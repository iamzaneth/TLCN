"""Current v2 numerical and daily serving acceptance entrypoints."""
import json
from pathlib import Path
from gold_numeric_oracle import same
OUT=Path('reports/gold/aqi_historical_optimization/v2_only')
NS='iceberg.gold_test_model_aqi_six_1day.'
CHANNEL='model_aqi_1day'


def verify(e):
    from verify_six_pollutant_aqi import main
    main()


def verify_serving(e):
    result=json.loads((OUT/'verification.json').read_text())
    timeline=e.query('current_timeline','SELECT timeline_id FROM '+NS+"gold_timeline_current WHERE channel='"+CHANNEL+"'")
    assert len(timeline)==1
    result['timeline_id']=timeline[0]['timeline_id']
    r=e.query('registered_release','SELECT * FROM '+NS+"gold_release WHERE channel='model_aqi_1day'")[0];snaps=json.loads(r['output_snapshots_json']);rid=r['release_id']
    registry=e.query('serving_manifest','SELECT * FROM '+NS+"gold_serving_manifest WHERE channel='"+CHANNEL+"'")
    if len(registry)!=1:raise ValueError('Build the v2 daily serving projection first')
    assert registry[0]['timeline_id']==result['timeline_id']
    pinned=json.loads(registry[0]['snapshots_json'])['serve_air_quality_daily']
    projected=e.query('serving_rows','SELECT * FROM '+NS+'serve_air_quality_daily FOR VERSION AS OF '+str(pinned),retain=False)
    canonical=e.query('canonical_daily_rows','SELECT * FROM '+NS+'mart_air_quality_daily FOR VERSION AS OF '+str(snaps['mart_air_quality_daily'])+" WHERE release_id='"+rid+"'",retain=False)
    assert len(projected)==len(canonical)==204
    assert len({p['compatibility_id'] for p in projected})==1
    for p in projected:p.pop('compatibility_id')
    key=lambda p:(p['series_id'],p['pollutant'],str(p['aqi_date_local']))
    assert sorted(projected,key=key)==sorted(canonical,key=key)
    monthly=e.query('monthly_rows','SELECT * FROM '+NS+'mart_air_quality_monthly FOR VERSION AS OF '+str(snaps['mart_air_quality_monthly'])+" WHERE release_id='"+rid+"'",retain=False)
    days={(p['series_id'],p['pollutant']):p for p in canonical}
    assert len(monthly)==204
    for row in monthly:
        daily=days[row['series_id'],row['pollutant']]
        same(row['value'],daily['value']);same(row['concentration_sum'],daily['concentration_sum'])
        assert row['valid_hours']==24 and row['expected_hours']==744 and row['valid_days']==1 and row['aqi_valid_days']==0
        assert not row['aqi_category_counts']
    for source_name,pinned_source in result['input_snapshots'].items():
        table=source_name.rsplit('.',1)[-1]
        now=e.query('silver_head_after_'+table,'SELECT snapshot_id FROM iceberg.silver."'+table+'$refs" WHERE name=\'main\'')[0]['snapshot_id']
        assert now==pinned_source
    for table,pinned_output in snaps.items():
        head=e.query('output_head_after_'+table,'SELECT snapshot_id FROM '+NS+'"'+table+'$refs" WHERE name=\'main\'')[0]['snapshot_id']
        assert head==pinned_output
    e.query('timeline_registry_count','SELECT count(*) n FROM '+NS+"gold_timeline WHERE channel='"+CHANNEL+"'")
    assert e.data['timeline_registry_count'][0]['n']==1
    summary=dict(status='passed_real_data',timeline_id=result['timeline_id'],serving_snapshot=pinned,
        rows=204,canonical_equal=True,reference_aqi_valid=0,model_aqi_integrated=False,
        monthly_concentration_rows_verified=204,silver_heads_unchanged=True,replay_output_heads_unchanged=True)
    (OUT/'serving-verification.json').write_text(json.dumps(summary,indent=2)+'\n')
    e.save();print('REAL_SERVING_VERIFIED',flush=True)
