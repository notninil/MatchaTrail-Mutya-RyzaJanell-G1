from collections import defaultdict

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Max, Q, Window
from django.db.models.functions import RowNumber
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from checkins.models import Cafe, CheckIn, Favorite
from checkins.visit_reads import (
    drink_label, visit_drift, visit_rating, warn_if_visit_drift, with_visit_details,
)
from matchatrail.database import unique_violation
from matchatrail.pagination import SpreadPaginator
from .forms import ProfileForm, RegistrationForm
from .models import User


class RoleLoginView(LoginView):
    template_name = "login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        return reverse("dashboard")


@login_required
def dashboard(request):
    if request.user.role == User.Role.EXPLORER:
        return redirect("explorer_dashboard")

    if request.user.role == User.Role.OWNER:
        return redirect("owner_dashboard")

    raise PermissionDenied


@login_required
def explorer_dashboard(request):
    if request.user.role != User.Role.EXPLORER:
        raise PermissionDenied

    mine = CheckIn.objects.filter(user=request.user)
    stats = mine.aggregate(total=Count("pk"), drift=Count("pk", filter=visit_drift()))
    warn_if_visit_drift(stats["drift"])

    saved = Favorite.objects.filter(user=request.user).select_related("cafe").order_by("cafe__name", "cafe_id")
    saved_page = Paginator(saved, 8).get_page(request.GET.get("saved_page"))
    return render(request, "explorer_dashboard.html", {
        "saved_page": saved_page,
        "saved_open": "saved_page" in request.GET,
        "title": "Explorer dashboard",
        "recent": mine.select_related("cafe").annotate(visit_drink=drink_label()).order_by("-visited_on", "-created_at", "-pk")[:3],
        "total": stats["total"],
        "cafes": mine.values("cafe").distinct().count(),
    })


@login_required
def owner_dashboard(request):
    if request.user.role != User.Role.OWNER:
        raise PermissionDenied

    owned = Cafe.objects.filter(owner=request.user)
    stats = owned.aggregate(
        cafes=Count("pk", distinct=True),
        visits=Count("checkins"),
        average=Avg(visit_rating("checkins__")),
        drift=Count("checkins", filter=visit_drift("checkins__")),
        visitors=Count(
            "checkins__user", filter=Q(checkins__user__role=User.Role.EXPLORER), distinct=True,
        ),
    )
    warn_if_visit_drift(stats.pop("drift"))
    stars = range(1, 6)
    cafes = owned.alias(review_rating=visit_rating("checkins__")).annotate(
        checkin_count=Count("checkins"),
        avg_rating=Avg("review_rating"),
        latest_visit=Max("checkins__visited_on"),
        unique_visitors=Count(
            "checkins__user", filter=Q(checkins__user__role=User.Role.EXPLORER), distinct=True,
        ),
        **{f"rating_{star}": Count("checkins", filter=Q(review_rating=star)) for star in stars},
    ).order_by("name", "pk")
    page_obj = SpreadPaginator(cafes, per_page=8, first_size=4).get_page(request.GET.get("page"))
    records = list(page_obj)
    add_cafe_insights(records, request.user, stars)
    left_count = (len(records) + 1) // 2
    if page_obj.number == 1:
        left_count = 0

    return render(request, "owner_dashboard.html", {
        "title": "Café Owner dashboard",
        "left_cafes": records[:left_count],
        "right_cafes": records[left_count:],
        "page_obj": page_obj,
        "stats": stats,
    })


def add_cafe_insights(cafes, owner, stars):
    if not cafes:
        return

    visits = CheckIn.objects.filter(cafe__owner=owner, cafe_id__in=[cafe.pk for cafe in cafes])
    drinks_by_cafe = defaultdict(list)
    drinks = visits.annotate(visit_drink=drink_label()).values("cafe_id", "visit_drink").annotate(
        total=Count("pk"),
    ).order_by("cafe_id", "-total", "visit_drink")
    for drink in drinks:
        drinks_by_cafe[drink["cafe_id"]].append({"drink_name": drink["visit_drink"], "total": drink["total"]})

    feedback_by_cafe = defaultdict(list)
    recent_feedback = with_visit_details(visits).exclude(visit_notes="").annotate(
        feedback_rank=Window(
            RowNumber(),
            partition_by=F("cafe_id"),
            order_by=[F("visited_on").desc(), F("created_at").desc(), F("pk").desc()],
        ),
    ).filter(feedback_rank__lte=3).values(
        "cafe_id", "visited_on", "visit_drink", "visit_rating", "visit_notes",
    ).order_by("cafe_id", "feedback_rank")
    for feedback in recent_feedback:
        feedback_by_cafe[feedback["cafe_id"]].append({
            "visited_on": feedback["visited_on"], "drink_name": feedback["visit_drink"],
            "rating": feedback["visit_rating"], "notes": feedback["visit_notes"],
        })

    for cafe in cafes:
        cafe.drink_counts = drinks_by_cafe[cafe.pk]
        cafe.rating_distribution = [(star, getattr(cafe, f"rating_{star}")) for star in stars]
        cafe.recent_feedback = feedback_by_cafe[cafe.pk]


SETTINGS_CATEGORIES = {
    "account": "Account & Security",
    "appearance": "Appearance",
    "about": "About",
}


@login_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def account_settings(request, category="account"):
    if request.user.role not in (User.Role.EXPLORER, User.Role.OWNER):
        raise PermissionDenied
    if category not in SETTINGS_CATEGORIES:
        raise Http404

    form = None
    if category == "account":
        form = PasswordChangeForm(request.user, request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been updated.")
            return redirect("settings_category", category="account")
    elif request.method == "POST":
        return HttpResponseNotAllowed(["GET", "HEAD"])

    return render(request, "account_settings.html", {
        "category": category,
        "categories": SETTINGS_CATEGORIES,
        "category_title": SETTINGS_CATEGORIES[category],
        "form": form,
    })


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    form = ProfileForm(
        request.POST if request.method == "POST" else None,
        instance=request.user,
    )

    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()

        except IntegrityError as error:
            if unique_violation(error) != "accounts_email_ci_unique":
                raise

            form.add_error(
                "email",
                "This email address is already registered.",
            )

        else:
            messages.success(request, "Your profile has been updated.")
            return redirect("profile")

    return render(request, "profile.html", {
        "form": form,
        "title": "My profile",
    })


@require_http_methods(["GET", "POST"])
def register(request):
    form = RegistrationForm(
        request.POST if request.method == "POST" else None
    )

    if form.is_valid():
        try:
            with transaction.atomic():
                form.save()

        except IntegrityError as error:
            field = {
                "accounts_email_ci_unique": "email",
                "accounts_username_ci_unique": "username",
                "accounts_user_username_key": "username",
                "accounts_user.username": "username",
            }.get(unique_violation(error))

            if field is None:
                raise

            form.add_error(
                field,
                f"This {field} is already registered.",
            )

        else:
            messages.success(
                request,
                "Your Explorer account was created.",
            )
            return redirect("register")

    return render(request, "form.html", {
        "form": form,
        "title": "Create an Explorer account",
    })
