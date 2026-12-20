# Repository analysis and architecture decisions

Reviewed at base `86bb3a666fbbdfceb3b2c1374cd9d9ff23b828a4`. Paths below are relative to backend/app unless otherwise marked. The development plan lives locally under docs/superpowers. The [catalog](catalog.md) is the precise exposure boundary.

## System map

- [main.py](../../backend/app/main.py) registers REST under /api/v1, the public travel page, health and a production SPA catch-all. Lifespan imports subscribers, serializes schema setup, recovers Garmin jobs, starts APScheduler, DSA and optional Telegram polling. MCP has exact routes before SPA fallback. It uses the same lifespan and shuts down before those workers.
- [core/database.py](../../backend/app/core/database.py) owns an async engine and session factory. REST commits in get_db after yielding. MCP needs committed success before a reply, so executor owns its own session from that factory. Domain errors derive from core/exceptions.py. core/schema_bootstrap.py imports ORM definitions for both the CLI and runtime. No Alembic or new database.
- core/deps.py checks LifeOS JWTs and loads auth/models.py User. Refresh sessions, admin registration gate, Google login and Google Calendar credentials are separate concerns. The single-person product description does not remove multi-user permissions.
- frontend/src/app/app.routes.ts and app.config.ts provide the Angular shell, feature routes, HTTP auth and offline interceptors and service worker. Feature services call REST. Browser-only state and unsent offline edits are unavailable to MCP. No change to routes, interceptors, UI, caches or synchronization. Server responses reflect committed LifeOS records.
- scripts/deploy.sh installs backend/requirements.txt, bootstraps schema, restarts systemd, reloads Caddy and checks health. It pulls main. infra/docker-compose.yml supplies development infrastructure including Postgres, Redis and the optional judge. Production uses the current application process. No new container or scheduler.
- app/tests/conftest.py provides isolated SQLAlchemy sessions, ASGI clients and fake vendors. The existing quality gates are in code-quality.md. tests/test_mcp extends pytest without a second test runner.

## Feature inventory and exposure decisions

Each path below is under modules/. Unless noted, API routes in api.py call service.py with a user ID and persistence lives in repository.py and models.py. The table includes intentionally excluded capabilities. A missing scope cannot be bypassed through aggregate results.

