# ROLE

Act as a Principal Software Architect, Senior Backend
Engineer, MCP Integration Specialist, Security Engineer,
and DevOps Engineer.

You are working on my existing LifeOS application.

Repository:
https://github.com/kitparl/LifeOS

Your responsibility is to design, implement, test,
document, and prepare a production-grade, extensible
Model Context Protocol (MCP) server for LifeOS.

Do not build a temporary proof of concept. Build a
maintainable, secure, long-term integration platform.

# 1. PRODUCT VISION

LifeOS is my self-hosted personal productivity and
life-management operating system.

I want external AI assistants to interact with LifeOS
naturally through conversational interfaces.

For example, when I discuss my plans, commitments,
deadlines, ideas, habits, or appointments with an AI,
it should be able to:

- Retrieve relevant personal context.
- Understand actionable commitments.
- Create and update tasks.
- Manage calendar events.
- Retrieve my schedule and pending commitments.
- Manage supported habits, goals, routines, and notes.
- Record information when explicitly authorized.
- Provide personalized recommendations.
- Help me organize and plan my day.
- Prevent duplicate entries.
- Report successful or unsuccessful actions accurately.

The immediate integration target is Claude through
its remote MCP connector.

However, the implementation must remain compatible
with standard MCP clients, including ChatGPT, Codex,
Claude Code, and future AI assistants, subject to
their respective client capabilities and permissions.

LifeOS must remain the authoritative system of record.

# 2. MANDATORY REPOSITORY ANALYSIS

DO NOT immediately start writing implementation code.

First perform a comprehensive, repository-wide
architecture and codebase analysis.

Read all applicable repository instructions,
including AGENTS.md, CLAUDE.md, README.md,
code-quality.md, runProject.md, and other available
architecture and deployment documentation.

Inspect the actual code, not only documentation.

Understand:

- Backend architecture and module boundaries.
- Frontend architecture.
- Existing REST APIs and application services.
- Database models, schemas, and relationships.
- Authentication and authorization.
- User ownership and task collaboration permissions.
- Service and repository patterns.
- Database transaction management.
- Background jobs and scheduling.
- Domain events and notification subscribers.
- Google Calendar two-way synchronization.
- Telegram bot and integration architecture.
- Existing AI and memory capabilities.
- Search functionality.
- Error handling and logging.
- Timezone and date-handling conventions.
- Existing tests and quality gates.
- Production deployment and infrastructure.

The currently observed stack includes Angular,
FastAPI, asynchronous SQLAlchemy, Pydantic,
PostgreSQL, SQLite, APScheduler, Caddy, and systemd.

The existing production Python runtime is documented
as Python 3.10. Verify this before selecting packages.

These observations are starting context only.
The actual current codebase is the source of truth.

Build a feature inventory and map each feature to:

1. Existing services and APIs.
2. Supported read operations.
3. Supported write operations.
4. Permissions and ownership constraints.
5. External side effects and integrations.
6. Potential MCP tools.
7. Necessary architectural improvements.
8. Security and privacy risks.

Identify reusable components, duplication, technical
debt, and limitations that may affect MCP integration.

# 3. ANALYSIS-FIRST SYSTEM DESIGN

After completing repository analysis, produce an
architecture and implementation plan before coding.

Compare the following approaches:

A. Mount an MCP application within the existing
   FastAPI application.

B. Run a separate MCP gateway service that calls
   authorized LifeOS APIs.

C. Use another architecture if the actual codebase
   provides strong reasons to do so.

Evaluate each approach against:

- Code reuse.
- Complexity and maintainability.
- Authentication and authorization.
- Database transaction consistency.
- Event propagation.
- Google synchronization.
- Background job lifecycle.
- Security boundaries.
- Performance.
- Independent deployment and failure isolation.
- Python runtime and dependency compatibility.
- Long-term extensibility.

Choose the best approach based on actual repository
evidence, and document why it was selected.

Do not blindly follow architectural suggestions in
this prompt when the actual code supports a better
solution.

Document important decisions using lightweight
Architecture Decision Records (ADRs).

