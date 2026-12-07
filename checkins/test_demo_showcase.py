from collections import Counter
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase

from accounts.models import User
from checkins.management.commands._demo_showcase import PLACES, TOTALS, fixture_visits
from checkins.models import Cafe, CheckIn, Favorite, MenuItem, Review


class DemoShowcaseTests(TestCase):
    def seed(self, **options):
        with patch.dict("os.environ", {
            "MATCHATRAIL_DEMO_EXPLORER_PASSWORD": "Fictional-test-journey-889!",
            "MATCHATRAIL_DEMO_OWNER_PASSWORD": "Fictional-test-journey-889!",
        }):
            call_command(
                "seed_demo", showcase=True, expect_backend=connection.vendor,
                stdout=StringIO(), **options,
            )

    def test_dry_run_is_read_only_and_seed_is_repeatable(self):
        self.seed(dry_run=True)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Cafe.objects.exists())
        self.seed()
        snapshot = list(CheckIn.objects.order_by("pk").values())
        self.seed()
        self.assertEqual(list(CheckIn.objects.order_by("pk").values()), snapshot)
        self.assertEqual(Review.objects.count(), len(snapshot))
        self.assertEqual(MenuItem.objects.count(), len({(v["cafe_id"], v["drink_name"]) for v in snapshot}))
        self.assertFalse(Favorite.objects.exists())
        for visit in CheckIn.objects.select_related("menu_item", "review"):
            self.assertEqual((visit.menu_item.cafe_id, visit.menu_item.display_name),
                             (visit.cafe_id, visit.drink_name))
            self.assertEqual((visit.review.rating, visit.review.notes), (visit.rating, visit.notes))
        owner = User.objects.get(username="owner_demo")
        explorer = User.objects.get(username="explorer_demo")
        self.assertEqual(explorer.checkins.count(), 36)
        self.assertEqual(explorer.checkins.values("cafe_id").distinct().count(), 12)
        self.assertEqual(owner.cafes.count(), 5)
        visits = CheckIn.objects.filter(cafe__owner=owner)
        self.assertEqual(Counter(visits.values_list("cafe__name", flat=True)), {
            place[0]: count for place, count in zip(PLACES, TOTALS)
        })
        self.assertEqual(visits.values("user_id").distinct().count(), 13)
        self.assertEqual(set(visits.values_list("rating", flat=True)), {1, 2, 3, 4, 5})
        self.assertEqual(visits.count(), 80)
        self.assertEqual(CheckIn.objects.count(), len(fixture_visits()))
        for user in (owner, explorer):
            self.assertFalse(user.is_staff or user.is_superuser)
            self.assertTrue(user.check_password("Fictional-test-journey-889!"))
        visitors = User.objects.filter(username__startswith="mt_demo_visitor_")
        self.assertEqual(visitors.count(), 12)
        self.assertTrue(all(not user.has_usable_password() for user in visitors))

    def test_existing_owner_assignments_are_preserved(self):
        owner = User.objects.create_user("owner_demo", "owner_demo@example.com", role=User.Role.OWNER)
        cafe = Cafe.objects.create(name="Legacy café", owner=owner)
        with self.assertRaisesMessage(CommandError, "Existing ownership preserved"):
            self.seed()
        cafe.refresh_from_db()
        self.assertEqual(cafe.owner, owner)
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(Cafe.objects.count(), 1)

    def test_conflicting_personal_cafe_is_preserved(self):
        name = PLACES[0][0]
        Cafe.objects.create(name=name, description="Private listing")
        with self.assertRaisesMessage(CommandError, "Existing listing and ownership preserved"):
            self.seed()
        self.assertEqual(Cafe.objects.get(name=name).description, "Private listing")
        self.assertFalse(User.objects.exists())
