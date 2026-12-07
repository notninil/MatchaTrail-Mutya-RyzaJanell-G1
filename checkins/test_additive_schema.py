from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from accounts.models import User
from checkins.models import Cafe, CheckIn, Favorite, MenuItem, Review


class AdditiveSchemaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.explorer = User.objects.create_user("schema_explorer", "schema@example.test")
        cls.cafe = Cafe.objects.create(name="Schema cafe")
        cls.other_cafe = Cafe.objects.create(name="Other schema cafe")
        cls.visit = CheckIn.objects.create(
            user=cls.explorer, cafe=cls.cafe, drink_name="Usucha", rating=4, notes="Legacy notes",
        )

    def make_item(self, cafe, label="Usucha"):
        return MenuItem.objects.create(
            cafe=cafe, display_name=label, identity_key=sha256(label.encode("utf-8")).hexdigest(),
        )

    def test_old_checkin_write_still_works_without_new_relations(self):
        self.visit.refresh_from_db()
        self.assertIsNone(self.visit.menu_item_id)
        self.assertFalse(Review.objects.filter(checkin=self.visit).exists())
        self.assertEqual((self.visit.drink_name, self.visit.rating, self.visit.notes),
                         ("Usucha", 4, "Legacy notes"))

    def test_menu_identity_is_scoped_and_keeps_exact_label(self):
        first = self.make_item(self.cafe, "Usucha")
        self.make_item(self.cafe, "usucha")
        self.make_item(self.other_cafe, "Usucha")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_item(self.cafe, "Usucha")
        labels = MenuItem.objects.filter(cafe=self.cafe).order_by("pk").values_list("display_name", flat=True)
        self.assertEqual(list(labels), ["Usucha", "usucha"])
        self.visit.menu_item = first
        self.visit.save(update_fields=["menu_item"])
        with self.assertRaises(ProtectedError):
            first.delete()

    def test_menu_identity_format_is_validated_by_django(self):
        item = MenuItem(cafe=self.cafe, display_name="Usucha", identity_key="invalid")
        with self.assertRaises(ValidationError) as error:
            item.full_clean()
        self.assertIn("identity_key", error.exception.message_dict)

    def test_review_is_one_to_one_accepts_blank_notes_and_follows_visit_deletion(self):
        review = Review.objects.create(checkin=self.visit, rating=1, notes="")
        self.assertEqual(review.pk, self.visit.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(checkin=self.visit, rating=5)
        self.assertEqual(self.visit.review.notes, "")
        self.visit.delete()
        self.assertFalse(Review.objects.filter(pk=review.pk).exists())

    def test_review_rating_constraints_reject_out_of_range_values(self):
        for rating in (0, 6):
            with self.subTest(rating=rating):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Review.objects.create(checkin=self.visit, rating=rating)

    def test_favorite_is_unique_per_user_and_cafe_and_cascades_on_delete(self):
        Favorite.objects.create(user=self.explorer, cafe=self.cafe)
        Favorite.objects.create(user=self.explorer, cafe=self.other_cafe)
        other = User.objects.create_user("schema_other", "schema-other@example.test")
        Favorite.objects.create(user=other, cafe=self.cafe)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Favorite.objects.create(user=self.explorer, cafe=self.cafe)
        self.other_cafe.delete()
        self.assertEqual(Favorite.objects.count(), 2)
        other.delete()
        self.assertEqual(Favorite.objects.get().user, self.explorer)

    def test_new_foreign_keys_reject_missing_references(self):
        for model, values in (
            (MenuItem, {"cafe_id": 999_999, "display_name": "Usucha", "identity_key": "a" * 64}),
            (Review, {"checkin_id": 999_999, "rating": 3}),
            (Favorite, {"user_id": 999_999, "cafe": self.cafe}),
        ):
            with self.subTest(model=model.__name__):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    model.objects.create(**values)
                    connection.check_constraints(table_names=[model._meta.db_table])
