"""Q&A entries. Deep personal ones are treated as if they did not exist, including in counts."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.exceptions import NotFoundError
from app.modules.qa.schemas import QA_LINKS_MAX, QACreate, QAResponse, QAUpdate
from app.modules.qa.service import QAService

from ..errors import require_distinct
from ..registry import Context, Input, NamedWrite, Page, Registry, Write
from .common import LongText, changes
from .productivity import KEYS, Results, Saved
from .tasks import EntityId

Question = Annotated[str, Field(min_length=1, max_length=2000)]
Answer = Annotated[LongText, Field(min_length=1)]
EntryType = Annotated[str, Field(min_length=1, max_length=64)]
EntryTags = Annotated[list[Annotated[str, Field(min_length=1, max_length=64)]], Field(max_length=30)]
EntryLinks = Annotated[list[str], Field(max_length=QA_LINKS_MAX, description="http or https addresses.")]


class QAFilter(Page):
    query: str | None = Field(None, min_length=1, max_length=120, description="Words in the question or answer.")
    type: EntryType | None = None
    tag: str | None = Field(None, min_length=1, max_length=64)


class QASummary(BaseModel):
    id: str
    question: str
    type: str | None
    tags: list[str]
    updated_at: datetime


class QAId(Input):
    entry_id: EntityId


class QADetail(QASummary):
    current_answer: str
    links: list[str]
    created_at: datetime


class QATypes(BaseModel):
    types: list[str]


class NewQA(NamedWrite):
    question: Question
    answer: Answer
    type: EntryType | None = None
    tags: EntryTags = Field(default_factory=list)
    links: EntryLinks = Field(default_factory=list)


class QAPatch(Write, QAId):
    question: Question | None = None
    answer: Answer | None = None
    type: EntryType | None = None
    tags: EntryTags | None = None
    links: EntryLinks | None = None


async def _visible(ctx: Context, entry_id: str) -> QAResponse:
    entry = await QAService(ctx.db).get_entry(ctx.user_id, entry_id, purge=False)
    if entry.is_deep_personal:
        raise NotFoundError("Q&A entry not found")
    return entry


async def search_qa(ctx: Context, args: QAFilter) -> Results[QASummary]:
    """List or search the user's Q&A entries, latest change first. Read one by ID for its answer."""
    rows, total = await QAService(ctx.db).list_entries(
        ctx.user_id,
        search=args.query,
        type_filter=args.type,
        tag=args.tag,
        deep_personal=False,
        limit=args.limit,
        offset=args.offset,
        include_answer=False,
        purge=False,
    )
    return Results[QASummary](items=[QASummary.model_validate(r, from_attributes=True) for r in rows], total=total)


async def get_qa_entry(ctx: Context, args: QAId) -> QADetail:
    """Read one Q&A entry with its current answer, tags and links."""
    return QADetail.model_validate(await _visible(ctx, args.entry_id), from_attributes=True)


async def list_qa_types(ctx: Context, args: Input) -> QATypes:
    """List Q&A types. Reuse one of these names before inventing a new one."""
    return QATypes(types=await QAService(ctx.db).list_types(ctx.user_id))


async def create_qa_entry(ctx: Context, args: NewQA) -> Saved:
    """Save one question and answer only on explicit request. Never store credentials or full conversations."""
    service = QAService(ctx.db)
    require_distinct(await service.question_candidates(ctx.user_id, args.question), args.distinct_from)
    return Saved(id=(await service.create_entry(ctx.user_id, QACreate(**args.model_dump(exclude=KEYS)))).id)


async def update_qa_entry(ctx: Context, args: QAPatch) -> Saved:
    """Patch one Q&A entry. Omit unchanged fields. A new answer replaces the whole current one, so read it first. The app keeps earlier answers as versions."""
    data = QAUpdate(**changes(args, "entry_id"))
    await _visible(ctx, args.entry_id)
    return Saved(id=(await QAService(ctx.db).update_entry(ctx.user_id, args.entry_id, data)).id)


def register(registry: Registry) -> None:
    for handler in (search_qa, get_qa_entry, list_qa_types):
        registry.register(handler, "qa", "sensitive_read", "qa:read")
    for handler in (create_qa_entry, update_qa_entry):
        registry.register(handler, "qa", "sensitive_write", "qa:read", "qa:write", replaces=handler is update_qa_entry)
