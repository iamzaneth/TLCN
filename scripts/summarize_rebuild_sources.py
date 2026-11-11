"""Summarize verified Landing sources without requiring a separate Bronze backup."""
import argparse
import json
from pathlib import Path
from verify_landing_sources import ROOT,verify_checkpoint


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=ROOT/'reports/acceptance/landing-source-inventory.json')
    args=p.parse_args();verified=verify_checkpoint()
    checkpoint=json.loads(Path(verified['checkpoint']).read_text())
    datasets={}
    for item in checkpoint['files']:
        parts=Path(item['path']).parts;key='/'.join(parts[:2])
        row=datasets.setdefault(key,dict(dataset_id=key,files=0,bytes=0))
        row['files']+=1;row['bytes']+=item['bytes']
    grib=ROOT/'reports/clean-rebuild/grib-coverage-verified.json'
    result=dict(source_of_truth='Landing',landing=verified,datasets=list(datasets.values()),
                grib_coverage=json.loads(grib.read_text()) if grib.exists() else None,
                caveats=['Available source coverage is distinct from published coverage',
                         'Current cloud subscription/availability is not asserted by frozen source replay',
                         'GRIB header coverage is distinct from value-level integrity of every historical message'])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(source_of_truth='Landing',source_files=verified['source_files'],source_bytes=verified['source_bytes'],datasets=len(datasets),providers=verified['providers'])))

if __name__=='__main__':main()
