"""Worker-local validated generations. Never retain raw rows on disk.

Each provider has one refresh flight. Readers use immutable published generations
while revision checks and verification run outside the cache lock.
"""
import json
import logging
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Lock, RLock
from time import monotonic

from app.repositories.live import LiveUnavailable
from app.schemas.live import LiveDetail

LOGGER = logging.getLogger(__name__)
SOURCES = ('waqi', 'api_ninjas')


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, default=str, separators=(',', ':')).encode()).hexdigest()


class CacheSnapshot(tuple):
    """Four-value compatibility tuple with metadata from the same read lock."""
    def __new__(cls, details, rows, runs, realtime, metadata):
        result = super().__new__(cls, (details, rows, runs, realtime))
        result.cache = metadata
        return result


@dataclass
class Entry:
    details: dict = field(default_factory=dict)
    rows: dict = field(default_factory=dict)
    fingerprints: dict = field(default_factory=dict)
    by_province: dict = field(default_factory=dict)
    by_representation: dict = field(default_factory=dict)
    run: dict = field(default_factory=dict)
    revision: str | None = None
    generation: str | None = None
    realtime: bool = False
    loaded: bool = False
    persisted: bool = False
    future: object = None
    check_requested: bool = False
    due: float = 0
    checked: float = 0
    wanted: int = 0
    applied: int = 0
    event_versions: dict = field(default_factory=dict)
    catalog_checked: float = 0
    failures: int = 0
    hits: int = 0
    misses: int = 0
    checks: int = 0
    loads: int = 0
    reused: int = 0
    last_success: str | None = None
    last_attempt: str | None = None
    error: str | None = None
    duration: float = 0
    query_duration: float = 0
    verification_duration: float = 0


