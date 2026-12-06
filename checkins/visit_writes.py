from django.db import DEFAULT_DB_ALIAS, router, transaction

from .migrations._visit_normalization_v1 import synchronize
from .models import CheckIn, MenuItem, Review


def synchronize_visit(visit, using):
    synchronize(
        visit, CheckIn.objects.using(using), MenuItem.objects.using(using),
        Review.objects.using(using),
    )


def save_visit(visit):
    """Persist the legacy visit first and synchronize while its write lock is held."""
    using = visit._state.db or router.db_for_write(CheckIn, instance=visit) or DEFAULT_DB_ALIAS
    with transaction.atomic(using=using):
        visit.save(using=using)
        synchronize_visit(visit, using)
    return visit
