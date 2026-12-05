"""Process-wide judge queue lifecycle (started from the app lifespan only when the judge is configured)."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from app.core.config import Settings
from app.core.database import async_session_factory
from app.core.timezone import utc_now
from app.modules.dsa.judge.client import GoJudgeClient
from app.modules.dsa.judge.queue import RUN_TTL_SECONDS, JudgeQueue, RunJob
from app.modules.dsa.judge.runner import Runner
from app.modules.dsa.service import run_result
from app.modules.dsa.worker import JudgeWorker

logger = logging.getLogger(__name__)

_queue: JudgeQueue | None = None
_recovery_task: asyncio.Task | None = None


def current_queue() -> JudgeQueue | None:
    return _queue


def install_queue(queue: JudgeQueue | None) -> None:
    """Set (or clear) the active queue; used by start_judge and by tests."""
    global _queue
    _queue = queue


def build_queue(worker: JudgeWorker, concurrency: int) -> JudgeQueue:
    async def judge_and_publish(job: RunJob) -> None:
        job.status = "running"
        await worker.publish_run(job, values={"result": run_result(job).model_dump(mode="json")})
        try:
            await worker.judge_run(job)
        except Exception:
            job.status = "error"
            logger.exception("Could not finish run %s", job.id)
        await worker.publish_run(job, values={
            "result": run_result(job).model_dump(mode="json"),
            "active_user_id": None,
            "expires_at": utc_now() + timedelta(seconds=RUN_TTL_SECONDS),
        })

    return JudgeQueue(concurrency, worker.judge_submission, judge_and_publish, worker.load_unfinished)


async def _recover_submissions(queue: JudgeQueue) -> None:
    while True:
        await asyncio.sleep(30)
        try:
            await queue.enqueue_unfinished()
        except Exception:
            logger.exception("Could not recover DSA submissions")


async def start_judge(settings: Settings) -> None:
    global _recovery_task
    if not settings.dsa_judge_url.strip():
        logger.info("dsa: DSA_JUDGE_URL not set; Run/Submit are disabled")
        return
    client = GoJudgeClient(settings.dsa_judge_url, settings.dsa_judge_token, settings.dsa_judge_timeout_seconds)
    queue = build_queue(JudgeWorker(async_session_factory, Runner(client)), settings.dsa_judge_concurrency)
    await queue.start()
    install_queue(queue)
    _recovery_task = asyncio.create_task(_recover_submissions(queue), name="dsa-submission-recovery")


async def stop_judge() -> None:
    global _recovery_task
    if _recovery_task is not None:
        _recovery_task.cancel()
        await asyncio.gather(_recovery_task, return_exceptions=True)
        _recovery_task = None
    queue = current_queue()
    if queue is not None:
        await queue.stop()
        install_queue(None)