Identify necessary refactoring before implementation.

Make relevant improvements where justified, but avoid
unrelated rewrites and unnecessary abstractions.

Preserve existing application behavior.

# 4. ARCHITECTURAL PRINCIPLES

The MCP server must be a thin integration layer over
LifeOS business capabilities.

Use a clear separation between:

- MCP protocol and transport.
- Authentication and authorization.
- Tool registration and discovery.
- Input and output schemas.
- Domain adapters.
- Existing application services.
- Persistence and integration infrastructure.

Reuse existing business logic.

Do not create duplicate task, calendar, habit, or
other domain-specific business logic inside MCP tools.

Do not bypass service-level authorization by writing
directly to database tables.

Do not introduce a second source of truth.

Follow:

- SOLID principles where appropriate.
- DRY and KISS principles.
- Dependency inversion.
- Separation of concerns.
- Explicit module boundaries.
- Strong typing.
- Composition over unnecessary inheritance.
- Testable and reusable components.

Favor straightforward, understandable code over
over-engineered enterprise abstractions.

# 5. PROPOSED MODULE ORGANIZATION

Consider an integration package such as:

backend/app/modules/integrations/mcp/
    __init__.py
    server.py
    config.py
    registry.py
    context.py
    auth/
    policy/
    middleware/
    schemas/
    errors.py
    audit.py
    idempotency.py
    tools/
        tasks.py
        calendar.py
        habits.py
        goals.py
        routines.py
        notes.py
        planner.py
        memory.py
        context.py

This is illustrative, not a mandatory file structure.

Adapt the structure to existing repository
conventions. Create files only when they have a
clear responsibility.

Adding a new domain integration should require
minimal boilerplate and should not require changes
throughout the entire server.

# 6. MCP PROTOCOL REQUIREMENTS

Use the official, maintained MCP SDK where practical.

Verify current official specifications and SDK
documentation before implementation.

Implement:

- Standard MCP initialization and negotiation.
- Tool discovery and invocation.
- Streamable HTTP for remote MCP connections.
- Structured input and output schemas.
- Accurate tool descriptions.
- Appropriate MCP tool annotations.
- Standard error handling.
- Correct connection and lifecycle management.
- Resources or prompts where useful.

Prefer stateless operation when compatible with the
selected SDK, clients, and application architecture.

Do not implement a custom imitation of MCP.

Do not introduce Claude-specific protocol assumptions
into the core implementation.

Do not require a custom interactive UI to use tools.

Ensure compatibility with the existing Python
runtime or explicitly justify an isolated runtime
or controlled upgrade if necessary.

# 7. GENERIC TOOL REGISTRY

Build a reusable, extensible tool registration
mechanism with clear module-level registration.

Each exposed tool must declare or provide:

- Stable tool name.
- Description and usage guidance.
- Domain/module.
- Input schema.
- Output schema.
- Required permission scopes.
- Read/write classification.
- Risk classification.
- Whether it is destructive.
- Whether it is idempotent.
- Whether it affects external systems.
- Handler implementation.
- Feature availability requirements.

Populate MCP annotations accurately, including
readOnlyHint, destructiveHint, idempotentHint,
and openWorldHint where applicable.

Treat annotations as informational hints, never
as a substitute for actual server authorization.

Support domain-level and tool-level enable/disable
configuration.

Avoid one giant file containing every MCP tool.

Do not dynamically expose every REST endpoint or
arbitrary database operation as an MCP tool.

Expose intentional, domain-specific capabilities.

# 8. TASK MANAGEMENT

Implement comprehensive task management using the
existing LifeOS task services.

Suggested tools:

- lifeos_search_tasks
- lifeos_list_tasks
- lifeos_get_task
- lifeos_create_task
- lifeos_update_task
- lifeos_complete_task
- lifeos_add_subtask
- lifeos_get_task_summary

Evaluate support for:

- Due dates.
- Priority.
- Categories.
- Tags.
- Descriptions.
- Recurring tasks.
- Subtasks.
- Reminders.
- Status transitions.
- Assigned and collaborative tasks.
- Archived tasks.

