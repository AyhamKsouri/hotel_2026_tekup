from django.db import migrations

STAFF = ('rh', 'receptionist', 'chef', 'cleaner')


def backfill(apps, schema_editor):
    """Le personnel déjà rattaché à un hôtel reçoit sa ligne d'historique d'emploi."""
    User = apps.get_model('account', 'User')
    Employment = apps.get_model('gestion_rh', 'Employment')
    Contract = apps.get_model('gestion_rh', 'Contract')
    for u in User.objects.filter(role__in=STAFF, hotel__isnull=False):
        if Employment.objects.filter(user=u, hotel_id=u.hotel_id, end__isnull=True).exists():
            continue
        c = Contract.objects.filter(user=u).first()
        Employment.objects.create(user=u, hotel_id=u.hotel_id, role=u.role,
                                  position=c.position if c else u.role,
                                  start=c.start_date if c else u.date_joined.date())


class Migration(migrations.Migration):
    dependencies = [('gestion_rh', '0002_employment_joboffer_application_jobproposal_and_more'),
                    ('account', '0004_alter_user_role')]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
