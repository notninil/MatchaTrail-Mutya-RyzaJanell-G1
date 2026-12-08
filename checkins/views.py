from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Exists, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.models import User
from matchatrail.database import unique_violation
from matchatrail.pagination import SpreadPaginator

from .forms import CheckInForm
from .models import Cafe, CheckIn, Favorite, MenuItem
from .visit_reads import visit_drift, visit_rating, warn_if_visit_drift, with_visit_details
from .visit_writes import save_visit


CHECKIN_ORDER = ("-visited_on", "-created_at", "-pk")
TICKETS_FIRST_SPREAD = 3
TICKETS_PER_SPREAD = 4
STAMPS_PER_SPREAD = 12


def ticket_position(checkins, ticket_id):
    try:
        pk = int(ticket_id)
    except (ValueError, OverflowError):
        raise Http404 from None
    if not 0 < pk < 2**63:
        raise Http404
    ticket = get_object_or_404(
        checkins.select_related(None).only("pk", "visited_on", "created_at"), pk=pk,
    )
    return checkins.filter(
        Q(visited_on__gt=ticket.visited_on)
        | Q(visited_on=ticket.visited_on, created_at__gt=ticket.created_at)
        | Q(visited_on=ticket.visited_on, created_at=ticket.created_at, pk__gt=ticket.pk)
    ).count()


def explorer_required(view):
    """Login is enforced first; then only Explorers may continue (others get HTTP 403)."""
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.user.role != User.Role.EXPLORER:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


@login_required
@require_http_methods(["GET", "HEAD"])
def checkin_list(request):
    """Explorers see their own check-ins; Café Owners see check-ins at their own cafés (read-only)."""
    page_number = request.GET.get("page")
    stamp_view = False
    selected_cafe = None
    is_owner = request.user.role == User.Role.OWNER
    if is_owner:
        checkins = CheckIn.objects.filter(cafe__owner=request.user).select_related("cafe", "user")
        if "cafe" in request.GET:
            try:
                cafe_id = int(request.GET["cafe"])
            except ValueError:
                raise Http404 from None
            if not 0 < cafe_id < 2**63:
                raise Http404
            selected_cafe = get_object_or_404(Cafe, owner=request.user, pk=cafe_id)
            checkins = checkins.filter(cafe=selected_cafe)
        stats = checkins.aggregate(
            total=Count("id"), average=Avg(visit_rating()), drift=Count("id", filter=visit_drift()),
        )
        template = "checkins/owner_list.html"
    elif request.user.role == User.Role.EXPLORER:
        checkins = CheckIn.objects.filter(user=request.user).select_related("cafe")
        stats = checkins.aggregate(
            total=Count("id"), cafes=Count("cafe", distinct=True), drift=Count("id", filter=visit_drift()),
        )
        template = "checkins/list.html"
        stamp_view = request.GET.get("view") == "stamps"
    else:
        raise PermissionDenied
    warn_if_visit_drift(stats.pop("drift"))
    if not stamp_view:
        checkins = with_visit_details(checkins)
    if not is_owner and not stamp_view:
        checkins = checkins.annotate(cafe_saved=Exists(
            Favorite.objects.filter(user=request.user, cafe_id=OuterRef("cafe_id")),
        ))
    ordered = checkins.order_by(*CHECKIN_ORDER)
    if is_owner:
        paginator = SpreadPaginator(ordered, per_page=6, first_size=5)
    elif stamp_view:
        paginator = Paginator(ordered, STAMPS_PER_SPREAD)
    else:
        paginator = SpreadPaginator(ordered, per_page=TICKETS_PER_SPREAD, first_size=TICKETS_FIRST_SPREAD)
        if "ticket" in request.GET:
            position = ticket_position(checkins, request.GET["ticket"])
            page_number = paginator.number_for_index(position)
    page_obj = paginator.get_page(page_number)
    records = list(page_obj)
    left_count = (len(records) + 1) // 2
    if is_owner and page_obj.number == 1:
        left_count = min(2, left_count)
    elif not is_owner and not stamp_view and page_obj.number == 1:
        left_count = min(1, left_count)
    return render(request, template, {
        "checkins": records,
        "left_records": records[:left_count],
        "right_records": records[left_count:],
        "page_obj": page_obj,
        "stamp_view": stamp_view,
        "selected_cafe": selected_cafe,
        "stats": stats,
        "title": "Check-ins",
    })


