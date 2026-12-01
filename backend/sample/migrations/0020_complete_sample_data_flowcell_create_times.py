import django.contrib.postgres.fields
from django.db import migrations, models

from common.sql import sample_insert_sql_from_select, sample_select_sql_pre_secondary


POPULATE_SQL = sample_insert_sql_from_select(sample_select_sql_pre_secondary())


class Migration(migrations.Migration):
    dependencies = [
        ("sample", "0019_alter_sample_index_fields_and_more"),
        ("request", "0016_request_submitted_at"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
ALTER TABLE complete_sample_data_mv
ADD COLUMN IF NOT EXISTS flowcell_create_times TIMESTAMP WITH TIME ZONE[];
TRUNCATE TABLE complete_sample_data_mv;
""",
                    reverse_sql=migrations.RunSQL.noop,
                ),
                migrations.RunSQL(
                    sql=POPULATE_SQL,
                    reverse_sql="TRUNCATE TABLE complete_sample_data_mv;",
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="completesampledata",
                    name="flowcell_create_times",
                    field=django.contrib.postgres.fields.ArrayField(
                        base_field=models.DateTimeField(), null=True, size=None
                    ),
                ),
            ],
        ),
    ]
