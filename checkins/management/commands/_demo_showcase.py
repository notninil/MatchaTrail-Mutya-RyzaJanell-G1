from datetime import date, datetime, timedelta, timezone

from django.core.management.base import CommandError
from django.db.models import Q

from accounts.models import User
from checkins.models import Cafe, CheckIn
from checkins.visit_writes import save_visit, synchronize_visit

from .seed_demo import DEMO_ACCOUNTS


MARKER = "Fictional MatchaTrail demo."
JOINED = datetime(2025, 1, 1, tzinfo=timezone.utc)
PLACES = (
    ("Midori Matcha House", "Fern Court, Lahug", "3", "A ceremony counter with a view of the garden."),
    ("Komorebi Tea Studio", "Canopy Lane, Banilad", "2", "A quiet tea studio with filtered afternoon light."),
    ("Little Kyoto Café", "Maple Alley, Mabolo", "2", "A pocket café with a changing sweet-pairing menu."),
    ("Sakura & Stone", "Petal Walk, Capitol Site", "3", "Seasonal fruit drinks served at a stone counter."),
    ("Moss and Whisk", "Moss Lane, Talamban", "1", "A small neighborhood counter with a leafy patio."),
    ("Tencha Reading Room", "Bookmark Court, Guadalupe", "2", "A reading room with shared library tables."),
    ("Jade Ferry Café", "Ferry Walk, North Reclamation", "1", "Quick iced drinks near a fictional ferry stop."),
    ("Cloud Pavilion", "Cloud Court, Apas", "2", "Known for its soft-whipped matcha toppings."),
    ("Usucha Veranda", "Willow Lane, Kasambagan", "3", "A veranda devoted to plain whisked tea."),
    ("Citrus Matcha Bar", "Calamansi Walk, Colon", "1", "A bright counter serving citrus and tea."),
    ("Ember Tea Counter", "Ember Lane, Basak", "2", "A late-afternoon counter specializing in warm drinks."),
    ("Moon Garden Tea", "Moon Court, Escario", "3", "A small garden café with dessert pairings."),
)
TOTALS = (22, 18, 16, 14, 10)
DRINKS = (
    "Ceremonial Matcha Latte", "Strawberry Matcha Latte", "Iced Dirty Matcha",
    "Coconut Matcha Latte", "Vanilla Matcha Latte", "Ube Matcha Latte",
    "Matcha Einspanner", "Matcha Cloud", "Hot Usucha", "Matcha Affogato",
    "Matcha Cream Latte", "Matcha Lemonade", "Sea Salt Matcha",
    "Brown Sugar Matcha Latte", "Matcha Cold Foam",
)
RATINGS = (5, 4, 5, 3, 4, 5, 4, 2, 5, 4, 3, 5, 4, 1, 5, 4, 5)
REVIEWS = {
    1: "The tea tasted harsh and the texture was grainy. I left most of it.",
    2: "The sweetness hid the matcha. I'd ask for a less sweet version next time.",
    3: "The first sip was pleasant, but the flavor faded as the drink settled.",
    4: "The tea stayed distinct through the milk, with a pleasant finish.",
    5: "The matcha was vivid, smooth, and balanced. I'd order this again.",
}
DETAILS = (
    "I sat by the window and finished a chapter while it was still cold.",
    "The staff explained the tea to me, which helped me notice its finish.",
    "I liked having water on the side between sips.",
    "The counter filled up quickly, so I took the drink on a short walk.",
    "I'd try it alongside the café's plain pastry on a return visit.",
    "It took a while to arrive, but I appreciated how carefully it was served.",
)


def fixture_visits():
    visits = {}

    def add(username, place, index, drink, rating):
        day = date(2025, 2, 1) + timedelta(days=len(visits) * 2)
        notes = f"{MARKER} I ordered {drink} at {place}. {REVIEWS[rating]}"
        if index % 3:
            notes += f" {DETAILS[index % len(DETAILS)]}"
        if index % 7 == 0:
            notes += " I sampled it again just before leaving. The temperature changed how much of the tea I could taste, so I'd make a note of that when I order it again."
        visits[username, place, day] = {"drink_name": drink, "rating": rating, "notes": notes}

    for trip in range(3):
        for place_index, (place, *_details) in enumerate(PLACES):
            index = trip * len(PLACES) + place_index
            add("explorer_demo", place, index, DRINKS[index % len(DRINKS)], RATINGS[index % len(RATINGS)])

    visitor_index = 0
    for place_index, total in enumerate(TOTALS):
        place = PLACES[place_index][0]
        for visit in range(total - 3):
            username = f"mt_demo_visitor_{visitor_index % 12 + 1:02d}"
            drink = DRINKS[place_index] if visit % 3 == 0 else DRINKS[(visit * 2 + place_index) % len(DRINKS)]
            add(username, place, visitor_index + 37, drink, RATINGS[(visit + 3 * place_index) % len(RATINGS)])
            visitor_index += 1
    return visits


