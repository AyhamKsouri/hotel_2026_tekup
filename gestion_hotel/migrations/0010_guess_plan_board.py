from django.db import migrations


def guess(apps, schema_editor):
    from gestion_hotel.catalog import guess_board
    BookingPlan = apps.get_model('gestion_hotel', 'BookingPlan')
    for plan in BookingPlan.objects.all():
        plan.board = guess_board(plan.name)
        plan.save(update_fields=['board'])


class Migration(migrations.Migration):
    dependencies = [('gestion_hotel', '0009_bookingplan_board_event_category_event_image_and_more')]
    operations = [migrations.RunPython(guess, migrations.RunPython.noop)]
