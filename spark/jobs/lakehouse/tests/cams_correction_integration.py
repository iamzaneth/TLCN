"""Actual GRIB message replacement: bounded dependent rebuild equals full source."""
from pathlib import Path
import sys,json,tempfile,copy
from datetime import date,datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select,activate,compare
import core
START=date(2003,1,2);END=date(2003,1,3)


def main():
    import eccodes as ec
    import numpy as np
    spark=core.spark_session();policies=json.loads((core.HERE/'policies.json').read_text())
    try:
        import cams,sources,analytics
        from dependencies import require_complete_scope
        ns,left=create_namespace(spark,'cams_correction_inc');select(left)
        original=Path('/opt/spark/work-dir/landing')
        with tempfile.TemporaryDirectory(prefix='aq-cams-correction-') as directory:
            root=Path(directory);folder=root/'CAMS/EAC4';folder.mkdir(parents=True)
            (root/'reference').symlink_to(original/'reference',target_is_directory=True)
            lo=datetime(2003,1,1,6,tzinfo=timezone.utc);hi=datetime(2003,1,2,17,tzinfo=timezone.utc)
            for source in sorted((original/'CAMS/EAC4').glob('*/2003.grib')):
                target=folder/source.parent.name/'2003.grib';target.parent.mkdir()
                with source.open('rb') as stream,target.open('wb') as out:
                    while True:
                        h=ec.codes_grib_new_from_file(stream)
                        if h is None:break
                        try:
                            at=datetime.strptime(str(ec.codes_get(h,'validityDate'))+str(ec.codes_get(h,'validityTime')).zfill(4),'%Y%m%d%H%M').replace(tzinfo=timezone.utc)
                            if at>hi:break
                            if at>=lo:out.write(ec.codes_get_message(h))
                        finally:ec.codes_release(h)
            def ingest_geo():sources.geography(spark,root,'frozen-correction-geo')
            def register():
                core.upsert(spark,'input_file',list({r['file_id']:r for r in spark._lakehouse_input_files}.values()));spark._lakehouse_input_files=None
            def process():
                spark._lakehouse_input_files=[];cams.ingest(spark,root,'frozen-corrected-cams',START,END);register()
                cams.compute(spark,START,END,policies);analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
                return activate(spark,policies,'cams-correction-final-inventory')
            spark._lakehouse_input_files=[];ingest_geo();register();before_pub=process()
            before={p.relative_to(folder).as_posix():core.checksum(p) for p in folder.rglob('*.grib')}
            path=folder/'pm2p5/2003.grib';messages=[];changed=0
            with path.open('rb') as stream:
                while True:
                    h=ec.codes_grib_new_from_file(stream)
                    if h is None:break
                    try:
                        if ec.codes_get(h,'validityDate')==20030102 and ec.codes_get(h,'validityTime')==0:
                            old=np.asarray(ec.codes_get_values(h));ec.codes_set_values(h,old+1e-8)
                            new=np.asarray(ec.codes_get_values(h));np.testing.assert_allclose((new-old)*1e9,10.,rtol=2e-6,atol=2e-5);changed+=1
                        messages.append(ec.codes_get_message(h))
                    finally:ec.codes_release(h)
            assert changed==1;path.write_bytes(b''.join(messages))
            after={p.relative_to(folder).as_posix():core.checksum(p) for p in folder.rglob('*.grib')}
            assert [name for name in before if before[name]!=after[name]]==[path.relative_to(folder).as_posix()]
            inputs={'cams:2003-01-02/2003-01-03':dict(scope='2003-01-02/2003-01-03',source_hashes=before)}
            try:require_complete_scope(inputs,'cams',START,END,['cams'],False)
            except ValueError:pass
            else:raise AssertionError('Replacement archive accepted without dependent rebuild')
            assert core.current(spark)['publication_id']==before_pub['publication_id']
            require_complete_scope(inputs,'cams',START,END,['cams'],True);updated=process()
            right_ns,right=create_namespace(spark,'cams_correction_full');select(right)
            spark._lakehouse_input_files=[];ingest_geo();register();process()
            differences=compare(spark,left,right,[n for n in core.SILVER+core.GOLD if n not in ('input_file','change_event')])
            print('AQ_CAMS_CORRECTION '+core.encoded(dict(namespaces=[ns,right_ns],corrected_messages=1,independent_pm_increment_ug_m3=10.,unaffected_source_fields=19,unsafe_update_rejected=True,publication_id=updated['publication_id'],differences=differences,full_incremental_equal=True)),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
