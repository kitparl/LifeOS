import logging
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging_config import configure_logging
from app.modules.activities.api import router as activities_router
from app.modules.ai.api import router as ai_router
from app.modules.analytics_dashboard.api import router as analytics_dashboard_router
from app.modules.auth.api import router as auth_router
from app.modules.calendar.api import router as calendar_router
from app.modules.communication.api import router as communication_router
from app.modules.dsa.api import router as dsa_router
from app.modules.export.api import router as export_router
from app.modules.files.api import router as files_router
from app.modules.finance.api import router as finance_router
from app.modules.finance.split.api import router as split_router
from app.modules.goals.api import router as goals_router
from app.modules.habits.api import router as habits_router
from app.modules.health.api import router as health_router
from app.modules.integrations.api import router as integrations_router
from app.modules.integrations.garmin.api import router as garmin_router
from app.modules.integrations.mcp.api import router as mcp_router
from app.modules.jobs.api import router as jobs_router
from app.modules.journal.api import router as journal_router
from app.modules.knowledge_notes.api import router as knowledge_notes_router
from app.modules.memory.api import router as memory_router
from app.modules.mood.api import router as mood_router
from app.modules.news.api import router as news_router
from app.modules.notifications.api import router as notifications_router
from app.modules.ocr.api import router as ocr_router
from app.modules.planner.api import router as planner_router
from app.modules.preferences.api import router as preferences_router
from app.modules.qa.api import router as qa_router
from app.modules.routines.api import router as routines_router
from app.modules.running.api import router as running_router
from app.modules.search.api import router as search_router
from app.modules.sticky_notes.api import router as sticky_notes_router
from app.modules.tasks.api import router as tasks_router
from app.modules.timeline.api import router as timeline_router
from app.modules.travel.api import router as travel_router
from app.modules.travel.share_page import router as shared_plan_page_router
from app.modules.users.api import router as users_router
from app.modules.wishlist.api import router as wishlist_router

