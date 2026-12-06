from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from accounts.models import User
from matchatrail.database import unique_violation
from matchatrail.pagination import SpreadPaginator

from .forms import CheckInForm
from .models import Cafe, CheckIn


CHECKIN_ORDER = ("-visited_on", "-created_at", "-pk")
TICKETS_PER_SPREAD = 2
STAMPS_PER_SPREAD = 16


def ticket_spread(checkins, ticket_id):
    try:
        pk = int(ticket_id)
    except (ValueError, OverflowError):
        raise Http404 from None
    if not 0 < pk < 2**63:
        raise Http404
    ticket = get_object_or_404(
        checkins.select_related(None).only("pk", "visited_on", "created_at"), pk=pk,
    )
    ahead = checkins.filter(
        Q(visited_on__gt=ticket.visited_on)
        | Q(visited_on=ticket.visited_on, created_at__gt=ticket.created_at)
        | Q(visited_on=ticket.visited_on, created_at=ticket.created_at, pk__gt=ticket.pk)
    ).count()
    return ahead // TICKETS_PER_SPREAD + 1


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
        stats = checkins.aggregate(total=Count("id"), average=Avg("rating"))
        template = "checkins/owner_list.html"
    elif request.user.role == User.Role.EXPLORER:
        checkins = CheckIn.objects.filter(user=request.user).select_related("cafe")
        stats = checkins.aggregate(total=Count("id"), cafes=Count("cafe", distinct=True))
        template = "checkins/list.html"
        stamp_view = request.GET.get("view") == "stamps"
        if not stamp_view and "ticket" in request.GET:
            page_number = ticket_spread(checkins, request.GET["ticket"])
    else:
        raise PermissionDenied
    ordered = checkins.order_by(*CHECKIN_ORDER)
    if is_owner:
        paginator = SpreadPaginator(ordered, per_page=6, first_size=5)
    else:
        paginator = Paginator(ordered, STAMPS_PER_SPREAD if stamp_view else TICKETS_PER_SPREAD)
    page_obj = paginator.get_page(page_number)
    records = list(page_obj)
    left_count = (len(records) + 1) // 2
    if is_owner and page_obj.number == 1:
        left_count = min(2, left_count)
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
            with transaction.atomic():
                form.instance.user = request.user  # always the signed-in user, never client data
                form.save()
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
    form = CheckInForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST" and _save_checkin(request, form, "Your check-in was added to your passport."):
        return redirect("checkin_list")
    return render(request, "checkins/form.html", {"form": form, "title": "New check-in", "editing": False})


@explorer_required
@require_http_methods(["GET", "POST"])
def checkin_update(request, pk):
    checkin = get_object_or_404(CheckIn, pk=pk, user=request.user)  # others' records are a 404
    form = CheckInForm(request.POST if request.method == "POST" else None, instance=checkin, user=request.user)
    if request.method == "POST" and _save_checkin(request, form, "Your check-in was updated."):
        return redirect("checkin_list")
    return render(request, "checkins/form.html",
                  {"form": form, "title": "Edit check-in", "editing": True, "checkin": checkin})


@explorer_required
@require_http_methods(["GET", "POST"])
def checkin_delete(request, pk):
    checkin = get_object_or_404(CheckIn, pk=pk, user=request.user)
    if request.method == "POST":
        checkin.delete()
        messages.success(request, "The check-in was removed from your passport.", extra_tags="Removed")
        return redirect("checkin_list")
    return render(request, "checkins/confirm_delete.html", {"checkin": checkin, "title": "Delete check-in"})
