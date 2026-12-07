from django.core.exceptions import ImproperlyConfigured
from django.test import Client, TestCase, override_settings

from accounts.models import User
from .maintenance import maintenance_enabled


class MaintenanceTests(TestCase):
    def test_configuration_is_strict(self):
        self.assertFalse(maintenance_enabled("0"))
        self.assertTrue(maintenance_enabled("1"))
        for value in ("", " 1", "false", "true", "2"):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                maintenance_enabled(value)

    @override_settings(MAINTENANCE_MODE=False)
    def test_normal_login_is_available(self):
        self.assertEqual(self.client.get("/login/").status_code, 200)

    @override_settings(
        MAINTENANCE_MODE=True, ALLOWED_HOSTS=["example.onrender.com", "passport.example.test"],
    )
    def test_public_and_authenticated_requests_stop_before_database(self):
        user = User.objects.create_user(username="maintenance_explorer", password="disposable-password")
        authenticated = Client()
        authenticated.force_login(user)
        before = User.objects.filter(pk=user.pk).values().get()
        paths = (
            "/", "/login/", "/register/", "/logout/", "/profile/", "/settings/",
            "/settings/appearance/", "/dashboard/explorer/", "/checkins/new/",
            "/checkins/1/edit/", "/checkins/1/delete/", "/checkins/favorites/1/save/",
            "/checkins/favorites/1/remove/", "/healthz", "/healthz/",
        )
        for client in (self.client, authenticated):
            for host in ("example.onrender.com", "passport.example.test"):
                for path in paths:
                    with self.subTest(host=host, path=path), self.assertNumQueries(0):
                        response = client.post(
                            path + "?maintenance=off", {"theme": "changed"}, secure=True,
                            HTTP_HOST=host, HTTP_X_MAINTENANCE_BYPASS="true",
                        )
                        self.assertEqual(response.status_code, 503)
                        self.assertEqual(response["Cache-Control"], "no-store")
                        self.assertEqual(response["Retry-After"], "300")
                        self.assertNotIn("Set-Cookie", response.headers)
                        self.assertFalse(response.cookies)
                with self.assertNumQueries(0):
                    self.assertEqual(client.get("/login/", HTTP_HOST=host).status_code, 503)
        self.assertEqual(User.objects.filter(pk=user.pk).values().get(), before)

    def test_health_is_database_and_session_free_in_both_states(self):
        for mode in (True, False):
            with override_settings(MAINTENANCE_MODE=mode), self.assertNumQueries(0):
                self.client.cookies["sessionid"] = "invalid"
                get = self.client.get("/healthz/")
                head = self.client.head("/healthz/")
                self.assertEqual((get.status_code, get.content), (200, b"OK\n"))
                self.assertEqual((head.status_code, head.content), (200, b""))
                self.assertEqual(get["Cache-Control"], "no-store")
                self.assertFalse(get.cookies)
