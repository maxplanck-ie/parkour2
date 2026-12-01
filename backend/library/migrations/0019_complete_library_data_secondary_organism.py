# complete_library_data_mv gets a secondary_organism_name column (and the name is
# added to the search vector); repopulate.

from django.db import migrations, models

from common.sql import library_insert_sql_from_select, library_select_sql

POPULATE_SQL = library_insert_sql_from_select(library_select_sql())


class Migration(migrations.Migration):
    dependencies = [
        ("library", "0018_historicallibrary_secondary_organism_and_more"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
ALTER TABLE complete_library_data_mv
ADD COLUMN IF NOT EXISTS secondary_organism_name VARCHAR(100);
TRUNCATE TABLE complete_library_data_mv;
""",
                    reverse_sql=migrations.RunSQL.noop,
                ),
                migrations.RunSQL(
                    sql=POPULATE_SQL,
                    reverse_sql="TRUNCATE TABLE complete_library_data_mv;",
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="completelibrarydata",
                    name="secondary_organism_name",
                    field=models.CharField(max_length=100, null=True),
                ),
            ],
        ),
    ]
