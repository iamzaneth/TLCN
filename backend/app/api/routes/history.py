from datetime import date
from typing import Annotated,Literal
from fastapi import APIRouter,Request,Query,HTTPException,Depends
from app.api.auth import require_admin
from app.repositories.history import HistoryRepository

router=APIRouter(prefix='/history',tags=['history'])

def repo(request):return HistoryRepository(request.app.state.gold_repository.client)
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
