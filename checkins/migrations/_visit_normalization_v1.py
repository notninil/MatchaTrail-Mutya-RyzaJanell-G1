"""Frozen normalization primitives for migration 0003 and compatible writers."""

from hashlib import sha256


class MenuIdentityConflict(Exception):
    """An existing identity does not represent the exact recorded label."""


def identity_key(label):
    return sha256(label.encode("utf-8")).hexdigest()


def synchronize(visit, checkins, menu_items, reviews):
    key = identity_key(visit.drink_name)
    item, _ = menu_items.get_or_create(
        cafe_id=visit.cafe_id, identity_key=key,
        defaults={"display_name": visit.drink_name},
    )
    if item.display_name != visit.drink_name:
        raise MenuIdentityConflict("A café-scoped menu identity has a conflicting label.")
    if visit.menu_item_id != item.pk:
        checkins.filter(pk=visit.pk).update(menu_item_id=item.pk)
        visit.menu_item_id = item.pk
    reviews.update_or_create(
        checkin_id=visit.pk, defaults={"rating": visit.rating, "notes": visit.notes},
    )
