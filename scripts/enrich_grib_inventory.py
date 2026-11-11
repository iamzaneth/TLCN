"""Attach first-message physical metadata to a completed/partial header checkpoint."""
import hashlib
import json
from pathlib import Path
import eccodes as ec
import numpy as np
p=Path('reports/clean-rebuild/grib-coverage-verified.json')
x=json.loads(p.read_text())
for record in x['files']:
    with Path(record['path']).open('rb') as stream:
        h=ec.codes_grib_new_from_file(stream)
        try:
            keys='Ni Nj gridType latitudeOfFirstGridPointInDegrees latitudeOfLastGridPointInDegrees longitudeOfFirstGridPointInDegrees longitudeOfLastGridPointInDegrees iDirectionIncrementInDegrees jDirectionIncrementInDegrees dataDate dataTime validityDate validityTime step stepType dataType level typeOfLevel NV uvRelativeToGrid missingValue bitmapPresent numberOfMissing'.split()
            meta={}
            for key in keys:
                try:meta[key]=ec.codes_get(h,key)
                except ec.CodesInternalError:meta[key]=None
            coords=np.column_stack([ec.codes_get_array(h,'latitudes'),ec.codes_get_array(h,'longitudes')])
            meta['ordered_coordinate_sha256']=hashlib.sha256(coords.astype('<f8').tobytes()).hexdigest()
            meta['sample_scope']='first physical message only; full timestamp/signature coverage is recorded separately'
            record['physical_sample_metadata']=meta
        finally:ec.codes_release(h)
temp=p.with_suffix('.enriched.partial');temp.write_text(json.dumps(x,indent=2)+'\n');temp.replace(p)
