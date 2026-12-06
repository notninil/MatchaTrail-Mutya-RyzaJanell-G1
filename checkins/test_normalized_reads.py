from datetime import date

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from checkins.migrations._visit_normalization_v1 import identity_key
from checkins.models import Cafe, CheckIn, MenuItem, Review
from checkins.visit_writes import save_visit


class NormalizedReadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.explorer = User.objects.create_user("normalized_explorer", "normalized-explorer@example.test")
        cls.owner = User.objects.create_user("normalized_owner", "normalized-owner@example.test", role=User.Role.OWNER)
        cls.other_owner = User.objects.create_user(
            "normalized_other_owner", "normalized-other@example.test", role=User.Role.OWNER,
        )
        cls.cafe = Cafe.objects.create(name="Normalization Tea", owner=cls.owner)
        cls.other_cafe = Cafe.objects.create(name="Private Tea", owner=cls.other_owner)

    def visit(self, day=1, **overrides):
        fields = dict(user=self.explorer, cafe=self.cafe, visited_on=date(2025, 1, day),
                      drink_name="Legacy label", rating=2, notes="Legacy notes")
        return save_visit(CheckIn(**(fields | overrides)))

    def diverge(self, visit, label="  Ube 茶  ", rating=5, notes="Exact normalized notes."):
        item = MenuItem.objects.create(
            cafe=visit.cafe, display_name=label, identity_key=identity_key(label),
        )
        CheckIn.objects.filter(pk=visit.pk).update(menu_item=item)
        Review.objects.filter(checkin=visit).update(rating=rating, notes=notes)
        return item

    def test_explorer_reads_normalized_label_rating_and_notes(self):
        visit = self.visit()
        menu = self.diverge(visit)
        self.client.force_login(self.explorer)
        with self.assertLogs("checkins.visit_reads", "WARNING"):
            response = self.client.get(reverse("explorer_dashboard"))
        self.assertContains(response, menu.display_name)
        self.assertNotContains(response, "Legacy label")
        with self.assertLogs("checkins.visit_reads", "WARNING"):
            response = self.client.get(reverse("checkin_list"), {"ticket": visit.pk})
        self.assertContains(response, menu.display_name)
        self.assertContains(response, "5/5")
        self.assertContains(response, "Exact normalized notes.")
        self.assertNotContains(response, "Legacy notes")
        with self.assertLogs("checkins.visit_reads", "WARNING"):
            form = self.client.get(reverse("checkin_update", args=[visit.pk])).context["form"]
        self.assertEqual([form[name].value() for name in ("drink_name", "rating", "notes")],
                         [menu.display_name, 5, "Exact normalized notes."])
        with self.assertLogs("checkins.visit_reads", "WARNING"):
            response = self.client.get(reverse("checkin_delete", args=[visit.pk]))
        self.assertContains(response, menu.display_name)
        self.assertContains(response, "5/5")

    def test_owner_read_aggregates_and_feedback_use_normalized_sources(self):
        first = self.visit()
        self.diverge(first)
        second = self.visit(day=2, notes="Hidden stale notes")
        CheckIn.objects.filter(pk=second.pk).update(menu_item_id=MenuItem.objects.get(
            cafe=self.cafe, identity_key=identity_key("  Ube 茶  "),
        ).pk)
        Review.objects.filter(checkin=second).update(rating=4, notes="")
        self.visit(cafe=self.other_cafe, drink_name="Private visitor order", notes="Private review text")
        self.client.force_login(self.owner)
        with self.assertLogs("checkins.visit_reads", "WARNING"):
            response = self.client.get(reverse("owner_dashboard"))
        self.assertEqual(response.context["stats"], {"cafes": 1, "visits": 2, "average": 4.5, "visitors": 1})
        cafe = response.context["right_cafes"][0]
        self.assertEqual(cafe.drink_counts, [{"drink_name": "  Ube 茶  ", "total": 2}])
        self.assertEqual(dict(cafe.rating_distribution), {1: 0, 2: 0, 3: 0, 4: 1, 5: 1})
        self.assertEqual(cafe.latest_visit, date(2025, 1, 2))
        self.assertEqual([f["notes"] for f in cafe.recent_feedback], ["Exact normalized notes."])
        self.assertNotContains(response, "Private review text")
        self.assertNotContains(response, "Hidden stale notes")
        with self.assertLogs("checkins.visit_reads", "WARNING"):
            response = self.client.get(reverse("checkin_list"), {"cafe": self.cafe.pk})
        self.assertEqual(response.context["stats"]["average"], 4.5)
        self.assertContains(response, "Exact normalized notes.")
        self.assertNotContains(response, "Hidden stale notes")
        self.assertEqual(self.client.get(reverse("checkin_list"), {"cafe": self.other_cafe.pk}).status_code, 404)

    def test_missing_or_foreign_relations_fall_back_and_report_drift(self):
        visit = self.visit()
        private_item = MenuItem.objects.create(
            cafe=self.other_cafe, display_name="Private menu item", identity_key=identity_key("Private menu item"),
        )
        CheckIn.objects.filter(pk=visit.pk).update(menu_item=private_item)
        Review.objects.filter(checkin=visit).delete()
        second = self.visit(day=2)
        CheckIn.objects.filter(pk=second.pk).update(menu_item=None)
        self.client.force_login(self.owner)
        with self.assertLogs("checkins.visit_reads", "WARNING") as captured:
            response = self.client.get(reverse("checkin_list"))
        self.assertRegex(captured.output[0], r"2 check-in")
        self.assertContains(response, "Legacy label")
        self.assertContains(response, "Legacy notes")
        self.assertNotContains(response, "Private menu item")
        call_command("reconcile_visits", expect_backend=connection.vendor, apply=True)
        response = self.client.get(reverse("checkin_list"))
        self.assertEqual(response.status_code, 200)

    def test_owner_list_query_count_stays_bounded_as_records_increase(self):
        self.visit()
        self.client.force_login(self.owner)
        with self.assertNumQueries(5):
            self.assertEqual(self.client.get(reverse("checkin_list")).status_code, 200)
        for day in range(2, 12):
            self.visit(day=day)
        with self.assertNumQueries(5):
            response = self.client.get(reverse("checkin_list"), {"page": 2})
        self.assertEqual(len(response.context["checkins"]), 6)
        self.assertEqual(response.context["stats"]["total"], 11)
