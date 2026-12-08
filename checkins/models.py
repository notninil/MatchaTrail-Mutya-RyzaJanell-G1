from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone


class Cafe(models.Model):
    class PriceRange(models.TextChoices):
        BUDGET = "1", "₱ · Budget"
        MID = "2", "₱₱ · Mid-range"
        PREMIUM = "3", "₱₱₱ · Premium"

    name = models.CharField(max_length=120, unique=True)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=80, default="Cebu City")
    price_range = models.CharField(max_length=1, choices=PriceRange, default=PriceRange.MID)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="cafes", limit_choices_to={"role": "owner"},
    )
    is_active = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False, db_default=False)
    public_phone = models.CharField(max_length=32, blank=True, db_default="")
    public_email = models.EmailField(blank=True, db_default="")

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(is_active=True, is_archived=True),
                                   name="checkins_cafe_archived_not_active"),
        ]

    def __str__(self):
        return self.name


class CafeHour(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    cafe = models.ForeignKey(Cafe, on_delete=models.CASCADE, related_name="hours")
    weekday = models.PositiveSmallIntegerField(choices=Weekday)
    opens_at = models.TimeField(null=True, blank=True)
    closes_at = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(fields=["cafe", "weekday"], name="checkins_cafe_one_hours_per_day"),
            models.CheckConstraint(condition=models.Q(weekday__range=(0, 6)), name="checkins_cafe_valid_weekday"),
            models.CheckConstraint(
                condition=(
                    models.Q(opens_at__isnull=True, closes_at__isnull=True)
                    | (models.Q(opens_at__isnull=False, closes_at__isnull=False)
                       & ~models.Q(opens_at=models.F("closes_at")))
                ),
                name="checkins_cafe_complete_hours",
            ),
        ]


class CheckIn(models.Model):
    """One Explorer's visit to a café: the drink tried, a 1-5 rating and optional notes."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="checkins",
    )
    cafe = models.ForeignKey(Cafe, on_delete=models.PROTECT, related_name="checkins")
    menu_item = models.ForeignKey(
        "MenuItem", null=True, blank=True, on_delete=models.PROTECT, related_name="checkins",
    )
    drink_name = models.CharField(max_length=100)
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    notes = models.TextField(blank=True, max_length=500)
    visited_on = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-visited_on", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "cafe", "visited_on"], name="checkins_one_per_cafe_per_day",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="checkins_rating_1_to_5",
            ),
        ]

    def __str__(self):
        return f"{self.user} @ {self.cafe} on {self.visited_on}"



class MenuItem(models.Model):
    """A cafe-scoped identity for an exact recorded drink label."""

    cafe = models.ForeignKey(Cafe, on_delete=models.CASCADE, related_name="menu_items")
    display_name = models.CharField(max_length=100)
    identity_key = models.CharField(
        max_length=64, validators=[RegexValidator(r"\A[a-f0-9]{64}\Z")],
    )
    class Status(models.TextChoices):
        UNLISTED = "unlisted", "Historical only"
        AVAILABLE = "available", "Available"
        UNAVAILABLE = "unavailable", "Unavailable"
        ARCHIVED = "archived", "Archived"

    description = models.TextField(blank=True, db_default="")
    price = models.DecimalField(max_digits=8, decimal_places=2, blank=True, null=True,
                                validators=[MinValueValidator(0)])
    status = models.CharField(max_length=12, choices=Status, default=Status.UNLISTED,
                              db_default=Status.UNLISTED)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cafe", "identity_key"], name="checkins_menu_item_cafe_identity",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["unlisted", "available", "unavailable", "archived"]),
                name="checkins_menu_valid_status",
            ),
            models.CheckConstraint(
                condition=(models.Q(price__isnull=True) | models.Q(price__gte=0))
                & (~models.Q(status__in=["available", "unavailable"]) | models.Q(price__isnull=False)),
                name="checkins_menu_listing_price",
            ),
        ]

    def __str__(self):
        return self.display_name


class Review(models.Model):
    """The rating and optional notes attached to one visit."""

    checkin = models.OneToOneField(
        CheckIn, primary_key=True, on_delete=models.CASCADE, related_name="review",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    notes = models.TextField(blank=True, max_length=500)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="checkins_review_rating_1_to_5",
            ),
        ]


class Favorite(models.Model):
    """One account's saved cafe."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites",
    )
    cafe = models.ForeignKey(Cafe, on_delete=models.CASCADE, related_name="favorites")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "cafe"], name="checkins_favorite_user_cafe",
            ),
        ]
