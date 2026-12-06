from unittest.mock import patch

from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse

from .forms import ProfileForm, RegistrationForm
from .models import User


class AccountTests(TestCase):
    password = "Matcha!trail-journey-406"

    def setUp(self):
        self.explorer = User.objects.create_user("explorer", "explorer@example.com", self.password)
        self.owner = User.objects.create_user(
            "owner", "owner@example.com", self.password, role=User.Role.OWNER,
        )
        self.registration = {
            "username": "newexplorer", "email": "new@example.com",
            "password1": self.password, "password2": self.password,
        }

    def test_settings_navigation_for_both_roles(self):
        url = reverse("account_settings")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")
        for user in (self.explorer, self.owner):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                account = self.client.get(url)
                self.assertContains(account, user.username)
                self.assertContains(account, user.email)
                self.assertContains(account, user.get_role_display())
                self.assertContains(account, f"{user.date_joined.day} {user.date_joined:%B %Y}")
                self.assertContains(account, f'href="{reverse("profile")}"')
                self.assertContains(account, 'name="old_password"')
                appearance = reverse("settings_category", args=["appearance"])
                self.assertContains(self.client.get(appearance), "System preference")
                self.assertEqual(self.client.post(appearance).status_code, 405)
                about = self.client.get(reverse("settings_category", args=["about"]))
                self.assertContains(about, "Project Development 4")
                self.assertContains(about, "https://github.com/notninil/MatchaTrail-Mutya-RyzaJanell-G1")
                self.assertEqual(self.client.get(reverse("settings_category", args=["unknown"])).status_code, 404)

    def test_password_change_preserves_current_session_and_invalidates_other_sessions(self):
        url = reverse("settings_category", args=["account"])
        new_password = "Mossy-Tea-Path-796-Season"
        for user in (self.explorer, self.owner):
            with self.subTest(role=user.role):
                second_session = Client()
                self.assertTrue(second_session.login(username=user.username, password=self.password))
                self.client.force_login(user)
                response = self.client.post(url, {
                    "old_password": self.password,
                    "new_password1": new_password,
                    "new_password2": new_password,
                    "role": "owner",
                    "username": "changed",
                }, follow=True)
                self.assertRedirects(response, url)
                self.assertContains(response, "Your password has been updated.")
                self.assertEqual(self.client.get(url).wsgi_request.user.pk, user.pk)
                self.assertRedirects(second_session.get(url), f"{reverse('login')}?next={url}")
                self.assertFalse(Client().login(username=user.username, password=self.password))
                self.assertTrue(Client().login(username=user.username, password=new_password))
                saved = User.objects.get(pk=user.pk)
                self.assertEqual((saved.role, saved.username), (user.role, user.username))
                self.assertNotEqual(saved.password, new_password)

    def test_password_change_rejects_invalid_values_without_saving(self):
        self.client.force_login(self.explorer)
        url = reverse("account_settings")
        safe = "Mossy-Tea-Path-796-Season"
        for password, first, second, field, code in [
            ("incorrect", safe, safe, "old_password", "password_incorrect"),
            (self.password, safe, "different", "new_password2", "password_mismatch"),
            (self.password, "123", "123", "new_password2", "password_too_short"),
        ]:
            with self.subTest(code=code):
                response = self.client.post(url, {
                    "old_password": password, "new_password1": first, "new_password2": second,
                })
                self.assertEqual(response.status_code, 200)
                self.assertIn(code, [error.code for error in response.context["form"].errors.as_data()[field]])
                self.assertContains(response, 'class="settings-password" open')
                self.assertNotContains(response, f'value="{first}"')
                self.explorer.refresh_from_db()
                self.assertTrue(self.explorer.check_password(self.password))

    def test_password_change_requires_authentication_and_csrf(self):
        url = reverse("account_settings")
        new_password = "Mossy-Tea-Path-796-Season"
        payload = {"old_password": self.password, "new_password1": new_password, "new_password2": new_password}
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.explorer)
        self.assertEqual(client.post(url, payload).status_code, 403)
        self.assertEqual(client.get(url).status_code, 200)
        token = client.cookies["csrftoken"].value
        self.assertRedirects(
            client.post(url, {**payload, "csrfmiddlewaretoken": token}),
            reverse("settings_category", args=["account"]),
        )

    def test_registration_hashes_password_and_ignores_submitted_role(self):
        response = self.client.post(reverse("register"), {**self.registration, "role": "owner"})
        self.assertRedirects(response, reverse("register"))
        user = User.objects.get(username="newexplorer")
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)
        self.assertEqual(user.role, User.Role.EXPLORER)

    def test_registration_validation(self):
        for field, value in [
            ("username", ""), ("username", "Explorer"), ("email", "invalid"),
            ("email", "OWNER@EXAMPLE.COM"), ("password2", "different"),
        ]:
            with self.subTest(field=field, value=value):
                response = self.client.post(reverse("register"), {**self.registration, field: value})
                self.assertIn(field, response.context["form"].errors)
                self.assertEqual(User.objects.count(), 2)

    def test_registration_reports_duplicate_writes(self):
        save = RegistrationForm.save
        for field, value in (
            ("username", "explorer"),
            ("username", "EXPLORER"),
            ("email", "EXPLORER@EXAMPLE.COM"),
        ):
            def save_with_duplicate(form):
                setattr(form.instance, field, value)
                return save(form)

            with self.subTest(field=field, value=value), patch.object(
                RegistrationForm, "save", save_with_duplicate,
            ):
                response = self.client.post(reverse("register"), self.registration)
                self.assertFormError(response.context["form"], field, f"This {field} is already registered.")
                self.assertEqual(User.objects.count(), 2)

    def test_registration_propagates_unrelated_integrity_errors(self):
        with patch.object(RegistrationForm, "save", side_effect=IntegrityError("unrelated")):
            with self.assertRaisesMessage(IntegrityError, "unrelated"):
                self.client.post(reverse("register"), self.registration)
        self.assertEqual(User.objects.count(), 2)

    def test_profile_reports_duplicate_email_after_database_rejection(self):
        self.client.force_login(self.explorer)
        save = ProfileForm.save

        def save_with_duplicate(form):
            form.instance.email = self.owner.email.upper()
            return save(form)

        with patch.object(ProfileForm, "save", save_with_duplicate):
            response = self.client.post(reverse("profile"), {"email": "available@example.com"})
        self.assertFormError(response.context["form"], "email", "This email address is already registered.")
        self.explorer.refresh_from_db()
        self.assertEqual(self.explorer.email, "explorer@example.com")

    def test_anonymous_users_must_log_in(self):
        for name in ("dashboard", "explorer_dashboard", "owner_dashboard"):
            with self.subTest(name=name):
                url = reverse(name)
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_login_routes_by_role_even_with_another_next_url(self):
        for user, destination in (
            (self.explorer, "explorer_dashboard"), (self.owner, "owner_dashboard"),
        ):
            with self.subTest(role=user.role):
                self.client.logout()
                response = self.client.post(
                    reverse("login") + "?next=" + reverse("owner_dashboard"),
                    {"username": user.username, "password": self.password},
                    follow=True,
                )
                self.assertEqual(response.redirect_chain, [
                    (reverse("dashboard"), 302), (reverse(destination), 302),
                ])
                self.assertEqual(response.status_code, 200)

    def test_dashboard_content_navigation_and_role_isolation(self):
        for user, allowed, forbidden, template, content in (
            (self.explorer, "explorer_dashboard", "owner_dashboard",
             "explorer_dashboard.html", "Your matcha trail"),
            (self.owner, "owner_dashboard", "explorer_dashboard",
             "owner_dashboard.html", "Your destinations"),
        ):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(reverse(allowed))
                self.assertTemplateUsed(response, template)
                self.assertContains(response, content)
                self.assertNotContains(response, reverse(forbidden))
                self.assertEqual(self.client.get(reverse(forbidden)).status_code, 403)
                self.assertEqual(self.client.post(reverse(forbidden), {"role": user.role}).status_code, 403)
                self.assertRedirects(self.client.get(reverse("login")), reverse("dashboard"),
                                     target_status_code=302)

    def test_invalid_login_does_not_create_session(self):
        response = self.client.post(reverse("login"), {
            "username": self.explorer.username, "password": "wrong-password",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_clears_session(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)
        url = reverse("owner_dashboard")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_profile_requires_login_for_read_and_update(self):
        url = reverse("profile")
        for method in (self.client.get, self.client.post):
            self.assertRedirects(method(url), f"{reverse('login')}?next={url}")

    def test_both_roles_can_view_and_update_own_profile(self):
        for user in (self.explorer, self.owner):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(reverse("profile"))
                self.assertContains(response, user.email)
                self.assertContains(response, user.username)
                self.assertTemplateUsed(response, "profile.html")
                data = {
                    "first_name": "Matcha", "last_name": "Lover",
                    "email": f"NEW-{user.username}@EXAMPLE.COM",
                    "contact_number": "+63 917 123 4567",
                }
                response = self.client.post(reverse("profile"), data, follow=True)
                self.assertContains(response, "Your profile has been updated.")
                user.refresh_from_db()
                self.assertEqual(user.first_name, "Matcha")
                self.assertEqual(user.last_name, "Lover")
                self.assertEqual(user.email, data["email"].lower())
                self.assertEqual(user.contact_number, data["contact_number"])

    def test_profile_rejects_invalid_or_duplicate_email_without_saving(self):
        self.client.force_login(self.explorer)
        for email in ("", "invalid", "OWNER@EXAMPLE.COM"):
            with self.subTest(email=email):
                response = self.client.post(reverse("profile"), {
                    "first_name": "Should not save", "email": email,
                })
                self.assertIn("email", response.context["form"].errors)
                self.explorer.refresh_from_db()
                self.assertEqual(self.explorer.email, "explorer@example.com")
                self.assertEqual(self.explorer.first_name, "")
        # Keeping your existing email is valid.
        self.assertRedirects(self.client.post(reverse("profile"), {
            "email": "EXPLORER@EXAMPLE.COM",
        }), reverse("profile"))

    def test_profile_ignores_other_user_ids_and_privilege_fields(self):
        self.client.force_login(self.explorer)
        response = self.client.get(reverse("profile"), {"user_id": self.owner.pk})
        self.assertContains(response, self.explorer.email)
        self.assertNotContains(response, self.owner.email)
        self.assertRedirects(self.client.post(reverse("profile"), {
            "id": self.owner.pk, "user_id": self.owner.pk, "pk": self.owner.pk,
            "username": "hacked", "role": "owner", "is_staff": "1",
            "is_superuser": "1", "password": "replacement",
            "first_name": "My name", "email": "mine@example.com",
        }), reverse("profile"))
        self.owner.refresh_from_db()
        self.explorer.refresh_from_db()
        self.assertEqual(self.owner.first_name, "")
        self.assertEqual(self.owner.email, "owner@example.com")
        self.assertEqual(self.explorer.first_name, "My name")
        self.assertEqual(self.explorer.username, "explorer")
        self.assertEqual(self.explorer.role, User.Role.EXPLORER)
        self.assertFalse(self.explorer.is_staff)
        self.assertFalse(self.explorer.is_superuser)
        self.assertTrue(self.explorer.check_password(self.password))
        self.assertEqual(self.client.get(f"/profile/{self.owner.pk}/").status_code, 404)

    def test_profile_update_requires_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.explorer)
        self.assertEqual(client.post(reverse("profile"), {
            "email": "changed@example.com",
        }).status_code, 403)
        self.explorer.refresh_from_db()
        self.assertEqual(self.explorer.email, "explorer@example.com")
