from django.db import migrations


def drafts(apps, schema_editor):
    Hotel = apps.get_model('gestion_hotel', 'Hotel')
    Hotel.objects.filter(completed_step__lt=3).update(status='draft')


class Migration(migrations.Migration):
    dependencies = [('gestion_hotel', '0011_hotel_latitude_hotel_longitude_hotel_review_note_and_more')]
    operations = [migrations.RunPython(drafts, migrations.RunPython.noop)]
