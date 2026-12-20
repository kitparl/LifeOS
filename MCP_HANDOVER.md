# LifeOS MCP independent review handover

> Historical record of the first implementation. [MCP_REMEDIATION.md](MCP_REMEDIATION.md) describes later changes and takes precedence where they differ.

**Review state** — Implemented and tested locally on `feature/lifeos-mcp`. Disabled by default. No push, merge, provider provisioning or production deployment. Public connector acceptance remains open.

| Revision | Commit |
|---|---|
| Original main checkout | `86bb3a666fbbdfceb3b2c1374cd9d9ff23b828a4` |
| Python 3.10 regression test compatibility | `2a77ce3` |
| Domain service and repository changes | `4a8ffaf` |
| Runtime and tools | `3ee323e` |
| Integration tests and catalog | `13714b7` |
| Final implementation, including engineering rules and runbook | `9ce0346e14a4b280113bc0c5e85546c7453fea0c` |

The following commit adds only this handover. This arrangement makes the implementation hash stable. The original specification was the only untracked input. It remains unchanged in the working directory as `MCP_REQUIREMENT.md`, SHA-256 `552c375f8759c6e83790e43104dae30bbf159ee97b306a97fb4b4eb8aae2239c`. The matrix below preserves its scope for reviewers without that local file. The pre-code plan is in ignored docs/superpowers/lifeos-mcp-plan.md. All decisions needed for review are tracked.

## Review route

```bash
git diff --stat 86bb3a6 9ce0346
git diff 86bb3a6 9ce0346 -- backend/app/modules/tasks backend/app/modules/calendar backend/app/modules/search backend/app/modules/knowledge_notes
git diff 86bb3a6 9ce0346 -- backend/app/main.py backend/app/core backend/app/modules/integrations/mcp
```

Read [repository analysis and ADRs](docs/mcp/architecture.md), [tool permissions and schema fingerprints](docs/mcp/catalog.md), [feature contract and extension example](docs/mcp/README.md) and [operations, security and client setup](docs/mcp/operations.md) alongside these changes. No prior chat, private notes or existing credentials are needed to run the suite.

## Original requirements and delivered scope

| § | Requested outcome | Implementation or remaining evidence |
|---|---|---|
| 1 | Conversational personal productivity with LifeOS authoritative | Explicit action tools, context and assistant guidance. The client interprets conversations. |
| 2 | Repository-wide inventory and risks | Architecture report covers REST, Angular, persistence, privacy, external effects and exclusions. |
| 3 | Compare hosting strategies before development | ADR 1 selects embedded SDK over REST gateway and second process. |
| 4 | Thin service-based adapters | All business writes use existing services. Only MCP audit and receipts use new tables. |
| 5 | Clear module ownership | Split transport, auth, registry, execution, persistence, catalog and domain contributors under integrations/mcp. |
| 6 | Official interoperable protocol | SDK handles initialization, negotiation, tools/list, tools/call and stateless Streamable HTTP. Official client tested locally. |
| 7 | Generic registry and policy | Explicit typed handlers, descriptions, scopes, risks, annotations and operator switches. |
| 8 | Task management | Eight tools, including scope filters, recurrence, tags, deadlines, status, subtask and archive visibility. Owner, participant, history and version checks retained. No assignment or permanent delete tools. |
| 9 | Calendar and Google behavior | Nine tools including availability, free slots, schedule, native cancellation and separate writable Google patch. Native events remain local. |
| 10 | Other domains with privacy controls | Habits, goals, routines, planner, wishlist, sticky notes, knowledge and memory projections. High-risk domains excluded with reasons in inventory. |
| 11 | Cross-domain capabilities | Clock, daily briefing, weekly overview and restricted search. Authorized optional sections only. |
| 12 | Intent and conversation workflow | Client instructions cover ambiguous matches, duplicate candidates, hypothetical ideas, timezone, truthful results and retries. |
| 13 | Authenticated remote access | External OAuth consent and PKCE, protected metadata, introspection, explicit mapping, expiring hashed keys, HTTPS and limits. Provider not provisioned here. |
| 14 | Enforceable privacy and approval | Scope intersection, domains, denylist, opt-in writes, individual sensitive switches and time-bound single-revision cancellation approval. |
| 15 | Consistency and durable retries | Transactional uniqueness, argument fingerprint, encrypted receipt, candidate IDs, version or revision locks. External Google actions cannot join SQL commit. |
| 16 | Audit and operations | Structured event logs, authenticated readiness, correlated audit rows, daily retention and monitoring queries. |
| 17 | Time conventions | UTC storage, offset-aware inputs, profile-local dates, Monday weeks, inclusive all-day end, DST and invalid-date tests. |
| 18 | Mandatory ongoing integration | Shared checklist and pytest gates for registry, schemas, evidence of positive cases and catalog drift. |
| 19 | Async performance and pooling | Existing engine and session factory, one pooled OAuth HTTP client, bounded body, result, query window, rates and execution times. |
| 20 | Evidence before coding | Local analysis-first plan, code references and tracked inventory. |
| 21 | Feature-level decisions | Contributor module registration, documented deferral for sensitive features. |
| 22 | Reusable developer experience | Typed Page, Write, Context, registry and executor. Live wishlist example and worked hypothetical adapter. |
| 23 | Persistent rules | AGENTS.md, CLAUDE.md, project workflow, code-quality guide and PR template reference one checklist. |
| 24 | Existing effects and integrity | Same subscriber, notification outbox, status history and Google services. Mocked external tests and local DB regression evidence below. |
| 25 | Acceptance | Local protocol, authorization, data and app checks passed. External Claude, OpenAI, OAuth, Google, Telegram and VPS acceptance require a separately authorized staging rollout. |
| 26 | Deliverables | Server, catalog, tests, ADRs, extension contract, operator runbook, limitations and complete revision inventory supplied. |
| 27 | Long-lived platform | No fork of business logic or blanket REST export. Maintain the official SDK pin and revisit the runtime before upgrading protocol generation. |

