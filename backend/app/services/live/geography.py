"""Exact EPSG:4326 coverage against the same versioned asset as Leaflet.

No snapping or coastal tolerance. Shared-boundary hits in different administrative
parents are ambiguous. Archipelagos inherit their province; holes remain holes.
"""
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path
from shapely.geometry import Point, shape
from shapely import make_valid
from shapely.ops import unary_union


def normalized_name(value):
    text = ''.join(c for c in unicodedata.normalize('NFD', value or '').casefold() if unicodedata.category(c) != 'Mn').replace('đ', 'd')
    text = re.sub(r'[^a-z0-9]+', ' ', text).strip()
    for prefix in ('thanh pho ', 'tinh ', 'tp '):
        if text.startswith(prefix):
            text = text[len(prefix):]
    return text.strip()


def valid_coordinates(lat, lon):
    return (isinstance(lat, (int, float)) and not isinstance(lat, bool) and math.isfinite(lat) and -90 <= lat <= 90
            and isinstance(lon, (int, float)) and not isinstance(lon, bool) and math.isfinite(lon) and -180 <= lon <= 180)


class ProvinceValidator:
    def __init__(self, path: Path):
        data = path.read_bytes()
        self.version = 'vietnam-34-sha256:' + hashlib.sha256(data).hexdigest()
        groups = {}
        self.names = {}
        for feature in json.loads(data)['features']:
            props = feature['properties']
            code = props.get('parentProvinceCode') or props['code']
            groups.setdefault(code, []).append(make_valid(shape(feature['geometry'])))
            if props.get('regionKind') != 'archipelago':
                self.names[code] = props['name']
        self.shapes = {code: unary_union(parts) for code, parts in groups.items()}
        self.codes_by_name = {normalized_name(name): code for code, name in self.names.items()}

    def validate(self, latitude, longitude, declared_code=None, declared_name=None):
        if not valid_coordinates(latitude, longitude):
            return dict(spatial_validation_status='invalid_coordinates', province_code=None, province_name=None,
                        spatial_candidates=[], mapped=False, boundary_version=self.version)
        point = Point(longitude, latitude)
        matches = sorted(code for code, geometry in self.shapes.items() if geometry.covers(point))
        # Names are a secondary declaration when the operational code is absent.
        declared = declared_code or self.codes_by_name.get(normalized_name(declared_name))
        # A known canonical code outranks a display-name alias. Coordinates
        # still have to cover exactly one canonical polygon. Unknown codes
        # remain mismatches, never rescued by a name.
        name_disagrees = bool(not declared_code and declared_name and normalized_name(declared_name) != normalized_name(self.names.get(matches[0], ''))) if len(matches) == 1 else False
        code = matches[0] if len(matches) == 1 else None
        status = ('out_of_coverage' if not matches else 'ambiguous' if len(matches) > 1 else
                  'mismatch' if (declared and declared != code) or name_disagrees else
                  'valid' if declared else 'assigned')
        # A mismatch retains the declaration and candidates, but is never reassigned.
        mapped = status in {'valid', 'assigned'}
        return dict(spatial_validation_status=status, province_code=code if mapped else None,
                    province_name=self.names.get(code) if mapped else None, spatial_candidates=matches,
                    mapped=mapped, boundary_version=self.version)
