import pytest
from shapely.geometry import Polygon
from legacy_geography import adapt


def test_province_boundaries_and_archipelagos_preserve_current_geometry_contract():
    units = []; boundaries = []; files = {}
    geom = bytes(Polygon([(0, 0), (1, 0), (1, 1), (0, 0)]).wkb)
    for i in range(34):
        code = str(i).zfill(2); path = 'json/geojson/' + code + '_province/' + code + '_province.geojson'
        units.append(dict(admin_unit_version_id='p'+code, admin_code=code, admin_level=1, is_current=True, name_vi='P'+code, created_by_run_id='run'))
        boundaries.append(dict(admin_unit_version_id='p'+code, ingestion_run_id='run', source_file=path, source_file_sha256='sha', srid=4326, boundary_wkb=geom))
        files[path, 'sha'] = 'file'+code
    for i, island in enumerate(('hoang_sa', 'truong_sa')):
        code = str(i).zfill(2); path = 'json/geojson/'+code+'_province/wards/ward_'+island+'.geojson'
        units.append(dict(admin_unit_version_id='w'+code, admin_code='w'+code, admin_level=2, parent_code=code, is_current=True, created_by_run_id='run'))
        boundaries.append(dict(admin_unit_version_id='w'+code, ingestion_run_id='run', source_file=path, source_file_sha256='sha', srid=4326, boundary_wkb=geom))
        files[path, 'sha'] = 'island'+code
    result, locations = adapt(units, boundaries, {'version': 1}, 'meta', 'hierarchy', files, {'run'})
    assert len(result) == 36 and len(locations) == 34
    assert sum(r['component_kind'] == 'archipelago' for r in result) == 2
    with pytest.raises(ValueError, match='archipelago'):
        adapt(units, boundaries[:-1], {'version': 1}, 'meta', 'hierarchy', files, {'run'})
