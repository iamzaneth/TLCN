"""Replay actual leap-month inputs against the source-backed acceptance reference."""
import argparse,json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from historical_scaling_integration import process,START,END
from acceptance_support import select
import core

def main():
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,required=True);args=p.parse_args()
    state=json.loads(args.reference.read_text());tables=state['reference_tables']
    if not state['reference_namespace'].startswith('aq_acceptance_scaling_full_'):raise ValueError('Requires isolated scaling reference')
    spark=core.spark_session();select(tables)
    try:
        before={q:core.snapshot(spark,q) for n,q in tables.items() if n in core.SILVER+core.GOLD}
        policies=json.loads((core.HERE/'policies.json').read_text())
        metrics=process(spark,Path(state['source_root']),START,END,policies,'calendar-month-real-reference')
        after={q:core.snapshot(spark,q) for n,q in tables.items() if n in core.SILVER+core.GOLD}
        # Raw ingestion/run audit may retain another attempt; materialized
        # scientific products and all dimensional relationships must not rewrite.
        scientific=core.GOLD+('cams_cube','cams_grid','geography','location','series','spatial_weight')
        changed=[n for n in scientific if before[tables[n]]!=after[tables[n]]]
        assert not changed,changed
        print('AQ_SCALING '+core.encoded(dict(status='PASS',replay=metrics,unchanged_scientific_tables=len(scientific),changed_scientific_tables=changed,namespace=state['reference_namespace'])),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
