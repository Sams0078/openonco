from fastapi import APIRouter

from app.api.v1 import cbc, health, history, imaging, models

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(models.router)
api_router.include_router(cbc.router)
api_router.include_router(imaging.router)
api_router.include_router(history.router)
