from collections.abc import Callable
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_db, ping_db
from app.registry import ModelRegistry


def get_registry(request: Request) -> ModelRegistry:
    return cast(ModelRegistry, request.app.state.registry)


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_db_ping() -> Callable[[], bool]:
    return ping_db


RegistryDep = Annotated[ModelRegistry, Depends(get_registry)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbPingDep = Annotated[Callable[[], bool], Depends(get_db_ping)]
DbSessionDep = Annotated[Session, Depends(get_db)]