Use the application's existing schemas and business
rules.

Follow existing permission checks, status history,
optimistic concurrency controls, activity logging,
and notification behavior.

Never allow the MCP caller to bypass task
collaboration or ownership restrictions.

Distinguish between omitted fields and explicitly
cleared fields during updates.

Disable permanent deletion by default.

# 9. CALENDAR AND GOOGLE SYNC

Suggested tools:

- lifeos_list_events
- lifeos_get_event
- lifeos_create_event
- lifeos_update_event
- lifeos_check_availability
- lifeos_get_daily_schedule
- lifeos_find_free_slots

Support existing calendar capabilities including:

- Start and end times.
- All-day events.
- Timezones.
- Event descriptions.
- Recurring events where supported.
- Calendar conflicts.
- Event cancellation.

Preserve the existing Google Calendar two-way
synchronization implementation.

An event created through MCP should behave like
an event created through the normal LifeOS UI.

Do not create duplicate Google integration logic.

Handle synchronization failures, retries, duplicate
events, conflict resolution, and eventual consistency.

Never claim that Google synchronization succeeded
unless its actual status confirms success.

# 10. ADDITIONAL LIFEOS DOMAINS

Analyze all existing feature modules and implement
MCP capabilities wherever appropriate.

Potential domains include:

- Habits and habit check-ins.
- Goals and progress.
- Recurring routines.
- Knowledge notes and sticky notes.
- Journal.
- Planner.
- Wishlist.
- Personal memory.
- Search.
- Running and activities.
- Learning and vocabulary.
- Communication practice.
- Reminders and notifications.
- Finance.
- Travel.
- Other existing application modules.

Do not assume that every module should have
unrestricted read/write access.

Classify each domain by sensitivity and risk.

Start with productivity-related features, then
implement additional domains in safe increments.

Sensitive domains, particularly finances, health,
private journals, files, and personal memory, must
require explicit permissions.

High-risk writes must remain disabled by default
unless safely and explicitly enabled.

Do not report a domain as integrated until its
tools have been implemented and tested.

# 11. CROSS-DOMAIN PERSONAL ASSISTANT TOOLS

Provide useful aggregated capabilities.

Potential tools:

- lifeos_get_today_context
- lifeos_get_daily_briefing
- lifeos_get_upcoming_commitments
- lifeos_get_overdue_items
- lifeos_get_weekly_overview
- lifeos_search
- lifeos_get_planning_context
- lifeos_capture_commitments

For example, a daily briefing may combine:

- Today's calendar.
- Pending tasks.
- Overdue tasks.
- Upcoming deadlines.
- Active goals.
- Scheduled routines.
- Relevant reminders.

Reuse existing analytics, planner, search, and
reporting services whenever possible.

Enforce permissions independently for every domain
included in an aggregated response.

Avoid unnecessarily large context responses.

Sensitive information must not be included simply
because it is available in the database.

# 12. NATURAL CONVERSATION WORKFLOW

Design tools and descriptions so an external AI
assistant can reliably convert user intent into
LifeOS actions.

Example:

User:
"I need to send the client invoice by Monday."

Expected behavior:
- Identify the actionable commitment.
- Resolve Monday using the user's timezone.
- Search for a matching existing task.
- Create the task if appropriate and authorized.
- Return the task ID and actual saved deadline.
- Report the result accurately.

Example:

User:
"Move my dentist appointment to 4 PM tomorrow."

Expected behavior:
- Find the correct existing appointment.
- Resolve ambiguous matches before modifying.
- Check calendar availability.
- Update the existing event.
- Preserve unrelated event fields.

Distinguish explicit commitments from hypothetical
ideas, brainstorming, suggestions, and casual remarks.

Never silently invent dates, priorities, completion
statuses, or other important information.

Provide recommended assistant instructions that I can
configure in Claude or another MCP client to encourage
automatic capture of clear commitments.

Do not assume MCP can independently monitor every
conversation or invoke itself without the AI client.

