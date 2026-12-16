# complete_sample_data_mv gets a secondary_organism_name column (and the name is
# added to the search vector); repopulate.

from django.db import migrations, models

# SQL frozen as it was when this migration was written. Never import it from
# common.sql: that module follows the live schema and changes every release.

POPULATE_SQL = """
INSERT INTO complete_sample_data_mv (
    sample_id,
    barcode,
    name,
    comment_input,
    organism_name,
    secondary_organism_name,
    status,
    sequencing_depth,
    nucleic_acid_type_id,
    nucleic_acid_type_name,
    measuring_unit,
    measured_value,
    measuring_unit_facility,
    measured_value_facility,
    concentration_library,
    gmo,
    library_protocol_id,
    library_protocol_name,
    analysis_type_id,
    analysis_type_name,
    read_length_id,
    read_length_name,
    average_fragment_size,
    starting_amount,
    pcr_cycles,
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
SELECT DISTINCT ON (s.id, r.id)
    s.id AS sample_id,
    s.barcode,
    s.name,
    s.comments AS comment_input,
    org.name AS organism_name,
    sorg.name AS secondary_organism_name,
    s.status,
    s.sequencing_depth,
    nat.id AS nucleic_acid_type_id,
    nat.name AS nucleic_acid_type_name,
    s.measuring_unit,
    s.measured_value,
    s.measuring_unit_facility,
    s.measured_value_facility,
    lp2.concentration_library,
    s.gmo,
    lp.id AS library_protocol_id,
    lp.name AS library_protocol_name,
    lt.id AS analysis_type_id,
    lt.name AS analysis_type_name,
    s.read_length_id,
    rl.name AS read_length_name,
    lp2.mean_fragment_size AS average_fragment_size,
    lp2.starting_amount,
    lp2.pcr_cycles,
    it.name AS index_type_name,
    CASE
        WHEN ip.char_coord IS NOT NULL AND ip.num_coord IS NOT NULL
        THEN ip.char_coord || ip.num_coord::text
        ELSE ''
    END AS coordinate,
    s.index_i7,
    COALESCE(i7.prefix, '') || COALESCE(i7.number, '') AS i7_id,
    s.index_i5,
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
        COALESCE(s.name,'') || ' ' ||
        COALESCE(s.comments,'') || ' ' ||
        COALESCE(org.name,'') || ' ' ||
        COALESCE(sorg.name,'') || ' ' ||
        COALESCE(s.barcode,'') || ' ' ||
        COALESCE(r.name,'') || ' ' ||
        COALESCE(array_to_string(pools.pool_names,' '),'') || ' ' ||
        COALESCE(array_to_string(fcids.flowcell_ids,' '),'')
    ) AS search_vector
FROM sample_sample AS s
JOIN request_request_samples AS rrs ON s.id = rrs.sample_id
JOIN request_request AS r ON rrs.request_id = r.id
LEFT JOIN library_sample_shared_organism AS org ON s.organism_id = org.id
LEFT JOIN library_sample_shared_organism AS sorg ON s.secondary_organism_id = sorg.id
LEFT JOIN sample_nucleicacidtype AS nat ON s.nucleic_acid_type_id = nat.id
LEFT JOIN library_sample_shared_libraryprotocol AS lp ON s.library_protocol_id = lp.id
LEFT JOIN library_sample_shared_analysistype AS lt ON s.analysis_type_id = lt.id
LEFT JOIN library_sample_shared_indextype AS it ON s.index_type_id = it.id
LEFT JOIN library_preparation_librarypreparation AS lp2 ON lp2.sample_id = s.id
LEFT JOIN library_sample_shared_readlength AS rl ON s.read_length_id = rl.id
LEFT JOIN library_sample_shared_indexi7 AS i7
    ON i7.index = s.index_i7
    AND EXISTS (
        SELECT 1
        FROM library_sample_shared_indextype_indices_i7 AS iti7
        WHERE iti7.indexi7_id = i7.id
          AND iti7.indextype_id = s.index_type_id
    )
LEFT JOIN library_sample_shared_indexi5 AS i5
    ON i5.index = s.index_i5
    AND EXISTS (
        SELECT 1
        FROM library_sample_shared_indextype_indices_i5 AS iti5
        WHERE iti5.indexi5_id = i5.id
          AND iti5.indextype_id = s.index_type_id
    )
LEFT JOIN library_sample_shared_indexpair AS ip
    ON ip.index1_id = i7.id AND ip.index2_id = i5.id AND ip.index_type_id = s.index_type_id
LEFT JOIN LATERAL (
    SELECT array_agg(DISTINCT p.name) AS pool_names
    FROM index_generator_pool_samples ps
    JOIN index_generator_pool p ON ps.pool_id = p.id
    WHERE ps.sample_id = s.id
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
        FROM index_generator_pool_samples ps2
        JOIN index_generator_pool p2 ON ps2.pool_id = p2.id
        JOIN flowcell_lane lane2 ON lane2.pool_id = p2.id
        JOIN flowcell_flowcell_lanes fc_lane ON fc_lane.lane_id = lane2.id
        JOIN flowcell_flowcell fc ON fc_lane.flowcell_id = fc.id
        LEFT JOIN flowcell_sequencer seq ON fc.sequencer_id = seq.id
        WHERE ps2.sample_id = s.id
    ) fc_agg
) fcids ON TRUE

ORDER BY s.id, r.id;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("sample", "0024_historicalsample_secondary_organism_and_more"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql="""
ALTER TABLE complete_sample_data_mv
ADD COLUMN IF NOT EXISTS secondary_organism_name VARCHAR(100);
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
                    name="secondary_organism_name",
                    field=models.CharField(max_length=100, null=True),
                ),
            ],
        ),
    ]
