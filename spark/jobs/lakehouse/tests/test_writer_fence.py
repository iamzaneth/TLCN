"""Use distinct OS processes to prove late and overlapping drivers are fenced."""
import os
from pathlib import Path
import subprocess
import sys
from writer_fence import control,token_for


def test_busy_driver_prevents_takeover_and_late_driver_cannot_write(tmp_path):
    old=token_for(dict(dag_id='dag',run_id='old'));new=token_for(dict(dag_id='dag',run_id='new'))
    assert control(tmp_path,'claim',old)=='OK'
    env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1]))
    program='from writer_fence import acquire; import sys; acquire(sys.argv[1],sys.argv[2]); print("READY",flush=True); sys.stdin.readline()'
    child=subprocess.Popen([sys.executable,'-c',program,str(tmp_path),old],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        assert child.stdout.readline().strip()=='READY'
        assert control(tmp_path,'claim',new)=='BUSY'
        assert control(tmp_path,'revoke',old)=='BUSY'
        overlap=subprocess.run([sys.executable,'-c','from writer_fence import acquire; import sys; acquire(sys.argv[1],sys.argv[2])',str(tmp_path),old],env=env,capture_output=True)
        assert overlap.returncode!=0
    finally:
        child.communicate('\n',timeout=5)
    assert control(tmp_path,'claim',new)=='OK'
    stale=subprocess.run([sys.executable,'-c','from writer_fence import acquire; import sys; acquire(sys.argv[1],sys.argv[2])',str(tmp_path),old],env=env,capture_output=True)
    assert stale.returncode!=0 and b'Stale or revoked' in stale.stderr
    assert control(tmp_path,'revoke',old)=='MISMATCH'
    assert control(tmp_path,'revoke',new)=='OK'
    revoked=subprocess.run([sys.executable,'-c','from writer_fence import acquire; import sys; acquire(sys.argv[1],sys.argv[2])',str(tmp_path),new],env=env,capture_output=True)
    assert revoked.returncode!=0 and b'Stale or revoked' in revoked.stderr
