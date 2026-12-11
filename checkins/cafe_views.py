from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.models import User

from .cafe_forms import CafeForm, CatalogForm, WeeklyHoursFormSet
from .migrations._visit_normalization_v1 import identity_key
from .models import Cafe, CafeHour, MenuItem
from .views import explorer_required


CAFE_FILTERS = {
    "all": ("All", Q(), "You have no cafés yet. Add a café to begin a draft."),
    "published": ("Published", Q(is_active=True, is_archived=False), "You have no published cafés."),
    "draft": ("Draft", Q(is_active=False, is_archived=False), "You have no draft cafés."),
    "archived": ("Archived", Q(is_archived=True), "You have no archived cafés."),
}


def status_filter(request):
    status = request.GET.get("status")
    return status if status in CAFE_FILTERS else "published"


def status_query(request):
    status = status_filter(request)
    return f"?status={status}" if status != "published" else ""


def manage_redirect(request, pk=None):
    url = reverse("cafe_manage_detail", args=[pk]) if pk is not None else reverse("cafe_manage")
    return redirect(url + status_query(request))


def owner_required(view):
    @login_required
    @wraps(view)
    def secured(request, *args, **kwargs):
        if request.user.role != User.Role.OWNER:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return secured


def owned_cafe(request, pk, lock=False):
    cafes = Cafe.objects.filter(owner=request.user)
    return get_object_or_404(cafes.select_for_update() if lock else cafes, pk=pk)


def catalog(cafe):
    return cafe.menu_items.exclude(status=MenuItem.Status.UNLISTED).order_by("display_name")


@owner_required
@require_safe
def manage_cafes(request):
    status = status_filter(request)
    _, predicate, empty_state = CAFE_FILTERS[status]
    return render(request, "cafes/manage.html", {
        "cafes": request.user.cafes.filter(predicate), "status": status, "empty_state": empty_state,
        "filters": [(key, value[0]) for key, value in CAFE_FILTERS.items()],
        "status_query": status_query(request),
    })


@owner_required
@require_http_methods(["GET", "POST"])
def edit_cafe(request, pk=None):
    with transaction.atomic():
        cafe = owned_cafe(request, pk, lock=request.method == "POST") if pk is not None else Cafe(
            owner=request.user, is_active=False,
        )
        form = CafeForm(request.POST if request.method == "POST" else None, instance=cafe)
        if request.method == "POST" and form.is_valid():
            try:
                with transaction.atomic():
                    cafe = form.save(commit=False)
                    cafe.save(update_fields=tuple(CafeForm.Meta.fields) if cafe.pk else None)
            except IntegrityError:
                if not Cafe.objects.filter(name=cafe.name).exclude(pk=cafe.pk).exists():
                    raise
                form.add_error("name", "A café with this name already exists.")
            else:
                messages.success(request, "Café details saved.")
                return manage_redirect(request, cafe.pk)
    return render(request, "cafes/cafe_form.html", {
        "form": form, "cafe": cafe, "status_query": status_query(request),
    })


@owner_required
@require_safe
def manage_cafe(request, pk):
    cafe = owned_cafe(request, pk)
    return render(request, "cafes/manage_detail.html", {
        "cafe": cafe, "items": catalog(cafe), "status_query": status_query(request),
    })


@owner_required
@require_POST
def cafe_visibility(request, pk, action):
    if action not in ("publish", "archive", "restore"):
        raise Http404
    with transaction.atomic():
        cafe = owned_cafe(request, pk, lock=True)
        if action == "archive":
            cafe.is_active, cafe.is_archived = False, True
        elif (action == "restore") != cafe.is_archived:
            messages.error(request, "This action is unavailable for the current listing status.")
            return manage_redirect(request, pk)
        else:
            cafe.is_active, cafe.is_archived = True, False
        cafe.save(update_fields=["is_active", "is_archived"])
    messages.success(request, "Café archived." if action == "archive" else "Café is now published.")
    if request.POST.get("return_to") == "list":
        return manage_redirect(request)
    return manage_redirect(request, pk)


