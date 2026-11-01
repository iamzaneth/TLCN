"""Independent area-ratio checks from pinned Silver boundaries and coordinates."""
import base64,math,json
from collections import defaultdict
from shapely import wkb,segmentize
from shapely.geometry import box
from shapely.ops import unary_union

# Direct shoelace integration in spherical CEA, independently of Gold area().
def area(shape):
    if shape.is_empty:return 0.
    if shape.geom_type in ('MultiPolygon','GeometryCollection'):
        return math.fsum(area(g) for g in shape.geoms)
    if shape.geom_type!='Polygon':return 0.
    def ring(coords):
        points=[(math.radians(x),math.sin(math.radians(y))) for x,y,*_ in coords]
        return abs(math.fsum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:])))/2
    dense=segmentize(shape,.025)
    return (ring(dense.exterior.coords)-math.fsum(ring(r.coords) for r in dense.interiors))*6371008.8**2


def check(e,selection,locations,weights):
    prefix='iceberg.silver.'
    def source(t):return prefix+t+' FOR VERSION AS OF '+str(selection['snapshots'][t])
    admins=e.query('geometry_admins','SELECT admin_unit_version_id,admin_code,parent_code FROM '+source('admin_unit')+' WHERE is_current',retain=False)
    chosen={a['admin_unit_version_id']:a for a in admins if a['admin_code'] in ('01','48','56','20333','22736')}
    bounds=e.query('geometry_boundaries','SELECT admin_unit_version_id,boundary_wkb FROM '+source('admin_boundary')+' WHERE admin_unit_version_id IN ('+','.join("'"+k+"'" for k in chosen)+')',retain=False)
    groups=defaultdict(list)
    for row in bounds:
        a=chosen[row['admin_unit_version_id']];code=a['parent_code'] if a['parent_code'] in ('01','48','56') else a['admin_code']
        groups[code].append(wkb.loads(base64.b64decode(row['boundary_wkb'])))
    grid=e.data['grids'][0]
    points=e.query('geometry_grid_points','SELECT grid_point_id,latitude,longitude FROM '+source('cams_grid_point')+" WHERE grid_id='"+grid['grid_id']+"'",retain=False)
    result={}
    for code,shapes in groups.items():
        geometry=unary_union(shapes);total=area(geometry)
        loc=next(k for k,v in locations.items() if v['admin_code']==code)
        published={int(w['grid_point_id']):w['area_fraction'] for w in weights if w['location_id']==loc}
        calculated={}
        for point in points:
            x,y=point['longitude'],point['latitude'];di,dj=grid['longitude_increment']/2,grid['latitude_increment']/2
            overlap=geometry.intersection(box(x-di,y-dj,x+di,y+dj))
            if not overlap.is_empty:
                overlap_area=area(overlap)
                if overlap_area>0:calculated[int(point['grid_point_id'])]=overlap_area/total
        assert calculated.keys()==published.keys(),(code,calculated.keys(),published.keys())
        errors=[abs(calculated[k]-published[k]) for k in published]
        assert max(errors)<2e-8,(code,max(errors))
        result[code]=dict(intersecting_cells=len(published),max_fraction_error=max(errors),coverage=math.fsum(published.values()))
    assert len(result)==3
    return result
