"""Pure local-day configuration shared by the two historical DAGs."""
from datetime import date,datetime,timedelta,timezone
UTC=timezone.utc

def resolve_supabase_daily_window(data_interval_end: datetime, conf: dict | None = None) -> dict:
    """Use a manually selected Vietnam business date, or the scheduled interval."""
    selected = (conf or {}).get("business_date")
    if selected in (None, ""):
        return daily_window(data_interval_end)
    if not isinstance(selected, str):
        raise ValueError("business_date must be a date in YYYY-MM-DD format")
    try:
        parsed = date.fromisoformat(selected)
        if parsed.isoformat() != selected:
            raise ValueError
    except ValueError as exc:
        raise ValueError("business_date must be a date in YYYY-MM-DD format") from exc
    from zoneinfo import ZoneInfo

    next_day = parsed + timedelta(days=1)
    interval_end = datetime.combine(next_day, datetime.min.time(), tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    return daily_window(interval_end)


def daily_window(data_interval_end: datetime) -> dict:
    """Normalize Airflow's 00:30 interval to a Vietnam calendar day."""
    if data_interval_end.tzinfo is None:
        raise ValueError("data_interval_end must be timezone-aware")
    try:
        from zoneinfo import ZoneInfo

        vietnam = ZoneInfo("Asia/Ho_Chi_Minh")
    except Exception as exc:  # pragma: no cover - system tzdata failure
        raise RuntimeError("Asia/Ho_Chi_Minh timezone is unavailable") from exc
    local_end = data_interval_end.astimezone(vietnam)
    window_end_local = local_end.replace(hour=0, minute=0, second=0, microsecond=0)
    window_start_local = window_end_local - timedelta(days=1)
    start = window_start_local.astimezone(UTC)
    end = window_end_local.astimezone(UTC)
    stamp_start = start.strftime("%Y%m%dT%H%M%SZ")
    stamp_end = end.strftime("%Y%m%dT%H%M%SZ")
    ingestion_date = window_end_local.date().isoformat()

    result = {
        "business_date": window_start_local.date().isoformat(),
        "end_date": window_end_local.date().isoformat(),
        "window_start_utc": start.isoformat().replace("+00:00", "Z"),
        "window_end_utc": end.isoformat().replace("+00:00", "Z"),
        "ingestion_date": ingestion_date,
        # Supabase stores objects under UTC hour prefixes.  A Vietnam calendar
        # day crosses two UTC dates, so rclone must receive the exact 24
        # prefixes instead of copying either UTC date folder wholesale.
        "rclone_hour_prefixes": ",".join(
            (start + timedelta(hours=offset)).strftime("%Y/%m/%d/%H")
            for offset in range(24)
        ),
    }
    for source, dataset in (("waqi", "live"), ("api_ninjas", "province_air_quality")):
        batch_id = f"{source}_{stamp_start}_{stamp_end}"
        result[f"{source}_batch_id"] = batch_id
        result[f"{source}_bronze_path"] = (
            f"s3a://lakehouse/bronze/{source}/{dataset}/"
            f"ingestion_date={ingestion_date}/batch_id={batch_id}"
        )
    return result