settings = get_settings()
configure_logging(level=logging.DEBUG if settings.is_development else logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core.schema_bootstrap import apply_schema
    from app.modules.integrations.notifications.subscriber import register_subscribers

    register_subscribers()
    # Serialised across workers — see schema_bootstrap module docstring.
    await apply_schema()

    from app.core.database import async_session_factory
    from app.modules.integrations.garmin.import_service import mark_interrupted_jobs

    await mark_interrupted_jobs(async_session_factory)

    from app.modules.integrations.scheduling.scheduler import (
        load_all_scheduled_jobs,
        shutdown_scheduler,
        start_scheduler,
    )

    scheduler = start_scheduler()
    if mcp_endpoint:
        mcp_endpoint.schedule(scheduler)
    await load_all_scheduled_jobs()

    from app.modules.dsa.runtime import start_judge, stop_judge

    await start_judge(settings)

    polling_started = False
    if settings.telegram_polling_enabled:
        from app.modules.integrations.telegram.polling import start_polling, stop_polling

        start_polling()
        polling_started = True

    try:
        async with mcp_endpoint.run() if mcp_endpoint else nullcontext():
            yield
    finally:
        if polling_started:
            await stop_polling()
        await stop_judge()
        await shutdown_scheduler()


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Map domain errors to the same JSON shape as FastAPI HTTPException."""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count", "X-Total-Amount", "Content-Range", "Accept-Ranges", "Content-Length", "ETag"],
)
mcp_endpoint = None
app.state.mcp_endpoint = None
if settings.mcp_enabled or settings.mcp_config_file:
    from app.modules.integrations.mcp.server import create_endpoint

    mcp_endpoint = create_endpoint(settings.mcp_config_file, user_keys=settings.mcp_enabled, origin=settings.mcp_origin)
    if mcp_endpoint:
        mcp_endpoint.install(app, chatgpt=settings.mcp_enabled)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(habits_router, prefix="/api/v1")
app.include_router(goals_router, prefix="/api/v1")
app.include_router(running_router, prefix="/api/v1")
app.include_router(calendar_router, prefix="/api/v1")
app.include_router(timeline_router, prefix="/api/v1")
app.include_router(routines_router, prefix="/api/v1")
app.include_router(preferences_router, prefix="/api/v1")
app.include_router(journal_router, prefix="/api/v1")
app.include_router(mood_router, prefix="/api/v1")
app.include_router(communication_router, prefix="/api/v1")
app.include_router(qa_router, prefix="/api/v1")
app.include_router(knowledge_notes_router, prefix="/api/v1")
app.include_router(wishlist_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(export_router, prefix="/api/v1")
app.include_router(files_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")
app.include_router(finance_router, prefix="/api/v1")
app.include_router(split_router, prefix="/api/v1")
app.include_router(analytics_dashboard_router, prefix="/api/v1")
app.include_router(memory_router, prefix="/api/v1")
app.include_router(ocr_router, prefix="/api/v1")
# Garmin first: its fixed paths (e.g. /integrations/garmin/sync) must win over /integrations/{conn_id}/sync.
app.include_router(garmin_router, prefix="/api/v1")
app.include_router(mcp_router, prefix="/api/v1")
app.include_router(integrations_router, prefix="/api/v1")
app.include_router(activities_router, prefix="/api/v1")
app.include_router(health_router, prefix="/api/v1")
app.include_router(sticky_notes_router, prefix="/api/v1")
app.include_router(planner_router, prefix="/api/v1")
app.include_router(news_router, prefix="/api/v1")
app.include_router(dsa_router, prefix="/api/v1")
app.include_router(travel_router, prefix="/api/v1")
# Friend planner page (/t/<code>): must be registered before the SPA catch-all below.
app.include_router(shared_plan_page_router)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "env": settings.app_env,
        "production": settings.is_production,
    }


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

# Without an explicit Cache-Control, browsers (notably iOS WebKit, including
# home-screen web apps) apply heuristic freshness and keep serving the previous
# deploy. These entry points must always be revalidated so the service worker
# can discover a new build; hashed bundles stay immutable.
NO_CACHE_FILES = frozenset(
    {
        "index.html",
        "ngsw.json",
        "ngsw-worker.js",
        "safety-worker.js",
        "worker-basic.min.js",
        "manifest.webmanifest",
    }
)
NO_CACHE_HEADERS = {"Cache-Control": "no-cache, no-store, must-revalidate"}
IMMUTABLE_HEADERS = {"Cache-Control": "public, max-age=31536000, immutable"}


def _static_headers(path: Path) -> dict[str, str]:
    # Self-hosted draw.io lives under a versioned path (drawio/<version>/...), so
    # every file in it, including index.html, can be cached forever.
    try:
        if path.relative_to(STATIC_DIR.resolve()).parts[0] == "drawio":
            return IMMUTABLE_HEADERS
    except (ValueError, IndexError):
        pass
    if path.name in NO_CACHE_FILES:
        return NO_CACHE_HEADERS
    # Angular emits content-hashed bundles (e.g. main-A1B2C3D4.js) under production
    # builds; anything else is revalidated to stay safe.
    stem_parts = path.stem.rsplit("-", 1)
    is_hashed = len(stem_parts) == 2 and len(stem_parts[1]) >= 8 and stem_parts[1].isalnum()
    return IMMUTABLE_HEADERS if is_hashed else NO_CACHE_HEADERS


async def spa_files(full_path: str):
    if full_path.startswith(
        ("api/", "mcp/", ".well-known/oauth-protected-resource", ".well-known/oauth-authorization-server")
    ) or full_path in {"health", "mcp"}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    candidate = (STATIC_DIR / full_path).resolve()
    if candidate.is_relative_to(STATIC_DIR.resolve()) and candidate.is_file():
        return FileResponse(candidate, headers=_static_headers(candidate))
    # A missing draw.io file must 404: falling back to the SPA index would load
    # LifeOS inside the editor iframe (e.g. an old client after a version bump).
    is_drawio = Path(full_path).parts[:1] == ("drawio",)
    index = STATIC_DIR / "index.html"
    if not is_drawio and index.is_file():
        if full_path == "connect/chatgpt":
            return FileResponse(
                index,
                headers={
                    **NO_CACHE_HEADERS,
                    "Content-Security-Policy": "frame-ancestors 'none'",
                    "Referrer-Policy": "no-referrer",
                    "X-Frame-Options": "DENY",
                },
            )
        return FileResponse(index, headers=NO_CACHE_HEADERS)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


def _register_spa_routes() -> None:
    if not STATIC_DIR.is_dir():
        return

    @app.get("/")
    async def spa_index():
        return FileResponse(STATIC_DIR / "index.html", headers=NO_CACHE_HEADERS)

    app.get("/{full_path:path}")(spa_files)


_register_spa_routes()
