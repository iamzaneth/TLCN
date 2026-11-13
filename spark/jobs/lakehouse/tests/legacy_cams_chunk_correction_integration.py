"""Real retained GRIB: full current Gold versus chunked legacy, then correction.

Only copies inside a temporary source directory are changed. All archived
objects, namespaces and publications remain in the owned acceptance catalog.
"""
from datetime import date,timedelta
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

import core
from acceptance_support import create_namespace,select,activate,compare


if not os.environ.get('AQ_LEGACY_ACCEPTANCE_PROJECT','').startswith('aq-legacy-acceptance-'):
    raise ValueError('CAMS correction requires an owned legacy acceptance project')
spark=core.spark_session(master='local[1]')
try:
    import cams,sources,analytics,legacy_workflow
    import eccodes as ec
    import numpy as np
    policies=json.loads((core.HERE/'policies.json').read_text())
    start=date(2003,1,1);middle=start+timedelta(days=1);end=middle+timedelta(days=1)
    _,left=create_namespace(spark,'legacy_cams_full_reference')
    _,right=create_namespace(spark,'legacy_cams_chunks')
    with tempfile.TemporaryDirectory(prefix='legacy-cams-correction-') as directory:
        root=Path(directory)/'source'
        root.mkdir()
        landing=Path('/opt/spark/work-dir/landing')
        (root/'reference').symlink_to(landing/'reference',target_is_directory=True)
        for source in (landing/'CAMS/EAC4').glob('*/2003.grib'):
            target=root/'CAMS/EAC4'/source.parent.name/'2003.grib'
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target)
        initial={}
        for tables in (left,right):
            select(tables);spark._lakehouse_input_files=[]
            sources.geography(spark,root,'frozen-geography')
            core.upsert(spark,'input_file',spark._lakehouse_input_files)
        names=[name for name in core.SILVER+core.GOLD if name not in ('input_file','change_event')]
        exclusions={name:[column for column in spark.table(left[name]).columns if column in
            ('lineage_json','revision_id','run_id','batch_id','metadata_json','conversion_json')] for name in names}
        results=[]
        for phase in ('original','corrected'):
            if phase=='corrected':
                _,left=create_namespace(spark,'legacy_cams_corrected_full_reference')
                select(left);spark._lakehouse_input_files=[]
                sources.geography(spark,root,'frozen-geography')
                core.upsert(spark,'input_file',spark._lakehouse_input_files)
            batch=core.identity('legacy-cams-chunk-correction',phase,uuid4().hex)
            select(left);spark._lakehouse_input_files=[]
            bronze=cams.stage_bronze(spark,root,batch,start,end)
            cams.ingest(spark,root,batch,start,end,bronze_slices=bronze['slices'])
            cams.compute(spark,start,end,policies)
            core.upsert(spark,'input_file',spark._lakehouse_input_files)
            analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
            reference=activate(spark,policies,'full-'+phase)
            select(right);spark._lakehouse_input_files=[]
            contract={'build_id':batch}
            silver=legacy_workflow.cams_silver(spark,contract,batch,bronze['slices'],start,end)
            # Process the later chunk first so its halo cannot depend on
            # earlier chunks having staged the same messages already.
            for lo,hi in ((middle,end),(start,middle)):
                legacy_workflow.cams_gold(spark,contract,{'result':silver},bronze,lo,hi,policies)
            # Stage the exact original Bronze identities used on the reference.
            core.upsert(spark,'input_file',[r.asDict(recursive=True) for r in spark.table(left['input_file']).collect()])
            analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
            candidate=activate(spark,policies,'chunked-'+phase)
            differences=compare(spark,left,right,names,exclusions)
            cube=spark.table(right['cams_cube']).where("metric='pm2p5' AND valid_time_utc=TIMESTAMP '2003-01-01 16:00:00'").collect()
            assert len(cube)==1,'Missing correction target'
            assert cube[0]['unit']=='ug/m3'
            values=np.asarray(cube[0]['values'])
            if phase=='original':initial['values']=values.copy()
            else:np.testing.assert_allclose(values-initial['values'],10.,rtol=2e-6,atol=2e-5)
            results.append(dict(phase=phase,differences=differences,reference=reference['publication_id'],legacy=candidate['publication_id']))
            if phase=='original':
                target=root/'CAMS/EAC4/pm2p5/2003.grib'
                before={p.name:core.checksum(p) for p in target.parent.glob('*.grib')}
                messages=[];changed=0
                with target.open('rb') as stream:
                    while True:
                        handle=ec.codes_grib_new_from_file(stream)
                        if handle is None:break
                        try:
                            # 23:00 Vietnam time: the correction belongs to
                            # day one and affects day two through its halo.
                            if ec.codes_get(handle,'validityDate')==20030101 and ec.codes_get(handle,'validityTime')==1600:
                                native=np.asarray(ec.codes_get_values(handle))
                                ec.codes_set_values(handle,native+1e-8)
                                np.testing.assert_allclose((np.asarray(ec.codes_get_values(handle))-native)*1e9,10.,rtol=2e-6,atol=2e-5)
                                changed+=1
                            messages.append(ec.codes_get_message(handle))
                        finally:ec.codes_release(handle)
                assert changed==1
                target.write_bytes(b''.join(messages))
                assert [p.name for p in target.parent.glob('*.grib') if core.checksum(p)!=before[p.name]]==[target.name]
        print('LEGACY_CAMS_CHUNK_CORRECTION_PASSED '+core.encoded(dict(results=results,
            chunks=2,chunk_order='later_first',halo_hours=11,corrected_messages=1,independent_pm_increment_ug_m3=10.,
            unchanged_fields=19,retained=True)),flush=True)
finally:spark.stop()
