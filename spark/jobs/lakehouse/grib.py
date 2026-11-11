"""Verified native GRIB identity, temporal and horizontal-grid validation."""
import math
from datetime import datetime,timezone,timedelta
from identities import DataQualityError,sha256_json
from physics import CONTRACTS
SILVER_TZ=timezone(timedelta(hours=7))

FIELD_SPECS = {
    "aod550": (210207, "aod550"),
    "co": (210123, "co"),
    "co_column": (210127, "tcco"),
    "d2m": (168, "2d"),
    "mslp": (151, "msl"),
    "no2": (210121, "no2"),
    "no2_column": (210125, "tcno2"),
    "o3": (210203, "go3"),
    "o3_column": (210206, "gtco3"),
    "pm10": (210074, "pm10"),
    "pm1": (210072, "pm1"),
    "pm2p5": (210073, "pm2p5"),
    "q_model": (133, "q"),
    "so2": (210122, "so2"),
    "so2_column": (210126, "tcso2"),
    "sp": (134, "sp"),
    "t2m": (167, "2t"),
    "t_model": (130, "t"),
    "u10": (165, "10u"),
    "v10": (166, "10v"),
}


PARAM_TO_COLUMN = {param_id: column for column, (param_id, _) in FIELD_SPECS.items()}


GRIB_KEYS = (
    "paramId", "shortName", "name", "units", "typeOfLevel", "level",
    "stepType", "dataType", "md5GridSection", "gridType", "Ni", "Nj",
    "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees",
    "validityDate", "validityTime", "numberOfMissing",
    "dataDate", "dataTime", "step", "NV", "uvRelativeToGrid",
)


REQUIRED_KEYS = (
    "paramId", "shortName", "name", "units", "typeOfLevel", "level",
    "stepType", "dataType", "md5GridSection", "gridType", "Ni", "Nj",
    "validityDate", "validityTime",
    "dataDate", "dataTime", "step", "numberOfMissing",
)


def ec_value(eccodes, handle, key):
    return eccodes.codes_get(handle, key) if eccodes.codes_is_defined(handle, key) else None


def measurement_contract(metadata):
    """Validate identity AND source unit; gas scale is spatially/time dependent."""
    column = PARAM_TO_COLUMN.get(int(metadata["paramId"]))
    if column is None or str(metadata["shortName"]) != FIELD_SPECS[column][1]:
        raise DataQualityError("Unexpected CAMS paramId/shortName")
    native, kind, unit, scale, offset = CONTRACTS[column]
    if metadata["units"] != native and not (column == "aod550" and metadata["units"] == "1"):
        raise DataQualityError(f"{column}: unexpected source unit {metadata['units']!r}; expected {native!r}")
    if column in ('co','no2','so2','o3','t_model','q_model') and (
            metadata.get('typeOfLevel')!='hybrid' or metadata.get('level')!=60):
        raise DataQualityError(f'{column}: requires hybrid model level 60')
    return kind, unit, scale, offset


def source_variable(metadata):
    return (
        f"paramId={metadata['paramId']};shortName={metadata['shortName']};"
        f"level={metadata['typeOfLevel']}:{metadata['level']};"
        f"stepType={metadata['stepType']};dataType={metadata['dataType']}"
    )