class ValidatedCache:
    def __init__(self, repository, settings, normalize):
        self.repository, self.settings, self.normalize = repository, settings, normalize
        self.lock = RLock()
        self.persist_lock = Lock()
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix='live-cache')
        self.entries = {source: Entry() for source in SOURCES}
        self.on_publish = None
        self.closed = False
        # Geometry or contract changes make any saved projection incompatible.
        try:
            boundary = sha256(settings.live_boundary_path.read_bytes()).hexdigest()
        except OSError:
            boundary = 'unavailable'
        self.identity = fingerprint([2, 'canonical-code-first', boundary, settings.live_database_url, settings.live_schema, settings.live_storage_bucket])
        self.path = settings.live_cache_path
        self._restore()
        for entry in self.entries.values():
            self._index(entry)

    @staticmethod
    def _index(entry):
        provinces, representations = {}, {}
        for identifier, detail in entry.details.items():
            if detail.mapped:
                provinces.setdefault(detail.province_code, set()).add(identifier)
            representations.setdefault(detail.spatial_representation, set()).add(identifier)
        entry.by_province, entry.by_representation = provinces, representations

    def lookup(self, identifier):
        self.snapshot()  # initialize/revalidate once, shared with every consumer
        with self.lock:
            source = identifier.split(':', 1)[0]
            entry = self.entries.get(source)
            return entry.details.get(identifier) if entry else None

    def _restore(self):
        if not self.path:
            return
        try:
            path = Path(self.path)
            if path.stat().st_size > 5_000_000:
                raise ValueError('Cache size exceeded')
            body = json.loads(path.read_text())
            payload = body['payload']
            if body['sha256'] != fingerprint(payload) or payload['identity'] != self.identity or payload['schema'] != 2:
                raise ValueError('Incompatible cache')
            restored = {}
            for source, data in payload['providers'].items():
                if source not in SOURCES:
                    raise ValueError('Unknown provider')
                details = {d['id']: LiveDetail.model_validate(d) for d in data['details']}
                if any(d.source != source for d in details.values()):
                    raise ValueError('Provider mismatch')
                verified_at = datetime.fromisoformat(data['last_success'])
                if verified_at.tzinfo is None or len(details) > 1000:
                    raise ValueError('Invalid cache metadata')
                age=(datetime.now(timezone.utc)-verified_at).total_seconds()
                if age<0 or age>self.settings.live_cache_max_age_seconds:
                    raise ValueError('Persisted cache expired')
                restored[source] = Entry(details=details, run=data['run'], revision=data['revision'], generation=data['generation'],
                    realtime=data['realtime'], loaded=True, persisted=True, last_success=data['last_success'])
            self.entries.update(restored)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            LOGGER.warning('Live persisted cache rejected: incompatible_or_corrupt')

    def _persist(self):
        if not self.path:
            return
        # Serialize disk writers, but never hold the serving lock during fsync.
        # A later writer captures the latest generations after the prior write.
        with self.persist_lock:
            with self.lock:
                payload = dict(schema=2, identity=self.identity, providers={source: dict(
                    details=[d.model_dump(mode='json') for d in e.details.values()], run=e.run,
                    revision=e.revision, generation=e.generation, realtime=e.realtime, last_success=e.last_success)
                    for source, e in self.entries.items() if e.loaded and e.last_success})
            body = json.dumps(dict(payload=payload, sha256=fingerprint(payload)), default=str, separators=(',', ':'))
            path = Path(self.path)
            temporary = None
            try:
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                fd, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
                os.fchmod(fd, 0o600)
                with os.fdopen(fd, 'w') as output:
                    output.write(body)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, path)
            except OSError:
                LOGGER.warning('Live persisted cache write failed')
            finally:
                if temporary:
                    Path(temporary).unlink(missing_ok=True)

    def schedule(self, source, hint=False):
        with self.lock:
            e = self.entries[source]
            now = monotonic()
            if self.closed:
                return None
            if e.future and not e.future.done():
                e.check_requested = e.check_requested or hint
                return e.future
            if e.loaded and now < e.due and not hint and not e.check_requested:
                return None
            # Anonymous refresh=true can request only a rate-limited revision
            # check. It cannot force catalog/Storage verification.
            if e.error and now < e.due:
                return None
            if e.loaded and now - e.checked < self.settings.live_revision_min_seconds:
                e.check_requested = e.check_requested or hint
                return None
            e.checked = now
            e.check_requested = False
            e.last_attempt = datetime.now(timezone.utc).isoformat()
            e.misses += int(not e.loaded)
            e.future = self.executor.submit(self._refresh, source)
            return e.future

    def notice(self, change):
        source = change['source']
        with self.lock:
            e = self.entries[source]
            version = int(change['version'])
            identity = change.get('location_id', source)
            if version <= e.event_versions.get(identity, -1):
                return
            e.event_versions[identity] = version
            # Different entities can commit in reverse sequence-allocation order.
            # Deduplicate per identity; count dirty generations per provider.
            e.wanted += 1
            # Trusted database events bypass the public request rate limiter.
            e.checked = 0
            e.due = 0
        self.schedule(source, hint=True)

    def _refresh(self, source):
        started = monotonic()
        e = self.entries[source]
        with self.lock:
            wanted = e.wanted
            previous_error = e.error
            previous = dict(e.details)
            old_fingerprints = dict(e.fingerprints)
        error = None
        changed = False
        query_start = started
        query_finished = None
        verification_start = None
        try:
            query_start = monotonic()
            revision = self.repository.revision(source)
            query_finished = monotonic()
            with self.lock:
                e.checks += 1
                # A finalized run emits a burst. Include notices received while
                # reading its revision so one catalog load serves that burst.
                wanted = e.wanted
            # None means the optional event table is missing: fall back to a
            # bounded catalog check, preserving deployments without Realtime.
            if (not e.loaded or (revision is None and monotonic() - e.catalog_checked >= self.settings.live_cache_seconds)
                    or (revision is not None and revision != e.revision) or wanted > e.applied):
                query_finished = None
                rows, runs, realtime = self.repository.catalog(source=source)
                query_finished = monotonic()
                run = next((r for r in runs if r['source'] == source), {})
                if run.get('serving_error_code'):
                    raise LiveUnavailable(code=run['serving_error_code'])
                with self.lock:
                    e.loads += 1
                verification_start = monotonic()
                details, row_index, fingerprints = {}, {}, {}
                rows = [row for row in rows if row['source'] == source]
                def project(row):
                    key = str(row['target']['source_uid'] if source == 'waqi' else row['target']['location_key'])
                    identifier = source + ':' + key
                    digest = fingerprint(row)
                    old = previous.get(identifier)
                    if old and old_fingerprints.get(identifier) == digest and old.verification_status != 'unavailable':
                        return identifier, digest, old, row, True
                    if monotonic() - started > self.settings.live_cache_load_timeout_seconds:
                        raise LiveUnavailable(code='refresh_timeout')
                    detail = self.normalize(row, datetime.now(timezone.utc))
                    if detail.verification_status == 'unavailable' and old and old.overall_aqi is not None:
                        detail = old.model_copy(update=dict(verification_status='unavailable', verification_issue=detail.verification_issue,
                            serving_previous_verified=True, latest_snapshot_id=detail.latest_snapshot_id,
                            latest_collected_at_utc=detail.latest_collected_at_utc))
                    return identifier, digest, detail, row, False
                with ThreadPoolExecutor(max_workers=6) as workers:
                    for identifier, digest, detail, row, reused in workers.map(project, rows):
                        details[identifier], row_index[identifier], fingerprints[identifier] = detail, row, digest
                        if reused:
                            with self.lock:
                                e.reused += 1
                issues = sorted({d.verification_issue for d in details.values() if d.verification_issue})
                generation = fingerprint([[(key, detail.model_dump(mode='json', exclude={'freshness'})) for key, detail in sorted(details.items())], run])
                with self.lock:
                    changed = generation != e.generation
                    e.details, e.rows, e.fingerprints = details, row_index, fingerprints
                    e.run, e.realtime, e.generation = run, realtime, generation
                    e.loaded, e.persisted = True, False
                    self._index(e)
                    e.catalog_checked = monotonic()
                if issues:
                    # Do not memoize a failed verification as a completed revision.
                    raise LiveUnavailable(code=issues[0])
            with self.lock:
                e.revision, e.applied = revision, wanted
                e.last_success = datetime.now(timezone.utc).isoformat()
                e.failures, e.error = 0, None
                e.due = monotonic() + self.settings.live_cache_seconds
            self._persist()
        except Exception as exc:
            error = exc.code if isinstance(exc, LiveUnavailable) else 'projection_failed'
            LOGGER.warning('Live cache refresh failed: source=%s code=%s', source, error)
            with self.lock:
                # A database error never replaces the published source generation.
                e.error = error
                e.check_requested = False
                e.failures += 1
                e.due = monotonic() + min(self.settings.live_cache_retry_seconds * 2 ** min(e.failures - 1, 5), 300)
        finally:
            with self.lock:
                e.duration = monotonic() - started
                e.query_duration = (query_finished or monotonic()) - query_start
                e.verification_duration = monotonic() - verification_start if verification_start else 0
                # The one flight completed. A newer event received mid-flight
                # schedules another pass rather than racing an older writer.
                again = e.wanted > wanted and not error
                e.future = None
                if again:
                    e.checked = 0
                    e.due = 0
            callback = self.on_publish
            if (changed or bool(previous_error) != bool(e.error)) and callback:
                callback(source)
            if again:
                self.schedule(source, hint=True)

    def snapshot(self, hint=False, source=None, province_code=None, spatial_representation=None, wait_seconds=None, allow_loading=False):
        futures = []
        for provider in SOURCES:
            future = self.schedule(provider, hint)
            with self.lock:
                loaded = self.entries[provider].loaded
            if future and not loaded:
                futures.append(future)
        if futures:
            # Requests never wait indefinitely on a cloud outage. Storage calls
            # and SQL also have their own configurable timeouts.
            wait(futures, timeout=self.settings.live_cache_load_timeout_seconds if wait_seconds is None else wait_seconds)
        with self.lock:
            available = [e for e in self.entries.values() if e.loaded]
            loading=any(e.future and not e.future.done() for e in self.entries.values())
            if not available and not (allow_loading and loading):
                raise LiveUnavailable(code=next((e.error for e in self.entries.values() if e.error), 'cache_loading'))
            for e in available:
                e.hits += 1
            details, rows = [], []
            for provider, entry in self.entries.items():
                if not entry.loaded or (source and provider != source):
                    continue
                identifiers = entry.by_province.get(province_code, set()) if province_code else entry.details.keys()
                if spatial_representation:
                    identifiers = set(identifiers) & entry.by_representation.get(spatial_representation, set())
                for identifier in sorted(identifiers):
                    detail = entry.details[identifier]
                    details.append(detail)
                    rows.append(entry.rows.get(detail.id))
            runs = [{**e.run, 'source': source, **({'serving_error_code': e.error or 'cache_loading'} if e.error or not e.loaded else {})}
                    for source, e in self.entries.items()]
            return CacheSnapshot(details, rows, runs, any(e.realtime for e in available), self.diagnostics())

    def diagnostics(self):
        with self.lock:
            now = datetime.now(timezone.utc)
            return {source: dict(state=('refreshing' if e.loaded else 'loading') if e.future else
                ('degraded' if e.loaded else 'unavailable') if e.error else 'ready' if e.loaded else 'cold',
                generation=e.generation, revision=e.revision, persisted=e.persisted, locations=len(e.details), revalidation_pending=e.check_requested,
                last_verified_at_utc=e.last_success, last_attempt_at_utc=e.last_attempt,
                cache_age_seconds=max(0, int((now - datetime.fromisoformat(e.last_success)).total_seconds())) if e.last_success else None,
                error_code=e.error, hits=e.hits, misses=e.misses, revision_checks=e.checks, catalog_loads=e.loads,
                reused_locations=e.reused, refresh_seconds=round(e.duration, 4), query_seconds=round(e.query_duration, 4),
                verification_seconds=round(e.verification_duration, 4)) for source, e in self.entries.items()}

    def close(self):
        self.closed = True
        self.executor.shutdown(wait=False, cancel_futures=True)