## Architecture and changes to review

Angular's REST service layer and offline state remain unchanged. The FastAPI lifespan already owns schema bootstrap, subscriber registration, APScheduler, optional Telegram polling and the judge. The exact /mcp route shares those resources while keeping bearer authorization independent from login cookies and app JWTs. A REST gateway would require delegated credentials and atomic retry changes across endpoints. A second service importing domain code would duplicate engine capacity, startup and event hooks. The trade-off is shared process availability.

One request creates an authenticated principal and passes it via SDK request state. Discovery filters the explicit manifest. Invocation checks again regardless of SDK tool caching. The executor validates typed input, opens a session, reserves the operation if applicable, checks the local account, calls the domain service, validates output, saves the receipt and audit, and commits before returning. Failed writes roll back. Errors use safe codes and correlation IDs. The existing Google import and Telegram dispatcher remain independent.

**Persistence and configuration.** Schema bootstrap creates mcp_receipts (operation hash, fingerprint, encrypted result, timestamp) and mcp_audit (correlation ID, time index, user, client digest prefix, tool, operation, affected ID, outcome, elapsed milliseconds). No existing data migration. Audit retention defaults to 30 days with daily cleanup while enabled. Failed calls are logged. Receipts have no automatic expiry. Back up the database, private policy and integration encryption key separately. Removing receipts weakens retry protection.

**Dependencies.** Added only mcp==1.30.0 directly in backend/requirements.txt. The isolated 3.10.12 environment resolved 77 packages including httpx-sse, jsonschema, PyJWT, sse-starlette and opentelemetry-api. HTTPX, SQLAlchemy, Pydantic, cryptography, FastAPI and APScheduler already existed. No new frontend dependency. SDK v1 supports the tested 2025-11-25 protocol. SDK v2 and the newer protocol require a planned upgrade beyond Python 3.10.

**Security model.** Set MCP_CONFIG_FILE to a private validated JSON file. OAuth issuer handles consent, S256 PKCE, registration, expiry and revocation. LifeOS verifies introspection over HTTPS, issuer, resource audience, time, access token type, subject and client. Effective scopes are capped by local grants. Optional los_ keys use stored SHA-256 digests and mandatory expiration. Remove grants and restart to revoke locally. Never map by user-supplied email or tool arguments. Preserve exact origin and Host validation, proxy trust, 64 KiB request cap, bounded output, rate limits and six-second authentication and fifteen-second execution budgets. No arbitrary SQL, filesystem access, credential reads, bulk operations or model-controlled approval.

## Tool and permission map

All names below take the `lifeos_` prefix. The [generated catalog](docs/mcp/catalog.md) is normative. Each domain must be enabled. All writes need writes=true and an operation key. Sensitive operations also need the exact full tool name in sensitive_tools.

