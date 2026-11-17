"""Operational PostgreSQL reads, independent of Trino and Gold publication.

The existing latest views are intentionally preserved: their collection-first
ordering cannot represent WAQI's latest actual observation. Lateral reads reuse
all five existing tables without storing another copy of the snapshots.
"""
import hashlib
import json
from collections import OrderedDict
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, quote, urlsplit
from contextlib import contextmanager
import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout, PoolClosed


class LiveUnavailable(Exception):
    def __init__(self, message='Live unavailable', code='live_unavailable'):
        super().__init__(message)
        self.code = code



SOURCES = {
    'waqi': ('waqi_stations', 'station_id', 'waqi_snapshots'),
    'api_ninjas': ('api_ninjas_locations', 'location_id', 'api_ninjas_snapshots'),
}
ELIGIBLE = "r.status IN ('succeeded','partial') AND r.manifest_object_path IS NOT NULL AND r.manifest_sha256 ~ '^[a-fA-F0-9]{64}$' AND r.source = %s"
VALID = "s.validation_status IN ('valid','partial')"


def connection_options(url, timeout):
    parsed = urlsplit(url.removeprefix('jdbc:'))
    params = parse_qs(parsed.query)
    if parsed.scheme not in {'postgres', 'postgresql'} or not parsed.hostname:
        raise LiveUnavailable('Live database is not configured', 'database_not_configured')
    from urllib.parse import unquote
    return dict(host=parsed.hostname, port=parsed.port or 5432, dbname=parsed.path.strip('/') or 'postgres',
                user=unquote(parsed.username) if parsed.username else params.get('user', [''])[0],
                password=unquote(parsed.password) if parsed.password else params.get('password', [''])[0],
                sslmode=params.get('sslmode', ['require'])[0], connect_timeout=timeout,
                options=f'-c statement_timeout={timeout * 1000} -c default_transaction_read_only=on')


