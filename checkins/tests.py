from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError, connection, transaction
from django.forms import ModelForm
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from .forms import CheckInForm
from .models import Cafe, CheckIn


class CheckInTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.explorer = User.objects.create_user("explorer_test", "explorer@test.example")
        cls.other = User.objects.create_user("other_test", "other@test.example")
        cls.owner = User.objects.create_user(
            "owner_test", "owner@test.example", role=User.Role.OWNER,
        )
        cls.cafe = Cafe.objects.create(name="Test Cafe", owner=cls.owner)
        cls.other_cafe = Cafe.objects.create(name="Other Cafe")
        cls.inactive = Cafe.objects.create(name="Inactive Cafe", is_active=False)
        cls.visit = CheckIn.objects.create(
            user=cls.other, cafe=cls.cafe, drink_name="Other drink", rating=4,
        )
        cls.unowned = CheckIn.objects.create(
            user=cls.other, cafe=cls.other_cafe, drink_name="Private drink", rating=4,
        )

    def setUp(self):
        self.client.force_login(self.explorer)
        self.create_url = reverse("checkin_create")
        self.list_url = reverse("checkin_list")
        self.data = {
            "cafe": self.cafe.pk,
            "drink_name": "Matcha latte",
            "rating": 5,
            "visited_on": timezone.localdate().isoformat(),
            "notes": "Test note",
        }

    def create_own(self):
        return CheckIn.objects.create(
            user=self.explorer, cafe=self.cafe, drink_name="Own drink", rating=4,
        )

    def mutation_urls(self, pk):
        return (
            self.create_url,
            reverse("checkin_update", args=[pk]),
            reverse("checkin_delete", args=[pk]),
        )

    def checkin_snapshot(self):
        return list(CheckIn.objects.order_by("pk").values())

    def assert_invalid_create(self, data, field, error_code):
        before = self.checkin_snapshot()
        response = self.client.post(self.create_url, data)
        self.assertEqual(response.status_code, 200)
        errors = response.context["form"].errors.as_data()
        self.assertIn(error_code, [error.code for error in errors.get(field, [])])
        self.assertEqual(self.checkin_snapshot(), before)

    def test_create_valid(self):
        response = self.client.post(
            self.create_url, {**self.data, "user": self.other.pk}, follow=True,
        )
        self.assertRedirects(response, self.list_url)
        visit = CheckIn.objects.get(drink_name=self.data["drink_name"])
        self.assertEqual(visit.user, self.explorer)
        self.assertEqual(visit.cafe, self.cafe)
        self.assertEqual(visit.rating, self.data["rating"])
        self.assertEqual(visit.visited_on.isoformat(), self.data["visited_on"])
        self.assertEqual(visit.notes, self.data["notes"])
        self.assertContains(response, "Your check-in was added")
        self.assertContains(response, 'class="notice notice-success notice-stamped"', count=1)
        self.assertContains(response, "Matcha Boarding Pass")

    def test_stamp_collection_links_to_the_explorers_own_ticket(self):
        stamp_url = f"{self.list_url}?view=stamps"
        self.assertContains(self.client.get(stamp_url), "Spread 1 of 1")
        own = self.create_own()
        response = self.client.get(stamp_url)
        self.assertContains(response, "Stamp collection")
        self.assertContains(response, f'href="{self.list_url}?ticket={own.pk}#ticket-{own.pk}"', count=1)
        self.assertNotContains(response, f'#ticket-{self.visit.pk}"')
        self.assertNotContains(response, f'#ticket-{self.unowned.pk}"')
        self.assertContains(self.client.get(self.list_url), f'id="ticket-{own.pk}"')
        self.assertEqual(self.client.get(self.list_url, {"ticket": self.visit.pk}).status_code, 404)

        self.client.force_login(self.owner)
        response = self.client.get(stamp_url)
        self.assertContains(response, "Guestbook entries")
        self.assertNotContains(response, "destination-stamp")
        self.assertNotContains(response, self.unowned.drink_name)

    def test_spreads_keep_all_records_in_order_across_collection_views(self):
        today = timezone.localdate()
        visits = [
            CheckIn.objects.create(
                user=self.explorer, cafe=self.cafe, drink_name=f"Journey {index}",
                rating=4, visited_on=today - timedelta(days=index),
            )
            for index in range(33)
        ]
        for role, mode, total, size, ordered in (
            (self.explorer, "stamps", 3, 12, visits),
            (self.explorer, "", 9, 4, visits),
            (self.owner, "", 6, 6, [visits[0], self.visit, *visits[1:]]),
        ):
            self.client.force_login(role)
            seen = []
            for number in range(1, total + 1):
                response = self.client.get(self.list_url, {"view": mode, "page": number})
                spread = response.context["page_obj"]
                self.assertEqual(spread.paginator.num_pages, total)
                self.assertLessEqual(len(spread), size)
                self.assertEqual(spread.start_index(), len(seen) + 1)
                if role == self.owner:
                    self.assertEqual(len(response.context["left_records"]), 2 if number == 1 else 3)
                else:
                    chapter = "Stamp collection" if mode else "Boarding passes"
                    heading = f"<h1>{chapter}</h1>" if number == 1 else f'<h1 class="visually-hidden">{chapter}</h1>'
                    self.assertContains(response, heading, count=1, html=True)
                    self.assertNotContains(response, "Destination impressions")
                    self.assertNotContains(response, "Journey records")
                    if not mode:
                        self.assertEqual(len(response.context["left_records"]), 1 if number in (1, total) else 2)
                self.assertContains(response, f"Spread {number} of {total}")
                self.assertContains(response, f"{2 * number - 1:02d}</span>")
                self.assertContains(response, f"{2 * number:02d}</span>")
                seen.extend(response.context["left_records"])
                seen.extend(response.context["right_records"])
                self.assertEqual(spread.end_index(), len(seen))
            self.assertEqual(seen, ordered)
            for invalid, expected in (("not-a-page", 1), ("999", total)):
                response = self.client.get(self.list_url, {"view": mode, "page": invalid})
                self.assertEqual(response.context["page_obj"].number, expected)

        self.client.force_login(self.explorer)
        for index, number in ((0, 1), (2, 1), (3, 2), (6, 2), (7, 3), (32, 9)):
            with self.subTest(index=index):
                ticket = visits[index]
                response = self.client.get(self.list_url, {"ticket": ticket.pk})
                self.assertEqual(response.context["page_obj"].number, number)
                self.assertContains(response, f'id="ticket-{ticket.pk}"', count=1)

    def test_ticket_spread_capacities_reflow_after_create_and_delete(self):
        for size in range(5):
            with self.subTest(visits=size):
                if size:
                    response = self.client.post(self.create_url, {
                        **self.data, "visited_on": timezone.localdate() - timedelta(days=size),
                    })
                    self.assertRedirects(response, self.list_url)
                response = self.client.get(self.list_url)
                self.assertEqual(len(response.context["left_records"]), min(size, 1))
                self.assertEqual(len(response.context["right_records"]), max(0, min(size, 3) - 1))
                self.assertEqual(response.context["page_obj"].paginator.num_pages, 1 if size < 4 else 2)
        last = CheckIn.objects.filter(user=self.explorer).order_by("visited_on").first()
        response = self.client.post(reverse("checkin_delete", args=[last.pk]))
        self.assertRedirects(response, self.list_url)
        self.assertContains(self.client.get(self.list_url, {"page": 2}), "Spread 1 of 1")

    def test_stamp_shapes_are_consistent_and_preserve_full_cafe_names(self):
        names = ["Midori Matcha House", "Usucha Veranda", "Moss and Whisk", "Tencha Reading Room",
                 "Ember Tea Counter", "Komorebi Tea Studio", "Little Kyoto Café", "Moon Garden Tea " * 7]
        cafes = [Cafe.objects.create(name=name.strip()) for name in names]
        today = timezone.localdate()
        for days in (0, 1):
            for cafe in cafes:
                CheckIn.objects.create(
                    user=self.explorer, cafe=cafe, drink_name="Matcha latte", rating=4,
                    visited_on=today - timedelta(days=days),
                )
        first = self.client.get(self.list_url, {"view": "stamps"})
        second = self.client.get(self.list_url, {"view": "stamps", "page": 2})
        shapes = set()
        for cafe in cafes:
            visits = CheckIn.objects.filter(user=self.explorer, cafe=cafe)
            variants = []
            for visit in visits:
                for response in (first, second):
                    link = f'href="{self.list_url}?ticket={visit.pk}#ticket-{visit.pk}"'
                    for stamp in response.content.decode().split('<a class="destination-stamp ')[1:]:
                        opening, content = stamp.split(">", 1)
                        if link in opening:
                            variants.append(opening.split('"', 1)[0])
                            self.assertIn(f"<strong>{cafe.name}</strong>", content)
                            self.assertIn(visit.visited_on.isoformat(), content)
            self.assertEqual(len(variants), 2)
            self.assertEqual(variants[0], variants[1])
            shapes.add(variants[0])
        self.assertEqual(len(shapes), 8)

    def test_owner_cafe_spread_keeps_non_owned_cafes_out(self):
        cafes = [
            Cafe.objects.create(name=f"Ledger {index:02d}", owner=self.owner)
            for index in range(8)
        ]
        for explorer in (self.explorer, self.other):
            CheckIn.objects.create(user=explorer, cafe=cafes[0], drink_name="Tea", rating=5)
        outsider = User.objects.create_user("unrelated_visitor", "outsider@test.example")
        other_owner = User.objects.create_user(
            "other_owner", "other-owner@test.example", role=User.Role.OWNER,
        )
        self.other_cafe.owner = other_owner
        self.other_cafe.save(update_fields=["owner"])
        CheckIn.objects.create(user=outsider, cafe=self.other_cafe, drink_name="Tea", rating=1)
        self.client.force_login(self.owner)
        first = self.client.get(reverse("owner_dashboard"))
        self.assertEqual(first.context["stats"]["cafes"], 9)
        self.assertEqual(first.context["stats"]["visits"], 3)
        self.assertAlmostEqual(first.context["stats"]["average"], 14 / 3)
        self.assertEqual(first.context["stats"]["visitors"], 2)
        self.assertEqual(first.context["left_cafes"], [])
        self.assertEqual(first.context["right_cafes"], cafes[:4])
        self.assertEqual(first.context["right_cafes"][0].unique_visitors, 2)
        response = self.client.get(reverse("owner_dashboard"), {"page": 2})
        self.assertEqual(response.context["page_obj"].number, 2)
        self.assertEqual(response.context["left_cafes"] + response.context["right_cafes"], cafes[4:] + [self.cafe])
        self.assertEqual(response.context["stats"], first.context["stats"])
        self.assertNotContains(response, self.other_cafe.name)

    def test_owner_performance_shows_empty_counts_without_inventing_a_rating(self):
        owner = User.objects.create_user("empty_owner", role=User.Role.OWNER)
        self.client.force_login(owner)
        response = self.client.get(reverse("owner_dashboard"))
        self.assertEqual(response.context["stats"], {
            "cafes": 0, "visits": 0, "average": None, "visitors": 0,
        })
        self.assertContains(response, "Not yet rated")

    def test_owner_cafe_insights_aggregate_all_owned_visits_and_limit_recent_feedback(self):
        empty = Cafe.objects.create(name="Empty café", owner=self.owner)
        today = timezone.localdate()
        for days, drink, rating, notes in [
            (0, "Hojicha", 1, ""),
            (1, "Latte", 5, "Newest note"),
            (2, "Latte", 5, "Second note"),
            (3, "Usucha", 2, "Third note"),
            (4, "Latte", 3, "Older note"),
        ]:
            CheckIn.objects.create(
                user=self.explorer, cafe=self.cafe, visited_on=today - timedelta(days=days),
                drink_name=drink, rating=rating, notes=notes,
            )
        other_owner = User.objects.create_user(
            "insight_owner", "insight-owner@test.example", role=User.Role.OWNER,
        )
        self.other_cafe.owner = other_owner
        self.other_cafe.save(update_fields=["owner"])
        CheckIn.objects.create(
            user=self.explorer, cafe=self.other_cafe, drink_name="Foreign drink",
            rating=5, notes="Foreign feedback",
        )
        self.client.force_login(self.owner)
        response = self.client.get(reverse("owner_dashboard"))
        results = {cafe.pk: cafe for cafe in response.context["right_cafes"]}
        self.assertEqual(set(results), {empty.pk, self.cafe.pk})
        cafe = results[self.cafe.pk]
        self.assertEqual([(d["drink_name"], d["total"]) for d in cafe.drink_counts], [
            ("Latte", 3), ("Hojicha", 1), ("Other drink", 1), ("Usucha", 1),
        ])
        self.assertEqual(cafe.rating_distribution, [(1, 1), (2, 1), (3, 1), (4, 1), (5, 2)])
        self.assertEqual(cafe.latest_visit, today)
        self.assertEqual([row["notes"] for row in cafe.recent_feedback], [
            "Newest note", "Second note", "Third note",
        ])
        self.assertIsNone(results[empty.pk].latest_visit)
        self.assertEqual(results[empty.pk].drink_counts, [])
        self.assertEqual(results[empty.pk].recent_feedback, [])
        self.assertContains(response, "No recorded check-ins yet.")
        self.assertContains(response, "5 / 5 stars")
        self.assertContains(response, "See all recorded drinks")
        self.assertNotContains(response, "Older note")
        self.assertNotContains(response, "Foreign drink")
        self.assertNotContains(response, "Foreign feedback")

    def test_owner_cafe_filter_scopes_results_and_pagination(self):
        second = Cafe.objects.create(name="Second owned café", owner=self.owner)
        CheckIn.objects.create(user=self.other, cafe=second, drink_name="Unfiltered drink", rating=1)
        other_owner = User.objects.create_user(
            "other_owner", "other-owner@test.example", role=User.Role.OWNER,
        )
        self.other_cafe.owner = other_owner
        self.other_cafe.save(update_fields=["owner"])
        for days in range(1, 7):
            CheckIn.objects.create(
                user=self.other, cafe=self.cafe, drink_name="Tea", rating=5,
                visited_on=timezone.localdate() - timedelta(days=days),
            )
        self.client.force_login(self.owner)
        overview = self.client.get(reverse("owner_dashboard"))
        self.assertContains(overview, f'{self.list_url}?cafe={self.cafe.pk}')
        for page, size, other_page in [(1, 5, 2), (2, 2, 1)]:
            response = self.client.get(self.list_url, {"cafe": self.cafe.pk, "page": page})
            self.assertEqual(response.context["stats"]["total"], 7)
            self.assertEqual(len(response.context["checkins"]), size)
            self.assertTrue(all(visit.cafe_id == self.cafe.pk for visit in response.context["checkins"]))
            self.assertContains(response, f'?cafe={self.cafe.pk}&amp;page={other_page}')
        for cafe in [self.other_cafe.pk, "invalid", "0", str(2**63)]:
            self.assertEqual(self.client.get(self.list_url, {"cafe": cafe}).status_code, 404)

    def test_empty_create_and_update_display_required_errors(self):
        visit = self.create_own()
        before = self.checkin_snapshot()
        urls = (self.create_url, reverse("checkin_update", args=[visit.pk]))
        for url in urls:
            with self.subTest(url=url):
                response = self.client.post(url, {})
                self.assertEqual(response.status_code, 200)
                form = response.context["form"]
                self.assertTrue(form.is_bound)
                for field in ("cafe", "drink_name", "rating", "visited_on"):
                    self.assertTrue(form.has_error(field, "required"), field)
        self.assertEqual(self.checkin_snapshot(), before)

    def test_missing_required_fields(self):
        for field in ("cafe", "drink_name", "rating", "visited_on"):
            with self.subTest(field=field):
                data = self.data.copy()
                del data[field]
                self.assert_invalid_create(data, field, "required")

    def test_invalid_rating(self):
        for rating in (0, 6, "invalid"):
            with self.subTest(rating=rating):
                self.assert_invalid_create({**self.data, "rating": rating}, "rating", "invalid_choice")

    def test_future_date(self):
        future = timezone.localdate() + timedelta(days=1)
        self.assert_invalid_create({**self.data, "visited_on": future.isoformat()}, "visited_on", None)

    def test_duplicate(self):
        self.create_own()
        before = self.checkin_snapshot()
        response = self.client.post(self.create_url, self.data)
        self.assertContains(response, "Edit that check-in instead.")
        self.assertNotContains(response, "notice-stamped")
        self.assertEqual(self.checkin_snapshot(), before)

    def test_invalid_or_inactive_cafe(self):
        for cafe in ("invalid", self.inactive.pk, 2**63):
            with self.subTest(cafe=cafe):
                self.assert_invalid_create({**self.data, "cafe": cafe}, "cafe", "invalid_choice")

    def test_login_required(self):
        self.client.logout()
        before = self.checkin_snapshot()
        for url in (self.list_url, *self.mutation_urls(self.visit.pk)):
            with self.subTest(url=url):
                target = f"{reverse('login')}?next={url}"
                self.assertRedirects(self.client.get(url), target, fetch_redirect_response=False)
                self.assertRedirects(
                    self.client.post(url, self.data), target, fetch_redirect_response=False,
                )
        self.assertEqual(self.checkin_snapshot(), before)

    def test_other_record_blocked(self):
        before = self.checkin_snapshot()
        for url in self.mutation_urls(self.visit.pk)[1:]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, self.data).status_code, 404)
        self.assertEqual(self.checkin_snapshot(), before)

    def test_edit_own(self):
        visit = self.create_own()
        url = reverse("checkin_update", args=[visit.pk])
        data = {**self.data, "cafe": self.other_cafe.pk, "user": self.other.pk}
        original_ids = set(CheckIn.objects.values_list("pk", flat=True))
        response = self.client.post(url, data, follow=True)
        self.assertRedirects(response, self.list_url)
        visit.refresh_from_db()
        self.assertEqual(visit.user, self.explorer)
        self.assertEqual(visit.cafe, self.other_cafe)
        self.assertEqual(visit.drink_name, data["drink_name"])
        self.assertEqual(visit.rating, data["rating"])
        self.assertEqual(set(CheckIn.objects.values_list("pk", flat=True)), original_ids)
        self.assertContains(response, "Your check-in was updated")
        self.assertNotContains(response, "notice-stamped")

    def test_delete_confirmation_and_post(self):
        visit = self.create_own()
        url = reverse("checkin_delete", args=[visit.pk])
        before = self.checkin_snapshot()
        self.assertContains(self.client.get(url, self.data), "Delete this check-in?")
        self.assertEqual(self.checkin_snapshot(), before)
        response = self.client.post(url, follow=True)
        self.assertRedirects(response, self.list_url)
        self.assertEqual(
            self.checkin_snapshot(), [row for row in before if row["id"] != visit.pk],
        )
        self.assertContains(response, "The check-in was removed from your passport.")
        self.assertContains(response, '<span class="notice-label">Removed</span>', html=True)

    def test_owner_cannot_mutate(self):
        self.client.force_login(self.owner)
        before = self.checkin_snapshot()
        for url in self.mutation_urls(self.visit.pk):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, self.data).status_code, 403)
        self.assertEqual(self.checkin_snapshot(), before)

    def test_owner_list_scope(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.list_url)
        self.assertContains(response, self.visit.drink_name)
        self.assertNotContains(response, self.unowned.drink_name)
        self.assertEqual(list(response.context["checkins"]), [self.visit])
        dashboard = self.client.get(reverse("owner_dashboard"))
        self.assertContains(dashboard, self.cafe.name)
        self.assertNotContains(dashboard, self.other_cafe.name)

    def test_explorer_list_scope(self):
        own = self.create_own()
        response = self.client.get(self.list_url)
        self.assertContains(response, own.drink_name)
        self.assertNotContains(response, self.visit.drink_name)
        self.assertEqual(list(response.context["checkins"]), [own])

    def test_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.explorer)
        visit = self.create_own()
        before = self.checkin_snapshot()
        for url in self.mutation_urls(visit.pk):
            with self.subTest(url=url):
                self.assertContains(client.get(url), 'name="csrfmiddlewaretoken"')
                self.assertEqual(client.post(url, self.data).status_code, 403)
        self.assertEqual(self.checkin_snapshot(), before)
        url = reverse("checkin_update", args=[visit.pk])
        token = client.cookies["csrftoken"].value
        self.assertRedirects(
            client.post(url, self.data, HTTP_X_CSRFTOKEN=token), self.list_url,
        )
        visit.refresh_from_db()
        self.assertEqual(visit.drink_name, self.data["drink_name"])

    @override_settings(DEBUG=False)
    def test_custom_404(self):
        update = reverse("checkin_update", args=[self.visit.pk])
        before = self.checkin_snapshot()
        for url in (
            "/missing-pd3-page/",
            "/checkins/abc/edit/",
            reverse("checkin_update", args=[2**63]),
            reverse("checkin_delete", args=[self.visit.pk + self.unowned.pk]),
            update,
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "This trail ends here.", status_code=404)
                self.assertTemplateUsed(response, "404.html")
        self.assertEqual(self.checkin_snapshot(), before)

    def test_database_duplicate_constraint(self):
        self.create_own()
        before = self.checkin_snapshot()
        with self.assertRaises(IntegrityError) as caught, transaction.atomic():
            self.create_own()
        if connection.vendor == "postgresql":
            self.assertEqual(
                caught.exception.__cause__.diag.constraint_name, "checkins_one_per_cafe_per_day",
            )
        self.assertEqual(self.checkin_snapshot(), before)

    def test_duplicate_is_reported_after_database_rejection(self):
        self.create_own()
        before = self.checkin_snapshot()
        # Bypass the pre-save duplicate query to exercise the database constraint.
        with patch.object(CheckInForm, "clean", ModelForm.clean):
            response = self.client.post(self.create_url, self.data)
        self.assertContains(response, "You already checked in")
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertEqual(self.checkin_snapshot(), before)

    def test_database_rating_constraint(self):
        before = self.checkin_snapshot()
        with self.assertRaises(IntegrityError) as caught, transaction.atomic():
            CheckIn.objects.create(user=self.explorer, cafe=self.cafe, drink_name="Invalid", rating=6)
        if connection.vendor == "postgresql":
            self.assertEqual(caught.exception.__cause__.diag.constraint_name, "checkins_rating_1_to_5")
        self.assertEqual(self.checkin_snapshot(), before)

    def test_get_edit_does_not_mutate(self):
        visit = self.create_own()
        before = self.checkin_snapshot()
        response = self.client.get(reverse("checkin_update", args=[visit.pk]), self.data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["form"].is_bound)
        self.assertEqual(self.checkin_snapshot(), before)

    @override_settings(DEBUG=False)
    def test_unexpected_integrity_error_rolls_back_and_renders_custom_500(self):
        before = self.checkin_snapshot()
        from .visit_writes import synchronize_visit

        def fail_after_synchronization(visit, using):
            synchronize_visit(visit, using)
            CheckIn.objects.using(using).filter(pk=visit.pk).update(rating=6)

        self.client.raise_request_exception = False
        with patch("checkins.visit_writes.synchronize_visit", fail_after_synchronization):
            response = self.client.post(self.create_url, self.data)
        self.assertContains(response, "Something went wrong.", status_code=500)
        self.assertTemplateUsed(response, "500.html")
        self.assertNotContains(response, "checkins_rating_1_to_5", status_code=500)
        self.assertNotContains(response, "already checked in", status_code=500)
        self.assertEqual(self.checkin_snapshot(), before)

    def test_user_content_is_escaped_for_explorer_and_owner(self):
        submitted = "<em>Matcha</em>"
        data = {**self.data, "drink_name": submitted, "notes": submitted}
        self.assertRedirects(self.client.post(self.create_url, data), self.list_url)
        visit = CheckIn.objects.get(user=self.explorer)
        self.assertEqual(visit.drink_name, submitted)
        self.assertEqual(visit.notes, submitted)
        for user in (self.explorer, self.owner):
            with self.subTest(user=user):
                self.client.force_login(user)
                response = self.client.get(self.list_url)
                self.assertContains(response, "&lt;em&gt;Matcha&lt;/em&gt;", count=2)
                self.assertNotContains(response, submitted)

    def test_unsupported_methods_do_not_mutate(self):
        visit = self.create_own()
        before = self.checkin_snapshot()
        self.assertEqual(self.client.head(self.list_url).status_code, 200)
        self.assertEqual(self.client.post(self.list_url, self.data).status_code, 405)
        for url in self.mutation_urls(visit.pk):
            for method in ("PUT", "PATCH", "DELETE"):
                with self.subTest(url=url, method=method):
                    self.assertEqual(self.client.generic(method, url).status_code, 405)
        self.assertEqual(self.checkin_snapshot(), before)
