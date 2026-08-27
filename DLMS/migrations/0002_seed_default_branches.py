from django.db import migrations

def create_default_branches(apps, schema_editor):
    Branch = apps.get_model('DLMS', 'Branch')
    branches_data = [
        {"name": "Central Library", "address": "123 Scholarly Way, Oxford City", "phone": "555-0100"},
        {"name": "West End Branch", "address": "456 Sunset Boulevard, Westside", "phone": "555-0200"},
        {"name": "Northside Tech Hub", "address": "789 Innovation Drive, Tech Valley", "phone": "555-0300"},
    ]
    for b in branches_data:
        Branch.objects.get_or_create(name=b["name"], defaults={"address": b["address"], "phone": b["phone"]})

def remove_default_branches(apps, schema_editor):
    pass

class Migration(migrations.Migration):

    dependencies = [
        ('DLMS', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_default_branches, reverse_code=remove_default_branches),
    ]