@owner_required
@require_http_methods(["GET", "POST"])
def edit_hours(request, pk):
    with transaction.atomic():
        cafe = owned_cafe(request, pk, lock=request.method == "POST")
        by_day = {hours.weekday: hours for hours in cafe.hours.all()}
        weekdays = CafeHour.Weekday
        initial = [
            {"opens_at": by_day[day].opens_at, "closes_at": by_day[day].closes_at} if day in by_day else {}
            for day in weekdays
        ]
        formset = WeeklyHoursFormSet(request.POST if request.method == "POST" else None, initial=initial)
        if request.method == "POST" and formset.is_valid():
            for day, form in zip(weekdays, formset.forms, strict=True):
                CafeHour.objects.update_or_create(cafe=cafe, weekday=day, defaults=form.cleaned_data)
            messages.success(request, "Weekly hours saved.")
            return manage_redirect(request, pk)
    return render(request, "cafes/hours.html", {
        "cafe": cafe, "formset": formset, "days": list(zip(weekdays, formset.forms)),
        "status_query": status_query(request),
    })


def save_catalog_item(cafe, original, data):
    label = data["display_name"]
    key = identity_key(label)
    # Recorded labels are immutable. A rename uses a different identity and archives the old listing.
    item, _ = MenuItem.objects.get_or_create(
        cafe=cafe, identity_key=key, defaults={"display_name": label},
    )
    if item.display_name != label:
        return "This name conflicts with an existing drink identity."
    if item != original and item.status in (MenuItem.Status.AVAILABLE, MenuItem.Status.UNAVAILABLE):
        return "A listed drink already uses this name."
    for field in ("description", "price", "status"):
        setattr(item, field, data[field])
    item.save(update_fields=["description", "price", "status"])
    if original is not None and item != original:
        original.status = MenuItem.Status.ARCHIVED
        original.save(update_fields=["status"])
    return None


@owner_required
@require_http_methods(["GET", "POST"])
def edit_menu_item(request, pk, item_pk=None):
    with transaction.atomic():
        cafe = owned_cafe(request, pk, lock=request.method == "POST")
        item = get_object_or_404(catalog(cafe), pk=item_pk) if item_pk is not None else None
        initial = {"status": MenuItem.Status.AVAILABLE}
        if item:
            initial.update(display_name=item.display_name, description=item.description, price=item.price)
            if item.status != MenuItem.Status.ARCHIVED:
                initial["status"] = item.status
        form = CatalogForm(request.POST if request.method == "POST" else None, initial=initial)
        if request.method == "POST" and form.is_valid():
            error = save_catalog_item(cafe, item, form.cleaned_data)
            if error:
                form.add_error("display_name", error)
            else:
                messages.success(request, "Drink saved.")
                return manage_redirect(request, pk)
    return render(request, "cafes/menu_form.html", {
        "cafe": cafe, "item": item, "form": form, "status_query": status_query(request),
    })


@owner_required
@require_POST
def archive_menu_item(request, pk, item_pk):
    with transaction.atomic():
        cafe = owned_cafe(request, pk, lock=True)
        item = get_object_or_404(catalog(cafe), pk=item_pk)
        item.status = MenuItem.Status.ARCHIVED
        item.save(update_fields=["status"])
    messages.success(request, "Drink archived.")
    return manage_redirect(request, pk)


@explorer_required
@require_safe
def discover(request):
    query = request.GET.get("q", "").strip()[:120]
    cafes = Cafe.objects.filter(is_active=True)
    if query:
        cafes = cafes.filter(
            Q(name__icontains=query) | Q(address__icontains=query) | Q(city__icontains=query),
        )
    return render(request, "cafes/discover.html", {"cafes": cafes, "query": query})


@explorer_required
@require_safe
def cafe_detail(request, pk):
    cafe = get_object_or_404(Cafe, is_active=True, pk=pk)
    return render(request, "cafes/detail.html", {
        "cafe": cafe, "items": cafe.menu_items.filter(status=MenuItem.Status.AVAILABLE).order_by("display_name"),
    })
