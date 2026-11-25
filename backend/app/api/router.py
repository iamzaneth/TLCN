from fastapi import APIRouter

from app.api.routes import history, dashboard, health, gold, emissions, live, exceedances, public_emissions, expert

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(history.router)
api_router.include_router(gold.router)

api_router.include_router(dashboard.router)
api_router.include_router(emissions.router)
api_router.include_router(live.router)

api_router.include_router(exceedances.router)
api_router.include_router(public_emissions.router)

api_router.include_router(expert.router)

from app.api.routes import chatbot
api_router.include_router(chatbot.router)
