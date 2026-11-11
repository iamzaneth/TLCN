"""Shared isolated CAMS driver and physically labeled source messages."""
import importlib.util
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cams_physics import CONTRACTS, L60_A, L60_B

common = types.ModuleType("common")
common.SILVER_TZ = timezone(timedelta(hours=7))
common.TABLE_PREFIX = "nessie.silver"
common.DataQualityError = type("DataQualityError", (RuntimeError,), {})
for name in (
    "bootstrap_schema", "create_spark", "finish_run", "load_bronze_batch",
    "merge_dataframe", "metadata_rows", "report_file_progress", "register_dataset",
    "start_run", "utc_now", "write_quality_issues",
):
    setattr(common, name, Mock())
common.sha256_json = lambda namespace, *parts: ":".join((namespace, *map(str, parts)))
spec = importlib.util.spec_from_file_location(
    "cams_under_test", Path(__file__).resolve().parents[1] / "cams_bronze_to_silver.py"
)
cams = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"common": common}):
    spec.loader.exec_module(cams)


def messages():
    result = {}
    for index, (column, (param_id, short_name)) in enumerate(cams.FIELD_SPECS.items()):
        model = column in cams.MODEL_LEVEL_FIELDS
        metadata = {
            "paramId": param_id, "shortName": short_name, "name": column,
            "Ni": 2, "Nj": 1, "typeOfLevel": "hybrid" if model else "surface",
            "level": 60 if model else 0, "units": CONTRACTS[column][0],
            "stepType": "instant", "dataType": "an",
            "dataDate": 20030101, "dataTime": 0, "step": 0,
            "validityDate": 20030101, "validityTime": 0,
            "NV": 122 if model else 0,
        }
        if model:
            metadata["pv"] = list(L60_A) + list(L60_B)
        values = {
            "K": [300., 290.], "Pa": [101325., 90000.],
            "kg m**-3": [1e-9, 2e-9], "kg m**-2": [1e-6, 2e-6],
            "kg kg**-1": [.01, .02] if column == "q_model" else [2e-8, 3e-8],
            "m s**-1": [-2., 3.], "~": [.1, .2],
        }[metadata["units"]]
        result[column] = (
            metadata, datetime(2003, 1, 1, tzinfo=timezone.utc),
            "hybrid-grid" if model else "surface-grid", values,
            ([10.0, 10.0], [105.0, 105.75]),
        )
    return result