def _save_checkin(request, form, success_message):
    if form.is_valid():
        try:
            visit = form.save(commit=False)
            visit.user = request.user
            with transaction.atomic():
                cafe = Cafe.objects.select_for_update().get(pk=visit.cafe_id)
                if not cafe.is_active and cafe.pk != form.original_cafe_id:
                    form.add_error("cafe", "This café is no longer available for check-in.")
                    return False
                item = form.cleaned_data.get("catalog_item")
                if item and not MenuItem.objects.filter(
                    pk=item.pk, cafe=cafe, status=MenuItem.Status.AVAILABLE, display_name=visit.drink_name,
                ).exists():
                    form.add_error("catalog_item", "This drink is no longer available.")
                    return False
                save_visit(visit)
        except Cafe.DoesNotExist:
            form.add_error("cafe", "This café is no longer available for check-in.")
        except IntegrityError as error:
            if unique_violation(error) not in {
                "checkins_one_per_cafe_per_day",
                "checkins_checkin.user_id, checkins_checkin.cafe_id, checkins_checkin.visited_on",
            }:
                raise
            form.add_error(None, "You already checked in at this café on that date.")
        else:
            messages.success(request, success_message, extra_tags="Saved")
            return True
    return False


@explorer_required
@require_http_methods(["GET", "POST"])
def checkin_create(request):
    initial = {}
    if request.method == "GET":
        initial = {
            field: request.GET[field]
            for field in ("cafe", "catalog_item")
            if field in request.GET and request.GET[field].isascii()
            and request.GET[field].isdigit() and len(request.GET[field]) <= 19
        }
    form = CheckInForm(request.POST if request.method == "POST" else None, user=request.user, initial=initial)
    if request.method == "POST" and _save_checkin(request, form, "Your check-in was added to your passport."):
        return redirect("checkin_list")
    return render(request, "checkins/form.html", {"form": form, "title": "New check-in", "editing": False})


@explorer_required
@require_http_methods(["GET", "POST"])
def checkin_update(request, pk):
    if request.method == "POST":
        checkin = get_object_or_404(CheckIn, pk=pk, user=request.user)
        form = CheckInForm(request.POST, instance=checkin, user=request.user)
    else:
        checkin = get_display_checkin(request.user, pk)
        form = CheckInForm(instance=checkin, user=request.user, initial={
            "drink_name": checkin.visit_drink, "rating": checkin.visit_rating, "notes": checkin.visit_notes,
        })
    if request.method == "POST" and _save_checkin(request, form, "Your check-in was updated."):
        return redirect("checkin_list")
    return render(request, "checkins/form.html",
                  {"form": form, "title": "Edit check-in", "editing": True, "checkin": checkin})


@explorer_required
@require_http_methods(["GET", "POST"])
def checkin_delete(request, pk):
    if request.method == "POST":
        checkin = get_object_or_404(CheckIn, pk=pk, user=request.user)
        checkin.delete()
        messages.success(request, "The check-in was removed from your passport.", extra_tags="Removed")
        return redirect("checkin_list")
    checkin = get_display_checkin(request.user, pk)
    return render(request, "checkins/confirm_delete.html", {"checkin": checkin, "title": "Delete check-in"})


def get_display_checkin(user, pk):
    visits = with_visit_details(CheckIn.objects.filter(user=user)).select_related("cafe")
    checkin = get_object_or_404(visits.annotate(has_visit_drift=visit_drift()), pk=pk)
    warn_if_visit_drift(int(checkin.has_visit_drift))
    return checkin


@explorer_required
@require_http_methods(["POST"])
def save_favorite(request, cafe_id):
    if not 0 < cafe_id < 2**63:
        raise Http404
    cafe = get_object_or_404(
        Cafe.objects.filter(checkins__user=request.user).distinct(), pk=cafe_id,
    )
    _, created = Favorite.objects.get_or_create(user=request.user, cafe=cafe)
    if created:
        messages.success(request, "Café saved.")
    return favorite_return(request)


@explorer_required
@require_http_methods(["POST"])
def remove_favorite(request, cafe_id):
    if not 0 < cafe_id < 2**63:
        raise Http404
    deleted, _ = Favorite.objects.filter(user=request.user, cafe_id=cafe_id).delete()
    if deleted:
        messages.success(request, "Café removed from Saved cafés.")
    return favorite_return(request)


def favorite_return(request):
    from urllib.parse import urlencode

    page = request.POST.get("page", "1")
    if not page.isascii() or not page.isdecimal() or len(page) > 10 or int(page) < 1:
        page = "1"
    if request.POST.get("source") == "overview":
        return redirect(reverse("explorer_dashboard") + "?" + urlencode({"saved_page": page}) + "#saved-cafes")
    return redirect(reverse("checkin_list") + "?" + urlencode({"page": page}))
