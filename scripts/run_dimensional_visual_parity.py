"""Self-contained local baseline/current screenshot run, with owned-server cleanup.

Uses real pinned Gold and synthetic Auth/Live fixtures. Never a deploy entrypoint.
Run with system python3 (Pillow installed), from repository root.
"""
import argparse,io,os,socket,subprocess,tarfile,tempfile,time,urllib.request
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--publication',default='9f4d4209b23cae7c379afe7672430bae73d939155d73959ad650ddf597f5af2a');p.add_argument('--trino',default='http://127.0.0.1:8083');p.add_argument('--output',type=Path,default=Path('reports/gold/aq_lakehouse/refinement'));args=p.parse_args()
repo=Path(__file__).resolve().parents[1];report=args.output.resolve();report.mkdir(parents=True,exist_ok=True)
processes=[];logs=[]
def port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));return listener.getsockname()[1]
def start(command,cwd,env,name,ready):
    log=open(report/(name+'.log'),'w');logs.append(log)
    process=subprocess.Popen(command,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT);processes.append(process)
    deadline=time.monotonic()+40
    while time.monotonic()<deadline:
        if process.poll() is not None:raise RuntimeError(name+' exited; inspect its log')
        try:
            with urllib.request.urlopen(ready,timeout=1) as response:
                if response.status==200:return
        except OSError:pass
        time.sleep(.2)
    raise TimeoutError(name+' readiness timeout')
try:
    with tempfile.TemporaryDirectory(prefix='aq-ui-baseline-') as temporary:
        root=Path(temporary)
        archive=subprocess.check_output(['git','archive','3dc692e','frontend'],cwd=repo)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:bundle.extractall(root,filter='data')
        (root/'frontend/node_modules').symlink_to(repo/'frontend/node_modules',target_is_directory=True)
        api,current,baseline=port(),port(),port();env=os.environ.copy()
        env.update(API_PROXY_TARGET=f'http://127.0.0.1:{api}',VITE_LIVE_REALTIME_TRANSPORT='direct',VITE_SUPABASE_URL='http://127.0.0.1:54321',VITE_SUPABASE_PUBLISHABLE_KEY='sb_publishable_local_browser_test')
        start([str(repo/'backend/.venv/bin/python'),str(repo/'scripts/serve_dimensional_qa.py'),'--publication',args.publication,'--port',str(api),'--trino',args.trino],repo,env,'visual-qa-api',f'http://127.0.0.1:{api}/api/health')
        vite=str(repo/'frontend/node_modules/vite/bin/vite.js')
        for label,directory,ui_port in [('current',repo/'frontend',current),('baseline',root/'frontend',baseline)]:
            start(['node',vite,'--host','127.0.0.1','--port',str(ui_port),'--strictPort'],directory,env,'visual-'+label,f'http://127.0.0.1:{ui_port}')
        env.update(AQ_VISUAL_OUTPUT=str(report),CURRENT_UI_URL=f'http://127.0.0.1:{current}',BASELINE_UI_URL=f'http://127.0.0.1:{baseline}')
        subprocess.run(['node','--experimental-strip-types','scripts/check_dimensional_parity.mjs'],cwd=repo,env=env,check=True)
        subprocess.run(['python3','scripts/compare_dimensional_screenshots.py'],cwd=repo,env=env,check=True)
finally:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
    for log in logs:log.close()
