import sys

from common.history_baseline import history_pairs, history_gaps, seed_baseline
from django.db import migrations
from django.utils import timezone


def seed_history_baseline(apps, schema_editor):
    """Baseline history row for every object of every history-tracked model that has none.

    See common/history_baseline.py. Prints one line per model that needed anything, so the
    deploy log shows what was written and what only needs attention.
    """
    now = timezone.now()
    for model, historical in history_pairs(apps):
        gaps = history_gaps(model, historical)
        created = seed_baseline(model, historical, now=now) if gaps["no_history"] else 0
        if created or gaps["starts_with_change"] or gaps["drift"]:
            sys.stdout.write(
                f"\n    history baseline {model._meta.label}: {created} baseline rows written, "
                f"{gaps['starts_with_change']} objects start with a change (original state "
                f"unrecorded), {gaps['drift']} differ from their latest history row"
            )


class Migration(migrations.Migration):
    # Lives in `sample`, the last app with history, on purpose: Django applies the leaf
    # migrations of the apps in alphabetical order, and an earlier-sorting leaf (for example in
    # `common`) reorders the whole plan, which breaks sample.0025: its SQL needs the request
    # tables but does not declare the dependency, so it only works while request goes first.
    # Depends on the latest migration of every app that has history tables.
    dependencies = [
        ("common", "0026_pi_delegate_users"),
        ("flowcell", "0006_historicalsequencer"),
        ("index_generator", "0006_historicalpoolsize"),
        ("invoicing", "0007_historicalfixedcosts_and_more"),
        ("library", "0019_complete_library_data_secondary_organism"),
        ("library_sample_shared", "0019_historicalindexi5_historicalindexi7"),
        ("request", "0017_remove_milestone_fields"),
        ("sample", "0025_complete_sample_data_secondary_organism"),
    ]

    operations = [
        migrations.RunPython(seed_history_baseline, migrations.RunPython.noop),
    ]
