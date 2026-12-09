"""DSA API schemas. All input bounds live here (SECURITY-05)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.dsa.judge.compare import CompareMode
from app.modules.dsa.judge.languages import LanguageId

Difficulty = Literal["easy", "medium", "hard"]
ProblemStatus = Literal["draft", "published"]
ProgressStatus = Literal["not_started", "attempted", "solved"]
JobStatus = Literal["pending", "running", "done", "error"]
TestKind = Literal["example", "edge", "random", "manual"]

MAX_CODE_CHARS = 64 * 1024
MAX_NOTE_CHARS = 100_000
MAX_RUN_CASES = 6
# Room for a failed hidden test copied into Run (generated inputs reach ~60 KB).
MAX_RUN_INPUT_BYTES = 64 * 1024
MAX_STATEMENT_CHARS = 50_000
MAX_TEST_JSON_BYTES = 256 * 1024


def _json_size(value: object) -> int:
    return len(json.dumps(value, separators=(",", ":")))


# ---------------------------------------------------------------- catalog (read)


class DsaMe(BaseModel):
    can_edit: bool


class PatternSummary(BaseModel):
    slug: str
    number: int
    name: str
    description: str
    week: int
    total: int
    solved: int
    attempted: int


class LeetCodeLink(BaseModel, frozen=True):
    url: str
    related: bool


class ProblemProgress(BaseModel):
    progress: ProgressStatus
    solved_elsewhere: bool = False


class SolvedElsewhereWrite(BaseModel):
    done: bool


class ProblemRow(ProblemProgress):
    slug: str
    title: str
    difficulty: Difficulty
    tags: list[str]
    is_variant: bool
    status: ProblemStatus
    leetcode: LeetCodeLink | None = None


class PatternDetail(PatternSummary):
    problems: list[ProblemRow]


class SampleCase(BaseModel):
    input: Any
    expected: Any
    explanation: str | None = None


class ProblemDetail(ProblemProgress):
    slug: str
    title: str
    difficulty: Difficulty
    tags: list[str]
    is_variant: bool
    status: ProblemStatus
    pattern_slug: str
    pattern_name: str
    statement: str
    constraints: str
    signature: dict | None
    time_limit_ms: int
    memory_limit_mb: int
    samples: list[SampleCase]
    starter_code: dict[str, str]
    languages: list[LanguageId]
    leetcode: LeetCodeLink | None = None


# ---------------------------------------------------------------- run / submit


class SubmitRequest(BaseModel):
    language: LanguageId
    code: str = Field(min_length=1, max_length=MAX_CODE_CHARS)


class RunRequest(SubmitRequest):
    """Run executes exactly these test inputs; ones equal to an example are checked against its output."""

    inputs: list[Any] = Field(min_length=1, max_length=MAX_RUN_CASES)

    @field_validator("inputs")
    @classmethod
    def _bounded(cls, values: list[Any]) -> list[Any]:
        for value in values:
            if _json_size(value) > MAX_RUN_INPUT_BYTES:
                raise ValueError(f"each test case must be at most {MAX_RUN_INPUT_BYTES} bytes of JSON")
        return values


class JobAccepted(BaseModel):
    id: str
    status: JobStatus


class RunCaseResult(BaseModel):
    index: int
    input: Any
    expected: Any | None
    actual: Any | None
    passed: bool | None
    ms: float | None
    error: str | None
    is_custom: bool
    # Set when a custom case could not be checked against the reference solution.
    unchecked_reason: str | None = None


class RunResult(BaseModel):
    id: str
    status: JobStatus
    verdict: str | None = None
    message: str | None = None
    # 1-based; may point at a case with no entry in `cases` (the program was stopped on it).
    failed_case: int | None = None
    cases: list[RunCaseResult] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""


class SubmissionSummary(BaseModel):
    id: str
    language: LanguageId
    status: JobStatus
    verdict: str | None
    passed: int
    total: int
    runtime_ms: int | None
    memory_kb: int | None
    created_at: datetime


class FailedTest(BaseModel):
    """The first failing test of a submission (a snapshot taken when it was judged)."""

    input: Any
    expected: Any
    actual: Any | None
    error: str | None
    # False when the program stopped on this test before producing a result (see `message`).
    answered: bool
    is_sample: bool


class SubmissionDetail(SubmissionSummary):
    problem_slug: str
    code: str
    failed_case: int | None
    failed_test: FailedTest | None
    message: str | None


class SubmissionPage(BaseModel):
    items: list[SubmissionSummary]
    total: int


# ---------------------------------------------------------------- admin


class AdminTestCase(BaseModel):
    id: str
    position: int
    input: Any
    expected: Any
    is_sample: bool
    kind: TestKind
    explanation: str | None


class AdminProblemDetail(ProblemDetail):
    compare_mode: CompareMode
    checker: str | None
    edited_in_ui: bool
    tests: list[AdminTestCase]


class ProblemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    difficulty: Difficulty | None = None
    tags: list[str] | None = Field(default=None, max_length=10)
    is_variant: bool | None = None
    status: ProblemStatus | None = None
    statement: str | None = Field(default=None, max_length=MAX_STATEMENT_CHARS)
    constraints: str | None = Field(default=None, max_length=MAX_STATEMENT_CHARS)
    signature: dict | None = None
    compare_mode: CompareMode | None = None
    checker: str | None = Field(default=None, max_length=60)
    time_limit_ms: int | None = Field(default=None, ge=100, le=5000)
    memory_limit_mb: int | None = Field(default=None, ge=32, le=512)

    @field_validator("tags")
    @classmethod
    def _tag_bounds(cls, tags: list[str] | None) -> list[str] | None:
        if tags is not None and any(not t or len(t) > 30 for t in tags):
            raise ValueError("tags must be 1-30 characters")
        return tags


class CaseWrite(BaseModel):
    input: Any
    expected: Any
    is_sample: bool = False
    explanation: str | None = Field(default=None, max_length=2000)
    position: int | None = Field(default=None, ge=0, le=10_000)

    @model_validator(mode="after")
    def _bounded(self) -> CaseWrite:
        if _json_size(self.input) + _json_size(self.expected) > MAX_TEST_JSON_BYTES:
            raise ValueError(f"a test case must be at most {MAX_TEST_JSON_BYTES} bytes of JSON")
        return self


class Note(BaseModel):
    """A user's note on a pattern or problem; empty content and no `updated_at` when none was written."""

    content: str
    updated_at: datetime | None = None


class NoteWrite(BaseModel):
    content: str = Field(max_length=MAX_NOTE_CHARS)