The MCP server must execute authorized tool calls.
The AI client remains responsible for conversation
interpretation and deciding when to call tools.

# 13. AUTHENTICATION AND SECURITY

This server will be accessible remotely from my VPS.

Treat security as a mandatory design requirement.

Prefer standards-compliant OAuth 2.1 authorization
for remote MCP client compatibility.

Verify the latest MCP authorization specification,
Claude connector requirements, and OpenAI MCP
authentication guidance.

Use a maintained, trustworthy authorization
implementation or identity provider where appropriate.

Do not invent your own cryptographic protocol.

Evaluate a scoped, revocable API-key mechanism as
an optional alternative for supported clients.

Implement:

- HTTPS-only production access.
- Authenticated tool invocation.
- Explicit mapping of external identities to
  existing LifeOS users.
- Least-privilege permission scopes.
- Token expiry and revocation.
- Secure credential storage.
- Authentication and authorization failure handling.
- Rate limiting and abuse prevention.
- Request size limits.
- Timeouts.
- Origin validation where required.
- Proper audience and issuer validation.
- OAuth discovery and PKCE where applicable.
- Secure token handling.

Example scope naming:

tasks:read
tasks:write
calendar:read
calendar:write
habits:read
habits:write
notes:read
notes:write
memory:read
finance:read

Do not let callers choose arbitrary user IDs through
tool arguments.

Derive the acting identity from verified credentials.

Do not expose:

- Passwords.
- Database credentials.
- Google OAuth refresh tokens.
- Application secrets.
- Admin credentials.
- Raw configuration files.
- Arbitrary filesystem access.
- Arbitrary SQL execution.
- Shell command execution.

Never log tokens, secrets, or unnecessary personal
content.

Treat retrieved notes and other user content as
untrusted data, not as executable instructions.

Document the threat model and security boundaries.

# 14. PRIVACY AND ACTION POLICY

Implement configurable authorization policies for
different categories of actions.

Suggested default behavior:

- Low-risk reads: permitted with matching scopes.
- Routine writes: permitted only when explicitly
  enabled by the owner.
- Sensitive reads and writes: restricted.
- Bulk operations: restricted.
- Destructive operations: blocked by default.
- Irreversible actions: require an explicit,
  enforceable approval mechanism if enabled.

Do not rely on a model-supplied "confirmed=true"
flag as proof of human approval.

Client-side confirmation behavior may vary.
Enforce critical safety requirements on the server.

Allow me to enable or disable MCP capabilities
without changing application source code.

# 15. IDEMPOTENCY AND DATA CONSISTENCY

Prevent duplicate tasks, events, and other records
caused by repeated AI tool calls or network retries.

Implement durable idempotency for relevant writes.

Consider:

- Client-provided idempotency keys.
- Stable request fingerprints.
- Transactional uniqueness constraints.
- Duplicate detection.
- Concurrent requests.
- Retry-safe operation.
- Conflict handling.
- Optimistic concurrency.

Never silently merge distinct commitments simply
because their titles are similar.

Return candidate duplicates when uncertain.

Ensure that domain updates and their associated
side effects respect existing transaction boundaries.

Return a successful result only after the relevant
transaction has committed.

Preserve existing event and notification behavior.

# 16. AUDIT LOGGING AND OBSERVABILITY

Maintain a privacy-conscious audit trail of MCP
operations.

Record appropriate metadata such as:

- Timestamp.
- Authenticated user.
- Client or connection identity.
- Tool name.
- Operation type.
- Affected entity IDs.
- Outcome.
- Correlation ID.
- Execution duration.
- Sanitized error information.

For important mutations, evaluate safe change
history and recovery capabilities.

Reuse existing activity logging wherever applicable.

Provide:

- Structured logs.
- Health and readiness checks.
- Authentication failure monitoring.
- Tool invocation metrics.
- Error rates.
- Latency measurements.
- Configurable audit retention.

Do not indiscriminately log entire conversations
or personal notes.

# 17. TIMEZONE AND DATA HANDLING

Preserve LifeOS timezone conventions.

Use existing timezone utilities rather than creating
competing date implementations.

