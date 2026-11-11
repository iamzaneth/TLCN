from datetime import datetime,timezone,timedelta
import hashlib,itertools
import pytest
from quality import resolve_revision,unavailable_source
from atmosphere import wind,wind_rows


def revision(rid,value,parent=None):
    return dict(revision_id=rid,value=value,quality_status='ok',supersedes_revision_id=parent,
                collected_at_utc=datetime(2026,1,1,tzinfo=timezone.utc))


def test_supersession_chain_is_order_independent():
    chain=[revision('a',1),revision('b',2,'a'),revision('c',3,'b')]
    for order in itertools.permutations(chain):assert resolve_revision(order)['revision_id']=='c'


def test_revision_cycle_and_fork_fail_closed():
    for rows in ([revision('a',1,'b'),revision('b',2,'a')],
                 [revision('a',1),revision('b',2,'a'),revision('c',3,'a')],
                 [revision('a',1),revision('a',2)]):
        with pytest.raises(ValueError):resolve_revision(rows)


def test_explicit_reversion_to_previous_value_keeps_terminal_revision():
    assert resolve_revision([revision('a',1),revision('b',2,'a'),revision('c',1,'b')])['revision_id']=='c'


def test_unavailable_source_requires_explicit_evidence_and_policy():
    inventory=dict(version=1,source='api_ninjas',runs=[],reporting_inventory=[],availability='no_finalized_runs',
        selection_verified=True,checked_at_utc='2026-11-11T00:00:00Z',scope_start='2026-11-09',scope_end='2026-11-10',
        source_selection_sha256=hashlib.sha256(b'[]').hexdigest())
    policy=dict(version='candidate',sources={'api_ninjas':'preserve_history_and_report_missing'})
    assert unavailable_source(inventory,'api_ninjas',policy)['observations_fabricated'] is False
    for source,rule in [('waqi',policy),('api_ninjas',{})]:
        with pytest.raises(ValueError):unavailable_source(inventory,source,rule)
    with pytest.raises(ValueError):unavailable_source(dict(inventory,selection_verified=False),'api_ninjas',policy)
    assert unavailable_source({'runs':[1]},'api_ninjas',policy) is None


@pytest.mark.parametrize('u,v,expected',[(0,-1,0),(-1,0,90),(0,1,180),(1,0,270),(0,0,None)])
def test_meteorological_direction_cardinal_and_calm(u,v,expected):
    speed,direction=wind(u,v,earth_relative=True)
    assert direction==expected
    assert speed==pytest.approx((u*u+v*v)**.5)


def test_missing_rotated_nonfinite_or_unverified_wind():
    assert wind(None,1,earth_relative=True)==(None,None)
    for args in [(1,1,'m/s',False),(1,1,'knots',True),(float('nan'),1,'m/s',True)]:
        with pytest.raises(ValueError):wind(*args)


def test_wind_direction_wrap_uses_vector_components():
    import math
    u=sum(-math.sin(math.radians(a)) for a in (350,10))/2
    v=sum(-math.cos(math.radians(a)) for a in (350,10))/2
    assert wind(u,v,earth_relative=True)[1]==pytest.approx(0,abs=1e-10)


def test_hourly_wind_requires_same_grid_window_support_and_accepted_quality():
    import json
    at=datetime(2026,1,1,tzinfo=timezone.utc)
    u=dict(series_id='s',metric='u10',granularity='hourly',period_start_utc=at,
        period_end_utc=at+timedelta(hours=1),unit='m/s',value=3.,valid_samples=1,
        expected_samples=1,quality_status='ok',lineage_json=json.dumps({'grid':'g','wind_earth_relative':True}))
    v=dict(u,metric='v10',value=4.)
    assert wind_rows([u,v])[0]['value']==5.
    for change in (dict(lineage_json=json.dumps({'grid':'other','wind_earth_relative':True})),
                   dict(lineage_json=json.dumps({'wind_earth_relative':True})),
                   dict(period_end_utc=at+timedelta(hours=2)),dict(valid_samples=2),
                   dict(expected_samples=2),dict(quality_status='invalid'),dict(value=None)):
        assert all(row['value'] is None for row in wind_rows([u,dict(v,**change)]))
    calm=wind_rows([dict(u,value=0.),dict(v,value=0.)])
    assert calm[0]['value']==0. and calm[1]['value'] is None


