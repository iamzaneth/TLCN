#!/usr/bin/env python3
"""Read-only provenance review of preserved objects without an identical Landing file."""
import argparse,hashlib,json
from pathlib import Path
import eccodes as ec
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
BACKUP=ROOT/'data/source-preservation/bronze-checkpoint-20261111/bronze'

def messages(path):
    with path.open('rb') as stream:
        while (handle:=ec.codes_grib_new_from_file(stream)) is not None:
            try:
                stamp=(int(ec.codes_get(handle,'validityDate')),int(ec.codes_get(handle,'validityTime')))
                yield stamp,hashlib.sha256(ec.codes_get_message(handle)).hexdigest()
            finally:ec.codes_release(handle)

def main(output=None):
    inventory=json.loads((ROOT/'reports/clean-rebuild/source-inventory.json').read_text())
    records=inventory['preserved_objects'];by_key={r['key']:r for r in records}
    landing={f['path']:f for d in inventory['landing_datasets'] for f in d['files']}
    reviewed=[]
    for record in records:
        if record['landing_match'] is not None:continue
        key=record['key'];path=BACKUP/key
        assert hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256']
        evidence=dict(key=key,sha256=record['sha256'],bytes=record['bytes'],preserve=True)
        if key.endswith('.grib'):
            expected=dict(messages(path));original=ROOT/'data/landing/CAMS/EAC4'/path.name
            actual={};last=max(expected)
            for stamp,digest in messages(original):
                if stamp in expected:actual[stamp]=digest
                if stamp>last:break
            assert actual==expected
            evidence.update(classification='EXACT_ORIGINAL_MESSAGE_SUBSET',messages=len(expected),first=list(min(expected)),last=list(last),original=str(original.relative_to(ROOT)))
        elif key.endswith('.parquet'):
            rows=pq.read_table(path).to_pylist();checked=0
            for row in rows:
                match=landing.get(row['source_file']) or landing.get('data/landing/'+row['source_file'])
                if match is None:
                    match=next((f for p,f in landing.items() if p.endswith('/'+row['source_file'])),None)
                assert match is not None,(row['source_file'],'missing Landing inventory')
                assert match['sha256']==row['file_sha256'] and match['bytes']==row['file_size']
                bronze=row['bronze_object'].split('/bronze/',1)[1]
                assert by_key[bronze]['sha256']==row['file_sha256']
                checked+=1
            evidence.update(classification='LEGACY_INGESTION_METADATA',source_records_checked=checked)
        elif key.endswith('.json'):
            manifest=json.loads(path.read_text())
            prefix=key.split('/_ingestion_manifest/')[0]
            metadata=next(BACKUP.glob(prefix+'/_file_metadata/*.parquet'))
            rows=pq.read_table(metadata).to_pylist()
            assert manifest['file_count']==len(rows)
            assert manifest['total_bytes']==sum(r['file_size'] for r in rows)
            assert all(r['batch_id']==manifest['batch_id'] for r in rows)
            evidence.update(classification='LEGACY_INGESTION_MANIFEST',source_records_checked=len(rows))
        elif path.name=='_SUCCESS':
            assert path.stat().st_size==0
            evidence.update(classification='EMPTY_SPARK_COMMIT_MARKER')
        elif key=='.keep':
            assert path.read_bytes()==b'Lakehouse logical layer: bronze\n'
            evidence.update(classification='LAYER_LABEL_MARKER',content='Lakehouse logical layer: bronze')
        else:raise ValueError('Unreviewed object '+key)
        reviewed.append(evidence)
    assert len(reviewed)==41
    result=dict(reviewed=len(reviewed),unresolved=0,objects_at_risk=0,records=reviewed,
        scope='Content classification; no author/time attribution inferred; backup retained without mutation')
    target=output or ROOT/'reports/acceptance/preservation-provenance.json';target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(result,indent=2)+'\n')
    target.with_suffix('.md').write_text('# Preserved object provenance\n\nAll 41 unmatched objects were inspected without modifying the backup: 20 GRIB slices match original Landing messages byte for byte, five Parquet metadata files and five manifests reference original files, ten empty Spark commit markers and one Bronze label. This is content evidence, not inferred author/time attribution. See ['+target.name+']('+target.name+').\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'}))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path)
    main(parser.parse_args().output)
