"""Only reviewed, frozen code/input/config may start acceptance resources."""
import hashlib
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_legacy_acceptance import validate_plan


def fixture(tmp_path):
    jobs=tmp_path/'jobs';jobs.mkdir();code=jobs/'example.py';code.write_text('print(1)\n')
    project='aq-legacy-acceptance-test'
    config=dict(name=project,services={'spark':dict(volumes=[dict(type='bind',source=str(jobs),
        target='/opt/spark/work-dir/jobs',read_only=True)])},
        volumes={'data':{'name':project+'-data'}},networks={'test':{'name':project+'-test'}})
    compose=tmp_path/'compose.json';compose.write_text(json.dumps(config))
    plan=dict(version=2,project=project,compose=str(compose),
        compose_sha256=hashlib.sha256(compose.read_bytes()).hexdigest(),
        source_hashes={'jobs/example.py':hashlib.sha256(code.read_bytes()).hexdigest()})
    path=tmp_path/'plan.json';path.write_text(json.dumps(plan))
    return path,code,compose


def test_unchanged_plan_passes_but_added_code_does_not(tmp_path):
    path,code,compose=fixture(tmp_path)
    assert validate_plan(path)['project']=='aq-legacy-acceptance-test'
    (code.parent/'shadow_module.py').write_text('print(2)')
    with pytest.raises(ValueError,match='file inventory'):validate_plan(path)


def test_changed_code_and_config_are_rejected_before_docker(tmp_path):
    path,code,compose=fixture(tmp_path)
    code.write_text('print(2)')
    with pytest.raises(ValueError,match='definition changed'):validate_plan(path)
    code.write_text('print(1)\n')
    compose.write_text(compose.read_text()+'\n')
    with pytest.raises(ValueError,match='Compose configuration'):validate_plan(path)
