"""Read-only finalized provider manifest and raw-byte verification."""
import hashlib,json,logging,re,time
from datetime import datetime,timezone
from pathlib import Path,PurePosixPath
from urllib.error import HTTPError,URLError
from urllib.request import Request,urlopen
from urllib.parse import quote

SHA = re.compile(r"^[0-9a-f]{64}$")


LOG = logging.getLogger("supabase_to_bronze")


STORAGE_ATTEMPTS = 5


RETRYABLE_HTTP_STATUS = {408, 429, 500, 502, 503, 504}


def utc(value):
    result = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timestamp must include UTC offset")
    return result.astimezone(timezone.utc)


def storage_get(base_url, key, path):
    request = Request(
        base_url + "/storage/v1/object/authenticated/raw-api/" + quote(path, safe="/"),
        headers={"apikey": key, "Authorization": "Bearer " + key},
    )
    for attempt in range(1, STORAGE_ATTEMPTS + 1):
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in RETRYABLE_HTTP_STATUS or attempt == STORAGE_ATTEMPTS:
                raise
            error = f"HTTP {exc.code}"
        except (URLError, TimeoutError, ConnectionError) as exc:
            if attempt == STORAGE_ATTEMPTS:
                raise
            error = f"{type(exc).__name__}: {exc}"
        delay = min(2 ** (attempt - 1), 8)
        LOG.warning(
            "Supabase Storage retry path=%s attempt=%d/%d delay=%ds error=%s",
            path,
            attempt,
            STORAGE_ATTEMPTS,
            delay,
            error,
        )
        time.sleep(delay)
    raise AssertionError("unreachable")


def staged_get(landing_root, path, source, run_id, hour):
    """Read one rclone-staged object without allowing path traversal."""
    root = Path(landing_root).resolve(strict=True)
    relative = source_path(path, source, run_id, hour)
    target = (root / relative).resolve(strict=True)
    if root not in target.parents:
        raise ValueError("Staged object resolves outside its batch directory")
    if not target.is_file():
        raise ValueError(f"Staged Supabase object is not a regular file: {relative}")
    return target.read_bytes()


def object_get(base_url, key, path, source, run_id, hour, landing_root=None):
    if landing_root is not None:
        return staged_get(landing_root, path, source, run_id, hour)
    return storage_get(base_url, key, path)


def source_path(path, source, run_id, hour):
    parts = PurePosixPath(path).parts
    prefix = (source, hour.strftime("%Y"), hour.strftime("%m"), hour.strftime("%d"), hour.strftime("%H"), run_id)
    if (len(parts) != 7 or parts[:6] != prefix or PurePosixPath(path).as_posix() != path
            or any(part in {".", "..", ""} for part in parts)):
        raise ValueError("Storage path is outside its declared collection run")
    if parts[6] != "manifest.json" and not re.fullmatch(r"[A-Za-z0-9_-]+\.raw\.json", parts[6]):
        raise ValueError("Unexpected Storage object filename")
    return "/".join(parts[1:])


def verified_manifest(run, source, base_url, key, landing_root=None):
    run_id = str(run["run_id"])
    hour = utc(run["scheduled_hour_utc"])
    path = run["manifest_object_path"]
    if not path or source_path(path, source, run_id, hour).split("/")[-1] != "manifest.json":
        raise ValueError("Run has no valid manifest path")
    payload = object_get(base_url, key, path, source, run_id, hour, landing_root)
    if not SHA.fullmatch(str(run["manifest_sha256"])) or hashlib.sha256(payload).hexdigest() != run["manifest_sha256"]:
        raise ValueError("Supabase manifest SHA-256 mismatch")
    manifest = json.loads(payload)
    expected = {"source": source, "collection_run_id": run_id, "attempt_number": run["attempt_number"],
                "status": run["status"], "expected_records": run["expected_records"],
                "successful_records": run["successful_records"], "failed_records": run["failed_records"]}
    if any(manifest.get(k) != v for k, v in expected.items()) or utc(manifest["scheduled_hour_utc"]) != hour:
        raise ValueError("Manifest disagrees with collection_runs")
    records = manifest.get("records")
    if not isinstance(records, list) or len(records) != run["expected_records"]:
        raise ValueError("Manifest target count mismatch")
    successes = sum(r.get("outcome") in {"valid", "partial"} for r in records)
    if successes != run["successful_records"] or len(records) - successes != run["failed_records"]:
        raise ValueError("Manifest outcome counts mismatch")
    target_key = "requested_source_uid" if source == "waqi" else "location_key"
    identities = [r.get(target_key) for r in records]
    if any(not v for v in identities) or len(set(identities)) != len(identities):
        raise ValueError("Missing or repeated manifest target")
    objects = [(path, payload, run["manifest_sha256"])]
    seen = {path}
    for record in records:
        raw_path = record.get("raw_object_path")
        if source == "waqi" and raw_path and record.get("raw_stored") is not True:
            if record.get("outcome") in {"valid", "partial"}:
                raise ValueError("Successful WAQI target has no stored raw object")
            continue
        if not raw_path:
            if record.get("outcome") in {"valid", "partial"}:
                raise ValueError("Successful target has no raw object")
            continue
        suffix = source_path(raw_path, source, run_id, hour).split("/")[-1]
        if suffix != str(record[target_key]) + ".raw.json" or raw_path in seen:
            raise ValueError("Raw path/target mismatch or duplicate")
        seen.add(raw_path)
        raw = object_get(base_url, key, raw_path, source, run_id, hour, landing_root)
        digest = record.get("payload_sha256")
        if not SHA.fullmatch(str(digest)) or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Raw object SHA-256 mismatch")
        objects.append((raw_path, raw, digest))
    return objects


def inventory(runs, source, base_url, key, landing_root=None):
    objects = {}
    for index, run in enumerate(runs, start=1):
        run_objects = verified_manifest(run, source, base_url, key, landing_root)
        for path, payload, digest in run_objects:
            relative = source_path(path, source, str(run["run_id"]), utc(run["scheduled_hour_utc"]))
            if relative in objects:
                raise ValueError("Duplicate Bronze relative path")
            objects[relative] = (path, payload, digest)
        LOG.info(
            "Verified Supabase Storage run source=%s hour=%s run=%d/%d objects=%d total_objects=%d",
            source,
            utc(run["scheduled_hour_utc"]).isoformat(),
            index,
            len(runs),
            len(run_objects),
            len(objects),
        )
    if not objects:
        raise ValueError("No completed collection runs in requested window")
    fingerprint = hashlib.sha256()
    for relative, (_, payload, digest) in sorted(objects.items()):
        fingerprint.update(json.dumps([relative, len(payload), digest], ensure_ascii=False).encode("utf-8") + b"\n")
    return objects, fingerprint.hexdigest()
