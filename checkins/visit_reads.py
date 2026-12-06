"""Normalized visit display with an observable compatibility fallback."""

import logging

from django.db.models import Case, F, Q, When
from django.db.models.functions import Coalesce


logger = logging.getLogger(__name__)


def drink_label(prefix=""):
    return Case(
        When(
            Q(**{f"{prefix}menu_item__cafe_id": F(f"{prefix}cafe_id")}),
            then=F(f"{prefix}menu_item__display_name"),
        ),
        default=F(f"{prefix}drink_name"),
    )


def visit_rating(prefix=""):
    return Coalesce(f"{prefix}review__rating", f"{prefix}rating")


def visit_notes(prefix=""):
    return Coalesce(f"{prefix}review__notes", f"{prefix}notes")


def visit_drift(prefix=""):
    return (
        Q(**{f"{prefix}menu_item__isnull": True})
        | Q(**{f"{prefix}review__isnull": True})
        | ~Q(**{f"{prefix}menu_item__cafe_id": F(f"{prefix}cafe_id")})
        | ~Q(**{f"{prefix}menu_item__display_name": F(f"{prefix}drink_name")})
        | ~Q(**{f"{prefix}review__rating": F(f"{prefix}rating")})
        | ~Q(**{f"{prefix}review__notes": F(f"{prefix}notes")})
    )


def with_visit_details(visits):
    return visits.annotate(
        visit_drink=drink_label(), visit_rating=visit_rating(), visit_notes=visit_notes(),
    )


def warn_if_visit_drift(count):
    if count:
        logger.warning(
            "Normalized visit drift detected in %d check-in(s); run reconcile_visits.", count,
        )
