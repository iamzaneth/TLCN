"""Publication reference inventory only. There is intentionally no delete/expire API."""
import json
from core import rows,current,table,validate_snapshot_pins


def inventory(spark):
    references={};missing=[]
    publications=rows(spark,'publication');lookup={r['publication_id']:r for r in publications}
    head=current(spark)
    if head and head['publication_id'] not in lookup:raise ValueError('Current publication is not registered')
    if head and json.loads(head['snapshots_json'])!=json.loads(lookup[head['publication_id']]['snapshots_json']):raise ValueError('Current/registry snapshot mismatch')
    for publication in publications:
        for qualified,pinned in validate_snapshot_pins(json.loads(publication['snapshots_json'])).items():
            references.setdefault(qualified,{}).setdefault(str(pinned),[]).append(publication['publication_id'])
        from legacy_snapshots import (validate_manifest,WAQI_TABLES,EMISSION_TABLES,CAMS_TABLES,GEOGRAPHY_TABLES,PROVIDER_TABLES)
        contract=json.loads(publication.get('inputs_json','{}')).get('__build_contract__',{})
        manifests=[]
        for kind,tables in (('waqi',WAQI_TABLES),('emissions',EMISSION_TABLES),('cams',CAMS_TABLES),('geography',GEOGRAPHY_TABLES)):
            manifest=contract.get('legacy_'+kind+'_snapshots')
            if manifest is not None:manifests.append((manifest,tables))
        manifests.extend((entry['manifest'],PROVIDER_TABLES) for entry in contract.get('legacy_provider_snapshots',{}).values())
        for manifest,tables in manifests:
            validate_manifest(manifest,tables)
            for qualified,pinned in manifest['snapshots'].items():
                targets=references.setdefault(qualified,{}).setdefault(str(pinned),[])
                if publication['publication_id'] not in targets:targets.append(publication['publication_id'])
    from legacy_snapshots import WAQI_TABLES,EMISSION_TABLES,CAMS_TABLES,GEOGRAPHY_TABLES,PROVIDER_TABLES
    legacy_tables=WAQI_TABLES|EMISSION_TABLES|CAMS_TABLES|GEOGRAPHY_TABLES|PROVIDER_TABLES
    for qualified,pins in references.items():
        if not qualified.startswith(('nessie.aq_silver.','nessie.aq_gold.')) and qualified not in legacy_tables:raise ValueError('Foreign retention scope')
        available={str(r.snapshot_id) for r in spark.table(qualified+'.snapshots').select('snapshot_id').collect()}
        missing += [{'table':qualified,'snapshot_id':pinned} for pinned in pins if pinned not in available]
    return dict(cleanup_enabled=False,delete_candidates=[],current_publication=head['publication_id'] if head else None,
        referenced_snapshots=references,missing_references=missing,policy='Protect every retained Lakehouse publication, including rollback targets; original catalogs retained independently')
