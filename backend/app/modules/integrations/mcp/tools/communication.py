"""Speaking, writing and vocabulary. Never starts LifeOS's own AI feedback, which costs money."""

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.core.exceptions import NotFoundError, get_or_404
from app.core.pagination import Pagination
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.communication.schemas import (
    SpeakingCategory,
    SpeakingCreate,
    SpeakingResponse,
    SpeakingUpdate,
    WritingIssueItem,
    WritingResponse,
)
from app.modules.communication.service import CommunicationService
from app.modules.communication.vocabulary.schemas import (
    Level,
    VocabularyCard,
    VocabularyDetailResponse,
    VocabularySetResponse,
)
from app.modules.communication.vocabulary.service import VocabularyService

from ..errors import Refused
from ..registry import Context, Input, Page, Registry, Write, WriteResult
from .common import RECORD_FIELDS, LongText, Records, changes
from .productivity import Results, Saved
from .tasks import EntityId, Title


class SpeakingFilter(Records):
    category: SpeakingCategory | None = None


class SpeakingSummary(BaseModel):
    id: str
    title: str
    prompt: str
    category: str
    created_at: datetime


class SpeakingId(Input):
    speaking_id: EntityId


class NewSpeaking(Write):
    title: Title
    prompt: LongText = Field(min_length=1, description="The question or topic.")
    response: LongText | None = Field(None, description="What the user said, in their own words and uncorrected.")
    category: SpeakingCategory = "hr"
    notes: LongText | None = Field(None, description="Feedback, such as corrections, better phrasing and a score.")


class SpeakingPatch(Write, SpeakingId):
    title: Title | None = None
    prompt: LongText | None = Field(None, min_length=1)
    response: LongText | None = None
    category: SpeakingCategory | None = None
    notes: LongText | None = None


class WritingFilter(Records):
    category: str | None = Field(None, max_length=64)


class WritingSummary(BaseModel):
    id: str
    title: str
    category: str
    updated_at: datetime


class WritingId(Input):
    writing_id: EntityId


class Feedback(BaseModel):
    overall_score: int
    dimensions: dict[str, int]
    strengths: list[str]
    issues: list[WritingIssueItem]
    suggestions: list[str]
    created_at: datetime


class WritingDetail(WritingResponse):
    feedback: Feedback | None


class DailyWords(BaseModel):
    set_id: str | None
    set_date: date | None
    learned: bool
    new_set_available: bool
    words: list[VocabularyCard]


class WordSet(Write):
    set_id: EntityId


class SavedWords(WriteResult):
    set_date: date
    learned: bool
    words: list[VocabularyCard]

    @classmethod
    def of(cls, saved: VocabularySetResponse):
        return cls(id=saved.id, set_date=saved.set_date, learned=saved.status == "accepted", words=_words(saved))


class WordSearch(Page):
    query: str = Field(min_length=1, max_length=120)
    level: Level | None = None


class WordId(Input):
    vocabulary_id: EntityId


def _words(saved: VocabularySetResponse) -> list[VocabularyCard]:
    return [item.vocabulary for item in saved.items]


async def _user(ctx: Context) -> User:
    return get_or_404(await UserRepository(ctx.db).get_by_id(ctx.user_id), "User not found")


async def list_speaking(ctx: Context, args: SpeakingFilter) -> Results[SpeakingSummary]:
    """List or search saved speaking practices, latest change first by default. Read one by ID for the answer and feedback."""
    rows, total = await CommunicationService(ctx.db).list_speaking(
        ctx.user_id, **args.model_dump(exclude=RECORD_FIELDS), records=args.record_filter(ctx.zone)
    )
    items = [SpeakingSummary.model_validate(row, from_attributes=True) for row in rows]
    return Results[SpeakingSummary](items=items, total=total)


async def get_speaking(ctx: Context, args: SpeakingId) -> SpeakingResponse:
    """Read one speaking practice with the question, the user's answer and the feedback in notes."""
    return await CommunicationService(ctx.db).get_speaking(ctx.user_id, args.speaking_id)


