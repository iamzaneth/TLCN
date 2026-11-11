"""Physically labeled synthetic native CAMS messages."""
from datetime import datetime,timezone
import grib as cams
from physics import CONTRACTS,L60_A,L60_B
cams.MODEL_LEVEL_FIELDS={'co','no2','so2','o3','t_model','q_model'}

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
