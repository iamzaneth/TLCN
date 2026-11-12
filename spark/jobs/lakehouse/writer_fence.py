"""Kernel-held writer fence shared by all approved Spark containers.

The owner marker is changed under the same lock held for the driver's whole
lifetime. A delayed driver from an old lease therefore cannot write after a
new owner has been admitted, even if Airflow task state changed externally.
"""
import fcntl
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

_held=None


def token_for(owner):
    import hashlib
    return hashlib.sha256((owner['dag_id']+'|'+owner['run_id']).encode()).hexdigest()


def control(directory,operation,token):
    if operation not in ('claim','revoke') or not re.fullmatch('[0-9a-f]{64}',token):
        raise ValueError('Invalid writer-fence operation/identity')
    root=Path(directory);root.mkdir(parents=True,exist_ok=True)
    root.chmod(0o777)
    descriptor=os.open(root/'writer.lock',os.O_CREAT|os.O_RDWR,0o666)
    try:
        os.fchmod(descriptor,0o666)
        try:fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 'BUSY'
        marker=root/'owner.json'
        previous=json.loads(marker.read_text()) if marker.exists() else None
        if operation=='revoke' and previous not in (None,token):return 'MISMATCH'
        temporary=root/('owner-'+uuid4().hex+'.tmp')
        temporary.write_text(json.dumps(token if operation=='claim' else None))
        temporary.chmod(0o644);temporary.replace(marker)
        return 'OK'
    finally:os.close(descriptor)


def acquire(directory,token):
    global _held
    if not token or not re.fullmatch('[0-9a-f]{64}',token):raise ValueError('Verified writer-fence identity required')
    if _held is not None:
        if _held[0]!=str(directory) or _held[1]!=token:raise ValueError('Writer-fence identity changed inside process')
        return
    root=Path(directory)
    descriptor=os.open(root/'writer.lock',os.O_RDWR)
    try:
        fcntl.flock(descriptor,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if json.loads((root/'owner.json').read_text())!=token:raise ValueError('Stale or revoked writer lease; driver refused before Spark startup')
    except BaseException:
        os.close(descriptor);raise
    _held=(str(directory),token,descriptor)


def acquire_from_environment():
    directory=os.getenv('LAKEHOUSE_WRITER_LOCK_DIR')
    if not directory or os.getenv('LAKEHOUSE_READ_ONLY_AUDIT')=='1':return
    token=os.getenv('AQ_CLI_WRITER_TOKEN')
    if not token:
        for flag in ('--build-id','--activate-build'):
            if flag in sys.argv:token=sys.argv[sys.argv.index(flag)+1];break
    acquire(directory,token)