async def create_speaking(ctx: Context, args: NewSpeaking) -> Saved:
    """Save one practised question after the user asks to save or sync the session. Use one call per question, with the user's answer in response and your feedback in notes."""
    data = SpeakingCreate(**args.model_dump(exclude={"idempotency_key"}))
    return Saved(id=(await CommunicationService(ctx.db).create_speaking(ctx.user_id, data)).id)


async def update_speaking(ctx: Context, args: SpeakingPatch) -> Saved:
    """Patch one speaking practice. Omit unchanged fields. New text replaces the old, so read it first."""
    fields = changes(args, "speaking_id", clearable=frozenset({"response", "notes"}))
    service = CommunicationService(ctx.db)
    return Saved(id=(await service.update_speaking(ctx.user_id, args.speaking_id, SpeakingUpdate(**fields))).id)


async def list_writing(ctx: Context, args: WritingFilter) -> Results[WritingSummary]:
    """List or search writing pieces, latest change first by default. Read one by ID for its text."""
    rows, total = await CommunicationService(ctx.db).list_writing(
        ctx.user_id, **args.model_dump(exclude=RECORD_FIELDS), records=args.record_filter(ctx.zone)
    )
    items = [WritingSummary.model_validate(row, from_attributes=True) for row in rows]
    return Results[WritingSummary](items=items, total=total)


async def get_writing(ctx: Context, args: WritingId) -> WritingDetail:
    """Read one writing piece with its latest saved AI feedback, if any. The text may have changed since that feedback."""
    service = CommunicationService(ctx.db)
    writing = await service.get_writing(ctx.user_id, args.writing_id)
    try:
        latest = await service.get_writing_feedback(ctx.user_id, args.writing_id)
    except NotFoundError:
        feedback = None
    else:
        feedback = Feedback.model_validate(latest, from_attributes=True)
    return WritingDetail(**writing.model_dump(), feedback=feedback)


async def get_daily_words(ctx: Context, args: Input) -> DailyWords:
    """Read the current vocabulary set. Use it for the word of the day. If new_set_available is true, offer start_daily_words."""
    current, due = await VocabularyService(ctx.db).peek_daily_set(ctx.user_id)
    return DailyWords(
        set_id=current.id if current else None,
        set_date=current.set_date if current else None,
        learned=current is not None and current.status == "accepted",
        new_set_available=due,
        words=_words(current) if current else [],
    )


async def start_daily_words(ctx: Context, args: Write) -> SavedWords:
    """Open today's new vocabulary set, like opening Vocabulary in the app. Returns the current set if none is due."""
    daily = await VocabularyService(ctx.db).get_daily_set(await _user(ctx))
    if daily.current_set is None:
        raise Refused("no_new_words_left")
    return SavedWords.of(daily.current_set)


async def accept_daily_words(ctx: Context, args: WordSet) -> SavedWords:
    """Mark the current set as learned, only when the user says they finished it. The next set opens the following day."""
    return SavedWords.of(await VocabularyService(ctx.db).accept_current_set(await _user(ctx), args.set_id))


async def search_vocabulary(ctx: Context, args: WordSearch) -> Results[VocabularyCard]:
    """Search the vocabulary collection by word or meaning."""
    page = await VocabularyService(ctx.db).search_vocabulary(
        q=args.query,
        level=args.level,
        type_=None,
        part_of_speech=None,
        topic=None,
        intent=None,
        pagination=Pagination(limit=args.limit, offset=args.offset),
    )
    return Results[VocabularyCard](items=page.items, total=page.total)


async def get_vocabulary_word(ctx: Context, args: WordId) -> VocabularyDetailResponse:
    """Read one word with usage, collocations, synonyms, antonyms and the user's progress on it."""
    return await VocabularyService(ctx.db).get_vocabulary_detail(await _user(ctx), args.vocabulary_id)


def register(registry: Registry) -> None:
    for handler in (
        list_speaking,
        get_speaking,
        list_writing,
        get_writing,
        get_daily_words,
        search_vocabulary,
        get_vocabulary_word,
    ):
        registry.register(handler, "communication", "read", "communication:read")
    for handler in (create_speaking, update_speaking, start_daily_words, accept_daily_words):
        registry.register(
            handler,
            "communication",
            "write",
            "communication:read",
            "communication:write",
            replaces=handler is update_speaking,
        )
