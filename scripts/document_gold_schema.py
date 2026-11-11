"""Generate the Gold inventory directly from canonical DDL and key definitions."""
from pathlib import Path
import re,sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'spark/jobs/lakehouse'))
from core import GOLD,PHYSICAL,KEYS
sql=(root/'spark/jobs/lakehouse/schema.sql').read_text()
info={
'dim_location':('One geographic or source-backed immutable request-point identity','Silver location','All dashboards, maps, station/province detail','Geographic identity and independently validated province association','dim_series.location_id'),
'dim_admin_unit':('One province and boundary version','Silver geography','Maps and administrative filters','Versioned province identity','dim_boundary.admin_unit_id'),
'dim_boundary':('One administrative boundary component','Silver geography','Maps and geography API','Geometry, islands and boundary provenance','dim_admin_unit.admin_unit_id'),
'dim_source':('One source dataset identity','Silver series and emission','Source filters and provenance','Provider/model/inventory distinction','dim_series.source_id; fact_emission.dataset_source_id'),
'dim_series':('One dataset/location/method/applicability identity','Silver series','Every historical consumer','Compatible analytical lane with active interval','dim_source.source_id; dim_location.location_id; dim_aqi_method.method_id'),
'dim_metric':('One metric/unit/verification identity','Metric stage, native observation and emission','Metric selectors and units','Prevent index/concentration/unit identity collisions','Measurement/IAQI/emission/regulatory facts.metric_id'),
'dim_aqi_method':('One method/origin/applicability identity','Silver series','AQI selection, categories, provenance','Explicit scientific method identity','dim_series.method_id'),
'dim_date':('One Vietnam local calendar date','Complete calendar years spanning daily AQI','Heatmaps and period selection','Leap-year-aware calendar','fact_aqi_daily.local_date'),
'aqi_hourly':('One series and UTC hour slot','CAMS model; WAQI actual-hour selection; Ninjas scheduled slot','Dashboard and hourly station/province charts','Source-specific overall hourly AQI','dim_series.series_id'),
'aqi_daily':('One series and Vietnam local day','CAMS model; WAQI native overall; provider eligible slot mean','Daily charts, heatmaps, calendar','Daily AQI with explicit kind, coverage and eligibility','dim_series.series_id; dim_date.local_date'),
'aqi_period':('One series, monthly/yearly grain and local period start','Eligible daily AQI','Monthly/yearly charts and Expert analysis','Daily sum/count/mean, calendar coverage and extrema','dim_series.series_id'),
'metric_period':('One series, metric, grain and UTC period start','CAMS normalized fields and provider IAQI','Internal dimensional projection only','Internal stage; never a backend fallback','dim_series.series_id'),
'fact_pollutant_measurement':('One series, metric identity, grain and period start','CAMS concentrations/columns; native provider evidence','Pollutant charts and Expert analysis','Physical/native values distinct from IAQI','dim_series.series_id; dim_metric.metric_id'),
'fact_environmental_measurement':('One series, metric identity, grain and period start','CAMS atmosphere/wind; provider native weather','Weather charts and Expert analysis','Verified fields and explicit native uncertainty','dim_series.series_id; dim_metric.metric_id'),
'fact_pollutant_iaqi':('One series, metric identity, grain and period start','WAQI and Ninjas components','Provider pollutant history and station detail','Native pollutant IAQI in AQI units','dim_series.series_id; dim_metric.metric_id'),
'fact_emission':('One canonical source inventory record','Climate TRACE','Admin/Public emissions maps and charts','Signed reported quantities at one hierarchy level','dim_source.source_id via dataset_source_id; dim_metric.metric_id'),
'fact_data_quality':('One series and local day','Daily AQI quality state','Quality panels and diagnostics','Source-specific coverage and eligibility','dim_series.series_id'),
'fact_regulatory_exceedance':('One series, metric, local date and standard','Eligible concentration evidence or explicit unavailable state','Admin exceedance evidence','Threshold/window evidence; no fabricated compliance','dim_series.series_id; dim_metric.metric_id')}
output='# Dimensional Gold schema\n\nGenerated from `spark/jobs/lakehouse/schema.sql` and `core.KEYS`. Regenerate with\n`python3 scripts/document_gold_schema.py`. All eighteen data tables participate\nin each complete publication; publication/current are metadata.\n\n'
for name in GOLD:
 physical=PHYSICAL.get(name,name)
 match=re.search(r'CREATE TABLE IF NOT EXISTS nessie.aq_gold\.'+physical+r' \((.*?)\) USING iceberg(.*?);',sql,re.S)
 if not match:raise ValueError(name)
 fields,tail=match.groups();grain,source,consumer,purpose,relations=info[name]
 partition=re.search(r'PARTITIONED BY \((.*?)\) LOCATION',tail,re.S)
 output+='## '+physical+'\n\n'+purpose+'.\n\n'
 incremental=('content-selective complete identity projection' if name.startswith('dim_') else
              'source-adapter keyed updates; complete source withdrawal/deletion semantics remain under validation' if name in ('aqi_hourly','metric_period') else
              'native daily scope replacement; CAMS/provider source-adapter updates require separate withdrawal validation' if name=='aqi_daily' else
              'exact affected-key/scope replacement; disappeared rows deleted')
 output+='- Grain: '+grain+'.\n- Logical key: `'+ '`, `'.join(KEYS[name])+'`.\n- Relationships: '+relations+'.\n- Source mapping: '+source+'.\n- Consumers: '+consumer+'.\n- Partition: '+('`'+partition[1].strip()+'`' if partition else 'unpartitioned')+'.\n- Incremental behavior: '+incremental+'.\n\n'
 output+='| Column | Spark / Iceberg type | Nullable |\n| --- | --- | --- |\n'
 for item in fields.strip().split(','):
  item=' '.join(item.split());bits=item.split(' ',1)
  if len(bits)!=2:raise ValueError(item)
  col,kind=bits;required=kind.endswith(' NOT NULL');kind=kind.removesuffix(' NOT NULL')
  output+='| '+col+' | '+kind+' | '+('no' if required else 'yes')+' |\n'
 output+='\n'
output+='## Provider request-point history\n\nAPI Ninjas point IDs derive from the source key and exact canonical decimal request coordinates; collector target UUIDs are provenance. Coordinates never identify an administrative province. Distinct configurations retain distinct locations/series and overlapping slots without implicit averaging or supersession. Exact decimal coordinates, declared province and collector UUIDs are in metadata_json; verified province_id is independent. Series active intervals describe observed request-day support, not inferred lifetime validity. Location validity dates stay NULL without an authoritative effective-time contract. See [complete lineage and migration](DATA_LINEAGE.md). No table or publication-pin count changed.\n\n'
output+='## Publication metadata\n\n`publication` stores publication_id, parent_id, operation, snapshot/input/policy/validation JSON\nand published_at. `current` stores the unique history channel, publication_id, exact pins and\npublished_at. Both are unpartitioned. See [publication contract](PUBLICATION.md).\n'
(root/'docs/architecture/GOLD_SCHEMA.md').write_text(output)
