"""Annual CAMS source selection; no Spark or GRIB decoder required."""
from datetime import date
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'bronze'))
import cams
from cams import annual_sources
from physics import CONTRACTS
from run import source_paths
import legacy_ingest
import legacy_workflow
from landing_to_bronze import inventory


class AnnualLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for year in (2003,2004,2005):
            for field in CONTRACTS:
                path=self.root/'CAMS/EAC4'/field/f'{year}.grib'
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b'GRIB')

    def test_one_year_reads_twenty_files_only(self):
        groups=annual_sources(self.root,date(2004,6,1),date(2004,6,2))
        self.assertEqual(list(groups),[2004])
        self.assertEqual(len(source_paths(self.root,'cams',start=date(2004,6,1),end=date(2004,6,2))),20)

    def test_year_boundary_includes_halo(self):
        groups=annual_sources(self.root,date(2004,1,1),date(2004,1,2))
        self.assertEqual(list(groups),[2003,2004])
        self.assertEqual(sum(map(len,groups.values())),40)

    def test_missing_field_or_empty_scope_fails(self):
        (self.root/'CAMS/EAC4/q_model/2004.grib').unlink()
        with self.assertRaisesRegex(ValueError,'19/20'):
            annual_sources(self.root,date(2004,6,1),date(2004,6,2))
        with self.assertRaisesRegex(ValueError,'No CAMS source'):
            annual_sources(self.root,date(2007,6,1),date(2007,6,2))

    def test_bronze_archives_only_selected_year(self):
        spark=SimpleNamespace(_lakehouse_input_files=[])
        def archive(spark,path,dataset,batch,metadata):
            self.assertEqual(dataset,'CAMS/EAC4')
            self.assertEqual(path.name,'2004.grib')
            file_id=path.parent.name
            spark._lakehouse_input_files.append(dict(file_id=file_id,bronze_uri='s3a://lakehouse/bronze/cams/eac4/'+file_id,
                                                    sha256='0'*64,bytes=4))
            return file_id
        with patch.object(cams,'bronze',side_effect=archive):
            result=cams.stage_bronze(spark,self.root,'batch',date(2004,6,1),date(2004,6,2))
        self.assertEqual(len(result['slices']),20)
        self.assertEqual({r['name'] for r in result['slices']},{f'{field}/2004.grib' for field in CONTRACTS})
        self.assertEqual(result['selected_grib_bytes'],80)

    def test_legacy_silver_uses_one_batch_per_year(self):
        slices=[dict(name=f'{field}/{year}.grib',uri=f's3a://lakehouse/bronze/{field}/{year}',
                     sha256='0'*64,bytes=4,file_id=field)
                for year in (2003,2004) for field in CONTRACTS]
        calls=[]
        def ingest(spark,dataset,batch,files,**kwargs):
            calls.append((batch,files,kwargs))
            return dict(dataset_id='dataset',run_id=f'run-{len(calls)}')
        with patch.object(legacy_ingest,'ingest',side_effect=ingest), \
             patch.object(legacy_workflow,'frozen_manifest',return_value={}):
            result=legacy_workflow.cams_silver(None,{},'batch',slices,date(2003,12,31),date(2004,1,2))
        self.assertEqual(len(calls),2)
        self.assertNotEqual(calls[0][0],calls[1][0])
        self.assertEqual([len(c[1]) for c in calls],[20,20])
        self.assertEqual(len(result['legacy_batches']),2)

    def test_standalone_bronze_requires_one_annual_year(self):
        with self.assertRaisesRegex(ValueError,'requires --year'):
            inventory(self.root,('CAMS','EAC4'))
        _,specs,_=inventory(self.root,('CAMS','EAC4'),2004)
        self.assertEqual(len(specs),20)
        self.assertEqual({s[2] for s in specs},{f'{field}/2004.grib' for field in CONTRACTS})


if __name__=='__main__':unittest.main()
