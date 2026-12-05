"""Process-local execution queue for persisted submissions and short-lived Run jobs.

Submission leases and Run poll results are kept in the database by the worker.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal

from app.modules.dsa.judge.runner import Limits
from app.modules.dsa.judge.verdict import Grading, JudgeOutcome

logger = logging.getLogger(__name__)

RUN_TTL_SECONDS = 600


@dataclass
class RunJob:
    user_id: str
    language: str
    code: str
    spec: dict
    grading: Grading
    limits: Limits
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: Literal["pending", "running", "done", "error"] = "pending"
    outcome: JudgeOutcome | None = None
    created_at: float = field(default_factory=time.monotonic)
    slug: str = ""
    # Per case: True when the input is not an example (its expected output comes from the reference).
    custom: list[bool] = field(default_factory=list)
    # Case index -> why a custom case could not be checked.
    unchecked: dict[int, str] = field(default_factory=dict)

    @property
    def finished(self) -> bool:
        return self.status in ("done", "error")


SubmissionHandler = Callable[[str], Awaitable[None]]
RunHandler = Callable[[RunJob], Awaitable[None]]
UnfinishedLoader = Callable[[], Awaitable[list[str]]]


class JudgeQueue:
    def __init__(
        self,
        concurrency: int,
        handle_submission: SubmissionHandler,
        handle_run: RunHandler,
        load_unfinished: UnfinishedLoader,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._concurrency = concurrency
        self._handle_submission = handle_submission
        self._handle_run = handle_run
        self._load_unfinished = load_unfinished
        self._clock = clock
        self._queue: asyncio.Queue[tuple[str, str | RunJob]] = asyncio.Queue()
        self._workers: list[asyncio.Task] = []
        self._runs: dict[str, RunJob] = {}
        self._submission_ids: set[str] = set()

    async def enqueue_unfinished(self) -> None:
        for submission_id in await self._load_unfinished():
            self.enqueue_submission(submission_id)

    async def start(self) -> None:
        await self.enqueue_unfinished()
        self._workers = [asyncio.create_task(self._work(), name=f"dsa-judge-{i}") for i in range(self._concurrency)]

    async def stop(self) -> None:
        for task in self._workers:
            task.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers = []

    async def drain(self) -> None:
        """Wait until every queued job is processed (tests)."""
        await self._queue.join()

    def enqueue_submission(self, submission_id: str) -> None:
        if submission_id not in self._submission_ids:
            self._submission_ids.add(submission_id)
            self._queue.put_nowait(("submission", submission_id))

    def enqueue_run(self, job: RunJob) -> None:
        self._purge_expired()
        self._runs[job.id] = job
        self._queue.put_nowait(("run", job))

    def get_run(self, user_id: str, run_id: str) -> RunJob | None:
        job = self._runs.get(run_id)
        return job if job is not None and job.user_id == user_id else None

    def has_active_run(self, user_id: str) -> bool:
        return any(j.user_id == user_id and not j.finished for j in self._runs.values())

    def _purge_expired(self) -> None:
        cutoff = self._clock() - RUN_TTL_SECONDS
        for run_id in [k for k, j in self._runs.items() if j.finished and j.created_at < cutoff]:
            del self._runs[run_id]

    async def _work(self) -> None:
        while True:
            kind, payload = await self._queue.get()
            try:
                if kind == "submission":
                    await self._handle_submission(payload)  # type: ignore[arg-type]
                else:
                    await self._handle_run(payload)  # type: ignore[arg-type]
            except asyncio.CancelledError:
                raise
            except Exception:
                # Handlers record failures themselves; this only guards the worker loop.
                logger.exception("dsa judge job failed (%s)", kind)
            finally:
                if isinstance(payload, str):
                    self._submission_ids.discard(payload)
                self._queue.task_done()
