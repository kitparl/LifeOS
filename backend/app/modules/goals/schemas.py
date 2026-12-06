from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

GoalStatus = Literal["active", "completed", "archived"]


class GoalCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    target_date: date | None = None
    reward_title: str | None = Field(default=None, max_length=200)
    reward_notes: str | None = None


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: GoalStatus | None = None
    target_date: date | None = None
    reward_title: str | None = Field(default=None, max_length=200)
    reward_notes: str | None = None
    reward_claimed: bool | None = None


class GoalItemCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = None
    reward_title: str | None = Field(default=None, max_length=200)


class GoalItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = None
    is_done: bool | None = None
    reward_title: str | None = Field(default=None, max_length=200)
    reward_claimed: bool | None = None


class GoalItemReorder(BaseModel):
    item_ids: list[str]


class GoalItemResponse(BaseModel):
    id: str
    title: str
    notes: str | None
    order_index: int
    is_done: bool
    done_at: datetime | None
    reward_title: str | None
    reward_claimed_at: datetime | None

    model_config = {"from_attributes": True}


class LinkedBrief(BaseModel):
    id: str
    name: str


class GoalProgress(BaseModel):
    done: int
    total: int


class GoalListItem(BaseModel):
    id: str
    title: str
    status: str
    target_date: date | None
    reward_title: str | None
    reward_claimed_at: datetime | None
    progress: GoalProgress
    updated_at: datetime


class GoalResponse(BaseModel):
    id: str
    title: str
    description: str | None
    status: str
    target_date: date | None
    completed_at: datetime | None
    reward_title: str | None
    reward_notes: str | None
    reward_claimed_at: datetime | None
    progress: GoalProgress
    items: list[GoalItemResponse]
    habits: list[LinkedBrief]
    routines: list[LinkedBrief]
    created_at: datetime
    updated_at: datetime
