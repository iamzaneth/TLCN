"""Extract structured Spark stage measurements from actual Airflow logs."""
from pathlib import Path
import json,re
result=[]
for dag in ('landing_batch_to_gold','supabase_daily_to_gold'):
    for path in Path('airflow/logs',f'dag_id={dag}').rglob('*.log'):
        for line in path.read_text(errors='replace').splitlines():
            match=re.search(r'(AQ_REBUILT|AQ_NO_CHANGE|AQ_DAG_ACTIVATED|AQ_PUBLICATION_VALIDATED|AQ_CURRENT_VERIFIED) (.*)',line)
            if not match:continue
            try:payload=json.loads(match[2])
            except ValueError:payload=match[2]
            if isinstance(payload,dict):
                for source in payload.get('results',{}).values():
                    if isinstance(source,dict):source.pop('source_manifest_hashes',None)
            result.append(dict(log=str(path),event=match[1],payload=payload))
Path('reports/gold/aq_lakehouse/refinement/spark-stage-evidence.json').write_text(json.dumps(result,indent=2)+'\n')
print('events',len(result))
