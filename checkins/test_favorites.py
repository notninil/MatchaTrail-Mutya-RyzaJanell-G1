from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from time import sleep

from django.db import OperationalError, connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from accounts.models import User
from .models import Cafe, CheckIn, Favorite, MenuItem, Review
from .visit_writes import save_visit


class FavoriteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.explorer = User.objects.create_user("favorite_explorer", "fav@example.test")
        cls.other = User.objects.create_user("favorite_other", "other@example.test")
        cls.owner = User.objects.create_user("favorite_owner", "owner@example.test", role=User.Role.OWNER)
        cls.cafe = Cafe.objects.create(name="Visited cafe", owner=cls.owner)
        cls.private = Cafe.objects.create(name="Private cafe")
        cls.visit = cls.create_visit(cls.explorer, cls.cafe, 1)
        cls.create_visit(cls.explorer, cls.cafe, 2)
        cls.create_visit(cls.other, cls.private, 1)

    @staticmethod
    def create_visit(user, cafe, day):
        return save_visit(CheckIn(user=user, cafe=cafe, drink_name="Tea",
                                  visited_on=date(2025, 2, day), rating=4))

    def action(self, name, cafe=None):
        return reverse("favorite_" + name, args=[(cafe or self.cafe).pk])

    def test_roles_csrf_and_method_restrictions(self):
        for name in ("save", "remove"):
            self.assertEqual(self.client.post(self.action(name)).status_code, 302)
        self.assertEqual(self.client.get(reverse("explorer_dashboard")).status_code, 302)
        self.client.force_login(self.owner)
        for name in ("save", "remove"):
            self.assertEqual(self.client.post(self.action(name)).status_code, 403)
        self.assertEqual(self.client.get(reverse("explorer_dashboard")).status_code, 403)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.explorer)
        for name in ("save", "remove"):
            self.assertEqual(csrf.post(self.action(name)).status_code, 403)
            self.assertEqual(csrf.get(self.action(name)).status_code, 405)
            self.client.force_login(self.explorer)
            self.assertEqual(self.client.put(self.action(name)).status_code, 405)
            self.client.force_login(self.owner)
        self.assertFalse(Favorite.objects.exists())

    def test_eligibility_and_private_retrieval_and_removal(self):
        favorite = Favorite.objects.create(user=self.other, cafe=self.private)
        self.client.force_login(self.explorer)
        self.assertEqual(self.client.post(self.action("save", self.private)).status_code, 404)
        self.assertEqual(self.client.post(reverse("favorite_save", args=[2**63])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("explorer_dashboard")), self.private.name)
        self.client.post(self.action("remove", self.private), {"user_id": self.other.pk})
        self.assertTrue(Favorite.objects.filter(pk=favorite.pk).exists())

    def test_repeat_actions_keep_ticket_state_and_do_not_change_visits(self):
        self.client.force_login(self.explorer)
        before = [list(model.objects.order_by("pk").values()) for model in (CheckIn, Review, MenuItem)]
        for _ in range(2):
            response = self.client.post(self.action("save"), {"page": "2", "next": "https://example.invalid"})
            self.assertEqual(response.url, reverse("checkin_list") + "?page=2")
        self.assertEqual(Favorite.objects.count(), 1)
        self.assertContains(self.client.get(reverse("checkin_list")), self.action("remove"), count=2)
        self.client.logout()
        self.client.force_login(self.explorer)
        self.assertContains(self.client.get(reverse("explorer_dashboard")), self.action("remove"))
        for _ in range(2):
            self.client.post(self.action("remove"))
        self.assertContains(self.client.get(reverse("checkin_list")), self.action("save"), count=2)
        self.assertEqual(before, [list(model.objects.order_by("pk").values()) for model in (CheckIn, Review, MenuItem)])

    def test_lifecycle_and_independent_users(self):
        self.create_visit(self.other, self.cafe, 1)
        for user in (self.explorer, self.other):
            self.client.force_login(user)
            self.client.post(self.action("save"))
        self.client.force_login(self.explorer)
        self.cafe.is_active = False
        self.cafe.save()
        visit = CheckIn.objects.get(pk=self.visit.pk)
        visit.cafe = self.private
        save_visit(visit)
        CheckIn.objects.filter(user=self.explorer, cafe=self.cafe).delete()
        self.assertEqual(Favorite.objects.filter(cafe=self.cafe).count(), 2)
        self.assertContains(self.client.get(reverse("explorer_dashboard")), self.cafe.name)
        self.client.post(self.action("remove"), {"source": "overview"})
        self.assertEqual(Favorite.objects.get().user, self.other)

    def test_overview_empty_ordering_and_bounded_queries(self):
        self.client.force_login(self.explorer)
        url = reverse("explorer_dashboard")
        self.assertContains(self.client.get(url), "No saved caf&eacute;s yet.")
        for i in reversed(range(10)):
            Favorite.objects.create(user=self.explorer, cafe=Cafe.objects.create(name=f"Saved {i:02}"))
        with self.assertNumQueries(7):
            response = self.client.get(url)
        self.assertEqual([f.cafe.name for f in response.context["saved_page"]], [f"Saved {i:02}" for i in range(8)])
        with self.assertNumQueries(7):
            response = self.client.get(url, {"saved_page": 2})
        self.assertTrue(response.context["saved_open"])
        self.assertEqual([f.cafe.name for f in response.context["saved_page"]], ["Saved 08", "Saved 09"])
        self.assertEqual(response.context["total"], 2)
        with self.assertNumQueries(5):
            self.client.get(reverse("checkin_list"))


class ConcurrentFavoriteTests(TransactionTestCase):
    def test_concurrent_save_requests_share_one_favorite(self):
        user = User.objects.create_user("favorite_concurrent", "concurrent@example.test")
        cafe = Cafe.objects.create(name="Concurrent favorite")
        FavoriteTests.create_visit(user, cafe, 1)
        barrier = Barrier(2)

        clients = [Client(), Client()]
        for client in clients:
            client.force_login(user)

        def save(client):
            try:
                barrier.wait(timeout=10)
                for attempt in range(8):
                    try:
                        return client.post(reverse("favorite_save", args=[cafe.pk])).status_code
                    except OperationalError as exc:
                        if connection.vendor != "sqlite" or "locked" not in str(exc) or attempt == 7:
                            raise
                        sleep(0.02 * (attempt + 1))
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(save, client) for client in clients]
            self.assertEqual([future.result(timeout=15) for future in futures], [302, 302])
        self.assertEqual(Favorite.objects.count(), 1)
