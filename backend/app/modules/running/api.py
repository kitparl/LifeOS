from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.running.schemas import (
    AccreditationCreate,
    RaceAttachRequest,
    RaceCreate,
    RaceResponse,
    RaceUpdate,
    RunCreate,
    RunListItem,
    RunningSettingsResponse,
    RunningSettingsUpdate,
    RunningStatsResponse,
    RunResponse,
    RunUpdate,
    ShoeCreate,
)
from app.modules.running.service import RunningService

router = APIRouter(prefix="/running", tags=["running"])


@router.get("/shoes", response_model=list[str])
async def list_shoes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).list_shoes(user.id)


@router.post("/shoes", response_model=list[str], status_code=status.HTTP_201_CREATED)
async def create_shoe(
    data: ShoeCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await RunningService(db).create_shoe(user.id, data.name)
    return await RunningService(db).list_shoes(user.id)


@router.get("/accreditations", response_model=list[str])
async def list_accreditations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).list_accreditations(user.id)


@router.post("/accreditations", response_model=list[str], status_code=status.HTTP_201_CREATED)
async def create_accreditation(
    data: AccreditationCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await RunningService(db).create_accreditation(user.id, data.name)
    return await RunningService(db).list_accreditations(user.id)


@router.get("/runs", response_model=list[RunListItem])
async def list_runs(
    response: Response,
    shoe: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await RunningService(db).list_runs(
        user.id, shoe=shoe, limit=limit, offset=offset
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("/runs", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
async def create_run(
    data: RunCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).create_run(user.id, data)


@router.get("/runs/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).get_run(user.id, run_id)


@router.patch("/runs/{run_id}", response_model=RunResponse)
async def update_run(
    run_id: str,
    data: RunUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).update_run(user.id, run_id, data)


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await RunningService(db).delete_run(user.id, run_id)


@router.get("/races", response_model=list[RaceResponse])
async def list_races(
    response: Response,
    upcoming_only: bool = Query(default=False),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items, total = await RunningService(db).list_races(
        user.id, upcoming_only=upcoming_only, limit=limit, offset=offset
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.post("/races", response_model=RaceResponse, status_code=status.HTTP_201_CREATED)
async def create_race(
    data: RaceCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).create_race(user.id, data)


@router.get("/races/{race_id}", response_model=RaceResponse)
async def get_race(
    race_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).get_race(user.id, race_id)


@router.patch("/races/{race_id}", response_model=RaceResponse)
async def update_race(
    race_id: str,
    data: RaceUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).update_race(user.id, race_id, data)


@router.delete("/races/{race_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_race(
    race_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await RunningService(db).delete_race(user.id, race_id)


@router.get("/runs/{run_id}/race-candidates", response_model=list[RaceResponse])
async def list_run_race_candidates(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).list_run_race_candidates(user.id, run_id)


@router.get("/races/{race_id}/candidates", response_model=list[RunListItem])
async def list_race_candidates(
    race_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).list_race_candidates(user.id, race_id)


@router.put("/races/{race_id}/attachment", response_model=RaceResponse)
async def attach_run_to_race(
    race_id: str,
    data: RaceAttachRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).attach_run_to_race(user.id, race_id, data.run_id)


@router.delete("/races/{race_id}/attachment", response_model=RaceResponse)
async def detach_run_from_race(
    race_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).detach_run_from_race(user.id, race_id)


@router.get("/settings", response_model=RunningSettingsResponse)
async def get_settings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).get_settings(user.id)


@router.patch("/settings", response_model=RunningSettingsResponse)
async def update_settings(
    data: RunningSettingsUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).update_settings(user.id, data)


@router.get("/stats", response_model=RunningStatsResponse)
async def get_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await RunningService(db).get_stats(user.id)
