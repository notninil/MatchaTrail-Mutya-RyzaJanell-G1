from datetime import timedelta

from django.core.management import call_command
from django.db import connection
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from accounts.models import User
from .models import Cafe, CafeHour, CheckIn, MenuItem, Review


class OwnerCafeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("cafe_owner", "owner@example.test", role=User.Role.OWNER)
        cls.other = User.objects.create_user("other_owner", "other@example.test", role=User.Role.OWNER)
        cls.explorer = User.objects.create_user("cafe_explorer", "explorer@example.test")
        cls.legacy = Cafe.objects.create(name="Existing active café")

    def setUp(self):
        self.cafe_data = {
            "name": "Fern & Whisk", "description": "A matcha counter.",
            "address": "12 Fern Lane", "city": "Cebu City", "price_range": "2",
            "public_phone": "", "public_email": "fern@example.test",
        }
        self.drink = {"display_name": "Ceremonial latte", "description": "Uji matcha",
                      "price": "160.50", "status": "available"}

    def create_cafe(self, **changes):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("cafe_create"), {**self.cafe_data, **changes})
        cafe = Cafe.objects.get(name=changes.get("name", self.cafe_data["name"]))
        self.assertRedirects(response, reverse("cafe_manage_detail", args=[cafe.pk]))
        return cafe

    def add_drink(self, cafe, **changes):
        response = self.client.post(reverse("menu_create", args=[cafe.pk]), {**self.drink, **changes})
        self.assertRedirects(response, reverse("cafe_manage_detail", args=[cafe.pk]))
        return cafe.menu_items.get(display_name=changes.get("display_name", self.drink["display_name"]))

    def change_visibility(self, cafe, action):
        return self.client.post(reverse("cafe_visibility", args=[cafe.pk, action]))

    def check_in(self, cafe, item, days=0):
        return self.client.post(reverse("checkin_create"), {
            "cafe": cafe.pk, "catalog_item": item.pk, "rating": 5,
            "visited_on": timezone.localdate() - timedelta(days=days), "notes": "Rich and grassy.",
        })

    def test_contact_fields_render_and_save_blank_or_existing_values(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("cafe_create"))
        for field in ("public_phone", "public_email"):
            self.assertEqual(response.context["form"][field].value(), "")
        self.assertNotContains(response, "DatabaseDefault")
        cafe = self.create_cafe(public_phone="", public_email="")
        self.assertEqual((cafe.public_phone, cafe.public_email), ("", ""))
        url = reverse("cafe_edit", args=[cafe.pk])
        saved = {**self.cafe_data, "public_phone": "0321234567"}
        self.client.post(url, saved)
        response = self.client.get(url)
        for field in ("public_phone", "public_email"):
            self.assertEqual(response.context["form"][field].value(), saved[field])
            self.assertContains(response, f'value="{saved[field]}"')
        self.assertNotContains(response, "DatabaseDefault")
        invalid = self.client.post(url, {**saved, "public_email": "invalid"})
        self.assertFormError(invalid.context["form"], "public_email", "Enter a valid email address.")
        cafe.refresh_from_db()
        self.assertEqual(cafe.public_email, saved["public_email"])
        self.client.post(url, {**saved, "public_phone": "", "public_email": ""})
        cafe.refresh_from_db()
        self.assertEqual((cafe.public_phone, cafe.public_email), ("", ""))

    def test_manage_filters_and_return_links_are_owner_scoped(self):
        self.client.force_login(self.owner)
        cafes = {
            "published": Cafe.objects.create(name="Published One", owner=self.owner),
            "draft": Cafe.objects.create(name="Draft One", owner=self.owner, is_active=False),
            "archived": Cafe.objects.create(
                name="Archived One", owner=self.owner, is_active=False, is_archived=True,
            ),
        }
        Cafe.objects.create(name="Other Owner Only", owner=self.other)
        url = reverse("cafe_manage")
        default = self.client.get(url)
        self.assertContains(default, cafes["published"].name)
        self.assertNotContains(default, cafes["archived"].name)
        self.assertNotContains(default, cafes["draft"].name)
        self.assertContains(default, 'aria-current="page">Published</a>')
        for status in ("all", *cafes):
            response = self.client.get(url, {"status": status})
            href = url if status == "published" else f"{url}?status={status}"
            self.assertContains(response, f'href="{href}" aria-current="page">{status.title()}</a>')
            self.assertNotContains(response, "Other Owner Only")
            for key, cafe in cafes.items():
                if status in ("all", key):
                    self.assertContains(response, cafe.name)
                else:
                    self.assertNotContains(response, cafe.name)
        deletion_url = f"{url}{cafes['archived'].pk}/delete/"
        self.assertEqual(self.client.get(deletion_url).status_code, 404)
        self.assertEqual(self.client.post(deletion_url).status_code, 404)
        self.assertTrue(Cafe.objects.filter(pk=cafes["archived"].pk, is_archived=True).exists())
        response = self.client.post(
            reverse("cafe_visibility", args=[cafes["archived"].pk, "restore"]) + "?status=archived",
            {"return_to": "list"}, follow=True,
        )
        self.assertContains(response, "You have no archived cafés.")

    def test_owner_creation_edit_and_weekly_hours(self):
        cafe = self.create_cafe(owner=self.other.pk, is_active="true")
        self.assertEqual(cafe.owner, self.owner)
        self.assertFalse(cafe.is_active)
        self.create_cafe(name="A second owned café")
        self.assertEqual(self.owner.cafes.count(), 2)
        url = reverse("cafe_edit", args=[cafe.pk])
        self.assertRedirects(self.client.post(url, {**self.cafe_data, "address": "18 Fern Lane"}),
                             reverse("cafe_manage_detail", args=[cafe.pk]))
        cafe.refresh_from_db()
        self.assertEqual(cafe.address, "18 Fern Lane")
        hours = {"form-TOTAL_FORMS": "7", "form-INITIAL_FORMS": "7", "form-0-opens_at": "09:00"}
        url = reverse("cafe_hours", args=[cafe.pk])
        self.assertContains(self.client.post(url, hours), "Enter both times")
        self.assertFalse(cafe.hours.exists())
        hours.update({"form-0-closes_at": "18:00", "form-6-opens_at": "22:00", "form-6-closes_at": "02:00"})
        self.assertRedirects(self.client.post(url, hours), reverse("cafe_manage_detail", args=[cafe.pk]))
        self.assertEqual(cafe.hours.count(), 7)
        self.assertIsNone(cafe.hours.get(weekday=CafeHour.Weekday.TUESDAY).opens_at)
        self.assertEqual(cafe.hours.get(weekday=CafeHour.Weekday.SUNDAY).closes_at.hour, 2)

    def test_cross_owner_and_explorer_cannot_mutate(self):
        cafe = self.create_cafe()
        item = self.add_drink(cafe)
        other_cafe = Cafe.objects.create(name="Other owner's café", owner=self.other)
        self.client.force_login(self.other)
        for name, args in (
            ("cafe_edit", [cafe.pk]), ("cafe_visibility", [cafe.pk, "publish"]),
            ("cafe_hours", [cafe.pk]), ("menu_create", [cafe.pk]),
            ("menu_edit", [cafe.pk, item.pk]), ("menu_archive", [cafe.pk, item.pk]),
            ("menu_edit", [other_cafe.pk, item.pk]),
        ):
            with self.subTest(name=name, args=args):
                self.assertEqual(self.client.post(reverse(name, args=args), self.drink).status_code, 404)
        self.client.force_login(self.explorer)
        self.assertEqual(self.client.post(reverse("cafe_create"), self.cafe_data).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("cafe_visibility", args=[cafe.pk, "publish"])).status_code, 405)
        cafe.refresh_from_db()
        item.refresh_from_db()
        self.assertFalse(cafe.is_active)
        self.assertEqual(item.status, MenuItem.Status.AVAILABLE)

    def test_directory_search_and_publication_without_coordinates(self):
        cafe = self.create_cafe(city="Mandaue City")
        self.create_cafe(name="Private Fern Annex", address="28 Fern Lane", city="Mandaue City")
        form = self.client.get(reverse("cafe_edit", args=[cafe.pk]))
        self.assertNotContains(form, 'name="latitude"')
        self.assertNotContains(form, 'name="longitude"')
        self.change_visibility(cafe, "publish")
        cafe.refresh_from_db()
        self.assertTrue(cafe.is_active)
        self.client.force_login(self.explorer)
        response = self.client.get(reverse("cafe_discover"))
        self.assertContains(response, self.legacy.name)
        self.assertContains(response, escape(cafe.name))
        self.assertNotContains(response, "Private Fern Annex")
        self.assertNotContains(response, "cafe-map")
        for term in ("fErN & whiSk", "fern lane", "  MANDAUE  "):
            with self.subTest(term=term):
                results = self.client.get(reverse("cafe_discover"), {"q": term})
                self.assertEqual(list(results.context["cafes"]), [cafe])
                self.assertContains(results, reverse("cafe_detail", args=[cafe.pk]))
        empty = self.client.get(reverse("cafe_discover"), {"q": "Private Fern Annex"})
        self.assertContains(empty, "No cafés match")

    def test_owner_explorer_analytics_and_historical_integrity(self):
        cafe = self.create_cafe()
        item = self.add_drink(cafe)
        unavailable = self.add_drink(cafe, display_name="Seasonal bowl", status="unavailable")
        self.change_visibility(cafe, "publish")
        self.client.force_login(self.explorer)
        response = self.client.get(reverse("cafe_discover"))
        self.assertContains(response, f"<h2>{escape(cafe.name)}</h2>", html=True)
        detail = reverse("cafe_detail", args=[cafe.pk])
        self.assertContains(self.client.get(detail), "160.50")
        self.assertNotContains(self.client.get(detail), unavailable.display_name)
        response = self.check_in(self.legacy, item)
        self.assertContains(response, "Choose a drink from the selected café.")
        self.assertContains(self.check_in(cafe, unavailable), "Select a valid choice")
        self.assertFalse(CheckIn.objects.filter(user=self.explorer).exists())
        self.assertRedirects(self.check_in(cafe, item), reverse("checkin_list"))
        visit = CheckIn.objects.get(user=self.explorer)
        self.assertEqual(visit.menu_item, item)
        self.assertEqual(visit.drink_name, item.display_name)
        self.assertEqual(Review.objects.get(checkin=visit).rating, 5)
        self.client.force_login(self.owner)
        dashboard = self.client.get(reverse("owner_dashboard"))
        self.assertEqual(dashboard.context["stats"]["visits"], 1)
        self.assertContains(self.client.get(reverse("checkin_list")), "Rich and grassy.")
        edit = reverse("menu_edit", args=[cafe.pk, item.pk])
        self.assertRedirects(self.client.post(edit, {**self.drink, "display_name": "Reserve latte", "price": "175"}),
                             reverse("cafe_manage_detail", args=[cafe.pk]))
        replacement = cafe.menu_items.get(display_name="Reserve latte")
        item.refresh_from_db()
        self.assertEqual(item.status, MenuItem.Status.ARCHIVED)
        self.assertEqual(item.display_name, visit.drink_name)
        with self.assertRaises(ProtectedError):
            item.delete()
        with self.assertRaises(ProtectedError):
            cafe.delete()
        self.change_visibility(cafe, "archive")
        self.client.force_login(self.explorer)
        self.assertNotContains(self.client.get(reverse("cafe_discover")), cafe.name)
        self.assertContains(self.client.get(reverse("checkin_list")), visit.drink_name)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.client.force_login(self.owner)
        self.change_visibility(cafe, "restore")
        self.client.force_login(self.explorer)
        self.assertContains(self.client.get(detail), replacement.display_name)
        self.assertNotContains(self.client.get(detail), item.display_name)
        call_command("reconcile_visits", expect_backend=connection.vendor, verbosity=0)
