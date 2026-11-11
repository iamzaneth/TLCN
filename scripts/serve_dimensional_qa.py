"""Local-only browser QA: real pinned Gold, synthetic auth, no cloud credentials.

Never a deployment entrypoint. Existing authorization is tested separately.
"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.main import create_app
from app.core.config import Settings
from app.api.auth import current_profile
from app.repositories.history import HistoryRepository
import uvicorn

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--publication',required=True);p.add_argument('--port',type=int,default=8046)
    p.add_argument('--trino',default='http://127.0.0.1:8083')
    args=p.parse_args()
    original=HistoryRepository.resolve
    def pinned(self,publication_id=None):return original(self,publication_id or args.publication)
    HistoryRepository.resolve=pinned
    # Explicit Settings avoids reading repository/cloud credentials.
    app=create_app(Settings(gold_trino_uri=args.trino))
    app.dependency_overrides[current_profile]=lambda:{'id':'local-browser-qa','role':'admin','is_active':True}
    HistoryRepository(app.state.gold_repository.client).resolve()
    uvicorn.run(app,host='127.0.0.1',port=args.port)
