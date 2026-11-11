"""Dependency plans for bounded, complete recomputation before publication.

The plan is conservative: unsupported contracts fail before source mutation.
A retained publication preserves the previous method/geography semantics.
"""
from datetime import date
from core import identity

GEOGRAPHIC_PRODUCTS=('geography','location','spatial_weight','cams_cube','aqi_hourly','aqi_daily',
    'aqi_period','metric_period','dim_admin_unit','dim_boundary','dim_location','dim_series',
    'dim_metric','fact_pollutant_measurement','fact_environmental_measurement',
    'fact_data_quality','fact_regulatory_exceedance')


def geographic_change(previous, candidate):
    def keys(rows):return {(r['province_id'],r['component_id']):r for r in rows}
    old,new=keys(previous),keys(candidate)
    if len(old)!=len(previous) or len(new)!=len(candidate):raise ValueError('Duplicate boundary identity')
    if not new or any(not r.get('boundary_sha256') or not r.get('province_id') for r in candidate):
        raise ValueError('Invalid geographic reference')
    if not old:return dict(kind='initial',affected_provinces=sorted({k[0] for k in new}))
    if {k[0] for k in old}!={k[0] for k in new}:kind='province_identity'
    elif set(old)!=set(new):kind='boundary_component'
    elif any(old[k]['boundary_sha256']!=new[k]['boundary_sha256'] for k in old):kind='geometry'
    elif any(old[k]['component_kind']!=new[k]['component_kind'] for k in old):kind='administrative_mapping'
    elif any((old[k]['name'],old[k]['geography_id'])!=(new[k]['name'],new[k]['geography_id']) for k in old):kind='metadata_only'
    else:kind='unchanged'
    affected=sorted({k[0] for k in set(old)|set(new) if k not in old or k not in new or
        any(old[k].get(c)!=new[k].get(c) for c in ('boundary_sha256','component_kind','name','geography_id'))})
    return dict(kind=kind,affected_provinces=affected,
        content_fingerprint=identity(sorted((k,new[k]['boundary_sha256'],new[k]['component_kind']) for k in new)),
        identity_fingerprint=identity(sorted(new)))


def bounded_scope(inputs, kind):
    intervals=[]
    for key,record in inputs.items():
        if not key.startswith(kind+':'):continue
        lo,hi=record['scope'].split('/')
        intervals.append((date.fromisoformat(lo),date.fromisoformat(hi)))
    if not intervals:return None
    lo=min(a for a,b in intervals);hi=max(b for a,b in intervals)
    if not 0<(hi-lo).days<=31:raise ValueError('Dependent history exceeds bounded 31-day rebuild; no partial publication')
    return lo,hi


def require_complete_scope(inputs,kind,start,end,sources,enabled):
    scope=bounded_scope(inputs,kind)
    if scope is None:return None
    if not enabled or kind not in sources or start is None or end is None or start>scope[0] or end<scope[1]:
        raise ValueError('Complete bounded '+kind+' dependent rebuild required before publication')
    return [str(scope[0]),str(scope[1])]


def policy_plan(previous, candidate, inputs, sources, start, end, enabled):
    from aqi.model import METHOD
    import math
    allowed={'daily','period','cams','version','status','availability','correction','units'}
    if set(candidate)-allowed:raise ValueError('Unsupported scientific/regulatory policy contract')
    if candidate.get('units')!={'ninjas_concentrations':'native_unverified','waqi_iaqi':'AQI_not_concentration','unknown_emissions':None}:
        raise ValueError('Unsupported unit-conversion policy contract')
    if set(candidate.get('cams',{}))!={'method','minimum_spatial_coverage'}:
        raise ValueError('Unsupported CAMS profile/spatial policy contract')
    if set(candidate.get('daily',{}))!={'minimum_valid_hours','expected_hours','ongoing_days','accepted_qc'}:
        raise ValueError('Unsupported daily policy contract')
    if set(candidate.get('period',{}))!={'minimum_coverage','minimum_valid_days','denominator','categories'} or candidate['period']['categories']!='none':
        raise ValueError('Unsupported period category/evaluation contract')
    if candidate.get('cams',{}).get('method')!=METHOD:
        raise ValueError('Unsupported AQI method: independent numerical validation and a new method identity required')
    coverage=candidate.get('cams',{}).get('minimum_spatial_coverage')
    if type(coverage) not in (float,int) or not math.isfinite(coverage) or not 0<=coverage<=1:
        raise ValueError('Invalid spatial coverage policy')
    if candidate.get('correction',{}).get('implicit_latest_collection_wins') is not False:
        raise ValueError('Unsupported implicit collection-time revision precedence')
    if not previous or previous==candidate:return dict(changed=False)
    supported={'daily','period','cams','version','status','availability','correction'}
    for key in set(previous)|set(candidate):
        if previous.get(key)!=candidate.get(key) and key not in supported:
            raise ValueError('Unsupported unit/regulatory/scientific policy dependency: '+key)
    if previous.get('correction')!=candidate.get('correction'):
        raise ValueError('Correction contract change requires a separately validated raw revision migration')
    required={}
    if previous.get('daily')!=candidate.get('daily'):
        # A date-covering request may still select only one provider or have
        # unavailable raw runs for retained history. It is not proof that every
        # dependent daily lane was rebuilt under the new policy.
        raise ValueError('Daily-provider policy migration requires verified complete raw inventory for every retained provider; unsupported before publication')
    if previous.get('cams')!=candidate.get('cams'):
        required['cams']=require_complete_scope(inputs,'cams',start,end,sources,enabled)
    if previous.get('period')!=candidate.get('period'):
        # All lanes/calendar years must be regenerated, not only this chunk.
        required['aggregate_all']=True
    return dict(changed=True,required=required,previous_policy=identity(previous),candidate_policy=identity(candidate))


SCIENTIFIC_DEFINITIONS=('aqi/engine.py','aqi/model.py','aqi/reference.py','physics.py','spatial.py','atmosphere.py')


def scientific_definition_guard(previous, archived=()):
    """Never silently reuse a method identity after its numerical code changes."""
    from core import HERE,checksum
    current={name:checksum(HERE/name) for name in SCIENTIFIC_DEFINITIONS}
    if not previous:return current
    known=previous.get('__scientific_contract__')
    if known is not None:
        if known!=current:raise ValueError('Scientific implementation changed: independent numerical validation and explicit method migration required before publication')
        return current
    # Migrate provenance of existing publications using their immutable archived
    # definitions, never by assuming that the current checkout is unchanged.
    import json
    found={name:set() for name in current}
    for record in archived:
        metadata=json.loads(record['metadata_json'])
        relative=metadata.get('relative_path','')
        for name in found:
            if relative=='lakehouse/'+name:found[name].add(record['sha256'])
    if any(found[name]!={sha} for name,sha in current.items()):
        raise ValueError('Retained scientific definition provenance differs or is incomplete; explicit method migration required')
    return current
