from copy import deepcopy
from datetime import date
import pytest
from dependencies import geographic_change,policy_plan,require_complete_scope
from core import HERE
import json


def boundary(**kw):
    return dict(province_id='01',component_id='main',boundary_sha256='geometry',component_kind='mainland',name='A',geography_id='version',**kw)


@pytest.mark.parametrize('field,value,kind',[
    ('boundary_sha256','new','geometry'),('name','renamed','metadata_only'),
    ('geography_id','new-version','metadata_only'),('province_id','02','province_identity'),
    ('component_id','island','boundary_component'),('component_kind','archipelago','administrative_mapping')])
def test_content_and_identity_detection(field,value,kind):
    a=boundary();b=dict(a,**{field:value})
    plan=geographic_change([a],[b])
    assert plan['kind']==kind and plan['affected_provinces']
    assert geographic_change([a],[dict(a)])['kind']=='unchanged'


def test_invalid_and_duplicate_reference_rejected():
    for rows in ([],[dict(boundary(),province_id='')],[boundary(),boundary()]):
        with pytest.raises(ValueError):geographic_change([boundary()],rows)


def inputs():return {'cams:2003-01-02/2003-01-09':{'scope':'2003-01-02/2003-01-09'}}


def test_complete_dependency_scope_is_required():
    start,end=date(2003,1,2),date(2003,1,9)
    assert require_complete_scope(inputs(),'cams',start,end,['cams'],True)==['2003-01-02','2003-01-09']
    for lo,hi,sources,enabled in [(start,end,['cams'],False),(start,end,[],True),(date(2003,1,3),end,['cams'],True),(start,date(2003,1,8),['cams'],True)]:
        with pytest.raises(ValueError):require_complete_scope(inputs(),'cams',lo,hi,sources,enabled)
    wide={'cams:2003-01-01/2004-01-01':{'scope':'2003-01-01/2004-01-01'}}
    with pytest.raises(ValueError,match='31-day'):require_complete_scope(wide,'cams',start,end,['cams'],True)


def test_policy_scope_and_unsupported_contracts():
    old=json.loads((HERE/'policies.json').read_text());new=deepcopy(old)
    assert policy_plan(old,new,inputs(),[],None,None,False)=={'changed':False}
    new['cams']['minimum_spatial_coverage']=.98
    with pytest.raises(ValueError):policy_plan(old,new,inputs(),['cams'],date(2003,1,2),date(2003,1,3),True)
    plan=policy_plan(old,new,inputs(),['cams'],date(2003,1,2),date(2003,1,9),True)
    assert plan['required']['cams']==['2003-01-02','2003-01-09']
    for key,value in [('units',{}),('regulatory',{'version':'new'}),('correction',{})]:
        candidate=deepcopy(old);candidate[key]=value
        with pytest.raises(ValueError):policy_plan(old,candidate,inputs(),[],None,None,True)
    candidate=deepcopy(old);candidate['cams']['method']='unvalidated'
    with pytest.raises(ValueError,match='Unsupported AQI method'):policy_plan(old,candidate,inputs(),[],None,None,True)
    candidate=deepcopy(old);candidate['period']['minimum_coverage']=.75
    assert policy_plan(old,candidate,inputs(),[],None,None,True)['required']['aggregate_all'] is True


def test_scientific_code_identity_cannot_silently_change_or_assume_old_provenance():
    from dependencies import scientific_definition_guard
    from core import checksum
    current=scientific_definition_guard({})
    assert scientific_definition_guard({'__scientific_contract__':current})==current
    broken=dict(current);broken['aqi/model.py']='changed-with-same-method-name'
    with pytest.raises(ValueError,match='Scientific implementation changed'):scientific_definition_guard({'__scientific_contract__':broken})
    archived=[dict(sha256=sha,metadata_json=json.dumps({'relative_path':'lakehouse/'+name})) for name,sha in current.items()]
    assert scientific_definition_guard({'retained':'inputs'},archived)==current
    with pytest.raises(ValueError,match='incomplete'):scientific_definition_guard({'retained':'inputs'},archived[:-1])
    archived[0]['sha256']='different'
    with pytest.raises(ValueError,match='differs'):scientific_definition_guard({'retained':'inputs'},archived)


def test_daily_policy_cannot_migrate_only_one_available_provider():
    old=json.loads((HERE/'policies.json').read_text());candidate=deepcopy(old)
    candidate['daily']['minimum_valid_hours']=19
    retained={'providers:2003-01-02/2003-01-03:waqi':{'scope':'2003-01-02/2003-01-03'}}
    with pytest.raises(ValueError,match='every retained provider'):
        policy_plan(old,candidate,retained,['providers'],date(2003,1,2),date(2003,1,3),True)


@pytest.mark.parametrize('section,field,value',[
    ('cams','profile','unvalidated-profile'),('cams','spatial_method','unvalidated-weighting'),
    ('daily','evaluation_contract','unvalidated'),('period','categories','certified'),
    (None,'regulatory',{'contract':'unvalidated'}),
    (None,'units',{'ninjas_concentrations':'assumed_verified'})])
def test_unknown_scientific_profiles_are_never_silently_ignored(section,field,value):
    candidate=json.loads((HERE/'policies.json').read_text())
    if section:candidate[section][field]=value
    else:candidate[field]=value
    for previous in ({},json.loads((HERE/'policies.json').read_text())):
        with pytest.raises(ValueError,match='Unsupported'):
            policy_plan(previous,candidate,{},['cams'],date(2003,1,2),date(2003,1,3),True)
