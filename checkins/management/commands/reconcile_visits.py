from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections, transaction

from checkins.migrations._visit_normalization_v1 import MenuIdentityConflict, identity_key
from checkins.models import CheckIn
from checkins.visit_writes import synchronize_visit


def out_of_sync(visit):
    item = visit.menu_item
    review = getattr(visit, "review", None)
    return (
        item is None or item.cafe_id != visit.cafe_id
        or item.identity_key != identity_key(visit.drink_name)
        or item.display_name != visit.drink_name
        or review is None or review.rating != visit.rating or review.notes != visit.notes
    )


class Command(BaseCommand):
    help = "Report or repair normalized visit drift after legacy writers have stopped."

    def add_arguments(self, parser):
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS, choices=tuple(connections))
        parser.add_argument("--expect-backend", choices=("sqlite", "postgresql"), required=True)
        parser.add_argument("--apply", action="store_true", help="Repair drift in one transaction.")

    def handle(self, *args, **options):
        alias = options["database"]
        applying = options["apply"]
        if connections[alias].vendor != options["expect_backend"]:
            raise CommandError("The selected database backend does not match --expect-backend.")
        checkins = CheckIn.objects.using(alias).order_by("pk")
        drift = 0
        try:
            with transaction.atomic(using=alias):
                if applying:
                    # Lock only legacy rows. The related rows can be absent or stale.
                    visits = checkins.select_for_update()
                else:
                    visits = checkins.select_related("menu_item", "review")
                for visit in visits.iterator(chunk_size=500):
                    if out_of_sync(visit):
                        drift += 1
                        if applying:
                            synchronize_visit(visit, alias)
        except MenuIdentityConflict as error:
            raise CommandError(str(error)) from None

        self.stdout.write(f"{'Repaired' if applying else 'Drifted'} visits: {drift}.")
        if drift and not applying:
            raise CommandError("Visit drift detected. Drain legacy writers before repairing.")