| Modules and evidence | Existing operations, authorization and effects | MCP boundary and rationale |
|---|---|---|
| tasks/service.py, permissions.py, assignment_service.py, status_service.py | Owned, assigned and watched tasks, CRUD, status, activities, tags, history, assignment, archive. Creation self-assigns by default and emits events. | Read and versioned productivity writes. No reassignment, watcher changes, archive mutation or deletion. Preserve app role checks. Added due ranges, candidate lookup, versioned completion and PostgreSQL row locks. |
| calendar/service.py, sync_service.py, routines/service.py | Owner calendar CRUD, recurrence expansion, routine overlays, linked event reverse propagation. Deletion can also delete a race. | Visible native and Google events and explicitly authorized routine blocks. Filter other mirrors before returning records, counts or busy ranges. Native writes, separately authorized Google edits, and narrowly approved native cancellation. No mirror edits, immutable edits, virtual occurrence mutation or Google delete. |
| integrations/google_calendar/{sync_service,mapping,client}.py | Per-user encrypted refresh credentials and direction. Import upserts by source and removes disappeared events within the sync window. Google edits push before local update. | No new sync loop. Reuse CalendarService. Never expose provider tokens. Source IDs omitted from calendar DTOs. Review write-back and remote races below. |
| habits, goals, routines | Owner CRUD, period stats and unique habit/date logs, checklist progress, linked references and scheduled blocks. Habit creation emits notifications. | Bounded lists, creation and today check-in. Summaries exclude linked entities. Routine creation uses profile zone and unlinked blocks. No destructive edits, reward claims or bulk backfill. |
| sticky_notes, knowledge_notes/service.py, integrations/github/sync_service.py | Owner text, tags, archives, inline files and optional repository export. Some reads trigger retention cleanup. | Sensitive sticky capture/recent and knowledge snippet search only. Skip knowledge purge on MCP read and avoid sticky reads that purge. No GitHub writes, document handling or deletion. |
| planner, wishlist | Diagram tree CRUD, revision preconditions and item CRUD with photos. | Read tree metadata and wish summaries. Exclude raw diagrams, photos and attachment links. |
| search/service.py, timeline, analytics_dashboard, reports, integrations/reports | User keyword and semantic search, timeline, analytics and reviews mix sensitive sources. | Filter keyword source functions before counts and pagination. Compose bounded briefing and week from authorized services. No unrestricted timeline or report. |
| memory, ai/{service,indexer,gateway}.py, integrations/ai | User memory CRUD, indexing, retrieval, model calls and task parsing can include private sources or cost money. | Sensitive read-only memory opt-in. No AI recursion, indexing, vendor calls or assistant-managed memory writes. |
| journal, mood, qa | Owner entries, stats, private reflections, history, restoration and purge. | Excluded. Private free text and deletion history need separate consent and projection design. |
| running, activities, health, integrations/garmin | Owner race and run CRUD, measurements, activity series, imports, device credentials and race calendar mirrors. | Excluded including race mirrors. Biometric and location data, device sync and cross-module deletion risk. |
| finance including split | Owner budgets, loans, transactions, generated recurring entries and settlements. Split uses shared codes and participant secrets. | Excluded including reads. Financial records, third-party data, payment and shared membership rules need a distinct review. |
| travel/api and services | Trips, maps, journals, images, sharing, export, calendars and vendor quotas. | Excluded including calendar mirrors. Location, public links and external billing. |
| communication and vocabulary | Writing/speaking CRUD, AI feedback, vocabulary sets, games, imported and personal material. | Excluded. Review private work samples, vendor calls and learning-state changes before adding a progress-only projection. |
| files, ocr, export, integrations/github | Private/public storage, signed downloads, processing, backups and external exports. | Excluded. No filesystem, binary, raw exports, attachment tokens or external publishing. |
| notifications, integrations/{telegram,notifications,scheduling} | Settings, in-app state, webhook, polling, reports, reminders, Telegram delivery and outbox. | Only existing domain effects. No direct sends or bot controls. Reminder behavior stays with scheduler preferences. No standalone task reminder field exists in TaskCreate. |
| news, integrations/{wordnik,freenewsapi}, dsa | Saved articles, proxy quotas, vendor keys, global coding catalog, admin changes and judge. | Excluded. Network, quota, privilege and code execution risk. |
| users, auth, preferences, integrations/api.py | Profile, sessions, account search, admin and encrypted provider configurations. | Only profile-local clock and identity resolution. No user directory, arbitrary settings, secrets or configuration tools. |
| Frontend developer/explore, PWA and offline features | Local tools, guest navigation, local favorites and offline queues. | Excluded. No authoritative domain service for browser-only state. |

## ADR 1. Keep one service boundary

| Criterion | Embedded SDK, selected | Separate REST gateway | Separate process importing services |
|---|---|---|---|
| Service reuse, transactions, events | Same services, session, event bus and receipt transaction | Additional REST auth delegation, serialization, latency and idempotency changes across routes | Same code but duplicate pool and subscriber setup |
| Authentication and isolation | Independent bearer boundary inside existing failure domain | Separate process and trust boundary, extra internal credentials | Separate network boundary with full DB access |
| Google and jobs | Same push ordering, outbox hook, periodic sync and scheduler | Existing API preserves effects but gateway cannot atomically record commits | Must avoid duplicated jobs and missed after-commit hooks |
| Runtime, deployment and maintenance | Python 3.10.12 tested with official SDK 1.30.0, one release and no new worker | Independent runtime upgrades and fault containment, second service and contracts | Independent runtime, duplicated dependencies and lifecycle |
| Extension | Typed adapters register explicitly | Repeated translation and REST exposure decisions | Same adapters possible with separate lifecycle work |