def test_bounded_quarantine_preserves_other_identities_and_raw_values():
    from analytics import selected_provider
    from sources import observation
    import copy,json
    at=datetime(2026,1,1,tzinfo=timezone.utc)
    row=observation('conflict','aqi',at,at.date(),'hourly',40.,'AQI','file','record','batch',
        observed_at_utc=at,scheduled_at_utc=at,collected_at_utc=at)
    row['revision_id']='a'
    changed=dict(row,revision_id='b',value=80.)
    good=dict(row,series_id='unrelated',observation_id='other',revision_id='c')
    raw=copy.deepcopy([row,changed,good]);conflicts=[]
    selected=selected_provider(raw,'waqi',conflict_policy='quarantine_identity',conflicts=conflicts)
    values={sid:r for sid,_,r in selected}
    assert values['unrelated']['value']==40.
    assert values['conflict']['value'] is None and values['conflict']['quality_status']=='conflict'
    assert json.loads(values['conflict']['lineage_json'])['conflict_revisions']==['a','b']
    assert raw==[row,changed,good] and len(conflicts)==1
    # A persisted quarantine is replayable without inventing a collection clock.
    replay=selected_provider([values['conflict']],'waqi')
    assert replay[0][2]['revision_id']==values['conflict']['revision_id']


def test_cross_batch_quarantine_keeps_all_original_revision_evidence():
    import json
    from quality import quarantine_revision
    a,b,c=revision('a',10.),revision('b',20.),revision('c',30.)
    a.update(observed_at_utc=a['collected_at_utc'],lineage_json='{}')
    b.update(observed_at_utc=b['collected_at_utc'],lineage_json='{}')
    c.update(observed_at_utc=c['collected_at_utc'],lineage_json='{}')
    first=quarantine_revision([a,b]);second=quarantine_revision([b,c])
    merged=quarantine_revision([first,second])
    provenance=json.loads(merged['lineage_json'])
    assert provenance['conflict_revisions']==['a','b','c']
    assert {r['revision_id'] for r in provenance['conflicting_source_records']}=={'a','b','c'}
    assert len(provenance['conflicting_source_records'])==3
    assert merged['value'] is None
    assert quarantine_revision([second,first])['lineage_json']==merged['lineage_json']
    assert quarantine_revision([merged,first])['revision_id']==merged['revision_id']


def test_component_only_revision_requires_explicit_precedence():
    import json
    from quality import committed_revision
    old=revision('a',50.);old['lineage_json']=json.dumps({'provider_signature':'component-a'})
    new=dict(old,revision_id='b',lineage_json=json.dumps({'provider_signature':'component-b'}))
    with pytest.raises(ValueError,match='Ambiguous'):resolve_revision([old,new])
    old.update(observed_at_utc=old['collected_at_utc'],source_file_id='file-a')
    new.update(observed_at_utc=new['collected_at_utc'],source_file_id='file-b')
    quarantined=committed_revision(old,new,'quarantine_identity')
    assert quarantined['value'] is None and quarantined['quality_status']=='conflict'
    new['lineage_json']=json.dumps({'provider_signature':'component-b','supersession_ancestors':['a']})
    assert committed_revision(old,new,'quarantine_identity')['revision_id']=='b'


def test_cross_chunk_quarantine_has_the_same_evidence_as_full_inventory():
    import json
    from quality import committed_revision,quarantine_revision
    from core import encoded
    rows=[]
    for rid,val in [('a',10.),('b',20.),('c',30.)]:
        r=revision(rid,val);r.update(lineage_json='{}',source_file_id='file-'+rid,observed_at_utc=r['collected_at_utc'])
        rows.append(r)
    full=quarantine_revision(rows)
    chunked=committed_revision(committed_revision(rows[0],rows[1],'quarantine_identity'),rows[2],'quarantine_identity')
    assert chunked['lineage_json']==full['lineage_json']
    assert chunked['source_file_id']==full['source_file_id']=='file-a'
    assert chunked['revision_id']==full['revision_id']


def test_identical_raw_replay_does_not_multiply_component_signature():
    from quality import component_signature
    row=dict(metric='iaqi_pm25',value=12.5,unit='AQI',native_value=12.5,native_unit='AQI',quality_status='ok')
    assert component_signature([row])==component_signature([row,dict(row)])
    assert component_signature([row])!=component_signature([dict(row,value=0.)])
