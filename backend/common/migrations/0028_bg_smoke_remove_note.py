from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("common", "0027_bg_smoke_test"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="bgsmoketest",
            name="note",
        ),
    ]
