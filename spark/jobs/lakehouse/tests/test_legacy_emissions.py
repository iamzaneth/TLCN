from datetime import date
import pytest
from legacy_emissions import adapt
from sources import identity


def test_aggregate_inclusive_end_and_negative_quantity():
    row = dict(dataset_id='ds', ingestion_run_id='run', source_file='a.csv', source_file_sha256='sha',
        variable_id='v', period_start=date(2024, 2, 1), period_end=date(2024, 2, 29),
        emission_quantity_native=-3.0, aggregation_level='sectors', sector='power', subsector=None,
        source_record_locator='csv:period=2024-02')
    result = adapt([row], [], [], {'v': 'co2'}, {('a.csv', 'sha'): 'file'}, {'run'}, 'batch')
    assert result[0]['period_end'] == date(2024, 3, 1)
    assert result[0]['record_id'] == identity('climate_trace/climate_trace_vietnam', 'sectors', None, 'power', None, 'co2', date(2024, 2, 1), date(2024, 3, 1))
    assert result[0]['quantity'] == -3.0 and result[0]['unit_status'] == 'unverified'
    with pytest.raises(ValueError, match='incomplete'):
        adapt([row], [], [], {'v': 'co2'}, {('a.csv', 'sha'): 'file'}, set(), 'batch')
    with pytest.raises(ValueError, match='Duplicate'):
        adapt([row, row], [], [], {'v': 'co2'}, {('a.csv', 'sha'): 'file'}, {'run'}, 'batch')
