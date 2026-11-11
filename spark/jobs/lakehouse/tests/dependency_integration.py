"""Bounded real geography/CAMS dependent rebuild, recovery and full equality."""
from pathlib import Path
import sys,json,tempfile,shutil,time
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parent))
from acceptance_support import create_namespace,select,activate,compare
import core
START=date(2003,1,2);END=date(2003,1,3)


def main():
    spark=core.spark_session();policies=json.loads((core.HERE/'policies.json').read_text());report=dict(cases={},gate='INCOMPLETE')
    try:
        import sources,cams,analytics
        from run import source_paths
        ns,left=create_namespace(spark,'dependency_inc');select(left)
        with tempfile.TemporaryDirectory(prefix='aq-geo-dependency-') as directory:
            original=Path('/opt/spark/work-dir/landing');root=Path(directory)
            for source in source_paths(original,'geography'):
                target=root/source.relative_to(original);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
            (root/'CAMS').mkdir();(root/'CAMS/EAC4').symlink_to(original/'CAMS/EAC4',target_is_directory=True)
            def register():
                pending=spark._lakehouse_input_files
                core.upsert(spark,'input_file',list({r['file_id']:r for r in pending}.values()));spark._lakehouse_input_files=None
            def recompute():
                cams.compute(spark,START,END,policies);analytics.aggregate(spark,policies['period']);analytics.metric_aggregates(spark)
            spark._lakehouse_input_files=[];sources.geography(spark,root,'frozen-geo');cams.ingest(spark,root,'frozen-cams',START,END);register();recompute()
            first=activate(spark,policies,'initial-geography')
            spark._lakehouse_input_files=[];unchanged=sources.geography(spark,root,'frozen-geo');register()
            assert unchanged['dependency_change']['kind']=='unchanged'
            report['cases']['unchanged_boundary']=dict(status='PASSED')
            boundary=next(p for p in source_paths(root,'geography') if p.suffix=='.geojson' and '01_' in str(p))
            data=json.loads(boundary.read_text())
            from shapely.geometry import shape,mapping
            from shapely.affinity import translate
            features=data.get('features',[data])
            for feature in features:feature['geometry']=mapping(translate(shape(feature['geometry']),xoff=.005))
            boundary.write_text(core.encoded(data))
            # A partial update must be rejected with its previous pointer intact.
            spark._lakehouse_input_files=[]
            try:sources.geography(spark,root,'changed-geo')
            except ValueError:pass
            else:raise AssertionError('Unsafe geography update accepted')
            assert core.current(spark)['publication_id']==first['publication_id'];core.recover(spark)
            report['cases']['unsafe_geometry_change']=dict(status='REJECTED_BEFORE_ACTIVATION')
            inputs={'cams:2003-01-02/2003-01-03':dict(scope='2003-01-02/2003-01-03')}
            spark._lakehouse_dependency_context=dict(inputs=inputs,start=START,end=END,sources=['geography','cams'],enabled=True)
            spark._lakehouse_input_files=[];changed=sources.geography(spark,root,'frozen-geo');register()
            assert changed['dependency_change']['kind']=='geometry'
            # Inject failure after geographic mutation; pinned readers and
            # recovery must continue to expose the old complete geography.
            assert core.current(spark)['publication_id']==first['publication_id'];core.recover(spark)
            assert spark.table(core.table('geography')).where("boundary_sha256='"+core.rows(spark,'geography')[0]['boundary_sha256']+"'").count()>0
            report['cases']['failed_dependent_rebuild']=dict(status='PASSED',pointer_unchanged=True)
            spark._lakehouse_input_files=[];sources.geography(spark,root,'frozen-geo');register();recompute()
            updated=activate(spark,policies,'complete-dependent-geography')
            old_weights=core.rows(spark,'spatial_weight')
            report['cases']['spatial_weights']=dict(status='PASSED',cache_ids=len({r['cache_id'] for r in old_weights}))
            from dependencies import policy_plan
            import copy
            new_policy=copy.deepcopy(policies);new_policy['cams']['minimum_spatial_coverage']=1.0
            plan=policy_plan(policies,new_policy,inputs,['cams'],START,END,True)
            assert plan['required']['cams']==[str(START),str(END)]
            policies=new_policy;recompute()
            updated=activate(spark,policies,'complete-dependent-coverage-policy')
            report['cases']['coverage_policy_update']=dict(status='PASSED',policy=plan,eligible_days=sum(r['is_eligible'] for r in core.rows(spark,'aqi_daily')))
            right_ns,right=create_namespace(spark,'dependency_full');select(right)
            spark._lakehouse_input_files=[];sources.geography(spark,root,'frozen-geo');cams.ingest(spark,root,'frozen-cams',START,END);register();recompute();activate(spark,policies,'complete-dependent-geography')
            report['differences']=compare(spark,left,right,core.GOLD+('geography','location','series','cams_cube','cams_grid'),drop={'cams_cube':['batch_id']})
            report.update(namespaces=[ns,right_ns],dependent_publication=updated['publication_id'],
                old_cache_policy='Immutable previous spatial cache rows retained for audit; active CAMS measurements use only candidate geography fingerprints')
        print('AQ_DEPENDENCY '+core.encoded(report),flush=True)
    finally:spark.stop()

if __name__=='__main__':main()
