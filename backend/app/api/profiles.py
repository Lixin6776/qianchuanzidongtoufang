import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import StrategyProfileCreate, StrategyProfileRead
from app.services.profiles import StrategyProfileService

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


@router.post("/versions", response_model=StrategyProfileRead, status_code=201)
def create_profile(payload: StrategyProfileCreate, db: Annotated[Session, Depends(get_db)]):
    return StrategyProfileService(db).create_version(payload)


@router.get("/active", response_model=StrategyProfileRead)
def active_profile(db: Annotated[Session, Depends(get_db)]):
    try:
        return StrategyProfileService(db).get_active()
    except LookupError:
        now = datetime.now(UTC)
        return {
            "id": str(uuid.uuid4()),
            "version": 0,
            "name": "未配置",
            "business_direction": "未加载",
            "primary_objective": "请先在投手知识库配置判断标准",
            "secondary_objectives": [],
            "hard_constraints": {},
            "monitoring_config": {"interval_minutes": 5},
            "allowed_actions": [],
            "notification_policy": {"dedupe_minutes": 10},
            "active": False,
            "created_at": now,
            "effective_at": now,
        }