class LiveRepository:
    def __init__(self, settings):
        self.settings = settings
        self.schema = settings.live_schema
        self._raw = OrderedDict()
        self._raw_lock = Lock()
        self._manifest_locks = {source: Lock() for source in SOURCES}
        self._fail_until = {}
        self._pool = None
        self._pool_lock = Lock()
        self._closed = False
        self._http = httpx.Client(timeout=settings.live_timeout_seconds,
            limits=httpx.Limits(max_connections=12,max_keepalive_connections=12,keepalive_expiry=60))

    @contextmanager
    def connect(self):
        try:
            with self._pool_lock:
                if self._closed:raise LiveUnavailable(code='database_connection_failed')
                if self._pool is None:
                    opts=connection_options(self.settings.live_database_url,self.settings.live_timeout_seconds)
                    self._pool=ConnectionPool(kwargs={**opts,'row_factory':dict_row,'prepare_threshold':None},
                        min_size=0,max_size=4,max_waiting=32,open=False,
                        timeout=self.settings.live_timeout_seconds,max_idle=300,
                        reconnect_timeout=self.settings.live_timeout_seconds)
                    self._pool.open()
            with self._pool.connection() as conn:
                yield conn
        except LiveUnavailable:
            raise
        except (PoolTimeout,PoolClosed,ValueError,TypeError) as exc:
            raise LiveUnavailable('Operational database unavailable', 'database_connection_failed') from exc

    def close(self):
        with self._pool_lock:
            self._closed=True
            if self._pool is not None:self._pool.close()
        self._http.close()

    def revision(self, source):
        """Small committed revision/run token; no Storage reads or payload scan."""
        try:
            with self.connect() as conn:
                run = conn.execute(f"""SELECT run_id,status,finished_at_utc,expected_records,successful_records,failed_records
                    FROM {self.schema}.collection_runs WHERE source=%s
                    ORDER BY scheduled_hour_utc DESC,attempt_number DESC,run_id DESC LIMIT 1""", (source,)).fetchone()
                try:
                    with conn.transaction():
                        event = conn.execute(f"SELECT md5(string_agg(location_id::text || ':' || version, ',' ORDER BY location_id)) AS revision FROM {self.schema}.live_location_events WHERE source=%s", (source,)).fetchone()
                except (psycopg.errors.UndefinedTable, psycopg.errors.InsufficientPrivilege):
                    return None
                return hashlib.sha256(json.dumps([event, run], default=str, sort_keys=True).encode()).hexdigest()
        except psycopg.Error as exc:
            raise LiveUnavailable(code="database_query_failed") from exc

    def catalog(self, source=None):
        targets, runs = [], []
        try:
            with self.connect() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                for source, (table, key, snapshots) in [(key, value) for key, value in SOURCES.items() if not source or key == source]:
                    order = 's.waqi_time DESC NULLS LAST,' if source == 'waqi' else 's.snapshot_hour_utc DESC,'
                    sql = f"""
                        SELECT %s::text AS source, to_jsonb(t) AS target, picked.snapshot,
                               latest.collected_at_utc AS latest_collected_at_utc,
                               latest.snapshot_id::text AS latest_snapshot_id,
                               latest.validation_status AS latest_validation_status
                        FROM public.{table} t
                        LEFT JOIN LATERAL (
                          SELECT to_jsonb(s) || jsonb_build_object('collection_status', r.status, 'attempt_number', r.attempt_number, '_manifest_object_path',r.manifest_object_path, '_manifest_sha256',r.manifest_sha256) AS snapshot
                          FROM public.{snapshots} s JOIN public.collection_runs r ON r.run_id = s.collection_run_id
                          WHERE s.{key} = t.{key} AND {ELIGIBLE} AND {VALID}
                          ORDER BY {order} s.collected_at_utc DESC, r.scheduled_hour_utc DESC,
                                   r.attempt_number DESC, r.run_id DESC, s.snapshot_id DESC LIMIT 1
                        ) picked ON true
                        LEFT JOIN LATERAL (
                          SELECT s.collected_at_utc, s.snapshot_id, s.validation_status
                          FROM public.{snapshots} s JOIN public.collection_runs r ON r.run_id=s.collection_run_id
                          WHERE s.{key}=t.{key} AND {ELIGIBLE}
                          ORDER BY s.collected_at_utc DESC, r.attempt_number DESC, s.snapshot_id DESC LIMIT 1
                        ) latest ON true
                        WHERE t.is_active ORDER BY t.{key} LIMIT 1001
                    """
                    try:
                        with conn.transaction():
                            rows = conn.execute(sql.replace('public.', self.schema + '.'), (source, source, source)).fetchall()
                            if len(rows) > 1000:
                                raise LiveUnavailable('Configured target limit exceeded')
                            run_sql = """SELECT source, status, expected_records, successful_records, failed_records,
                                (SELECT max(finished_at_utc) FROM public.collection_runs WHERE source=%s AND status IN ('succeeded','partial')) AS latest_successful_collection_utc
                                FROM public.collection_runs WHERE source=%s
                                ORDER BY scheduled_hour_utc DESC, attempt_number DESC, run_id DESC LIMIT 1"""
                            run = conn.execute(run_sql.replace('public.', self.schema + '.'), (source, source)).fetchone()
                            targets.extend(rows)
                            if run:
                                runs.append(run)
                    except psycopg.Error:
                        runs.append(dict(source=source, status="unavailable", serving_error_code="database_query_failed"))
                if all(run.get('serving_error_code') for run in runs) and len(runs) == 2:
                    raise LiveUnavailable('Both provider queries unavailable', 'database_query_failed')
                realtime = False
                try:
                    with conn.transaction():
                        realtime = conn.execute("""SELECT EXISTS (SELECT 1 FROM pg_publication_tables
                            WHERE pubname='supabase_realtime' AND schemaname=%s AND tablename='live_location_events') AS configured""", (self.schema,)).fetchone()['configured']
                except psycopg.Error:
                    pass  # Realtime metadata must not gate authoritative snapshot reads.
                for run in runs:
                    run['scheduler_status'] = 'unknown'
                    try:
                        with conn.transaction():
                            job = conn.execute("""SELECT d.status,d.start_time FROM cron.job j
                                LEFT JOIN LATERAL (SELECT status,start_time FROM cron.job_run_details WHERE jobid=j.jobid ORDER BY start_time DESC LIMIT 1) d ON true
                                WHERE j.jobname=%s LIMIT 1""", ('collect-waqi-hourly' if run['source']=='waqi' else 'collect-api-ninjas-hourly',)).fetchone()
                            if job:
                                run['scheduler_status'] = 'failed' if job['status']=='failed' else 'healthy' if job['status']=='succeeded' else 'unknown'
                                run['scheduler_checked_at_utc'] = job['start_time']
                    except psycopg.Error:
                        pass  # A least-privileged reader may not inspect pg_cron.
            return targets, runs, realtime
        except psycopg.Error as exc:
            raise LiveUnavailable('Operational query unavailable', 'database_query_failed') from exc

    def observations(self, source, target_id, limit):
        _, key, table = SOURCES[source]
        order = 's.waqi_time DESC NULLS LAST,' if source == 'waqi' else 's.snapshot_hour_utc DESC,'
        try:
            with self.connect() as conn:
                return [r['snapshot'] for r in conn.execute(f"""
                    SELECT to_jsonb(s) || jsonb_build_object('collection_status',r.status,'attempt_number',r.attempt_number, '_manifest_object_path',r.manifest_object_path, '_manifest_sha256',r.manifest_sha256) AS snapshot
                    FROM {self.schema}.{table} s JOIN {self.schema}.collection_runs r ON r.run_id=s.collection_run_id
                    WHERE s.{key}=%s AND {ELIGIBLE} AND {VALID}
                    ORDER BY {order} s.collected_at_utc DESC, r.attempt_number DESC, r.run_id DESC, s.snapshot_id DESC LIMIT %s
                """, (target_id, source, limit)).fetchall()]
        except psycopg.Error as exc:
            raise LiveUnavailable('Operational history unavailable') from exc

    def waqi_payload(self, snapshot):
        return self._storage_payload(snapshot.get('raw_object_path'), snapshot.get('payload_sha256'), 'waqi')

    def manifest_entry(self, source, snapshot, target):
        with self._manifest_locks[source]:
            manifest = self._storage_payload(snapshot.get('_manifest_object_path'), snapshot.get('_manifest_sha256'), source)
        if (manifest.get('schema_version') != 1 or manifest.get('source') != source
                or manifest.get('collection_run_id') != str(snapshot['collection_run_id'])
                or manifest.get('status') not in {'succeeded', 'partial'}):
            raise ValueError('Invalid manifest identity')
        from app.services.live.semantics import instant
        if instant(manifest.get('scheduled_hour_utc')) != instant(snapshot.get('snapshot_hour_utc')):
            raise ValueError('Manifest schedule mismatch')
        identity = 'requested_source_uid' if source == 'waqi' else 'location_key'
        expected = str(target['source_uid'] if source == 'waqi' else target['location_key'])
        records = manifest.get('records')
        if not isinstance(records, list) or len(records) != manifest.get('expected_records'):
            raise ValueError('Invalid manifest records')
        matches = [r for r in records if str(r.get(identity)) == expected]
        if len(matches) != 1:
            raise ValueError('No unique manifested target')
        entry = matches[0]
        if (entry.get('outcome') not in {'valid', 'partial'} or entry.get('validation_status') != entry.get('outcome')
                or entry.get('payload_sha256') != snapshot.get('payload_sha256')
                or entry.get('raw_object_path') != snapshot.get('raw_object_path')
                or instant(entry.get('collected_at_utc')) != instant(snapshot.get('collected_at_utc'))):
            raise ValueError('Manifest snapshot mismatch')
        return entry

    def _storage_payload(self, path, digest, source):
        if not path or not digest or not path.startswith(source + '/') or '..' in path.split('/'):
            raise ValueError('Missing verifiable payload')
        cache_key = (path, digest)
        with self._raw_lock:
            if self._fail_until.get(cache_key, (0, None))[0] > monotonic():
                raise LiveUnavailable('Snapshot verification temporarily unavailable', self._fail_until[cache_key][1])
            if cache_key in self._raw:
                self._raw.move_to_end(cache_key)
                return self._raw[cache_key]
        base = self.settings.live_supabase_url
        if not base:
            opts = connection_options(self.settings.live_database_url, self.settings.live_timeout_seconds)
            user = opts['user']
            if user.startswith('postgres.'):
                base = 'https://' + user.removeprefix('postgres.') + '.supabase.co'
        if not base or not self.settings.live_service_key:
            raise LiveUnavailable('Snapshot verification is not configured', 'storage_not_configured')
        # This path originates from the trusted DB, and never reaches the public response.
        url = base.rstrip('/') + '/storage/v1/object/authenticated/' + quote(self.settings.live_storage_bucket, safe='') + '/' + quote(path, safe='/')
        try:
            with self._http.stream('GET',url,headers={'apikey':self.settings.live_service_key,'Authorization':'Bearer '+self.settings.live_service_key,'Cookie':''}) as response:
                response.raise_for_status()
                chunks=[];size=0
                for chunk in response.iter_bytes(65536):
                    size+=len(chunk)
                    if size>1_048_576:raise LiveUnavailable('Snapshot size exceeded','integrity_failed')
                    chunks.append(chunk)
                body=b''.join(chunks)
            if len(body) > 1_048_576 or hashlib.sha256(body).hexdigest() != digest:
                raise LiveUnavailable('Snapshot checksum mismatch', 'integrity_failed')
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise LiveUnavailable('Invalid provider payload', 'integrity_failed')
        except (httpx.HTTPError,OSError, ValueError, LiveUnavailable) as exc:
            code = (exc.code if isinstance(exc, LiveUnavailable) else
                    'storage_authentication_failed' if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (401, 403) else
                    'storage_object_missing' if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404 else
                    'integrity_failed' if isinstance(exc, ValueError) else 'storage_unavailable')
            with self._raw_lock:
                self._fail_until[cache_key] = (monotonic() + 15, code)
                while len(self._fail_until) > 512:
                    self._fail_until.pop(next(iter(self._fail_until)))
            raise LiveUnavailable('Snapshot verification unavailable', code) from exc
        with self._raw_lock:
            self._raw[cache_key] = payload
            while len(self._raw) > 512:
                self._raw.popitem(last=False)
        return payload
