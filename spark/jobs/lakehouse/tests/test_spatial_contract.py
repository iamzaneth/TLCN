"""Preserved independent spatial and calendar fixtures from contract tests."""
from datetime import date
from shapely.geometry import box
from aqi.engine import local_day_bounds,HOUR
from spatial import weights,area


def test_intersection_denominator_and_partial_domain():
    geometry=box(0,0,2,1);points=[(0,.5,.5),(1,.5,1.5)]
    complete=weights(geometry,points,1,1)
    assert abs(sum(r[3] for r in complete)-1)<1e-8
    assert abs(complete[0][3]-.5)<1e-8
    assert abs(sum(r[3] for r in weights(geometry,points[:1],1,1))-.5)<1e-8
    assert abs(area(geometry.union(box(0,0,1,1)))-area(geometry))<1e-3


def test_24_hour_spine_including_leap_day():
    start,end=local_day_bounds(date(2024,2,29))
    assert int((end-start)/HOUR)==24
    assert end.date()==date(2024,2,29)
