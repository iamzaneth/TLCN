"""Five real S3 Bronze/legacy Silver adapters versus current scientific Gold.

Run only inside a prepared legacy acceptance project. Every namespace, Bronze
object and publication is retained. Operational ingestion IDs may differ;
typed scientific values, IDs, units, QC, coverage and source-file IDs may not.
"""
from datetime import date
import json
import os
from pathlib import Path
from uuid import uuid4
from core import spark_session
import core
from acceptance_support import create_namespace,select,activate,compare

if not os.environ.get('AQ_LEGACY_ACCEPTANCE_PROJECT','').startswith('aq-legacy-acceptance-'):
    raise ValueError('Five-source parity requires a dedicated legacy acceptance project')
spark=spark_session(master='local[1]')
try:
    import sources,cams,analytics,legacy_workflow
    from static_staging import archive_sources
    from run import source_paths,DATASET
    root=Path('/opt/spark/work-dir/landing');start=date(2003,1,1);end=date(2003,1,2)
    policies=json.loads((core.HERE/'policies.json').read_text())
    batch=core.identity('five-source-legacy-parity',uuid4().hex)
    _,left=create_namespace(spark,'legacy_reference');select(left)
    spark._lakehouse_input_files=[]
    archives={kind:archive_sources(spark,root,DATASET[kind],source_paths(root,kind,legacy_silver=True),batch)
              for kind in ('reference_admin','geography','waqi','emissions')}
    bronze=cams.stage_bronze(spark,root,batch,start,end)
    sources.geography(spark,root,batch);sources.waqi(spark,root,batch);sources.emissions(spark,root,batch)
    cams.ingest(spark,root,batch,start,end,bronze_slices=bronze['slices'])
    cams.compute(spark,start,end,policies)
    core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()))
    analytics.native(spark);analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
    baseline=activate(spark,policies,'current-source-reference')
    _,right=create_namespace(spark,'legacy_candidate');select(right)
    spark._lakehouse_input_files=[]
    contract={'build_id':batch}
    metadata=json.loads((root/DATASET['geography']/'json/vn_provinces_metadata.json').read_text())
    for kind in ('reference_admin','geography','waqi','emissions'):
        legacy_workflow.static_silver(spark,kind,contract,batch,archives[kind],metadata if kind=='geography' else None)
    silver=legacy_workflow.cams_silver(spark,contract,batch,bronze['slices'],start,end)
    legacy_workflow.cams_gold(spark,contract,{'result':silver},bronze,start,end,policies)
    # These are verified original Bronze identities in both scientific builds.
    original_files=spark.table(left['input_file']).collect()
    core.upsert(spark,'input_file',[row.asDict(recursive=True) for row in original_files])
    analytics.native(spark);analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
    candidate=activate(spark,policies,'legacy-source-candidate')
    exclusions={}
    for name in core.SILVER+core.GOLD:
        columns=spark.table(left[name]).columns
        exclusions[name]=[column for column in columns if column in
            ('lineage_json','revision_id','run_id','batch_id','metadata_json','conversion_json')]
    names=[name for name in core.SILVER+core.GOLD if name not in ('input_file','change_event')]
    differences=compare(spark,left,right,names,exclusions)
    # Excluding operational lineage JSON is not permission to lose provenance.
    for tables in (left,right):
        files={r.file_id for r in spark.table(tables['input_file']).select('file_id').collect()}
        for name in ('observation','emission','geography','cams_cube'):
            rows=spark.table(tables[name]).select('source_file_id').distinct().collect()
            assert all(row.source_file_id in files for row in rows),(name,'unresolved Bronze source')
    print('LEGACY_LANDING_EQUIVALENCE_PASSED '+core.encoded(dict(differences=differences,
        operational_columns_excluded=exclusions,source_file_references_verified=True,
        baseline_publication=baseline['publication_id'],legacy_publication=candidate['publication_id'],
        baseline_tables=left,legacy_tables=right,retained=True)),flush=True)
finally:spark.stop()
