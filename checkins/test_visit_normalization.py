from concurrent.futures import ThreadPoolExecutor
from datetime import date
from importlib import import_module
from io import StringIO
from threading import Barrier
from time import sleep
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, OperationalError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from accounts.models import User
from .migrations._visit_normalization_v1 import MenuIdentityConflict, identity_key
from .models import Cafe, CheckIn, Favorite, MenuItem, Review
from .visit_writes import save_visit


class VisitNormalizationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.explorer = User.objects.create_user("visit_explorer", "visits@example.test")
        cls.cafe = Cafe.objects.create(name="Visit lab")
        cls.other_cafe = Cafe.objects.create(name="Other visit lab")

    def visit(self, label="Usucha", cafe=None, day=1, **values):
        return CheckIn(
            user=self.explorer, cafe=cafe or self.cafe, drink_name=label,
            rating=4, visited_on=date(2025, 2, day), **values,
        )

    def test_backfill_preserves_exact_historical_content_and_timestamps(self):
        labels = (" Ube  茶 ", "Ube 茶", "ube 茶", "é", "é", " Ube  茶 ")
        for index, label in enumerate(labels, 1):
            self.visit(label, day=index, notes="" if index == 1 else "  Té\n茶  ").save()
        self.visit(labels[0], cafe=self.other_cafe).save()
        old = list(CheckIn.objects.order_by("pk").values())
        migration = import_module("checkins.migrations.0003_backfill_visit_details")
        for _ in range(2):
            with transaction.atomic():
                migration.backfill(apps, SimpleNamespace(connection=connection))
        self.assertEqual(MenuItem.objects.count(), 6)
        self.assertEqual(Review.objects.count(), 7)
        for before, current in zip(old, CheckIn.objects.select_related("menu_item", "review").order_by("pk")):
            for field, value in before.items():
                if field != "menu_item_id":
                    self.assertEqual(getattr(current, field), value)
            self.assertEqual(current.menu_item.display_name, before["drink_name"])
            self.assertEqual(current.menu_item.cafe_id, current.cafe_id)
            self.assertEqual(current.review.notes, before["notes"])
            self.assertEqual(current.review.rating, before["rating"])
        self.assertFalse(Favorite.objects.exists())

    def test_view_create_edit_cafe_and_drink_then_delete(self):
        self.client.force_login(self.explorer)
        data = {
            "cafe": self.cafe.pk, "drink_name": "Matcha Latte", "rating": 5,
            "notes": "", "visited_on": "2025-02-01",
        }
        self.assertRedirects(self.client.post(reverse("checkin_create"), data), reverse("checkin_list"))
        visit = CheckIn.objects.get()
        first_item = visit.menu_item
        self.assertEqual((visit.review.rating, visit.review.notes), (5, ""))
        data.update(cafe=self.other_cafe.pk, drink_name="Iced Matcha", rating=2, notes="Fresh review")
        self.assertRedirects(
            self.client.post(reverse("checkin_update", args=[visit.pk]), data), reverse("checkin_list"),
        )
        visit.refresh_from_db()
        self.assertEqual((visit.menu_item.cafe_id, visit.menu_item.display_name), (self.other_cafe.pk, "Iced Matcha"))
        self.assertEqual((visit.review.rating, visit.review.notes), (2, "Fresh review"))
        shared = save_visit(self.visit("Iced Matcha", cafe=self.other_cafe, day=2))
        self.assertEqual(shared.menu_item_id, visit.menu_item_id)
        self.assertRedirects(self.client.post(reverse("checkin_delete", args=[visit.pk])), reverse("checkin_list"))
        self.assertFalse(Review.objects.filter(pk=visit.pk).exists())
        self.assertTrue(Review.objects.filter(pk=shared.pk).exists())
        self.assertTrue(MenuItem.objects.filter(pk=first_item.pk).exists())
        self.assertTrue(MenuItem.objects.filter(pk=shared.menu_item_id).exists())

    def test_duplicate_legacy_write_does_not_leave_normalized_rows(self):
        save_visit(self.visit())
        with self.assertRaises(IntegrityError):
            save_visit(self.visit("Different label"))
        self.assertEqual(CheckIn.objects.count(), 1)
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(MenuItem.objects.count(), 1)

    def test_conflicting_identity_rolls_back_legacy_and_preserves_existing_item(self):
        item = MenuItem.objects.create(
            cafe=self.cafe, identity_key=identity_key("Usucha"), display_name="Conflicting label",
        )
        with self.assertRaises(MenuIdentityConflict):
            save_visit(self.visit())
        self.assertFalse(CheckIn.objects.exists())
        self.assertFalse(Review.objects.exists())
        item.refresh_from_db()
        self.assertEqual(item.display_name, "Conflicting label")

    def test_failed_review_rolls_back_an_edit_and_new_menu_identity(self):
        visit = save_visit(self.visit())
        original_item = visit.menu_item_id
        visit.drink_name = "New drink"
        visit.rating = 2
        with patch("django.db.models.query.QuerySet.update_or_create", side_effect=IntegrityError):
            with self.assertRaises(IntegrityError):
                save_visit(visit)
        visit.refresh_from_db()
        self.assertEqual((visit.drink_name, visit.rating, visit.menu_item_id), ("Usucha", 4, original_item))
        self.assertEqual(visit.review.rating, 4)
        self.assertEqual(MenuItem.objects.count(), 1)

    def test_reconcile_repairs_legacy_created_and_edited_visits_without_touching_timestamps(self):
        old = save_visit(self.visit())
        new = self.visit("Legacy creation", day=2)
        new.save()
        CheckIn.objects.filter(pk=old.pk).update(
            cafe=self.other_cafe, drink_name="Legacy edit", rating=1, notes="  Exact notes  ",
        )
        timestamps = list(CheckIn.objects.order_by("pk").values_list("created_at", "updated_at"))
        with self.assertRaisesMessage(CommandError, "Visit drift detected"):
            call_command("reconcile_visits", expect_backend=connection.vendor, stdout=StringIO())
        self.assertEqual(Review.objects.count(), 1)
        output = StringIO()
        call_command("reconcile_visits", expect_backend=connection.vendor, apply=True, stdout=output)
        self.assertIn("Repaired visits: 2", output.getvalue())
        old.refresh_from_db()
        new.refresh_from_db()
        self.assertEqual(old.menu_item.cafe_id, old.cafe_id)
        self.assertEqual(old.menu_item.display_name, "Legacy edit")
        self.assertEqual((old.review.rating, old.review.notes), (1, "  Exact notes  "))
        self.assertEqual(new.review.rating, 4)
        self.assertEqual(timestamps, list(CheckIn.objects.order_by("pk").values_list("created_at", "updated_at")))
        output = StringIO()
        call_command("reconcile_visits", expect_backend=connection.vendor, apply=True, stdout=output)
        self.assertIn("Repaired visits: 0", output.getvalue())


class ConcurrentMenuIdentityTests(TransactionTestCase):
    def test_simultaneous_visits_reuse_one_menu_identity(self):
        cafe = Cafe.objects.create(name="Concurrent cafe")
        users = [
            User.objects.create_user(f"visit_thread_{i}", f"visit-thread-{i}@example.test").pk
            for i in range(2)
        ]
        barrier = Barrier(2)

        def write(user_id):
            try:
                barrier.wait(timeout=10)
                for attempt in range(8):
                    try:
                        visit = save_visit(CheckIn(
                            user_id=user_id, cafe_id=cafe.pk, drink_name="Shared tea", rating=4,
                        ))
                        return visit.menu_item_id
                    except OperationalError as error:
                        # Django's shared in-memory SQLite test DB can reject a
                        # competing writer immediately. Retry the whole transaction.
                        if connection.vendor != "sqlite" or "locked" not in str(error) or attempt == 7:
                            raise
                        sleep(0.01 * (attempt + 1))
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            links = list(pool.map(write, users))
        self.assertEqual(links[0], links[1])
        self.assertEqual(MenuItem.objects.count(), 1)
        self.assertEqual(Review.objects.count(), 2)
