#!/usr/bin/env python3
"""Read-only Bronze inventory by default; explicit --copy or --verify host backup.

Remote SHA256 is streamed independently. No remote mutation or deletion exists.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
from lakehouse_ops import compose, resolved, ROOT


def local_hash(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def object_path(destination,key):
    path=(destination/'bronze'/key).resolve()
    if (destination/'bronze').resolve() not in path.parents:
        raise ValueError('Unsafe object key')
    return path


def remote_command(cfg,script,mount=None):
    credentials=cfg['services']['minio']['environment']
    cmd=['docker','run','--rm','-i','--user',str(os.getuid())+':'+str(os.getgid()),
         '--network',cfg['networks']['lakehouse-net']['name'],
         '-e','MINIO_ROOT_USER','-e','MINIO_ROOT_PASSWORD']
    if mount:cmd+=['-v',str(mount)+':/preserved']
    cmd+=['--entrypoint','/bin/sh','cgr.dev/chainguard/minio-client@sha256:fcc386401031a266a961637d21f6939e0a3032b63e904950c6277bfca260cc29','-s']
    prefix='set -eu\nset -o pipefail\nexport MC_CONFIG_DIR=/tmp/mc\nmc alias set source http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null\n'
    return subprocess.run(cmd,input=prefix+script,env=dict(os.environ,**credentials),check=True,text=True,capture_output=True).stdout


def inventory(cfg):
    result=[]
    for line in remote_command(cfg,'mc ls --recursive --json source/lakehouse/bronze\n').splitlines():
        row=json.loads(line)
        if row.get('status')!='success':raise ValueError('Remote object inventory failed')
        if row.get('type')=='file':result.append(row)
    return sorted(result,key=lambda r:r['key'])


def run(args):
    cfg=resolved(compose(args.compose,args.project));before=inventory(cfg)
    report=dict(project=args.project,objects=len(before),bytes=sum(r['size'] for r in before),
                mode='inventory',remote_objects=before,verified=False)
    if args.copy or args.verify:
        if not args.destination:raise ValueError('--destination required for --copy/--verify')
        destination=args.destination.resolve()
        if args.copy:
            if destination.exists():raise ValueError('Copy requires a new destination; use --verify for an existing backup')
            stage=destination.with_name(destination.name+'.partial')
            if stage.exists():raise ValueError('Interrupted copy exists; inspect its manifest before resuming')
            stage.mkdir(parents=True,mode=0o700)
            remote_command(cfg,'mc mirror source/lakehouse/bronze /preserved/bronze >/dev/null\n',stage)
            stage.rename(destination)
        records=[]
        for row in before:
            path=object_path(destination,row['key'])
            if not path.is_file() or path.stat().st_size!=row['size']:raise ValueError('Missing/incorrect backup: '+row['key'])
            records.append(dict(key=row['key'],bytes=row['size'],sha256=local_hash(path)))
        script=''
        for index,row in enumerate(before):
            script+='printf '+shlex.quote(str(index)+' ')+'\nmc cat '+shlex.quote('source/lakehouse/bronze/'+row['key'])+' | sha256sum\n'
        lines=remote_command(cfg,script).splitlines()
        if len(lines)!=len(records):raise ValueError('Incomplete remote checksum stream')
        for index,(line,record) in enumerate(zip(lines,records)):
            parts=line.split()
            if len(parts)!=3 or parts[0]!=str(index) or parts[1]!=record['sha256']:
                raise ValueError('Remote/local checksum mismatch: '+record['key'])
        after=inventory(cfg)
        stable=lambda rows:[(r['key'],r['size'],r.get('etag')) for r in rows]
        if stable(before)!=stable(after):raise ValueError('Remote objects changed during preservation verification')
        manifest=dict(project=args.project,files=records,verification='independent remote/local SHA256; stable remote inventory')
        # Verification is read-only, including the protected backup's manifest.
        # Only the explicit creation of a new backup writes its initial manifest.
        if args.copy:
            target=destination/'sha256-manifest.verified.json'
            with target.open('x') as stream:
                stream.write(json.dumps(manifest,indent=2)+'\n')
        report.update(mode='copy_verified' if args.copy else 'verify',verified=True,destination=str(destination),
                      remote_objects=None,files=records)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('remote_objects','files')}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination',type=Path)
    modes=p.add_mutually_exclusive_group();modes.add_argument('--copy',action='store_true');modes.add_argument('--verify',action='store_true')
    p.add_argument('--compose',type=Path,default=ROOT/'docker-compose.yml')
    p.add_argument('--project',default='air-quality-lakehouse')
    p.add_argument('--output',type=Path,default=ROOT/'reports/clean-rebuild/preservation-inventory.json')
    run(p.parse_args())
