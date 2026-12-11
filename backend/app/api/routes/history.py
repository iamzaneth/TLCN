from datetime import date, timedelta
import csv
import io
from threading import BoundedSemaphore
from typing import Annotated,Literal
import zlib
from fastapi import APIRouter,Request,Query,HTTPException,Depends
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from anyio import CancelScope
from app.api.auth import require_admin
from app.core.http_cache import accepts_gzip
from app.repositories.gold.client import TrinoClient

router=APIRouter(prefix='/history',tags=['history'])
export_slots = BoundedSemaphore(1)

EXPORT_COLUMNS = ('period_start', 'series_id', 'source_system', 'province_id', 'location_id', 'name',
                  'value', 'unit', 'quality_status', 'coverage_ratio', 'method_version', 'applicability_profile')


class ExportResponse(StreamingResponse):
    def __init__(self, content, **kwargs):
        super().__init__(content, **kwargs)
        self.csv_chunks = content

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                with CancelScope(shield=True):
                    await run_in_threadpool(self.csv_chunks.close)
            finally:
                export_slots.release()


def csv_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
        return "'" + value
    return value


def export_windows(start, end, grain):
    # Keep each Trino sort bounded. Adjacent half-open windows preserve the
    # same chronological and series-ID order as the interactive cursor.
    days = {'hourly': 31, 'daily': 366, 'monthly': 1830, 'yearly': 1830}[grain]
    while start < end:
        upper = start + timedelta(days=min(days, (end - start).days))
        yield start, upper
        start = upper

def repo(request):
    return request.app.state.gold_repository
def checked(fn,*args,**kw):
    try:return fn(*args,**kw)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc

@router.get('/catalog')
def catalog(request:Request,publication_id:str|None=None):return checked(repo(request).catalog,publication_id)

@router.get('/series')
def history(request:Request,metric:str='aqi',granularity:Literal['hourly','daily','monthly','yearly']='daily',
            start:date|None=None,end:date|None=None,location_grain:Literal['province','station']|None=None,
            province_id:str|None=None,station_id:str|None=None,source_system:str|None=None,series_id:str|None=None,
            method_version:str|None=None,publication_id:str|None=None,cursor:str|None=None,
            limit:Annotated[int,Query(ge=1,le=25000)]=1000):
    return checked(repo(request).history,metric,granularity,start,end,location_grain,province_id,station_id,
        source_system,series_id,method_version,publication_id,cursor,limit)

@router.get('/series/export')
def export_series(request: Request, start: date, end: date, metric: str = 'aqi',
                  granularity: Literal['hourly', 'daily', 'monthly', 'yearly'] = 'daily',
                  location_grain: Literal['province', 'station'] | None = None, province_id: str | None = None,
                  station_id: str | None = None, source_system: str | None = None, series_id: str | None = None,
                  method_version: str | None = None, applicability_profile: str | None = None,
                  publication_id: str | None = None):
    if start >= end:
        raise HTTPException(422, 'End must follow start, end exclusive')
    if not export_slots.acquire(blocking=False):
        raise HTTPException(429, 'An export is already running', headers={'Retry-After': '10'})
    try:
        history = repo(request)
        context = history.resolve(publication_id)
        publication = context['publication_id']
        dedicated = TrinoClient(history.client.uri, history.client.user, timeout=300, source='dashboard-export')
    except BaseException:
        export_slots.release()
        raise

    gzip = accepts_gzip(request.headers)

    def chunks():
        compressor = zlib.compressobj(level=3, wbits=31) if gzip else None

        def encoded(text):
            raw = text.encode('utf-8')
            return compressor.compress(raw) if compressor is not None else raw

        buffer = io.StringIO(newline='')
        writer = csv.writer(buffer)
        writer.writerow(('publication_id', 'metric', 'granularity', *EXPORT_COLUMNS))
        for lower, upper in export_windows(start, end, granularity):
            with history.history(metric, granularity, lower, upper, location_grain, province_id, station_id,
                                 source_system, series_id, method_version, publication,
                                 applicability_profile=applicability_profile, context=context,
                                 export_client=dedicated) as rows:
                for row in rows:
                    writer.writerow((publication, csv_cell(metric), granularity, *(csv_cell(row.get(key)) for key in EXPORT_COLUMNS)))
                    if buffer.tell() >= 64 * 1024:
                        block = encoded(buffer.getvalue())
                        if block:
                            yield block
                        buffer.seek(0)
                        buffer.truncate(0)
        if buffer.tell():
            block = encoded(buffer.getvalue())
            if block:
                yield block
        if compressor is not None:
            yield compressor.flush()

    headers = {
        'Content-Disposition': 'attachment; filename="historical-series.csv"',
        'Cache-Control': 'no-store',
        'Vary': 'Accept-Encoding',
    }
    if gzip:
        headers['Content-Encoding'] = 'gzip'
    return ExportResponse(chunks(), media_type='text/csv', headers=headers)

@router.get('/emissions')
def emissions(request:Request,gas:str='co2',aggregation_level:Literal['totals','sectors','subsectors','source']='totals',
              start:date|None=None,end:date|None=None,publication_id:str|None=None,
              limit:Annotated[int,Query(ge=1,le=25000)]=1000):
    return checked(repo(request).emissions,gas,aggregation_level,start,end,publication_id,limit)

@router.get('/geography')
def geography(request:Request,publication_id:str|None=None):return checked(repo(request).geography,publication_id)

@router.get('/quality')
def quality(request:Request,publication_id:str|None=None):return checked(repo(request).quality,publication_id)


@router.get('/categories')
def categories(request:Request,publication_id:str|None=None):return checked(repo(request).categories,publication_id)

@router.get('/exceedance-evidence',dependencies=[Depends(require_admin)])
def exceedance_evidence(request:Request,start:date,end:date,province_id:str|None=None,publication_id:str|None=None,limit:Annotated[int,Query(ge=1,le=25000)]=1000):
    return checked(repo(request).regulatory_evidence,start,end,province_id,publication_id,limit)