| Required permissions | Operations |
|---|---|
| tasks:read | list_tasks, search_tasks, get_task, get_task_summary |
| tasks:read + tasks:write | create_task, add_subtask, update_task, complete_task |
| calendar:read | list_events, get_event, get_daily_schedule, check_availability, find_free_slots |
| calendar:read + calendar:write | create_event, update_event |
| Both calendar scopes above + calendar:google_write | update_google_event (sensitive, two-way only) |
| calendar:read + calendar:cancel | cancel_event (destructive, approved native single event only) |
| habits:read / plus habits:write | list_habits / create_habit, check_in_habit |
| goals:read / plus goals:write | list_goals / create_goal |
| routines:read / plus routines:write | list_routines / create_routine |
| planner:read / wishlist:read | list_planner_nodes / list_wishlist |
| notes:read / plus notes:write | list_recent_notes / create_note (both sensitive) |
| knowledge:read / memory:read | search_knowledge / list_memory (both sensitive) |
| context:read | get_local_time |
| context:read + tasks:read | search, with authorized optional habits and wishlist |
| context:read + tasks:read + calendar:read | get_daily_briefing, get_weekly_overview, with separately authorized optional domains |

For future changes use the [feature checklist](docs/mcp/README.md#feature-checklist). Identify record owners, relevant reads and writes, external effects, privacy and consent. Add a typed adapter to tools, register it, exercise positive and negative calls, regenerate the catalog, inspect compatibility and document any exclusion. Never assume a new service or field is safe to expose automatically.

## Actual validation

All backend evidence used an isolated Python 3.10.12 environment with development settings and disposable databases. No production account was accessed.

| Check | Result |
|---|---|
| First full backend regression before new tests were collected | 1,419 passed, 10 failed, 82 skipped. All failures were Python 3.10 test parsers rejecting UTC Z. Updated three test files to normalize Z to +00:00 without changing requests, responses or assertions. |
| Full backend rerun, pytest -q -rs --tb=short --show-capture=no | **1,468 passed, 82 skipped, 0 failed** in 469.04 seconds. Included 39 MCP cases at collection time. Skips were 67 live judge, five opt-in DSA content, nine optional pypdf and one LibreOffice. One OpenTelemetry deprecation warning and a pytest-asyncio loop scope configuration notice. |
| Final pytest -q app/tests/test_mcp | **41 passed** on SQLite, including two cases added after full-suite collection for concurrent principals and chunked body limits. |
| Same 41 cases on PostgreSQL | **41 passed** in 41.79 seconds on disposable local PostgreSQL 18.7 via asyncpg. A temporary pytest fixture override created an isolated database per test in a loopback-only container. Container stopped after testing. This override is outside the repository. The normal fixture uses SQLite. |
| SDK and security | Real Python ClientSession over HTTPX ASGI transport initialized, listed and called tools with a test key. OAuth introspection, Google Calendar HTTP and Telegram delivery boundaries were isolated. Real subscriber and outbox rows, stale edits, rollback, scope filtering, cancellation, replay after access loss, rate, host, origin and size rejection covered. |
| Startup smoke | Real app lifespan with synthetic production settings and temporary SQLite. Schema, scheduler, /health, protected /mcp/ready, discovery of four task reads and clean shutdown passed. |
| Static checks | Ruff app check and MCP format check passed. uv pip check reported all 77 packages compatible. Regeneration produced no catalog diff. Sample policy and local documentation links checked. |
| Frontend on local Node 22.15.0 | npm run lint passed. npm run test:ci passed all 866. npm run build passed with NG8102/NG8107, initial bundle and component style budgets and skipped selector warnings. Karma needed permission to bind its local port and the successful build used two workers. Production Node 25.9.0 was not exercised. |

To reproduce, follow runProject.md with an isolated backend venv, ENV=dev, a disposable database and no live integrations. Run the commands in docs/mcp/README.md and frontend checks from code-quality.md. For PostgreSQL repetition, supply a fresh empty disposable database per test through test_database_url. Never repoint fixtures at an existing installation.

## Deployment, troubleshooting and independent review priorities

1. Read [operations.md](docs/mcp/operations.md) before rollout. Verify backups, test the sample's replacement policy privately, bootstrap schema and keep the existing systemd service on loopback behind HTTPS Caddy. Use one worker. The repository deploy script pulls main. No deployment is authorized by this handover.
2. Verify protected metadata, a 401 challenge, readiness with a mapped user, minimal discovery, denial and revocation. Configure the exact /mcp URL in Claude with a registered connector or supported bearer key. Verify actual provider claims and returned scopes. Test ChatGPT separately with its displayed callback and registration method. No live authorization flow, TLS proxy, systemd host or external assistant was tested.
3. Review identity isolation and credential lifecycle first. Test OAuth grant changes across reconnects, permission removal and role changes. Scopes and tool switches must apply independently to aggregate sections. Read projections can contain sensitive user-authored content. Check new schema fields and prompt-injection guidance.
4. Review database lock ordering, credential rotation and recovery. Receipts survive restarts. A different key can create a distinct record. Duplicate candidates are heuristic. A replay after an assignment closes can be denied. Existing UI edits without a supplied version can still overwrite newer data.
5. Review Google failure windows carefully. The provider may accept a PATCH before a local commit fails. Reconcile through normal sync and reread before retrying. No upstream ETag or distributed transaction was added. Native creation never implies a Google push. Telegram outbox acceptance never guarantees delivery. No live vendor message was sent.
6. Load-test representative calendars, large task hierarchies and log retention on staging. In-memory limits are per worker. Some existing services materialize results before paging. Availability is bounded to visible calendars. Full data recovery requires backups. Keep finance, health, private journals, travel, files, administration, vendor management and code execution excluded.
7. On failures inspect structured mcp_auth, mcp_limit and mcp_call events by outcome and correlation ID. Check 403 host/origin, 413 size, 429 limits and 503 issuer, startup and DB availability. To disable, block at the edge, revoke access, clear MCP_CONFIG_FILE and restart. Preserve tables and encryption keys for recovery.

## Complete file inventory

The implementation diff covers 48 paths. The final documentation-only commit adds `MCP_HANDOVER.md`. A means added and M means modified.

```text
M	.agents/skills/lifeos-feature-workflow/SKILL.md
A	.github/pull_request_template.md
M	AGENTS.md
M	CLAUDE.md
M	README.md
M	backend/.env.example
M	backend/app/core/config.py
M	backend/app/core/logging_config.py
M	backend/app/core/schema_bootstrap.py
M	backend/app/main.py
M	backend/app/modules/calendar/repository.py
M	backend/app/modules/calendar/service.py
A	backend/app/modules/integrations/mcp/__init__.py
A	backend/app/modules/integrations/mcp/auth.py
A	backend/app/modules/integrations/mcp/catalog.py
A	backend/app/modules/integrations/mcp/config.py
A	backend/app/modules/integrations/mcp/execution.py
A	backend/app/modules/integrations/mcp/models.py
A	backend/app/modules/integrations/mcp/registry.py
A	backend/app/modules/integrations/mcp/server.py
A	backend/app/modules/integrations/mcp/tools/__init__.py
A	backend/app/modules/integrations/mcp/tools/calendar.py
A	backend/app/modules/integrations/mcp/tools/context.py
A	backend/app/modules/integrations/mcp/tools/dates.py
A	backend/app/modules/integrations/mcp/tools/notes.py
A	backend/app/modules/integrations/mcp/tools/productivity.py
A	backend/app/modules/integrations/mcp/tools/tasks.py
M	backend/app/modules/knowledge_notes/service.py
M	backend/app/modules/search/service.py
M	backend/app/modules/tasks/assignment_service.py
M	backend/app/modules/tasks/repository.py
M	backend/app/modules/tasks/service.py
M	backend/app/tests/test_integrations_freenewsapi.py
A	backend/app/tests/test_mcp/__init__.py
A	backend/app/tests/test_mcp/conftest.py
A	backend/app/tests/test_mcp/test_calendar.py
A	backend/app/tests/test_mcp/test_contract.py
A	backend/app/tests/test_mcp/test_productivity.py
A	backend/app/tests/test_mcp/test_tasks.py
A	backend/app/tests/test_mcp/test_transport.py
M	backend/app/tests/test_news_saved.py
M	backend/app/tests/test_split_bills.py
M	backend/requirements.txt
M	code-quality.md
A	docs/mcp/README.md
A	docs/mcp/architecture.md
A	docs/mcp/catalog.md
A	docs/mcp/operations.md
A	MCP_HANDOVER.md
```
