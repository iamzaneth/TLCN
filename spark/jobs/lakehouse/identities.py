"""Frozen source identity and quality-error contracts."""
import hashlib,json,unicodedata
from datetime import date,datetime

class DataQualityError(RuntimeError):
    """Raised when continuing would choose one conflicting/invalid record."""


def _normalized_component(value, *, lowercase: bool = False) -> str:
    if value is None:
        result = ""
    elif isinstance(value, (date, datetime)):
        result = value.isoformat()
    else:
        result = unicodedata.normalize("NFC", str(value).strip())
    return result.lower() if lowercase else result


def sha256_json(namespace: str, *components) -> str:
    """Return the README contract's compact UTF-8 JSON SHA-256 identity."""
    values = [_normalized_component(namespace)]
    values.extend(_normalized_component(value) for value in components)
    payload = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
