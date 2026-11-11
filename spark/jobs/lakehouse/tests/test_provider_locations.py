from decimal import Decimal
import pytest
from provider_locations import canonical_coordinate,point

def test_exact_coordinate_identity_without_rounding():
    a=dict(location_key='khanh-hoa',latitude=Decimal('12.2388000'),longitude='109.1967')
    assert point(a)==point(dict(a,latitude='12.2388',longitude='109.196700'))
    assert point(a)[0]!=point(dict(a,latitude='12.23880000000000000000000000000001'))[0]
    assert canonical_coordinate('-0.000',90)=='0'
    assert point(a)[0]!=point(dict(a,longitude='109.196700000000000000001'))[0]
    assert point(a)[0]!=point(dict(a,location_key='another-source-key'))[0]

@pytest.mark.parametrize('value',[None,True,'NaN','Infinity','-Infinity','90.00001'])
def test_unknown_or_invalid_point_never_becomes_an_identity(value):
    with pytest.raises(ValueError):canonical_coordinate(value,90)


def test_same_payload_at_a_different_run_or_slot_is_not_complete_retained_evidence():
    from provider_locations import verify_retained_evidence
    from datetime import datetime,timezone,timedelta
    old=dict(source_file_id='identical-payload',run_id='run-a',time_start_utc=datetime(2026,11,4,4,tzinfo=timezone.utc),metric='aqi',quality_status='ok',lineage_json='{}')
    verify_retained_evidence([old],[dict(old)])
    for replacement in [dict(old,run_id='run-b'),dict(old,time_start_utc=old['time_start_utc']+timedelta(hours=1)),dict(old,metric='iaqi_pm25')]:
        with pytest.raises(ValueError,match='Incomplete retained raw history'):verify_retained_evidence([old],[replacement])
