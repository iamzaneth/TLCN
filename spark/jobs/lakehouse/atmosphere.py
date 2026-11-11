"""Earth-relative wind vectors, meteorological direction from true north.

Reference: ECMWF https://confluence.ecmwf.int/pages/viewpage.action?pageId=242074496
A province product is the speed/direction of its area-weighted vector. A period
product is the speed/direction of the mean of coincident component samples.
Neither is the mean of scalar speeds or an arithmetic average of angles.
"""
import math
import json
from core import encoded


def wind(u, v, unit='m/s', earth_relative=False):
    if unit != 'm/s' or not earth_relative:
        raise ValueError('Verified earth-relative m/s components required')
    if u is None or v is None:
        return None, None
    if any(isinstance(x,bool) or not math.isfinite(x) for x in (u,v)):
        raise ValueError('Nonfinite wind vector')
    speed=math.hypot(u,v)
    direction=math.degrees(math.atan2(-u,-v))%360 if speed>1e-12 else None
    if direction is not None and direction>=360:direction=0.0
    return speed,direction


def wind_rows(rows):
    components={}
    for row in rows:
        if row['metric'] in ('u10','v10'):
            key=(row['series_id'],row['granularity'],row['period_start_utc'])
            group=components.setdefault(key,{})
            if row['metric'] in group:raise ValueError('Duplicate wind component')
            group[row['metric']]=row
    result=[]
    for group in components.values():
        sample=next(iter(group.values()))
        u,v=group.get('u10'),group.get('v10')
        provenance={component:json.loads(row['lineage_json']) for component,row in group.items()}
        verified=bool(u and v and u['unit']==v['unit']=='m/s' and
            u['period_end_utc']==v['period_end_utc'] and
            u['expected_samples']==v['expected_samples'] and
            u['valid_samples']==v['valid_samples'] and
            all(provenance[c].get('wind_earth_relative') is True for c in ('u10','v10')) and
            provenance['u10'].get('grid')==provenance['v10'].get('grid') and
            (sample['granularity']!='hourly' or provenance['u10'].get('grid') is not None))
        valid=bool(verified and all(r['value'] is not None and r['valid_samples']>0 and
            r['quality_status'] in ('ok','complete','partial') for r in (u,v)))
        speed,direction=wind(u['value'],v['value'],earth_relative=True) if valid else (None,None)
        for metric,value,unit in [('wind_vector_speed',speed,'m/s'),('wind_from_direction',direction,'degree')]:
            row=dict(sample,metric=metric,value=value,unit=unit,sum_value=value,
                valid_samples=int(value is not None),minimum=value,maximum=value,
                quality_status='ok' if value is not None else 'unavailable',
                aggregation_policy='earth_relative_vector_meteorological_from',
                lineage_json=encoded({'u':json.loads(u['lineage_json']) if u else None,
                    'v':json.loads(v['lineage_json']) if v else None,
                    'wind_earth_relative':verified,'calm':valid and direction is None,
                    'reason':None if value is not None else 'calm_direction_undefined' if valid else 'missing_or_unverified_vector'}))
            result.append(row)
    return result
