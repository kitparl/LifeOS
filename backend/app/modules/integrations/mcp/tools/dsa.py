"""DSA questions with the user's own notes, read only. Never runs code or returns hidden tests."""

from pydantic import BaseModel, Field

from app.modules.dsa.schemas import LeetCodeLink, Note, PatternDetail, PatternSummary, ProblemProgress, SampleCase
from app.modules.dsa.service import DsaCatalogService, DsaNoteService

from ..registry import Context, Input, Registry


class Slug(Input):
    slug: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9-]+$")


class Pattern(PatternDetail):
    note: Note


class Problem(ProblemProgress):
    slug: str
    title: str
    difficulty: str
    tags: list[str]
    status: str
    pattern_slug: str
    pattern_name: str
    statement: str
    constraints: str
    samples: list[SampleCase]
    leetcode: LeetCodeLink | None


class ProblemWithNote(Problem):
    note: Note


class Patterns(BaseModel):
    items: list[PatternSummary]


async def list_dsa_patterns(ctx: Context, args: Input) -> Patterns:
    """List DSA patterns with solved and attempted counts. Read one by slug for its questions."""
    return Patterns(items=await DsaCatalogService(ctx.db).patterns(ctx.user_id))


async def get_dsa_pattern(ctx: Context, args: Slug) -> Pattern:
    """Read one DSA pattern with its questions, the user's progress and their own note."""
    pattern = await DsaCatalogService(ctx.db).pattern_detail(ctx.user_id, args.slug)
    note = await DsaNoteService(ctx.db).pattern_note(ctx.user_id, args.slug)
    return Pattern(**pattern.model_dump(), note=note)


async def get_dsa_problem(ctx: Context, args: Slug) -> ProblemWithNote:
    """Read one DSA question by slug, such as two-sum, with examples, progress and the user's own note. Give hints before a full solution unless asked."""
    problem = await DsaCatalogService(ctx.db).problem(ctx.user_id, args.slug)
    note = await DsaNoteService(ctx.db).problem_note(ctx.user_id, args.slug)
    return ProblemWithNote(**Problem.model_validate(problem, from_attributes=True).model_dump(), note=note)


def register(registry: Registry) -> None:
    for handler in (list_dsa_patterns, get_dsa_pattern, get_dsa_problem):
        registry.register(handler, "dsa", "read", "dsa:read")