def valid_time(metadata):
    day = str(int(metadata["validityDate"]))
    clock = f"{int(metadata['validityTime']):04d}"
    source_utc = datetime.strptime(day + clock, "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
    if source_utc.minute:
        raise DataQualityError("EAC4 analysis requires aligned UTC hourly timestamps")
    if metadata["dataType"] != "an" or metadata["stepType"] != "instant" or float(metadata["step"]) != 0:
        raise DataQualityError("Expected instantaneous EAC4 analysis at forecast step 0")
    if (int(metadata["dataDate"]), int(metadata["dataTime"])) != (
        int(metadata["validityDate"]), int(metadata["validityTime"])
    ):
        raise DataQualityError("Analysis reference time differs from valid time")
    return source_utc.astimezone(SILVER_TZ)


def read_message(eccodes, handle, seen_grids, source_file):
    grib = eccodes.codes_grib_new_from_file(handle)
    if grib is None:
        return None
    try:
        metadata = {key: ec_value(eccodes, grib, key) for key in GRIB_KEYS}
        if eccodes.codes_is_defined(grib, "pv"):
            metadata["pv"] = [float(x) for x in eccodes.codes_get_array(grib, "pv")]
        missing = [key for key in REQUIRED_KEYS if metadata[key] is None]
        if missing:
            raise DataQualityError(f"{source_file}: missing GRIB metadata {missing}")
        measurement_contract(metadata)
        if int(metadata.get("numberOfMissing") or 0):
            raise DataQualityError(f"{source_file}: GRIB field contains missing grid values")

        grid_id = sha256_json("cams-grid-v1", str(metadata["md5GridSection"]).lower())
        ni, nj = int(metadata["Ni"]), int(metadata["Nj"])
        raw_values = eccodes.codes_get_array(grib, "values")
        if len(raw_values) != ni * nj:
            raise DataQualityError(f"{source_file}: grid size and value count disagree")
        # Preserve decoded precision until physics and unit conversions finish.
        values = [float(value) for value in raw_values]
        if any(not math.isfinite(value) for value in values):
            raise DataQualityError(f"{source_file}: non-finite native value")

        coordinates = None
        if grid_id not in seen_grids:
            latitudes = [float(x) for x in eccodes.codes_get_array(grib, "latitudes")]
            longitudes = [float(x) for x in eccodes.codes_get_array(grib, "longitudes")]
            if len(latitudes) != len(values) or len(longitudes) != len(values):
                raise DataQualityError(f"{source_file}: coordinate/value count mismatch")
            if any(not -90 <= x <= 90 for x in latitudes):
                raise DataQualityError(f"{source_file}: latitude outside [-90, 90]")
            if any(not -180 <= x <= 180 for x in longitudes):
                raise DataQualityError(f"{source_file}: longitude outside [-180, 180]")
            coordinates = latitudes, longitudes
        return metadata, valid_time(metadata), grid_id, values, coordinates
    finally:
        eccodes.codes_release(grib)


def align_grid_messages(messages, grid_coordinates, aligned_grids):
    """Align horizontal grids even when GRIB sections include different vertical metadata."""
    metadata, timestamp, grid_id, values, coordinates = messages[next(iter(FIELD_SPECS))]
    if len({message[1] for message in messages.values()}) != 1:
        raise DataQualityError("CAMS GRIB fields have different times")
    if coordinates is None:
        coordinates = grid_coordinates.get(grid_id)
    if coordinates is None:
        raise DataQualityError("Missing coordinates for a new CAMS grid")
    if grid_id in grid_coordinates and grid_coordinates[grid_id] != coordinates:
        raise DataQualityError("CAMS grid coordinates changed for the same grid ID")
    shape = (int(metadata["Ni"]), int(metadata["Nj"]))
    for other_metadata, _, other_grid_id, other_values, other_coordinates in messages.values():
        if (int(other_metadata["Ni"]), int(other_metadata["Nj"])) != shape or len(other_values) != len(values):
            raise DataQualityError("CAMS field grid shape mismatch")
        if other_coordinates is not None:
            if other_coordinates != coordinates:
                raise DataQualityError("CAMS grid coordinates conflict")
        elif aligned_grids.get(other_grid_id) != grid_id:
            raise DataQualityError("CAMS field has no verified horizontal grid alignment")
        if other_grid_id in aligned_grids and aligned_grids[other_grid_id] != grid_id:
            raise DataQualityError("CAMS GRIB grid section changed its horizontal alignment")
    grid_coordinates[grid_id] = coordinates
    for message in messages.values():
        aligned_grids[message[2]] = grid_id
    return metadata, timestamp, grid_id, coordinates
