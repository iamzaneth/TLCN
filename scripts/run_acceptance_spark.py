#!/usr/bin/env python3
"""Run an isolated acceptance program under the shared CLI/DAG build lease."""
import argparse,json,subprocess,sys
from pathlib import Path
from lakehouse_ops import ROOT,compose,resolved,cli_build_lease


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--program',choices=['source_equivalence_integration','provider_equivalence_integration','provider_location_integration','historical_scaling_integration','month_replay_integration','dependency_integration','scientific_regression_integration','cams_correction_integration'],required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--compose',type=Path,default=ROOT/'.local/cleanroom-rebuild/compose.json')
    p.add_argument('--project',default='aq-cleanroom-cleanroom-rebuild')
    args,extra=p.parse_known_args()
    if args.project!='aq-cleanroom-cleanroom-rebuild':raise ValueError('Acceptance runner requires the audited clean-room project')
    config=resolved(compose(args.compose,args.project))
    if not config['name'].startswith('aq-cleanroom-'):raise ValueError('Not a clean-room configuration')
    subprocess.run([sys.executable,str(ROOT/'scripts/audit_rebuild_isolation.py')],check=True)
    cmd=compose(args.compose,args.project);args.output.parent.mkdir(parents=True,exist_ok=True)
    with cli_build_lease(cmd):
        event_directory='/tmp/aq-acceptance-events/'+args.output.stem
        subprocess.run(cmd+['exec','-T','spark-master','mkdir','-p',event_directory],check=True)
        command=cmd+['exec','-T','spark-master','/opt/spark/bin/spark-submit','--master','local[1]','--driver-memory','2g',
            '--conf','spark.eventLog.enabled=true','--conf','spark.eventLog.dir=file://'+event_directory,
            '/opt/spark/work-dir/jobs/lakehouse/tests/'+args.program+'.py']+extra
        with args.output.open('w') as stream:
            result=subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT)
    parsed=[]
    for line in args.output.read_text().splitlines():
        if line.startswith(('AQ_SOURCE_EQUIVALENCE ','AQ_SCALING ','AQ_DEPENDENCY ','AQ_SCIENTIFIC_RECOVERY ','AQ_CAMS_CORRECTION ')):
            parsed.append(json.loads(line.split(' ',1)[1]))
    if parsed:args.output.with_suffix('.json').write_text(json.dumps(parsed[-1],indent=2)+'\n')
    raise SystemExit(result.returncode)

if __name__=='__main__':main()
