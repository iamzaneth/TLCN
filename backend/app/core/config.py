import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import dotenv_values

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_PARQUET_PATH = Path(__file__).resolve().parents[2] / "data/samples/cams/eac4_provinces"


@dataclass(frozen=True)
class Settings:
    dashboard_data_source: str = "gold"
    dashboard_parquet_path: Path = DEFAULT_PARQUET_PATH

    gold_trino_uri: str = "http://127.0.0.1:8083"
    gold_trino_user: str = "gold_api"
    gold_schema: str = "gold"
    gold_channel: str = "air_quality"

    auth_supabase_url: str = ""
    auth_supabase_publishable_key: str = field(default="", repr=False)

    live_database_url: str = field(default="", repr=False)
    live_schema: str = "public"
    live_supabase_url: str = ""
    live_service_key: str = field(default="", repr=False)
    live_storage_bucket: str = "raw-api"
    live_timeout_seconds: int = 8
    live_cache_seconds: int = 300
    live_revision_min_seconds: int = 2
    live_cache_retry_seconds: int = 5
    live_cache_load_timeout_seconds: int = 30
    live_cache_path: Path | None = None
    live_waqi_fresh_seconds: int = 10800
    live_ninjas_fresh_seconds: int = 7200
    live_boundary_path: Path = Path(__file__).resolve().parents[3] / "frontend/public/data/vietnam-provinces.geojson"

    environment_file_loaded: bool = False

    def __post_init__(self):
        if min(self.live_cache_seconds, self.live_cache_retry_seconds, self.live_cache_load_timeout_seconds, self.live_timeout_seconds) <= 0 or self.live_revision_min_seconds < 0:
            raise ValueError('Live cache and connection deadlines must be positive')
        if self.live_schema != 'public' and not re.fullmatch(r'tlcn_live_test_[a-z0-9_]{1,40}', self.live_schema):
            raise ValueError('Live schema must be public or an explicitly isolated tlcn_live_test_* schema')

    def live_configuration(self) -> dict[str, bool]:
        return dict(database_configured=bool(self.live_database_url), storage_key_configured=bool(self.live_service_key),
                    storage_url_configured=bool(self.live_supabase_url or 'postgres.' in self.live_database_url),
                    boundary_available=self.live_boundary_path.is_file(), environment_file_loaded=self.environment_file_loaded)

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Settings":
        # Repository-local defaults support the documented dev startup; deployment
        # environment always wins. No mutation of os.environ and no interpolation
        # of credentials. TLCN_ENV_FILE='' explicitly disables file loading.
        configured = os.environ.get('TLCN_ENV_FILE')
        if env_file is not None:
            path = env_file
        elif configured is not None:
            path = Path(configured) if configured else None
        else:
            path = REPOSITORY_ROOT / '.env'
        file_values = dotenv_values(path, interpolate=False) if path and path.is_file() else {}
        env = {**{key: value for key, value in file_values.items() if value is not None}, **os.environ}
        return cls(
            environment_file_loaded=bool(path and path.is_file()),
            live_schema=env.get("LIVE_SCHEMA", "public"),
            live_database_url=env.get("LIVE_DATABASE_URL", env.get("AWS_CONNECTION_STRING", "")),
            live_supabase_url=env.get("LIVE_SUPABASE_URL", ""),
            live_service_key=env.get("LIVE_SUPABASE_SERVICE_KEY", env.get("AWS_SECRET_KEY", "")),
            live_storage_bucket=env.get("LIVE_STORAGE_BUCKET", "raw-api"),
            live_timeout_seconds=int(env.get("LIVE_TIMEOUT_SECONDS", "8")),
            live_cache_seconds=int(env.get("LIVE_CACHE_SECONDS", "300")),
            live_revision_min_seconds=int(env.get("LIVE_REVISION_MIN_SECONDS", "2")),
            live_cache_retry_seconds=int(env.get("LIVE_CACHE_RETRY_SECONDS", "5")),
            live_cache_load_timeout_seconds=int(env.get("LIVE_CACHE_LOAD_TIMEOUT_SECONDS", "30")),
            live_cache_path=Path(env["LIVE_CACHE_PATH"]) if env.get("LIVE_CACHE_PATH") else None,
            live_waqi_fresh_seconds=int(env.get("LIVE_WAQI_FRESH_SECONDS", "10800")),
            live_ninjas_fresh_seconds=int(env.get("LIVE_NINJAS_FRESH_SECONDS", "7200")),
            live_boundary_path=Path(env.get("LIVE_BOUNDARY_PATH", str(cls.live_boundary_path))),
            gold_trino_uri=env.get("GOLD_TRINO_URI", "http://127.0.0.1:8083"),
            gold_trino_user=env.get("GOLD_TRINO_USER", "gold_api"),
            gold_schema=env.get("GOLD_SCHEMA", "gold"),
            gold_channel=env.get("GOLD_CHANNEL", "air_quality"),
            auth_supabase_url=env.get("SUPABASE_URL", ""),
            auth_supabase_publishable_key=env.get("SUPABASE_PUBLISHABLE_KEY", ""),
            dashboard_data_source=env.get("DASHBOARD_DATA_SOURCE", "gold"),
            dashboard_parquet_path=Path(env.get("DASHBOARD_PARQUET_PATH", str(DEFAULT_PARQUET_PATH))),
        )
