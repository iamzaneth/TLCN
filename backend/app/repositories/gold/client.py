"""Minimal Trino statement protocol client, bounded queries; no data fallback."""
import json
import time
import re
from threading import local
from urllib.error import URLError,HTTPError
from urllib.parse import urlsplit
from urllib.request import Request,urlopen
from app.repositories.base import DataSourceUnavailable
from app.core.result_cache import ResultCache


class TrinoClient:
    def __init__(self,uri,user='gold_api',timeout=30,source='dashboard-api'):
        self.uri=uri.rstrip('/')
        self.user=user
        self.timeout=timeout
        self.source=source
        self.cache=ResultCache()
        self._local=local()

    @property
    def last_stats(self):return getattr(self._local,'stats',{})
    @last_stats.setter
    def last_stats(self,value):self._local.stats=value
    @property
    def last_query_id(self):return getattr(self._local,'query_id',None)
    @last_query_id.setter
    def last_query_id(self,value):self._local.query_id=value

    def query(self,sql):
        # Only known publication reads and fully snapshot-pinned statements may
        # be reused. Unpinned mutable reads and failures always go to Trino.
        tables=re.findall(r'\b(?:FROM|JOIN)\s+(iceberg\.\w+\.\w+)(\s+FOR VERSION AS OF\s+\d+)?',sql,re.I)
        pinned=bool(tables) and all(version for _,version in tables)
        registry=bool(tables) and all(table in ('iceberg.aq_gold.current','iceberg.aq_gold.publication') for table,_ in tables)
        if not sql.lstrip().upper().startswith('SELECT') or not (pinned or registry):
            return self._execute(sql)
        executed=False
        def load():
            nonlocal executed
            executed=True
            rows=self._execute(sql)
            return rows,self.last_stats,self.last_query_id
        rows,stats,query_id=self.cache.get(sql,load,ttl=3600 if pinned else 5)
        self.last_stats={**stats,'cacheHit':not executed}
        self.last_query_id=query_id
        return rows

    def _execute(self,sql):
        result = []
        with self.stream(sql) as rows:
            for row in rows:
                result.append(row)
                if len(result) > 200000:
                    raise DataSourceUnavailable('Gold query exceeded bounded result size')
        return result

    def stream(self, sql):
        from contextlib import closing
        return closing(self._rows(sql))

    def _rows(self, sql):
        self.last_stats={}
        self.last_query_id=None
        deadline=time.monotonic()+self.timeout
        url=self.uri+'/v1/statement'
        data=sql.encode()
        columns=None
        cancel_uri = None
        try:
            while url:
                if time.monotonic()>=deadline:
                    raise DataSourceUnavailable('Trino query deadline exceeded')
                if urlsplit(url).netloc!=urlsplit(self.uri).netloc:
                    raise DataSourceUnavailable('Unexpected Trino nextUri host')
                request=Request(url,data=data,headers={'X-Trino-User':self.user,'X-Trino-Time-Zone':'UTC','X-Trino-Source':self.source})
                with urlopen(request,timeout=max(0.1,min(10,deadline-time.monotonic()))) as response:
                    page=json.load(response)
                url = cancel_uri = page.get('nextUri')
                self.last_stats=page.get('stats',self.last_stats)
                self.last_query_id=page.get('id',self.last_query_id)
                if page.get('error'):
                    error=page['error'].get('errorName','unknown')
                    raise DataSourceUnavailable('Trino query failed: '+error, 'history_schema_not_initialized' if error in ('TABLE_NOT_FOUND','SCHEMA_NOT_FOUND') else 'history_service_unavailable')
                if page.get('columns'):
                    columns=[c['name'] for c in page['columns']]
                if page.get('data'):
                    for row in page['data']:
                        yield dict(zip(columns, (v.replace(' UTC','Z').replace(' ','T',1) if isinstance(v,str) and v.endswith(' UTC') else v for v in row)))
                data=None
        except (URLError,HTTPError,OSError,ValueError) as exc:
            raise DataSourceUnavailable('Gold Trino service unavailable') from exc
        finally:
            if cancel_uri and urlsplit(cancel_uri).netloc == urlsplit(self.uri).netloc:
                try:
                    with urlopen(Request(cancel_uri, method='DELETE', headers={'X-Trino-User': self.user}), timeout=1):
                        pass
                except OSError:
                    pass