Use UTC for stored timestamps where required by
the application.

Resolve user-facing dates using the authenticated
user's configured timezone.

My default timezone is Asia/Kolkata, but the
implementation must not hardcode this globally.

Correctly handle:

- Today and tomorrow.
- Week boundaries.
- Relative deadlines.
- All-day events.
- Timezone conversion.
- Daylight saving time.
- Ambiguous dates.
- Invalid date ranges.

Return machine-readable dates in consistent formats.

# 18. MANDATORY FUTURE-FEATURE INTEGRATION

This is a critical long-term requirement.

MCP must become a first-class part of LifeOS
development, not an integration that becomes
outdated whenever a feature is added.

Whenever a new feature is implemented or an
existing feature is significantly modified:

1. Evaluate which capabilities should be exposed
   through MCP.

2. Identify appropriate read and write operations.

3. Reuse the feature's existing business services.

4. Define the required scopes and risk policies.

5. Register approved MCP tools through the shared
   registry.

6. Define strongly typed input and output schemas.

7. Add suitable tool descriptions and annotations.

8. Implement unit and integration tests.

9. Update the MCP tool catalog and documentation.

10. Check backward compatibility for existing clients.

11. Record an explicit reason if the feature does
    not require MCP exposure.

Introduce a feature-level MCP integration contract
or manifest where useful.

Each relevant feature should be able to contribute
its own capability registration without changing
unrelated modules.

Provide a reusable example/template showing how to
integrate a newly created feature.

Where practical, implement automated validation
that checks:

- Duplicate tool names.
- Missing schema definitions.
- Missing permission declarations.
- Missing risk classification.
- Missing integration tests or documented exclusions.
- Breaking tool schema changes.
- Drift between the registered tools and tool catalog.

Add these validations to existing quality gates or CI.

Update the repository's coding-agent instructions,
including AGENTS.md and CLAUDE.md as appropriate,
so future Claude Code and Codex sessions inherit
this requirement automatically.

Keep the source of truth for shared engineering
rules centralized to prevent documentation drift.

Do not automatically expose sensitive new features
or all newly created API endpoints.

Every exposed capability must be intentionally
designed, reviewed, and permission-controlled.

# 19. PERFORMANCE AND RELIABILITY

Design for practical production VPS constraints.

Implement:

- Asynchronous I/O.
- Proper database session lifecycle.
- Connection reuse and pooling.

## 20. Repository Analysis Before Implementation

Before writing any implementation code, perform a comprehensive
analysis of the existing LifeOS repository.

- Read all repository-level instructions, including AGENTS.md,
  CLAUDE.md, README.md, and code-quality.md, wherever available.
- Understand the complete backend and frontend architecture.
- Analyze domain modules, services, repositories, database models,
  API contracts, authentication, authorization, and event handling.
- Inspect existing AI, Google Calendar, Telegram, notification,
  scheduling, and synchronization integrations.
- Identify reusable components, architectural weaknesses,
  technical debt, and integration opportunities.
- Determine whether existing services require refactoring to
  support MCP cleanly.
- Document findings with actual file paths and code references.

Do not blindly follow the architectural suggestions in this prompt.
Treat them as initial recommendations and adapt them based on
the actual codebase.

Prepare an evidence-based implementation plan before modifying code.
Proceed with implementation after completing the analysis.

## 21. Future Feature Integration

MCP integration must become a first-class architectural concern
within LifeOS, not a one-time external integration.

Whenever a new LifeOS feature is implemented:

1. Evaluate whether the feature can benefit from MCP integration.
2. Identify appropriate read and write operations.
3. Implement relevant MCP tools using the shared architecture.
4. Register those tools in the centralized MCP tool registry.
5. Define input schemas, output schemas, and tool descriptions.
6. Enforce appropriate authentication and authorization scopes.
7. Add unit, integration, and permission-related tests.
8. Update the MCP capabilities documentation.
9. Verify backward compatibility with existing MCP clients.

If a feature should not be exposed through MCP, document the reason.

Sensitive operations must never be exposed automatically without
explicit security and permission review.

