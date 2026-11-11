"""Bounded, read-only scientific checks against actual local EAC4 archives.

Only the first two messages of each field are decoded. No Spark job, catalog
write or historical backfill is involved. Synthetic edge cases live separately.
"""
import json
import math
import os
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from atmosphere import wind_rows
from grib import FIELD_SPECS, align_grid_messages, read_message
from physics import normalize_fields


@pytest.fixture(scope='module')
def native_samples():
    root=Path(os.environ.get('AQ_CAMS_GRIB_ROOT',str(Path(__file__).resolve().parents[4]/'data/landing/CAMS/EAC4')))
    paths={name:root/(name+'_2003_2025_vietnam.grib') for name in FIELD_SPECS}
    if not all(p.is_file() for p in paths.values()):
        pytest.skip('Requires local twenty-field EAC4 GRIB archive (AQ_CAMS_GRIB_ROOT)')
    ec=pytest.importorskip('eccodes',reason='Native GRIB validation requires ecCodes')
    from contextlib import ExitStack
    samples=[]
    with ExitStack() as stack:
        streams={name:stack.enter_context(path.open('rb')) for name,path in paths.items()}
        for _ in range(2):
            messages={name:read_message(ec,stream,set(),name) for name,stream in streams.items()}
            assert all(messages.values()),'Two native messages required per field'
            align_grid_messages(messages,{}, {})
            samples.append(messages)
    return samples


def test_actual_grib_gas_density_before_any_spatial_aggregation(native_samples):
    for messages in native_samples:
        normalized=normalize_fields(messages)
        pv=messages['t_model'][0]['pv']
        sp=np.asarray(messages['sp'][3]);t=np.asarray(messages['t_model'][3]);q=np.asarray(messages['q_model'][3])
        p=((pv[59]+pv[120]*sp)+(pv[60]+pv[121]*sp))/2
        density=p/(287.05*t*(1+(1-.621981)/.621981*q))
        for gas in ('co','no2','so2','o3'):
            expected=np.asarray(messages[gas][3])*density*1e9
            np.testing.assert_allclose(normalized[gas],expected,rtol=6e-8,atol=1e-10)
        np.testing.assert_allclose(normalized['pm2p5'],np.asarray(messages['pm2p5'][3])*1e9,rtol=6e-8)


def test_actual_u10_v10_metadata_alignment_and_derived_rows(native_samples):
    for messages in native_samples:
        for component in ('u10','v10'):
            assert messages[component][0]['uvRelativeToGrid']==0
            assert messages[component][0]['units']=='m s**-1'
        _,at,grid,_=align_grid_messages(messages,{}, {})
        converted=normalize_fields(messages)
        for u,v in zip(converted['u10'],converted['v10']):
            base=dict(series_id='native-grid-check',granularity='hourly',period_start_utc=at,
                period_end_utc=at+timedelta(hours=1),unit='m/s',valid_samples=1,expected_samples=1,
                quality_status='ok',lineage_json=json.dumps({'grid':grid,'wind_earth_relative':True}))
            speed,direction=wind_rows([dict(base,metric='u10',value=u),dict(base,metric='v10',value=v)])
            assert speed['value']==pytest.approx(math.sqrt(u*u+v*v))
            expected=(270-math.degrees(math.atan2(v,u)))%360 if math.hypot(u,v)>1e-12 else None
            if expected is None:assert direction['value'] is None
            else:assert direction['value']==pytest.approx(expected,abs=1e-10)


def test_actual_grib_missing_density_dependency_fails_closed(native_samples):
    incomplete=dict(native_samples[0]);incomplete.pop('q_model')
    with pytest.raises(ValueError,match='all 20'):
        normalize_fields(incomplete)
