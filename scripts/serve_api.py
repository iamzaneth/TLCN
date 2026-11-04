"""Start the configured API with bounded shutdown for long-lived notification streams."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import uvicorn

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--reload',action='store_true')
    args=parser.parse_args()
    uvicorn.run('app.main:app',host=args.host,port=args.port,reload=args.reload,timeout_graceful_shutdown=5)
