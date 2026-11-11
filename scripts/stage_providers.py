"""CLI for canonical read-only provider staging; no collector or cloud writes."""
import argparse
from datetime import date
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'spark/jobs/lakehouse'))
from acquire import stage

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start',required=True,type=date.fromisoformat)
    p.add_argument('--end',required=True,type=date.fromisoformat)
    p.add_argument('--source',required=True,choices=('waqi','api_ninjas'))
    p.add_argument('--destination',required=True,type=Path,help='Path ending in provider-manifests')
    p.add_argument('--cache-root',type=Path)
    args=p.parse_args()
    if args.destination.name!='provider-manifests':p.error('destination must end in provider-manifests')
    stage(args.start,args.end,args.destination,args.source,args.cache_root)
