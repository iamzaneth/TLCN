"""Read-only, scope-limited Climate TRACE exploration for the Public dashboard."""
from typing import Annotated, Literal
from fastapi import APIRouter, HTTPException, Path, Query, Request
from app.api.routes.emissions import repository as emissions_repository
from app.api.routes.gold import checked

router = APIRouter(prefix='/public/emissions', tags=['public-emissions'])
Pollutant = Literal['co2', 'pm2_5', 'so2']
Sector = Annotated[str | None, Query(pattern=r'^[a-z0-9-]{1,100}$')]


def geography(request: Request):
    return request.app.state.live_service.geography


@router.get('/catalog')
def catalog(request: Request):
    data = checked(emissions_repository(request).catalog)
    # Public exploration is restricted to point-source records carrying the
    # position scope added in 2026; aggregation geometries are never markers.
    return dict(release_id=data['release_id'], pollutants=['co2', 'pm2_5', 'so2'],
                years=sorted({row['year'] for row in data['source_options']
                              if row['year'] >= 2026 and row['source_type'] == 'point-source'}),
                sectors=data['sectors'])


@router.get('/provinces/{province_code}/sources')
def province_sources(request: Request, province_code: Annotated[str, Path(pattern=r'^\d{2}$')],
                     year: Annotated[int, Query(ge=2026, le=2026)] = 2026,
                     pollutant: Pollutant = 'pm2_5', sector: Sector = None):
    return checked(emissions_repository(request).public_province_sources,
                   province_code, year, pollutant, sector, geography(request))


@router.get('/nearby')
def nearby(request: Request,
           latitude: Annotated[float, Query(ge=-90, le=90)],
           longitude: Annotated[float, Query(ge=-180, le=180)],
           radius_km: Annotated[int, Query(ge=5,le=50,json_schema_extra={'enum':[5,10,20,50]})] = 10,
           year: Annotated[int, Query(ge=2026, le=2026)] = 2026,
           pollutant: Pollutant = 'pm2_5', sector: Sector = None):
    # Query strings arrive as text. Parse int before checking the allowed set;
    # Literal[int] rejects valid browser requests such as radius_km=10.
    if radius_km not in (5,10,20,50):raise HTTPException(422,'radius_km must be 5, 10, 20 or 50')
    # The queried origin must itself be inside the versioned Vietnam geometry.
    origin = geography(request).validate(latitude, longitude)
    if not origin['mapped']:
        raise HTTPException(422, 'Tọa độ trạm không nằm trong một tỉnh/thành đã xác minh.')
    result = checked(emissions_repository(request).public_nearby_sources,
                     latitude, longitude, radius_km, year, pollutant, sector)
    valid_rows = [row for row in result['rows'] if geography(request).validate(row['latitude'], row['longitude'])['mapped']]
    result['records_outside_verified_vietnam'] = len(result['rows']) - len(valid_rows)
    result['rows'] = valid_rows
    result['records'] = len(valid_rows)
    return result
