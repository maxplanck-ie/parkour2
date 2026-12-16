# complete_library_data_mv gets a secondary_organism_name column (and the name is
# added to the search vector); repopulate.

from django.db import migrations, models

# SQL frozen as it was when this migration was written. Never import it from
# common.sql: that module follows the live schema and changes every release.

POPULATE_SQL = """
INSERT INTO complete_library_data_mv (
    library_id,
    barcode,
    name,
    comment_input,
    organism_name,
    secondary_organism_name,
    status,
    sequencing_depth,
    measuring_unit,
    measured_value,
    measuring_unit_facility,
    measured_value_facility,
    concentration_library,
    percent_total,
    library_protocol_id,
    library_protocol_name,
    analysis_type_id,
    analysis_type_name,
    read_length_id,
    read_length_name,
    average_fragment_size,
    index_type_name,
    coordinate,
    index_i7,
    i7_id,
    index_i5,
    i5_id,
    request_id,
    request_name,
    create_time,
    pool_names,
    flowcell_ids,
    flowcell_create_times,
    sequencer_ids,
    sequencer_names,
    search_vector
)
SELECT DISTINCT ON (l.id, r.id)
    l.id AS library_id,
    l.barcode,
    l.name,
    l.comments AS comment_input,
    org.name AS organism_name,
    sorg.name AS secondary_organism_name,
    l.status,
    l.sequencing_depth,
    l.measuring_unit,
    l.measured_value,
    l.measuring_unit_facility,
    l.measured_value_facility,
    l.measured_value_facility AS concentration_library,
    l.percent_total,
    lp.id AS library_protocol_id,
    lp.name AS library_protocol_name,
    lt.id AS analysis_type_id,
    lt.name AS analysis_type_name,
    l.read_length_id,
    rl.name AS read_length_name,
    l.size_distribution_facility AS average_fragment_size,
    it.name AS index_type_name,
    CASE
        WHEN ip.char_coord IS NOT NULL AND ip.num_coord IS NOT NULL
        THEN ip.char_coord || ip.num_coord::text
        ELSE ''
    END AS coordinate,
    l.index_i7,
    COALESCE(i7.prefix, '') || COALESCE(i7.number, '') AS i7_id,
    l.index_i5,
    COALESCE(i5.prefix, '') || COALESCE(i5.number, '') AS i5_id,
    r.id AS request_id,
    r.name AS request_name,
    COALESCE(
        r.submitted_at,
        CASE WHEN r.approval->>'TIMESTAMP' ~ '^[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T'
             THEN (r.approval->>'TIMESTAMP')::timestamptz END,
        r.create_time
    ) AS create_time,
    pools.pool_names,
    fcids.flowcell_ids,
    fcids.flowcell_create_times,
    fcids.sequencer_ids,
    fcids.sequencer_names,
    to_tsvector('simple',
        COALESCE(l.name,'') || ' ' ||
        COALESCE(l.comments,'') || ' ' ||
        COALESCE(org.name,'') || ' ' ||
        COALESCE(sorg.name,'') || ' ' ||
        COALESCE(l.barcode,'') || ' ' ||
        COALESCE(r.name,'') || ' ' ||
        COALESCE(array_to_string(pools.pool_names,' '),'') || ' ' ||
        COALESCE(array_to_string(fcids.flowcell_ids,' '),'')
    ) AS search_vector
FROM library_library AS l
JOIN request_request_libraries AS rrl ON l.id = rrl.library_id
JOIN request_request AS r ON rrl.request_id = r.id
LEFT JOIN library_sample_shared_organism AS org ON l.organism_id = org.id
LEFT JOIN library_sample_shared_organism AS sorg ON l.secondary_organism_id = sorg.id
LEFT JOIN library_sample_shared_libraryprotocol AS lp ON l.library_protocol_id = lp.id
LEFT JOIN library_sample_shared_analysistype AS lt ON l.analysis_type_id = lt.id
LEFT JOIN library_sample_shared_indextype AS it ON l.index_type_id = it.id
LEFT JOIN library_sample_shared_readlength AS rl ON l.read_length_id = rl.id
LEFT JOIN library_sample_shared_indexi7 AS i7
    ON i7.index = l.index_i7
    AND EXISTS (
        SELECT 1
        FROM library_sample_shared_indextype_indices_i7 AS iti7
        WHERE iti7.indexi7_id = i7.id
          AND iti7.indextype_id = l.index_type_id
    )
LEFT JOIN library_sample_shared_indexi5 AS i5
    ON i5.index = l.index_i5
    AND EXISTS (
        SELECT 1
        FROM library_sample_shared_indextype_indices_i5 AS iti5
        WHERE iti5.indexi5_id = i5.id
          AND iti5.indextype_id = l.index_type_id
    )
LEFT JOIN library_sample_shared_indexpair AS ip
    ON ip.index1_id = i7.id AND ip.index2_id = i5.id AND ip.index_type_id = l.index_type_id
LEFT JOIN LATERAL (
    SELECT array_agg(DISTINCT p.name) AS pool_names
    FROM index_generator_pool_libraries pl
    JOIN index_generator_pool p ON pl.pool_id = p.id
    WHERE pl.library_id = l.id
) pools ON TRUE
LEFT JOIN LATERAL (
    SELECT
        array_agg(fc_agg.flowcell_id ORDER BY fc_agg.flowcell_id) AS flowcell_ids,
        array_agg(fc_agg.create_time ORDER BY fc_agg.flowcell_id) AS flowcell_create_times,
        array_agg(DISTINCT fc_agg.sequencer_id) AS sequencer_ids,
        array_agg(DISTINCT fc_agg.sequencer_name) AS sequencer_names
    FROM (
        SELECT DISTINCT
            fc.flowcell_id,
            fc.create_time,
            seq.id::integer AS sequencer_id,
            seq.name AS sequencer_name
        FROM index_generator_pool_libraries ipl2
        JOIN index_generator_pool p2 ON ipl2.pool_id = p2.id
        JOIN flowcell_lane lane2 ON lane2.pool_id = p2.id
        JOIN flowcell_flowcell_lanes fc_lane ON fc_lane.lane_id = lane2.id
        JOIN flowcell_flowcell fc ON fc_lane.flowcell_id = fc.id
        LEFT JOIN flowcell_sequencer seq ON fc.sequencer_id = seq.id
        WHERE ipl2.library_id = l.id
    ) fc_agg
) fcids ON TRUE

ORDER BY l.id, r.id;
"""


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
