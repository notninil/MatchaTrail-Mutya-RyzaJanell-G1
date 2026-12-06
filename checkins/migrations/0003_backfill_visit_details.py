from django.db import migrations

from ._visit_normalization_v1 import synchronize


def backfill(apps, schema_editor):
    alias = schema_editor.connection.alias
    checkins = apps.get_model("checkins", "CheckIn").objects.using(alias)
    menu_items = apps.get_model("checkins", "MenuItem").objects.using(alias)
    reviews = apps.get_model("checkins", "Review").objects.using(alias)
    for visit in checkins.order_by("pk").select_for_update().iterator(chunk_size=500):
        synchronize(visit, checkins, menu_items, reviews)


class Migration(migrations.Migration):
    dependencies = [("checkins", "0002_menu_item_review_favorite")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
