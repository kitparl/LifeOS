from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.record_filter import DateSort

RaceDistanceType = Literal["5k", "10k", "15k", "half_marathon", "marathon", "other"]


class RunCreate(BaseModel):
    run_date: date
    distance_km: float = Field(gt=0, le=500)
    duration_seconds: int = Field(gt=0, le=86400)
    weather: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=200)
    shoe: str | None = Field(default=None, max_length=80)
    notes: str | None = None


class RunUpdate(BaseModel):
    run_date: date | None = None
    distance_km: float | None = Field(default=None, gt=0, le=500)
    duration_seconds: int | None = Field(default=None, gt=0, le=86400)
    weather: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=200)
    shoe: str | None = Field(default=None, max_length=80)
    notes: str | None = None


class ShoeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class AccreditationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


AccreditationName = Annotated[str, Field(max_length=80)]


RunSort = DateSort | Literal["longest"]


class RunListItem(BaseModel):
    id: str
    run_date: date
    distance_km: float
    duration_seconds: int
    pace_min_per_km: float
    weather: str | None
    location: str | None
    shoe: str | None = None
    updated_at: datetime
    source: Literal["run", "race"] = "run"
    event_name: str | None = None
    # Who created the run ("manual" or an import source); activity_id set means synced detail exists.
    origin: str = "manual"
    activity_id: str | None = None
    race_id: str | None = None

    model_config = {"from_attributes": True}


class RunResponse(BaseModel):
    id: str
    run_date: date
    distance_km: float
    duration_seconds: int
    pace_min_per_km: float
    weather: str | None
    location: str | None
    shoe: str | None = None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    origin: str = "manual"
    activity_id: str | None = None
    race_id: str | None = None
    start_time_utc: datetime | None = None
    elapsed_seconds: int | None = None

    model_config = {"from_attributes": True}


class RaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    race_date: date
    distance_type: RaceDistanceType = "other"
    distance_km: float | None = Field(default=None, gt=0, le=500)
    location: str | None = Field(default=None, max_length=200)
    organizer: str | None = Field(default=None, max_length=200)
    bib_number: str | None = Field(default=None, max_length=50)
    finish_time_seconds: int | None = Field(default=None, gt=0, le=86400)
    position: int | None = Field(default=None, gt=0)
    medal: bool = False
    certificate_url: str | None = None
    event_url: str | None = None
    photos: list[str] = Field(default_factory=list)
    registered: bool = False
    attended: bool = False
    skipped: bool = False
    shoe: str | None = Field(default=None, max_length=80)
    accreditations: list[AccreditationName] = Field(default_factory=list, max_length=20)
    notes: str | None = None


class RaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    race_date: date | None = None
    distance_type: RaceDistanceType | None = None
    distance_km: float | None = Field(default=None, gt=0, le=500)
    location: str | None = Field(default=None, max_length=200)
    organizer: str | None = Field(default=None, max_length=200)
    bib_number: str | None = Field(default=None, max_length=50)
    finish_time_seconds: int | None = Field(default=None, gt=0, le=86400)
    position: int | None = Field(default=None, gt=0)
    medal: bool | None = None
    certificate_url: str | None = None
    event_url: str | None = None
    photos: list[str] | None = None
    registered: bool | None = None
    attended: bool | None = None
    skipped: bool | None = None
    shoe: str | None = Field(default=None, max_length=80)
    accreditations: list[AccreditationName] | None = Field(default=None, max_length=20)
    notes: str | None = None


class RaceResponse(BaseModel):
    id: str
    name: str
    race_date: date
    distance_type: str
    distance_km: float | None
    location: str | None
    organizer: str | None
    bib_number: str | None
    finish_time_seconds: int | None
    position: int | None
    medal: bool
    certificate_url: str | None
    event_url: str | None
    photos: list[str]
    registered: bool
    attended: bool
    skipped: bool
    shoe: str | None = None
    accreditations: list[str] = []
    notes: str | None
    created_at: datetime
    updated_at: datetime
    # Attached synced run and its activity (activity_id is filled on single-race responses only).
    run_id: str | None = None
    activity_id: str | None = None

    model_config = {"from_attributes": True}


class RaceAttachRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=36)


class RunningSettingsUpdate(BaseModel):
    weekly_goal_km: float | None = Field(default=None, gt=0, le=500)
    target_marathon_date: date | None = None
    target_half_marathon_date: date | None = None
    target_marathon_name: str | None = Field(default=None, max_length=200)


class RunningSettingsResponse(BaseModel):
    weekly_goal_km: float
    target_marathon_date: date | None
    target_half_marathon_date: date | None
    target_marathon_name: str | None

    model_config = {"from_attributes": True}


class PersonalBest(BaseModel):
    distance_type: str
    label: str
    run_id: str | None
    run_date: date | None
    distance_km: float | None
    pace_min_per_km: float | None
    duration_seconds: int | None
    source: Literal["run", "race"] | None = None
    source_id: str | None = None
    source_name: str | None = None


class ChartPoint(BaseModel):
    label: str
    value: float


class ShoeTotal(BaseModel):
    shoe: str
    total_km: float
    run_count: int
    last_run_date: date | None


class RunningStatsResponse(BaseModel):
    weekly_km: float
    weekly_goal_km: float
    total_runs: int
    total_km: float
    last_run_date: date | None
    personal_bests: list[PersonalBest]
    shoe_totals: list[ShoeTotal] = []
    events_attended: int = 0
    events_registered: int = 0
    last_event_name: str | None = None
    last_event_date: date | None = None
    next_event_name: str | None = None
    next_event_date: date | None = None
    event_total_km: float = 0.0
    event_year_km: float = 0.0
    event_year: int = 0
    distance_over_time: list[ChartPoint] = []
    weekly_totals: list[ChartPoint] = []
