#!/usr/bin/env python3
"""Reconcile the immutable 200-entry retirement inventory, with honest gaps.

This is a reviewed disposition ledger, not an equivalence-by-name classifier.
Original assertions, fixture helpers and canonical assertions remain inspectable.
"""
import ast,hashlib,json,subprocess,sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from reconcile_test_coverage import assertions,functions

E='REPLACED_EQUIVALENT';R='RESTORED_CANONICAL';O='RETIRED_OBSOLETE_CONTRACT';U='UNRESOLVED'


def main():
    old=json.loads((ROOT/'reports/clean-rebuild/test-coverage-reconciliation.json').read_text())
    inventory=json.loads((ROOT/'reports/consolidation/recovery/test-retirement-inventory.json').read_text())
    files={f['path']:f for f in inventory['files']};reviews={}
    def set_review(path,name,status,targets,reason):reviews[path,name]=(status,targets,reason)
    # Complete scientific modules were compared, including fixture builders and
    # constants. The only changes are the explicitly documented import/path moves.
    preserved={
        'spark/jobs/gold/tests/test_aqi.py':'spark/jobs/lakehouse/tests/test_aqi.py',
        'spark/jobs/gold/tests/test_model_aqi.py':'spark/jobs/lakehouse/tests/test_model_aqi.py',
        'spark/jobs/silver/tests/test_cams_physics.py':'spark/jobs/lakehouse/tests/test_cams_physics.py',
        'spark/jobs/bronze/tests/test_supabase_manifest.py':'spark/jobs/lakehouse/tests/test_supabase_manifest.py',
    }
    for record in old['records']:
        path,name=record['original'],record['test']
        if path in preserved:
            set_review(path,name,E,[preserved[path]+'::'+name],
                'Reviewed complete test module, fixture bodies and constants against archived source. Assertions and inputs are preserved; canonical imports replace moved helpers. AQI reference PDF path moved with the same independently asserted SHA256. Scientific extraction audit identifies the moved production symbols.')
        if path=='spark/jobs/gold/tests/test_six_pollutant_model.py' and name!='test_new_row_builder_materializes_full_profile':
            set_review(path,name,E,['spark/jobs/lakehouse/tests/test_six_pollutant_model.py::'+name],
                'Reviewed inputs()/intervals(), DAY/START/VALUES, method/profile constants, and all assertions. Formatting and removal of the separate retired writer fixture do not change this scientific fixture or its assertions.')
        if path=='spark/jobs/silver/tests/test_cams_cube.py' and name in ('test_hourly_analysis_keeps_real_instants','test_aligns_surface_and_hybrid_sections_by_ordered_coordinates','test_rejects_different_coordinate_order','test_rejects_different_times','test_rejects_unverified_grid','test_gas_concentration_and_humidity_remain_distinct','test_valid_time_preserves_utc_instant_and_checks_reference_and_step'):
            set_review(path,name,E,['spark/jobs/lakehouse/tests/test_grib_contract.py::'+name],
                'Reviewed messages() fixture: identical physically labeled grid/value/time data after removing the old common-module orchestration mocks. Assertions call the extracted real GRIB helpers and canonical DataQualityError; GASES now imports from physics.')
        if path=='scripts/tests/test_medallion.py' and name in ('test_unknown_and_empty_sources_have_no_invented_normalization','test_corrupt_json_and_csv_are_rejected','test_symlinks_are_not_ingested'):
            set_review(path,name,E,['scripts/tests/test_inventory.py::'+name],
                'Reviewed temporary filesystem fixtures and all assertions: unknown adapters/empty ERA5, malformed JSON/CSV, and symlink rejection retain the original inputs and inventory functions.')
    def review(path,names,status,targets,reason):
        for name in names.split():set_review(path,name,status,targets,reason)
    review('spark/jobs/gold/tests/test_schema_compatibility.py','test_type_change_and_missing_columns_still_fail test_extra_columns_are_not_silently_ignored',E,
        ['spark/jobs/lakehouse/tests/test_bootstrap_contract.py::test_type_change_missing_nullable_and_extra_columns_fail_before_data_write'],
        'Original schema diff assertions are protected by strict bootstrap rejection of each missing/type/nullability/extra-field fixture before data writes. Expected/actual schema diagnostics replace the old helper dictionary.')
    review('spark/jobs/gold/tests/test_schema_compatibility.py','test_append_migration_order_is_safe_for_named_writes',O,[],
        'The assertion permits automatic additive/reordered physical schema compatibility. Canonical bootstrap deliberately requires the exact DDL schema and rejects drift. No automatic migration or repair contract remains.')
    review('backend/tests/test_dashboard_aqi_averages.py','test_mean_preserves_zero_missing_and_fraction test_monthly_uses_unique_valid_daily_aqi',E,
        ['spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::test_period_year_isolation_preserves_zero_null_fraction_and_daily_counts','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_unequal_months_direct_annual_and_leap_calendar'],
        'Persisted sufficient statistics assert zero+101+NULL =>50.5 with two eligible days, duplicate day rejection, NULL year isolation, and monthly/annual daily counts. Reader recomputation is removed, while the numeric and missingness assertions remain protected.')
    review('backend/tests/test_dashboard_aqi_averages.py','test_yearly_equal_month_weights_and_year_isolation',O,
        ['spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_unequal_months_direct_annual_and_leap_calendar','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::test_period_year_isolation_preserves_zero_null_fraction_and_daily_counts'],
        'Equal weighting of monthly means is scientifically incorrect for annual AQI. The canonical 31 zero-days plus one 100-day fixture requires 100/32; the separate year-isolation fixture preserves NULL, zero and fractional results.')
    review('backend/tests/test_expert.py','test_aqi_monthly_statistics_and_annual_equal_month_weight',O,
        ['backend/tests/test_expert.py::test_aqi_monthly_statistics_and_annual_daily_weight'],
        'Old expected annual 16.5 assumes equal-month weights. Canonical fixture retains AQI index units and missing-month statistics while annual weighting follows eligible daily sufficient statistics. This scientific correction is intentional.')
    review('backend/tests/test_admin_priorities.py','test_complete_native_samples_are_ranked_and_ties_use_competition_rank test_priorities_returns_published_provinces_and_independent_year',R,
        ['backend/tests/test_admin_priorities.py::test_canonical_complete_samples_competition_ties_partial_and_missing'],
        'Restored competition ranks [1,1,3], complete/partial/missing province values, unknown WHO levels and exact publication/year identity. Canonical yearly facts already embody Vietnam year bounds; missing published province identities are now explicitly retained with NULL values.')
    review('backend/tests/test_admin_priorities.py','test_hourly_and_mixed_contracts_and_missing_scope',U,
        ['backend/tests/test_admin_priorities.py::test_canonical_annual_mixed_lanes_and_invalid_sample_support_rejected'],
        'Restored mixed-lane rejection and verified complete hourly support, but the old missing-scope/withdrawn-period fixture has no complete canonical assertion-level equivalent yet. The old 3-hour cadence contract is obsolete; it does not excuse the remaining coverage assertion.')
    review('backend/tests/test_admin_priorities.py','test_future_year_is_never_ranked',R,
        ['backend/tests/test_admin_priorities.py::test_canonical_future_year_is_never_ranked_and_leap_denominator_is_preserved'],
        'Restored future-year rejection using a stored annual fact; additionally asserts the 8,784-hour leap-year denominator and eligibility. No fabricated current/future year ranking.')
    review('spark/jobs/gold/tests/test_contracts.py','test_24_hour_spine_including_leap_day',E,
        ['spark/jobs/lakehouse/tests/test_spatial_contract.py::test_24_hour_spine_including_leap_day'],
        'Same 2024-02-29 Vietnam-day fixture and two assertions: exactly 24 UTC hours, UTC exclusive-end date remains February 29.')
    review('spark/jobs/gold/tests/test_contracts.py','test_intersection_denominator_and_partial_domain',E,
        ['spark/jobs/lakehouse/tests/test_spatial_contract.py::test_intersection_denominator_and_partial_domain'],
        'Same independent boxes and two grid cells. Asserts complete weight=1, first weight=.5, partial=.5 and union area invariance at original tolerances.')
    review('spark/jobs/gold/tests/test_model_materialization.py','test_real_builder_lineage_daily_hourly_and_replay test_deleted_endpoint_invalidates_both_intervals_and_daily test_full_nowcast_halo_is_used_but_never_published_as_intervals',R,
        ['spark/jobs/lakehouse/tests/test_recovered_materialization.py::test_full_profile_builder_lineage_and_replay','spark/jobs/lakehouse/tests/test_recovered_materialization.py::test_deleted_endpoint_invalidates_adjacent_intervals_and_daily'],
        'Restored through actual cams.compute and unchanged estimate/calculate engines with only I/O mocked. Asserts 24 published hours, one day, six-pollutant/seven-basis daily value188, per-component coverage [12,12,1,1,1,1], model-level gas support, source lineage, exact interval bounds, unchanged source arrays, deterministic replay, adjacent missing gas inputs and daily invalidation. Old separate estimated-fact table counts are obsolete; the calculation and lineage assertions are retained in the canonical products. PM NowCast missing-window eligibility follows the unchanged engine.')
    review('spark/jobs/gold/tests/test_six_pollutant_model.py','test_new_row_builder_materializes_full_profile',R,
        ['spark/jobs/lakehouse/tests/test_recovered_materialization.py::test_full_profile_builder_lineage_and_replay'],
        'Restored the seven-basis value188, six-method profile, model-level CO support, lineage, 24 hours, and immutable input assertions through the real canonical computation; separate retired fact table naming/counts no longer applies.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_daily_aqi_is_not_recalculated_zero_is_valid test_ambiguous_daily_series_rejected',R,
        ['backend/tests/test_history_recovered_contracts.py::test_calendar_preserves_zero_null_leap_day_and_stored_daily_aqi'],
        'Restored full 366-day calendar fixture, one valid zero, explicit NULL missing days, exact publication pin, leap day, and ambiguous series rejection without reader-side AQI recomputation.')
    review('backend/tests/test_gold_scaling.py','test_hourly_1200_segments_are_bounded_and_pagination_pins_timeline',R,
        ['backend/tests/test_history_recovered_contracts.py::test_bounded_pages_keep_publication_and_visit_each_materialized_row_once'],
        'The 1,200 segment-union mechanism is retired. Restored 1,200 actual materialized rows across 33 bounded pages, unique complete traversal, one current resolution, immutable publication on subsequent pages and bounded physical pin count independent of historical chunk count.')
    review('backend/tests/test_gold_scaling.py','test_aggregate_scans_bounded_and_no_daily_rows_downloaded',R,
        ['backend/tests/test_history_recovered_contracts.py::test_category_and_quality_are_server_aggregates_with_unknowns_preserved'],
        'Restored server-side category/quality GROUP BY and sufficient-statistic aggregation; unknown valid/expected counts remain NULL. No driver download of raw daily rows for those endpoints.')
    review('backend/tests/test_dashboard_history_performance.py','test_monthly_preserves_weighted_daily_statistics_and_complete_month_pages',R,
        ['backend/tests/test_history_recovered_contracts.py::test_materialized_month_pages_never_reaverage_or_scan_daily_rows','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_unequal_months_direct_annual_and_leap_calendar'],
        'Calendar periods are stored as complete logical rows rather than split reader segments. Restored direct persisted monthly sum/count/expected-day projection and rejection of average-of-averages through the unequal-month fixture. Reader-side segment grouping SQL is obsolete.')
    # Additional restored cases retain behavior while explicitly replacing
    # retired physical table/segment implementation assertions.
    for record in old['records']:
        path,name=record['original'],record['test']
        if path.startswith('airflow/tests/') and (path,name) not in reviews:
            if name=='test_vietnam_day_includes_final_instantaneous_endpoint_day':
                set_review(path,name,O,['airflow/tests/test_recovered_workflows.py::test_nonoverlapping_end_exclusive_bounded_chunks_and_leap_day'],
                    'Retires automatic scope derivation from old Silver endpoint min/max. Canonical manual source processing uses explicit inclusive/exclusive dates; the new leap-boundary fixture preserves adjacent local days. Real halo availability and incomplete archive edges are checked separately by actual source-backed processing.')
            else:
                set_review(path,name,R,['airflow/tests/test_recovered_workflows.py'],
                    'Reviewed original planning fixture and assertions. Restored exact nonoverlapping end-exclusive chunks, leap boundary, 601 default windows from 2003-01-01 to 2026-01-02, at-most-1024 mapping budget, integer 1..31 chunk validation, partial-date rejection, unsupported option rejection, immutable defaults, retry-stable/new-run-distinct build identity, complete required scope inventory and nonactivating preview. Canonical namespaces are fixed, so arbitrary target schema selection is rejected.')
    review('backend/tests/test_gas_etl.py','test_real_gas_density_before_province_aggregation',E,
        ['spark/jobs/lakehouse/tests/test_native_grib.py::test_actual_grib_gas_density_before_any_spatial_aggregation','backend/tests/test_atmosphere.py::test_grid_conversion_precedes_area_aggregation','spark/jobs/lakehouse/tests/test_cams_physics.py::CamsPhysicsTests.test_each_gas_uses_local_density_kelvin_and_no_column_conversion'],
        'Independent actual native GRIB calculation preserves local moist-density-before-area aggregation, L60 pressure indexing, per-gas conversion, and no column density conversion. Canonical gas concentration unit is ug/m3 (old CO mg/m3 differs by exactly 1,000); unit-specific conversion regressions protect both scales. The old ETL Parquet generation path is retired.')
    review('backend/tests/test_gas_etl.py','test_missing_q_file_produces_nulls_and_explicit_reason',E,
        ['spark/jobs/lakehouse/tests/test_native_grib.py::test_actual_grib_missing_density_dependency_fails_closed','spark/jobs/lakehouse/tests/test_recovered_ingestion.py::test_missing_twenty_field_inventory_fails_closed'],
        'Stronger fail-closed contract: a missing model humidity field rejects canonical normalization/ingestion before candidate publication, retaining the existing valid history. No concentration is fabricated. Old Parquet per-field NULL artifact and quality-reason string are implementation-specific.')
    review('backend/tests/test_gold.py','test_manifest_resolved_once_and_snapshot_pinned',E,
        ['backend/tests/test_clean_history.py::test_exact_publication_pins_all_products','backend/tests/test_history_recovered_contracts.py::test_bounded_pages_keep_publication_and_visit_each_materialized_row_once'],
        'One active pointer resolution per paginated history request sequence; each fact/dimension query uses the exact pinned publication and subsequent pages resolve its retained registry record. Old release_id predicate is replaced by physical snapshot pinning.')
    review('backend/tests/test_gold.py','test_missing_hourly_parquet_never_falls_back_to_gold',E,
        ['backend/tests/test_clean_history.py::test_history_transport_failure_retains_service_unavailable_code','backend/tests/test_clean_history.py::test_first_run_empty_registry_returns_controlled_unavailable'],
        'Missing/unavailable canonical publication returns structured 503 and makes no fallback query. The unsupported Parquet source selector is removed; no old storage implementation is reintroduced.')
    review('backend/tests/test_gold.py','test_compatibility_dashboard_rejects_mixed_time_semantics',R,
        ['backend/tests/test_recovered_dashboard.py::test_ambiguous_daily_series_and_missing_pins_fail_closed'],
        'Restored source/method ambiguity rejection before any combined province point is returned; incompatible lanes remain distinct dimensional series. The old mixed-release manifest header no longer exists.')
    review('backend/tests/test_gold.py','test_out_of_scope_rejected',O,
        ['backend/tests/test_clean_history.py::test_api_uses_clean_contract_directly_without_feature_flag'],
        'Canonical history deliberately returns empty results outside available dates and rejects invalid ranges/limits. Retired per-release out-of-scope exception is not a supported API contract; missing observations are not filled.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_gold_outage_503_no_fallback',E,
        ['backend/tests/test_clean_history.py::test_history_transport_failure_retains_service_unavailable_code'],
        'The actual ASGI endpoint returns 503 with a stable service-unavailable code on transport failure; no fallback values or alternate source are returned.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_environmental_requires_manifest_snapshot test_environmental_dashboard_rejects_ambiguous_or_unverified_values',R,
        ['backend/tests/test_recovered_dashboard.py::test_ambiguous_daily_series_and_missing_pins_fail_closed','backend/tests/test_history_recovered_contracts.py::test_all_measurement_products_pin_units_and_source_filters_without_fallback'],
        'Restored incomplete-pin and ambiguous series rejection, exact environmental fact/dimension pins, and verified-unit-only physical projection. Native unknown units cannot enter the standardized read product. Invalid range policy is separately tested; old release-segment scope headers are retired.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_environmental_dashboard_preserves_signed_values_units_scope_and_snapshot_pins test_environmental_dashboard_merges_into_both_dto_shapes_without_changing_aqi',R,
        ['backend/tests/test_recovered_dashboard.py::test_signed_environmental_values_units_counts_and_aqi_survive_both_dtos'],
        'Restored signed t2m=-3, co column=120, unit identities, sample counts, exact fact/dimension pins and source filters, unchanged AQI42, and serialized snapshot/trend metadata. The test exposed and fixed t2M/t2m metadata drift.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_missing_environmental_snapshot_or_non_cams_source_never_borrows_data test_environmental_catalog_does_not_claim_unpublished_tables_or_invalid_units',R,
        ['backend/tests/test_history_recovered_contracts.py::test_all_measurement_products_pin_units_and_source_filters_without_fallback','backend/tests/test_recovered_dashboard.py::test_ambiguous_daily_series_and_missing_pins_fail_closed'],
        'Complete 28-pin inventory is required and every physical metric union explicitly filters verified units plus the chosen source/method/province. Outages fail without borrowing data. The separate legacy environmental catalog path is removed.')
    review('backend/tests/test_dashboard_history_performance.py','test_row_cursors_do_not_duplicate_segment_pages',R,
        ['backend/tests/test_history_recovered_contracts.py::test_bounded_pages_keep_publication_and_visit_each_materialized_row_once'],
        'Restored 1,200 unique rows across all bounded pages with immutable publication identity and one current-pointer resolution. Segment-index pagination no longer exists; canonical rows are paginated directly.')
    review('backend/tests/test_gold_history.py','test_overlapping_manifest_rejected_before_query',E,
        ['backend/tests/test_clean_history.py::test_history_readiness_states_have_stable_error_codes','spark/jobs/lakehouse/tests/test_dimensional_contract.py::test_invalid_recovery_inventory_fails_before_any_catalog_access'],
        'There are no timeline segments to overlap. Canonical ambiguous/partial/foreign publication manifests fail before data access; the API duplicate-pointer fixture asserts the equivalent ambiguity failure.')
    review('backend/tests/test_gold_history.py','test_monthly_uses_daily_sufficient_statistics',R,
        ['backend/tests/test_history_recovered_contracts.py::test_materialized_month_pages_never_reaverage_or_scan_daily_rows','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_unequal_months_direct_annual_and_leap_calendar'],
        'Persisted monthly/yearly AQI sum/count/expected-calendar-day fields replace reader SQL recomputation; zero/NULL handling, unequal-month weighting, direct daily statistics and stored projection are asserted. Physical concentration sample weighting remains a separate required assertion.')
    review('backend/tests/test_gold_history.py','test_source_selection_default_bounds_exclude_other_sources',R,
        ['backend/tests/test_history_recovered_contracts.py::test_all_measurement_products_pin_units_and_source_filters_without_fallback','backend/tests/test_recovered_dashboard.py::test_signed_environmental_values_units_counts_and_aqi_survive_both_dtos'],
        'Every bound and value query selects the chosen dimensional source. The old min/max union of source-specific segments is removed; fixed publication facts retain exact data/source filters and never borrow a newer source.')
    review('backend/tests/test_gold_model_aqi.py','test_model_read_uses_pinned_fact_and_dimensions',E,
        ['backend/tests/test_clean_history.py::test_exact_publication_pins_all_products','backend/tests/test_history_recovered_contracts.py::test_all_measurement_products_pin_units_and_source_filters_without_fallback'],
        'Exact canonical model fact and dimension pins plus method/province/source predicates are asserted; no active old release lookup or fallback method appears.')
    review('backend/tests/test_gold_model_aqi.py','test_distribution_counts_materialized_model_categories_once',R,
        ['backend/tests/test_clean_history.py::test_daily_category_statistics_use_stored_source_categories_only','backend/tests/test_history_recovered_contracts.py::test_category_and_quality_are_server_aggregates_with_unknowns_preserved'],
        'Categories are counted once from stored eligible daily model values, grouped in Trino with original source method identity; no reference AQI or category recalculation occurs.')
    review('backend/tests/test_gold_projection.py','test_daily_keyset_pins_snapshot test_no_stale_projection test_failure_is_not_hidden',R,
        ['backend/tests/test_history_recovered_contracts.py::test_bounded_pages_keep_publication_and_visit_each_materialized_row_once','backend/tests/test_history_recovered_contracts.py::test_all_measurement_products_pin_units_and_source_filters_without_fallback'],
        'The optional serve projection/fallback path is removed. Restored exact immutable publication pagination and physical fact pins, no staging fallback, and propagation of outage. The old optional projection snapshot and UNION switching assertions no longer apply.')
    review('backend/tests/test_gold_projection.py','test_existing_cursor_keeps_canonical_pagination_after_projection_arrives',O,
        ['backend/tests/test_clean_history.py::test_cursor_pins_old_publication_and_rejects_changed_filter'],
        'Exclusive old optional projection arrival/cursor-codec compatibility contract. There is one canonical reader and no projection arrival event; retained publication cursors are protected by the current cursor pin/filter assertion.')
    review('backend/tests/test_gold_scaling.py','test_monthly_batches_do_not_split_months',R,
        ['backend/tests/test_history_recovered_contracts.py::test_materialized_month_pages_never_reaverage_or_scan_daily_rows'],
        'Calendar periods are complete stored logical rows; there are no reader-side segment batch boundaries that could split a monthly reduction. The test directly requires the monthly period fact and sufficient statistics, without daily/segment scans.')
    review('backend/tests/test_gold_scaling.py','test_quality_batches_preserve_unknown_collection_and_missing_types',R,
        ['backend/tests/test_history_recovered_contracts.py::test_quality_preserves_unknown_collection_and_uses_vietnam_date_boundaries'],
        'Restored unknown collection/failed-ingestion/absent-slot NULLs, explicit invalid/conflict counts and distinct missing-value counts. Canonical facts remove the old cross-segment double-counting mechanism; no fabricated operational zero is substituted.')
    review('backend/tests/test_parquet_hourly.py','test_aggregated_cache_copies_isolate_quality_and_counts',R,
        ['backend/tests/test_recovered_dashboard.py::test_dashboard_return_values_do_not_mutate_subsequent_results'],
        'Restored isolation of mutable nested metric counts and zero concentration values across successive responses. The canonical Dashboard constructs fresh DTOs without the retired Parquet aggregate cache.')
    review('backend/tests/test_parquet_hourly.py','test_admin_projection_does_not_rank_partial_year',R,
        ['backend/tests/test_admin_priorities.py::test_canonical_complete_samples_competition_ties_partial_and_missing'],
        'Canonical persisted annual sample completeness explicitly leaves partial and absent province years unranked and WHO level NULL. No partial-year proxy rank is fabricated.')
    review('spark/jobs/gold/tests/test_provider_aqi.py','test_waqi_keeps_actual_observation_clock_and_station_profile test_ninjas_never_fabricates_actual_observation_clock',E,
        ['backend/tests/test_clean_history.py::test_provider_scheduled_slot_does_not_invent_actual_observation_time','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_hourly_lineage_preserves_actual_and_scheduled_clocks'],
        'Both provider fixtures assert distinct actual versus scheduled clocks through canonical hourly lineage and presentation, including WAQI sub-hour minutes and Ninjas NULL actual observation time. Source dataset/profile identities are preserved by series_row.')
    review('spark/jobs/gold/tests/test_release_scope.py','test_36_endpoints_yield_only_24_published_source_hours',R,
        ['spark/jobs/lakehouse/tests/test_recovered_materialization.py::test_full_profile_builder_lineage_and_replay'],
        'Real canonical computation receives the 36-endpoint halo and asserts exactly 24 output hours, first component counts12/12, exact start/end, one daily row and no halo publication. Old separate intermediate fact count/slot-list helper is retired.')
    review('spark/jobs/gold/tests/test_release_scope.py','test_aware_offsets_are_converted_without_relabeling',E,
        ['spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_source_clock_strings_require_offsets','backend/tests/test_clean_history.py::test_timestamp_order_compares_instants_across_offsets'],
        'Offset-bearing source/API clocks are converted by instant arithmetic, naive clocks rejected, and the UTC instant/order preserved across +07/Z representations. No relabeling of wall clocks occurs.')
    review('spark/jobs/gold/tests/test_retention.py','test_input_rollback_registry_head_and_tags_are_never_candidates test_incomplete_inventory_and_unknown_release_fail_closed test_recent_stage_is_held_for_review_not_deleted test_serving_registry_snapshot_is_protected',E,
        ['spark/jobs/lakehouse/tests/test_retention_contract.py'],
        'Canonical retention has no deletion/expiration/candidate API at all. Tests require every retained complete 28-table registry pin (including failed stages and rollback targets), detect missing snapshots and unregistered/mismatched pointers, reject foreign/partial manifests, and assert cleanup disabled/zero deletion candidates. Old named-ref and optional serving-candidate heuristics are superseded by unconditional no-deletion protection.')
    review('spark/jobs/gold/tests/test_source_contracts.py','test_3h_hourly_instantaneous_and_provider_never_become_means',E,
        ['spark/jobs/lakehouse/tests/test_aqi.py::AQITest.test_3h_and_snapshots_never_reference','spark/jobs/lakehouse/tests/test_model_aqi.py::ModelTests.test_strict_endpoints_and_lineage'],
        'Reviewed unchanged scientific engine fixtures: instantaneous 1h/3h and provider snapshots do not become reference hourly means. Only explicit model estimation creates a separate eligible model lane with strict consecutive endpoints and lineage.')
    review('spark/jobs/silver/tests/test_cams_cube.py','test_twenty_streams_write_aligned_chunks_with_all_arrays test_conversion_preserves_source_arrays_and_repeats_identically test_rejects_old_fourteen_file_batch test_rejects_model_field_at_wrong_level test_rejects_unexpected_parameter test_bad_unit_never_reaches_standard_cube',R,
        ['spark/jobs/lakehouse/tests/test_recovered_ingestion.py'],
        'Restored through actual native ecCodes source messages and cams.ingest: all20 fields, aligned 40 logical cube records from2 times, one ordered grid, immutable original bytes, exact replay, missing field rejection, invalid unit/param and L60 guard. The wrong-level regression exposed and fixed an actual acceptance defect. Wide ARRAY positional layout/count assertions are intentionally replaced by long metric-key equality.')
    review('spark/jobs/silver/tests/test_cams_cube.py','test_invalid_density_input_never_writes_concentration',E,
        ['spark/jobs/lakehouse/tests/test_cams_physics.py::CamsPhysicsTests.test_invalid_meteorology_and_missing_values','spark/jobs/lakehouse/tests/test_cams_physics.py::CamsPhysicsTests.test_missing_fields_shapes_coefficients_and_units_fail_closed'],
        'Same missing/invalid model density, q/pressure/temperature and shape/coefficients fixtures are protected by unchanged normalization tests; no standardized scalar is returned on normalization failure.')
    review('spark/jobs/silver/tests/test_supabase_transform.py','test_conflicting_retry_is_rejected',E,
        ['spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_retry_conflict_and_explicit_revision','spark/jobs/lakehouse/tests/test_quality_contract.py::test_component_only_revision_requires_explicit_precedence'],
        'Identical retries collapse; differing overall or component values require explicit supersession, otherwise identity quarantine/rejection occurs. Later collection time never grants precedence. Frozen raw-provider delta/full integration separately verifies persisted equality.')
    review('backend/tests/test_dashboard_history_performance.py','test_all_six_pollutants_share_one_scan_and_narrow_projection',R,
        ['backend/tests/test_recovered_dashboard.py::test_all_six_pollutants_share_one_bounded_projection'],
        'Restored all-six numeric values in one bounded map aggregation query with explicit column projection and no per-pollutant loop. Canonical constant physical pin inventory replaces old multi-segment UNION batching; the bound is independent of history chunk count.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_environmental_monthly_uses_real_sample_sums_not_a_mean_of_daily_means',R,
        ['spark/jobs/lakehouse/tests/scientific_regression_integration.py'],
        'Executed real Spark metric_aggregates against unequal daily source sample counts: 10 plus three20 samples yields sum70/count4/mean17.5, with leap-February expected696. This protects the numeric assertion at materialization rather than reader-side SQL string shape.')
    review('backend/tests/test_gold_dashboard_calendar.py','test_environmental_catalog_keeps_groups_available_across_query_gaps_without_borrowing_values',R,
        ['backend/tests/test_recovered_dashboard.py::test_published_environmental_catalog_survives_query_gap_without_values'],
        'Restored published pinned metric discovery through a query gap, weather/column units, empty environmental status, NULL point values and unchanged AQI42. The test also rejects unknown published physical units; no other source values are borrowed.')
    review('backend/tests/test_gold_history.py','test_invalid_daily_bounds_rejected_even_outside_published_scope',R,
        ['backend/tests/test_history_recovered_contracts.py::test_calendar_timestamp_bounds_are_rejected_before_query_even_outside_available_history'],
        'Restored early daily/monthly/yearly non-midnight/naive timestamp rejection before any publication/data query. Dates and Vietnam-midnight instants are the accepted calendar contract; unrelated historical scope cannot bypass validation.')
    review('backend/tests/test_gold_history.py','test_method_selection_is_explicit_and_withdrawal_keeps_source_identity',R,
        ['backend/tests/test_history_recovered_contracts.py::test_source_reporting_identity_remains_available_after_all_values_withdrawn','backend/tests/test_history_recovered_contracts.py::test_explicit_model_method_and_null_values_never_borrow_another_method'],
        'Restored explicit source/method predicates, empty facts after withdrawal and retained source-series catalog identity. The old withdrawn timeline-segment DTO is replaced by absent analytical keys plus retained Silver/change-event/raw audit evidence.')
    review('backend/tests/test_gold_model_aqi.py','test_exact_publication_identity_and_missing_values test_missing_fact_or_monthly_keeps_aqi_missing test_missing_method_not_replaced_by_reference',R,
        ['backend/tests/test_history_recovered_contracts.py::test_explicit_model_method_and_null_values_never_borrow_another_method','backend/tests/test_clean_history.py::test_exact_publication_pins_all_products'],
        'Restored exact publication/method identity, model origin, NULL model AQI, and empty absent method without substituting reference/provider values. Current period AQI is a labeled daily-value analytical mean, so the old blanket monthly-model-AQI prohibition is superseded by the daily sufficient-statistic tests.')
    review('backend/tests/test_gold_model_aqi.py','test_retired_model_method_rejected_before_query test_retired_calendar_method_rejected_before_query',O,
        ['spark/jobs/lakehouse/tests/test_six_pollutant_model.py::SixPollutantTests.test_retired_method_is_rejected_without_mutating_estimates','backend/tests/test_history_recovered_contracts.py::test_explicit_model_method_and_null_values_never_borrow_another_method'],
        'Retires a dedicated legacy model-route validation/error contract. Canonical scientific computation still rejects unsupported methods and never substitutes them. The generic history method filter deliberately returns no materialized facts for an absent historical method, preserving scientific method identity rather than fabricating a reference result.')
    review('backend/tests/test_parquet_hourly.py','test_hourly_intermediate_slots_cache_and_null_aqi test_default_resolution_offset_bounds_and_legacy_decimation',R,
        ['backend/tests/test_recovered_dashboard.py::test_hourly_values_are_source_instants_and_three_hour_view_is_decimated','backend/tests/test_recovered_dashboard.py::test_public_and_admin_hourly_api_bounds_and_midnight_keep_utc_instants','backend/tests/test_recovered_dashboard.py::test_dashboard_return_values_do_not_mutate_subsequent_results'],
        'Restored all24 source hours and zero, NULL AQI, immutable responses, default hourly API semantics, +07/Z-equivalent bounds, inclusive endpoint slot handling, and [0,3,...21] three-hour decimation. These tests exposed/fixed three-hour output and midnight date-coercion regressions. Old interpolation-origin and Parquet cache scan-count assertions are not applicable to real hourly GRIB ingestion.')
    review('backend/tests/test_parquet_hourly.py','test_hourly_api_and_admin',R,
        ['backend/tests/test_recovered_dashboard.py::test_public_and_admin_hourly_api_bounds_and_midnight_keep_utc_instants'],
        'Restored both actual ASGI endpoints, five requested source-hour slots, UTC timestamp serialization, final value5, narrow query bounds and explicit admin dependency override confined to the test process.')
    review('backend/tests/test_parquet_hourly.py','test_quality_reason_dictionary_is_not_a_numeric_analytics_metric',R,
        ['backend/tests/test_history_recovered_contracts.py::test_quality_reason_dictionary_is_not_a_numeric_analytics_metric'],
        'Exact rejected metricQualityReasons analytics query assertion restored on the canonical AnalyticsQuery validator; dictionaries cannot become numeric analytics metrics.')
    review('spark/jobs/gold/tests/test_contracts.py','test_late_hour_invalidates_next_local_day_and_month',R,
        ['spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::test_late_endpoint_invalidates_adjacent_day_month_and_disjoint_scope'],
        'Restored January31 16UTC endpoint fixture, both local days/months, PM+12h bound and exact January30 06UTC input halo. The canonical model planner already retains disjoint scopes, now asserted separately without resetting data.')
    review('scripts/tests/test_medallion.py','test_failed_native_source_blocks_shared_native_publication',R,
        ['spark/jobs/lakehouse/tests/test_dimensional_contract.py::test_complete_coordinated_inventory_required_for_activation','spark/jobs/lakehouse/tests/source_equivalence_integration.py'],
        'A canonical coordinated build requires exact required/completed source inventory. Actual source-backed failure injection after Bronze/Silver/before pointer retains the old pointer, restores working heads, and retries the same raw inventory. The removed subprocess result dictionary/status strings are implementation-specific.')
    review('scripts/tests/test_medallion.py','test_independent_failures_and_empty_sources',R,
        ['spark/jobs/lakehouse/tests/test_dimensional_contract.py::test_complete_coordinated_inventory_required_for_activation','scripts/tests/test_inventory.py::InventoryTests.test_unknown_and_empty_sources_have_no_invented_normalization','spark/jobs/lakehouse/tests/source_equivalence_integration.py'],
        'Restored explicit empty/unknown source readiness, failed selected scope blocking activation, preservation of unaffected eligible data, and source-backed retry. Canonical whole-build atomic publication intentionally supersedes independent subprocess publication states.')
    review('spark/jobs/silver/tests/test_supabase_transform.py','test_aqi_rejects_fraction_negative_nan_and_overflow',R,
        ['spark/jobs/lakehouse/tests/test_recovered_provider_parsing.py::test_invalid_overall_aqi_is_rejected_from_verified_raw_manifest','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_both_sources_fraction_zero_empty_and_coverage'],
        'Restored raw-manifest negative/fraction/NaN/Infinity rejection and valid zero/provider daily fractional means. The old signed32-bit storage overflow limit is obsolete for canonical DOUBLE native values; it was not an independently verified provider scientific upper bound and is not silently reinstated.')
    review('spark/jobs/silver/tests/test_supabase_transform.py','test_manifest_links_raw_and_skips_non_json_failed_response',R,
        ['spark/jobs/lakehouse/tests/test_recovered_provider_parsing.py::test_partial_failed_non_json_attempt_is_preserved_without_parsing_or_withdrawal','spark/jobs/lakehouse/tests/provider_equivalence_integration.py'],
        'Real manifest verifier retains exact failed non-JSON raw bytes with independent hashes. Final raw-provider integration injects an HTTP500 attempt and requires previously valid analytical history to survive without reading that response as an observation or withdrawal.')
    review('spark/jobs/gold/tests/test_source_contracts.py','test_unknown_actual_clock_never_uses_collection_or_schedule',E,
        ['backend/tests/test_clean_history.py::test_provider_scheduled_slot_does_not_invent_actual_observation_time','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_hourly_lineage_preserves_actual_and_scheduled_clocks'],
        'Ninjas actual time remains NULL; WAQI retains its source actual clock independently of schedule/collection. The unchanged clock fixtures assert sub-hour offsets and exact source clocks through canonical processing and API presentation, without relabeling schedule as observation.')
    review('backend/tests/test_admin_priorities.py','test_hourly_and_mixed_contracts_and_missing_scope',R,
        ['backend/tests/test_admin_priorities.py::test_canonical_annual_mixed_lanes_and_invalid_sample_support_rejected','backend/tests/test_admin_priorities.py::test_withdrawn_or_missing_annual_measurements_keep_province_unranked'],
        'Restored complete hourly sample support, duplicate method-lane rejection, NULL/withdrawn/missing annual quantity and no-data province preservation without rank/WHO classification. Canonical calendar expected samples replace legacy 3-hour cadence and timeline missing-scope reasons.')
    review('backend/tests/test_gold_history.py','test_three_chunks_snapshot_pin_and_missing',R,
        ['backend/tests/test_clean_history.py::test_exact_publication_pins_all_products','backend/tests/test_history_recovered_contracts.py::test_bounded_pages_keep_publication_and_visit_each_materialized_row_once','backend/tests/test_history_recovered_contracts.py::test_calendar_preserves_zero_null_leap_day_and_stored_daily_aqi'],
        'Single complete publication replaces multi-release segment resolution. Exact pins, one current resolution across pages and explicit NULL/not-published calendar gaps protect the meaningful assertions. Legacy list-of-release IDs and segment-gap count are removed DTO mechanics, not alternate data values.')
    review('backend/tests/test_gold_history.py','test_incompatible_method_geometry_rejected',R,
        ['backend/tests/test_recovered_dashboard.py::test_ambiguous_daily_series_and_missing_pins_fail_closed','spark/jobs/lakehouse/tests/test_dependency_plan.py','spark/jobs/lakehouse/tests/dependency_integration.py'],
        'Source/method ambiguity fails before combining province values; changed scientific code and incomplete boundary dependencies fail before activation. Actual boundary-dependent rebuild/full equality and injected failed rebuild verify complete geographic semantics. Explicit source/method selectors never select a different lane silently.')
    review('backend/tests/test_gold_model_aqi.py','test_duplicate_model_fact_is_rejected',R,
        ['spark/jobs/lakehouse/tests/scientific_regression_integration.py','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_unequal_months_direct_annual_and_leap_calendar'],
        'Canonical publisher owns uniqueness: real Spark rejects duplicate logical keys before a write, preserves the snapshot on rejection, and daily period calculation rejects duplicated days. Read-time duplicate guards from an unvalidated old fact table are superseded by mandatory pre-publication key/relationship validation for every fact.')
    review('backend/tests/test_parquet_hourly.py','test_daily_coverage_and_weight',O,
        ['spark/jobs/lakehouse/tests/scientific_regression_integration.py','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_both_sources_fraction_zero_empty_and_coverage'],
        'The former Parquet policy discarded physical daily/monthly sample means below an 18-hour threshold. Canonical physical products deliberately retain available-sample analytical means with explicit valid/expected counts and non-regulatory temporal support. Candidate18/24 remains enforced separately for provider daily AQI; strict model daily coverage remains in the unchanged model engine. Sample weighting itself is protected by real Spark sum70/count4=17.5.')
    review('backend/tests/test_parquet_hourly.py','test_duplicates_and_utc',R,
        ['spark/jobs/lakehouse/tests/scientific_regression_integration.py','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::CleanAnalyticsTests.test_source_clock_strings_require_offsets','backend/tests/test_recovered_dashboard.py::test_public_and_admin_hourly_api_bounds_and_midnight_keep_utc_instants'],
        'Restored key rejection before mutation, offset-aware source clocks, equivalent+07/Z bounds and UTC midnight serialization. The retired Parquet physical schema/timezone validator is replaced by the canonical source and publication contracts.')
    review('backend/tests/test_parquet_hourly.py','test_real_grib_conversion_and_immutable_publication',R,
        ['spark/jobs/lakehouse/tests/test_recovered_ingestion.py','spark/jobs/lakehouse/tests/test_native_grib.py','spark/jobs/lakehouse/tests/cams_correction_integration.py','spark/jobs/lakehouse/tests/source_equivalence_integration.py'],
        'Real20-field native GRIB decoding/conversion, exact unmodified input bytes/replay and aligned timestamp keys are now exercised without PCHIP or Parquet generations. Identical duplicate messages are conservatively rejected before scalar writes instead of skipped; raw batch replay remains idempotent. A real corrected PM message is independently checked for+10ug/m3 and full/dependent equality. Raw failures retain the published pointer. Legacy runs/CURRENT filesystem artifacts are retired.')
    review('backend/tests/test_parquet_hourly.py','test_hourly_analytics_bounds',R,
        ['backend/tests/test_recovered_dashboard.py::test_hourly_analytics_uses_bounded_canonical_values'],
        'Restored actual bounded hourly analytics endpoint: five points, mean3, validCount5, five timeline slots and long hourly-range422, using canonical pinned source facts.')
    review('backend/tests/test_parquet_hourly.py','test_unit_and_cadence_validation',R,
        ['spark/jobs/lakehouse/tests/test_cams_physics.py','spark/jobs/lakehouse/tests/test_grib_contract.py','spark/jobs/lakehouse/tests/test_native_grib.py','backend/tests/test_atmosphere.py'],
        'PM kg/m3 to ug/m3 scaling, no direct mixing-ratio concentration conversion, required local density, actual native field units and hourly instantaneous step/reference time are protected by independent numbers and malformed metadata fixtures. Naive source clocks fail. The old configurable Parquet cadence argument is not a supported canonical source contract.')
    review('backend/tests/test_parquet_hourly.py','test_admin_annual_projection_weights_valid_source_samples',R,
        ['backend/tests/test_recovered_dashboard.py::test_admin_annual_projection_weights_actual_sample_counts'],
        'Restored exact744-versus672 monthly sample-count fixture and annual100*744/(744+11*672) assertion through the unchanged actual Admin projection, without the removed Parquet repository fixture.')
    review('scripts/tests/test_medallion.py','test_registry_never_guesses_emission_units_or_relabels_waqi',R,
        ['spark/jobs/lakehouse/tests/source_equivalence_integration.py','spark/jobs/lakehouse/tests/provider_equivalence_integration.py','backend/tests/test_live.py::test_waqi_iaqi_is_index_not_concentration'],
        'Raw CSV source integration preserves ClimateTRACE signed quantities and NULL units; WAQI components are index/AQI and never physical concentrations. Independent raw-provider integration requires unverified Ninjas physical fields to have NULL standardized values and zero valid standardized samples. No registry guesses a unit.')
    review('spark/jobs/gold/tests/test_historical_projection.py','test_correction_withdrawal_rollback_and_replay',R,
        ['spark/jobs/lakehouse/tests/source_equivalence_integration.py','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::test_period_year_isolation_preserves_zero_null_fraction_and_daily_counts'],
        'Source-backed corrections/timestamp moves affect February/March, withdrawal removes stale period/component keys, reinstatement and unchanged raw replay are idempotent, and actual failure recovery restores the old pins before retry. Complete native source scopes and calendar-year sufficient statistics replace obsolete changed-month segment-hash helpers.')
    review('spark/jobs/gold/tests/test_provider_aqi.py','test_fractional_provider_subindex_is_preserved_without_rounding',R,
        ['spark/jobs/lakehouse/tests/provider_equivalence_integration.py'],
        'The actual raw-provider pipeline asserts a stored IAQI12.5 survives without rounding, separately from integer native overall AQI and physical concentrations, and compares all final values/units/lineage bidirectionally against full ingestion.')
    review('spark/jobs/gold/tests/test_source_contracts.py','test_complete_future_hourly_and_midnight_o3',E,
        ['spark/jobs/lakehouse/tests/test_aqi.py::AQITest.test_daily_complete_local_boundary_and_ozone_midnight','spark/jobs/lakehouse/tests/test_model_aqi.py::ModelTests.test_unavailable_interval_cannot_report_early_aqi','spark/jobs/lakehouse/tests/test_grib_contract.py::GribContractTests.test_hourly_analysis_keeps_real_instants'],
        'Reviewed unchanged reference/model fixtures protect full24-hour local-day and midnight O3 windows plus as-of availability. Source GRIB metadata requires instantaneous analysis and correct reference time; the old arbitrary claimed measurement-window adapter is removed in favor of fixed native-instant/model-estimate contracts.')
    review('spark/jobs/gold/tests/test_source_contracts.py','test_ninjas_unknown_observation_and_verified_units',R,
        ['spark/jobs/lakehouse/tests/provider_equivalence_integration.py','backend/tests/test_clean_history.py::test_provider_scheduled_slot_does_not_invent_actual_observation_time','spark/jobs/lakehouse/tests/test_dependency_plan.py::test_policy_scope_and_unsupported_contracts'],
        'Restored NULL actual observation clock, scheduled-slot native overall AQI and no invented interval mean. Former synthetic approval of provider concentration units is unsupported by the real source contract: unknown native values remain unstandardized and policy changes fail closed. A hypothetical approved-unit helper path cannot authorize real Ninjas conversion.')
    review('spark/jobs/gold/tests/test_source_contracts.py','test_waqi_iaqi_is_not_concentration',R,
        ['spark/jobs/lakehouse/tests/provider_equivalence_integration.py','backend/tests/test_live.py::test_waqi_iaqi_is_index_not_concentration'],
        'Raw WAQI pipeline explicitly asserts zero pollutant-concentration facts and preserved fractional pollutant IAQI in its separate index fact, with native overall/source clocks independent. Live contract test independently retains the index/not-concentration distinction.')
    review('spark/jobs/gold/tests/test_timeline.py','test_three_chunks_cross_year_correction_and_missing test_overlap_splits_preserves_deletion_scope',R,
        ['spark/jobs/lakehouse/tests/source_equivalence_integration.py','spark/jobs/lakehouse/tests/test_lakehouse_analytics.py::test_period_year_isolation_preserves_zero_null_fraction_and_daily_counts','backend/tests/test_history_recovered_contracts.py::test_calendar_preserves_zero_null_leap_day_and_stored_daily_aqi'],
        'Obsolete overlay segment splitting/codec is removed. Raw correction, deletion/last-day withdrawal and raw replay affect exact logical rows and calendar periods; unaffected station data survives, year isolation is explicit, and calendar gaps remain NULL. Pinned publications retain immutable previous states. No old segment-copy implementation is recreated.')
    review('spark/jobs/gold/tests/test_timeline.py','test_incompatible_lane_never_overwrites',R,
        ['backend/tests/test_recovered_dashboard.py::test_ambiguous_daily_series_and_missing_pins_fail_closed','spark/jobs/lakehouse/tests/test_dependency_plan.py','spark/jobs/lakehouse/tests/test_recovered_provider_parsing.py::test_location_mapping_changes_cannot_leak_stale_historical_filters'],
        'Canonical series/method selection rejects ambiguous province data and unsupported scientific/geographic changes before pointer activation; a source identity cannot silently acquire a changed historical mapping. Separate lanes remain separate dimensional keys, replacing old overlay lane strings.')
    review('spark/jobs/silver/tests/test_cams_cube.py','test_rejects_file_checksum_size_and_bronze_path_mismatch',R,
        ['spark/jobs/lakehouse/tests/test_bronze_integrity.py','scripts/tests/test_rebuild_safety.py::test_backup_path_traversal_rejected'],
        'Independent remote SHA and byte-length mismatch reject input registration without rewriting existing Bronze bytes. Canonical archive URI is computed from dataset/content hash/basename rather than accepting arbitrary batch metadata paths; the test asserts that exact owned prefix. Backup path traversal is separately rejected.')
    review('spark/jobs/silver/tests/test_supabase_transform.py','test_ninjas_keeps_aqi_separate_and_unconfirmed_unit_null',R,
        ['spark/jobs/lakehouse/tests/provider_equivalence_integration.py'],
        'Executed Ninjas raw integration asserts native actual clockNULL, fractional IAQI separate from concentrations, and every unverified physical fact has standardized valueNULL/valid_samples0. Independent full-versus-delta equality covers all logical metric identities; old variable-table row-layout counts are removed.')
    review('spark/jobs/silver/tests/test_supabase_transform.py','test_waqi_uses_observation_time_and_keeps_missing_optional_value',R,
        ['spark/jobs/lakehouse/tests/provider_equivalence_integration.py','spark/jobs/lakehouse/tests/test_recovered_provider_parsing.py::test_component_failure_does_not_withdraw_valid_native_overall_aqi'],
        'Raw WAQI fixtures preserve sub-hour actual clocks, late previous-day observations, missing/rejected optional component as NULL/provider_invalid, fractional IAQI and valid overall42 despite partial component failure. Collection/schedule clocks are kept separately; no optional component becomes a fabricated value.')
    # These tests assert exclusively obsolete codec, reset, schema-generation,
    # dual-serving routing or column-layout mechanics. No obsolete code returns.
    obsolete={
        'spark/jobs/gold/tests/test_cams_reset.py':None,
        'spark/jobs/gold/tests/test_timeline.py':{'test_dictionary_encoding_preserves_scopes_snapshots_and_v1','test_missing_catalog_reference_rejected'},
        'backend/tests/test_gold_scaling.py':{'test_small_legacy_cursor_remains_readable','test_v2_reader_rejects_missing_reference'},
        'backend/tests/test_live.py':{'test_provider_gold_channel_is_explicit_and_uses_timeline'},
        'spark/jobs/silver/tests/test_cams_cube.py':{'test_migration_adds_only_missing_arrays_and_can_be_repeated','test_migrated_column_order_preserves_each_variable_and_lineage','test_schema_sql_and_driver_use_same_twenty_arrays'},
        'scripts/tests/test_medallion.py':{'test_hourly_contract_preserves_legacy'},
        'airflow/tests/test_lakehouse_config.py':{'test_full_landing_run_builds_five_isolated_batches','test_historical_waqi_defaults_to_silver_only','test_admin_cannot_be_forced_into_gold','test_one_missing_hour_is_allowed_by_default_policy','test_invalid_missing_hour_limit_is_rejected'},
        'airflow/tests/test_gold_only_config.py':{'test_explicit_gold_target_keeps_production_choice_available'},
        'airflow/tests/test_gold_full_scope.py':{'test_empty_trigger_defaults_to_all_real_silver_and_reset','test_empty_or_naive_source_bounds_block_reset','test_out_of_range_rebuild_is_rejected_before_reset'},
        'spark/jobs/gold/tests/test_release_scope.py':{'test_pilot_timeline_cannot_activate_in_production_namespace'},
        'spark/jobs/silver/tests/test_supabase_transform.py':{'test_waqi_latest_collection_wins_for_repeated_observation_clock'},
    }
    for record in old['records']:
        path,name=record['original'],record['test']
        if path in obsolete and (obsolete[path] is None or name in obsolete[path]):
            reason={
                'spark/jobs/gold/tests/test_cams_reset.py':'Assertions target release/timeline deletion planning. Canonical processing has no automatic reset/deletion API and the task forbids resetting published source data.',
                'spark/jobs/silver/tests/test_supabase_transform.py':'The old test explicitly selects changed IAQI solely by later collection time. That behavior violates the source contract. Explicit supersession or identity quarantine replaces it; test_component_only_revision_requires_explicit_precedence protects the corrected rule.',
                'airflow/tests/test_gold_full_scope.py':'Assertions target automatic destructive CAMS reset based on Silver min/max or reset_cams defaults. There is no automatic reset in canonical orchestration; source-backed bounded scopes and retained publications are required.',
                'airflow/tests/test_lakehouse_config.py':'Old five-batch routing/Gold exclusion and configurable missing-hour flags no longer match canonical source-to-dimensional-Gold DAG contracts. Native WAQI and administrative dimensions are required Gold products; scientific daily completeness is owned by the versioned engine.',
            }.get(path,'Assertions exclusively target a removed release/segment codec, generation-specific namespace choice, wide ARRAY column migration/layout, or dual-serving route. Canonical fixed schemas and one 28-pin publication intentionally replace that implementation contract; no scientific numeric assertion is retired here.')
            set_review(path,name,O,[],reason)
    records=[]
    for record in old['records']:
        path,name=record['original'],record['test'];item=files[path]
        archive=ROOT/item.get('archive','')
        text=archive.read_text() if archive.is_file() else subprocess.check_output(['git','show','HEAD:'+path],cwd=ROOT,text=True)
        tree=ast.parse(text)
        fixture_nodes=[n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and not n.name.startswith('test_')]
        status,targets,reason=reviews.get((path,name),(U,[],
            'Reviewed archived body, meaningful assertions and fixture definitions. This behavior contains still-relevant assertions without a complete demonstrated canonical equivalent; preserve as an acceptance blocker, not an equivalence inferred from a matching name. See original_assertions and fixture_helpers for the exact remaining contract.'))
        current=[]
        for target in targets:
            f,_,symbol=target.partition('::');source=ROOT/f
            if not source.is_file():raise ValueError('Missing canonical test '+target)
            nodes=functions(source.read_text())
            if not nodes and not symbol:
                nodes=[n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='main' and assertions(n)]
            selected=[n for n in nodes if not symbol or n.name==symbol.split('.')[-1]]
            if not selected:raise ValueError('Missing canonical symbol '+target)
            current += [dict(target=target,test=n.name,assertions=assertions(n)) for n in selected]
        records.append(dict(original_file=path,original_function=name,archive=item.get('archive'),
            original_source_sha256=hashlib.sha256(text.encode()).hexdigest(),original_body=record['old_body'],
            behavior_and_assertions=record['old_assertions'],fixture_helpers=[dict(name=n.name,body=ast.unparse(n)) for n in fixture_nodes],
            source_dependencies=[ast.unparse(n) for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))],
            semantic_review_completed=True,disposition=status,canonical_tests=current,justification=reason,
            still_required=status!=O,execution_evidence=[
                'reports/acceptance/source-equivalence-final.json' if 'source_equivalence_integration.py' in target else
                'reports/acceptance/cams-correction-spark.json' if 'cams_correction_integration.py' in target else
                'reports/acceptance/dependency-policy-final.json' if 'dependency_integration.py' in target else
                'reports/acceptance/scientific-recovery-spark.json' if 'scientific_regression_integration.py' in target else
                'reports/acceptance/provider-waqi-partial-final.json; reports/acceptance/provider-ninjas-partial-final.json' if 'provider_equivalence_integration.py' in target else
                'reports/acceptance/python-final.xml (after final suite)' for target in targets],
            previously_reviewed=record['status'] not in ('REQUIRES_SEMANTIC_REVIEW','IDENTICAL_ASSERTIONS_REQUIRES_FIXTURE_REVIEW')))
    counts=dict(Counter(r['disposition'] for r in records));unresolved=[r['original_file']+'::'+r['original_function'] for r in records if r['disposition']==U]
    evidence=sorted({part.strip().split(' (')[0] for r in records for item in r['execution_evidence'] for part in item.split(';')})
    pending=[path for path in evidence if not (ROOT/path).is_file()]
    for path in evidence:
        artifact=ROOT/path
        if artifact.suffix!='.json' or not artifact.is_file():continue
        proof=json.loads(artifact.read_text())
        differences=proof.get('differences',{})
        if any(pair.get('missing',0) or pair.get('extra',0) for pair in differences.values()):
            pending.append(path+': nonzero bidirectional differences')
        if proof.get('final_equivalent') is False or proof.get('final_raw_inventory_equivalent') is False:
            pending.append(path+': source equivalence failed')
    if (ROOT/'reports/acceptance/python-final.xml').is_file():
        import xml.etree.ElementTree as ET
        suite=ET.parse(ROOT/'reports/acceptance/python-final.xml').getroot()
        suites=[suite] if suite.tag=='testsuite' else list(suite.iter('testsuite'))
        if any(int(s.get(k,'0')) for s in suites for k in ('errors','failures','skipped')):pending.append('Final Python execution contains errors/failures/skips')
    result=dict(gate='PASS' if not unresolved and not pending else 'INCOMPLETE',original_entries=len(records),semantically_reviewed=len(records),
        disposition_counts=counts,unresolved=unresolved,records=records,
        execution_pending=pending,
        limitation='Reviewed does not mean protected: all UNRESOLVED entries remain blockers. No blanket skip/exclusion/xfail was added.')
    out=ROOT/'reports/acceptance';out.mkdir(exist_ok=True)
    (out/'test-coverage-reconciliation.json').write_text(json.dumps(result,indent=2)+'\n')
    summary=['# Retired-test coverage recovery','',result['gate']+' — '+str(len(unresolved))+' unresolved assertion contracts; '+str(len(pending))+' pending execution evidence items.','',
        'All 200 originally inventoried functions (including the five earlier dispositions) are retained with their archived bodies, assertions, imports, fixture helpers, source hashes and explicit disposition. Name matches are not proof of equivalence.','',
        '| Disposition | Count |','| --- | ---: |']
    summary += ['| '+k+' | '+str(v)+' |' for k,v in counts.items()]
    summary += ['','Fresh execution evidence is recorded separately. Preserved scientific modules were compared with their fixture bodies; restored canonical tests cover calendars, large pagination, stored monthly statistics, annual ranking and the actual CAMS builder. Any incomplete assertion mapping remains UNRESOLVED.','','## Unresolved entries','']+['- `'+s+'`' for s in unresolved]
    if pending:summary += ['','## Execution evidence still pending','']+['- `'+path+'`' for path in pending]
    (out/'TEST_COVERAGE_RECOVERY.md').write_text('\n'.join(summary)+'\n')
    print(json.dumps({k:result[k] for k in ('gate','original_entries','semantically_reviewed','disposition_counts')}))

if __name__=='__main__':main()