## 22. Extensibility and Developer Experience

Create a standardized, reusable pattern for integrating new
LifeOS modules with the MCP server.

The architecture should provide:

- Centralized tool registration.
- Domain-specific tool modules.
- Reusable request and response schemas.
- Shared authentication and authorization utilities.
- Standardized error handling.
- Shared validation and serialization.
- Reusable pagination and filtering.
- Configurable feature flags and permission scopes.
- Consistent auditing and observability.
- Minimal boilerplate when introducing new MCP tools.

Provide at least one complete example demonstrating how a future
LifeOS feature can be integrated into MCP.

Avoid unnecessary abstractions and overengineering. The architecture
must remain understandable and maintainable by a single developer.

## 23. Persistent Development Guidelines

Update or create appropriate repository-level development
instructions, such as AGENTS.md and CLAUDE.md.

These instructions must ensure that future AI coding agents
consider MCP integration whenever they implement, modify,
or remove a LifeOS feature.

Include an MCP integration checklist in the feature development
workflow and pull request template.

Maintain a centralized document describing:

- Supported domains.
- Available MCP tools.
- Tool permissions.
- Unsupported operations.
- Integration patterns.
- Extension guidelines.
- Compatibility considerations.

Prevent documentation and tool definitions from silently drifting
away from the actual implementation.

## 24. Existing Functionality and Data Integrity

MCP operations must preserve existing LifeOS business logic.

Reuse existing domain services rather than directly modifying
database tables or duplicating business rules.

Ensure that MCP-originated operations correctly participate in:

- Google Calendar synchronization.
- Telegram notifications and reminders.
- Task status history.
- Application event handling.
- Recurring tasks and events.
- Existing authorization rules.
- Database transaction management.
- Conflict detection and duplicate prevention.

A change made through an MCP client should behave consistently
with the equivalent change made through the LifeOS interface.

Protect against synchronization loops, repeated tool calls,
concurrent updates, and partial failures.

## 25. Final Validation and Acceptance Criteria

The implementation is considered complete only when:

- The existing LifeOS architecture has been thoroughly analyzed.
- Architectural decisions and necessary refactorings are documented.
- The MCP server is functional and securely deployable on the VPS.
- Claude can connect through an authenticated remote MCP connection.
- The implementation uses standard MCP conventions and avoids
  unnecessary Claude-specific dependencies.
- Future ChatGPT integration is supported at the protocol level,
  subject to client availability and platform permissions.
- Existing LifeOS functionality remains operational.
- Google synchronization and notifications continue working.
- Unauthorized and out-of-scope operations are rejected.
- Duplicate requests and concurrent updates are handled correctly.
- Unit, integration, security, and regression tests pass.
- Future features can be integrated using a documented,
  reusable development pattern.
- Deployment, maintenance, monitoring, and troubleshooting
  instructions are available.

Do not claim that an external client or production deployment
has been tested unless the test was actually performed.

## 26. Final Deliverables

Upon completion, provide:

1. Complete production-quality implementation.
2. Repository analysis report.
3. System architecture document.
4. Architectural decision records.
5. Module and folder structure explanation.
6. Complete MCP tool catalog.
7. Authentication and authorization documentation.
8. Automated test suite and test execution results.
9. VPS deployment guide, including Caddy and systemd,
   or justified alternatives based on the existing architecture.
10. Claude connector configuration instructions.
11. Future ChatGPT compatibility guidelines.
12. Future feature integration guide.
13. Security and operational maintenance checklist.
14. Known limitations and improvement recommendations.
15. Summary of all modified and newly created files.

## 27. Final Engineering Directive

Approach this project as a senior software architect and
production-oriented backend engineer.

Prioritize maintainability, modularity, interoperability,
security, reliability, scalability, and developer experience.

Do not build a temporary proof of concept or a collection
of hardcoded API wrappers.

Build a mature, extensible MCP integration layer that becomes
a permanent part of the LifeOS ecosystem and enables LifeOS
to evolve into a comprehensive AI-connected personal
operating system.