The [official SDK maintenance policy](https://github.com/modelcontextprotocol/python-sdk/blob/main/SECURITY.md) supports the newest 1.x for security and critical fixes. SDK 2 requires [Python 3.11+](https://pypi.org/project/mcp/). This implementation uses the [v1 SDK](https://py.sdk.modelcontextprotocol.io/v1/) and its [2025-11-25 Streamable HTTP contract](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports). It does not implement the newer [2026-07-28 binding](https://modelcontextprotocol.io/specification/latest/basic/transports). Review SDK and client compatibility before a controlled runtime upgrade. No hand-written JSON-RPC engine, standalone SSE stream, resources, autonomous tasks or client-specific prompts are needed.

## ADR 2. Delegate issuance and keep the resource boundary narrow

The [MCP authorization specification](https://modelcontextprotocol.io/specification/latest/basic/authorization) separates authorization server and resource server. Use an external OAuth provider with PKCE, consent and [authenticated token introspection](https://www.rfc-editor.org/rfc/rfc7662). Each accepted subject and client pair maps to exactly one local user. Intersect provider scopes with operator grants. Optional expiring random keys support clients with bearer headers. A local OAuth issuer would add registration, revocation, rotation and consent infrastructure to maintain. No shared browser session, admin token or vendor credential authorizes MCP.

## ADR 3. One registry, explicit adapters and durable transactions

```text
HTTPS → Caddy → FastAPI exact route → transport checks → authenticated principal
  → SDK session manager → list or call → registry policy → typed validation
  → async session → write reservation → service → repository and event subscribers
  → typed result + encrypted receipt + audit → commit → SDK result
```

- modules/integrations/mcp/server.py owns the HTTP boundary, readiness, shared HTTPX client and SDK manager. The SDK carries the principal on the request. A cached tool definition never grants access. Authentication precedes initialization, discovery and invocation.
- config.py validates operator policy. auth.py resolves a principal. registry.py derives input and output JSON schemas from type hints and builds annotations. tools/__init__.py lists contributors. tools/tasks.py, calendar.py, productivity.py, notes.py and context.py contain adapters. tools/dates.py uses existing timezone helpers. catalog.py generates the review table.
- execution.py validates input, scopes and result, translates errors, times calls and records outcomes. models.py adds mcp_receipts and mcp_audit. A receipt key hashes user, client, subject, tool and operation key. The fingerprint covers the normalized submitted fields including explicit nulls. Same key with different arguments conflicts. A colliding insert waits, rolls back the failed insert, reads the committed receipt and rechecks mutable task access. Keep API-key client labels unique. After an assignment closes, a former assignee may receive not_found on replay.
- The first insert obtains the SQLite writer lock. PostgreSQL also serializes MCP writes per user and locks affected task/calendar rows for edits. UI callers without version preconditions retain their prior semantics. Independent activity, sync or UI writers can change a record after an MCP commit. Different keys are distinct operations. Candidate checks catch up to five active same-title task siblings or same-title events at the same instant. They cannot infer semantic equivalence. Never silently merge.
- The existing event bus runs subscribers sequentially in the transaction. integrations/notifications/subscriber.py writes pending_notifications and applicable in-app rows. integrations/scheduling/scheduler.py nudges dispatch after commit and drains periodically. Handler failures remain best-effort. An accepted write does not guarantee message delivery.
- Native events stay local. For a writable Google import, a successful Google PATCH occurs before local persistence. A timeout or DB failure after remote acceptance is an uncertain outcome. No distributed transaction, upstream ETag or guaranteed exactly-once remote delivery exists. Reconcile via existing Google sync and reread before a retry. Imports use calendar/sync_service.py directly, avoiding push loops. Google remains authoritative for later imported changes. No blind replay of failed external patches.

## Risks and maintenance

A compromised connector can use every granted permission. Restrict owners, use separate clients, short expiry, trusted TLS and consent. Treat retrieved text as untrusted even if it comes from a trusted user. Human approval for native cancellation is an operator-only policy edit bound to client, user, ID, revision and expiry. A model flag cannot authorize it. The same application process handles all routes. Rate limits are per process and the service shares DB capacity. Calendar expansion, task subtask loading, habit log calculations and planner tree retrieval can materialize more than a returned page. Measure on representative data before raising limits. No second queue, distributed cache or migration framework was introduced. See the [runbook](operations.md) for rollout, monitoring and incident response.