def planned_accounts():
    profiles = {
        "explorer_demo": ("Emi", "Tanaka", User.Role.EXPLORER, ""),
        "owner_demo": ("Aki", "Nakamura", User.Role.OWNER, "+1 202-555-0142"),
        **{f"mt_demo_visitor_{i:02d}": ("Demo Visitor", f"{i:02d}", User.Role.EXPLORER, "")
           for i in range(1, 13)},
    }
    accounts = {}
    for username, (first, last, role, contact) in profiles.items():
        email = f"{username}@example.com"
        user = User.objects.select_for_update().filter(username__iexact=username).first()
        if user is not None and (
            user.username != username or user.email != email or user.role != role
            or user.is_staff or user.is_superuser or user.groups.exists() or user.user_permissions.exists()
            or (username.startswith("mt_demo_visitor_") and user.has_usable_password())
        ):
            raise CommandError("Demo username conflict. Existing account preserved.")
        if user is None:
            if User.objects.filter(email__iexact=email).exists():
                raise CommandError("Demo email conflict. Existing account preserved.")
            user = User(username=username, email=email, role=role)
        user.first_name = first
        user.last_name = last
        user.contact_number = contact
        user.date_joined = JOINED
        user.is_active = True
        accounts[username] = user
    return accounts


def seed_showcase(command, options):
    accounts = planned_accounts()
    owner = accounts["owner_demo"]
    places = {}
    intended_owned = {name for name, *_rest in PLACES[:len(TOTALS)]}
    if owner.pk and Cafe.objects.filter(owner=owner).exclude(name__in=intended_owned).exists():
        raise CommandError("The demo owner already owns cafés outside the five designated cafés. Existing ownership preserved.")
    for name, area, price, description in PLACES:
        expected_owner = owner if name in intended_owned else None
        place = Cafe.objects.select_for_update().filter(name__iexact=name).first()
        if place is not None and (
            place.name != name or not place.description.startswith(MARKER)
            or place.owner_id != (expected_owner.pk if expected_owner else None)
            or (expected_owner is not None and expected_owner.pk is None)
        ):
            raise CommandError("Demo café conflict. Existing listing and ownership preserved.")
        place = place or Cafe(name=name)
        place.address = f"{area} (fictional demo location)"
        place.city, place.price_range = "Cebu City", price
        place.description = f"{MARKER} {description}"
        place.is_active = True
        places[name] = place, expected_owner

    visits = fixture_visits()
    existing = {}
    scope = Q(user_id__in=[user.pk for user in accounts.values() if user.pk])
    scope |= Q(cafe_id__in=[places[name][0].pk for name in intended_owned if places[name][0].pk])
    for visit in CheckIn.objects.select_for_update().filter(scope).select_related("user", "cafe"):
        key = visit.user.username, visit.cafe.name, visit.visited_on
        if key not in visits or not visit.notes.startswith(MARKER):
            raise CommandError("Check-in conflict in the demo accounts or owned cafés. Existing visits preserved.")
        existing[key] = visit

    summary = f"{len(places)} cafés, 12 synthetic visitors, 36 Explorer journeys, 80 Owner visits."
    if options["dry_run"]:
        command.stdout.write(f"Dry run passed. Planned totals: {summary}")
        return

    variables = {username: variable for username, _role, variable in DEMO_ACCOUNTS}
    for username, user in accounts.items():
        if username in variables:
            if user.pk is None or options["rotate_passwords"]:
                user.set_password(command.get_password(user, variables[username]))
        elif user.pk is None:
            user.set_unusable_password()
        user.save()
    for place, expected_owner in places.values():
        place.owner = expected_owner
        place.save()
    for key, values in visits.items():
        username, place, day = key
        visit = existing.get(key) or CheckIn(user=accounts[username], cafe=places[place][0], visited_on=day)
        if visit.pk is None or any(getattr(visit, field) != value for field, value in values.items()):
            for field, value in values.items():
                setattr(visit, field, value)
            save_visit(visit)
        else:
            synchronize_visit(visit, visit._state.db)
    command.stdout.write(command.style.SUCCESS(f"Verified showcase totals: {summary}"))
