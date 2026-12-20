# LifeOS MCP independent review

| | |
|---|---|
| Branch | `feature/lifeos-mcp` |
| Range reviewed | `86bb3a6` (base) to `0349ef0` (handover). 49 files, no frontend files |
| Review date | 2026-12-20 |
| Method | Full read of the MCP module, its tests and docs, and the domain services it calls. Independent test runs. 17 adversarial probes, 15 on both file-backed SQLite and PostgreSQL 18.7 and 2 on PostgreSQL only. End-to-end run against a real uvicorn process |
| Application code changed by this review | None |

## 1. Verdict

**Not ready for production writes. Suitable for a read-only pilot once the conditions in section 8 are met.**

The design is sound. Authorization is layered and fails closed, business logic stays in the existing services, and most handover claims reproduced. The problems are in concurrency and in what the server tells the assistant:

1. On PostgreSQL, an MCP task edit and a UI edit of the same task deadlock. In a worst-case stress test 58 of 60 pairs deadlocked, and 38 of those failed the **UI** edit (MCP-01).
2. No OAuth provider has been chosen and no real Claude client has connected, so a core acceptance criterion is still open (MCP-02).
3. A reused operation key returns an old result that looks like a new success. A habit check-in can report "completed today" when nothing was recorded (MCP-04).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 2 | MCP-01, MCP-02 |
| Medium | 8 | MCP-03 to MCP-10 |
| Low | 8 | MCP-11 to MCP-18 |
| Informational | 5 | MCP-19 to MCP-23 |

Severity scale:

- **Critical**: exploitable data exposure or data loss.
- **High**: blocks production writes or a stated acceptance criterion.
- **Medium**: wrong result, outage or misleading outcome under realistic conditions.
- **Low**: limited impact, or a workaround exists.
- **Informational**: no defect, but worth knowing.

Evidence labels: **Reproduced** means a probe showed the behavior. **By inspection** means it follows from the code and was not executed.

Paths are relative to `backend/app/` unless they start with `docs/`, `scripts/` or `MCP_`. `mcp/` is short for `modules/integrations/mcp/`.

## 2. Findings

### High

#### MCP-01. UI and MCP edits of the same task deadlock on PostgreSQL

- **Severity:** High
- **Files:** `mcp/execution.py:78`, `modules/tasks/service.py:184`, `modules/tasks/service.py:255`, `modules/tasks/repository.py` (`get_by_id_any`)
- **Explanation:** The two paths take locks in opposite order.
  - An MCP write locks the `users` row with `FOR UPDATE`, then locks the task.
  - A UI edit now locks the task first. This branch added that lock. It then inserts activity and history rows whose foreign keys need a `KEY SHARE` lock on the same `users` row.
  - `FOR UPDATE` conflicts with `KEY SHARE`, so each waits for the other until PostgreSQL aborts one.
- **Evidence (reproduced):** 60 rounds, each running one UI-path `TaskService.update_task` and one `lifeos_update_task` on the same task at the same time.

  | Lock used in `reserve` | UI edits | MCP edits |
  |---|---|---|
  | As shipped, `FOR UPDATE` | 22 ok, **38 `DeadlockDetectedError`** | 38 ok, 20 `internal_error`, 2 version conflicts |
  | `FOR NO KEY UPDATE` | 60 ok | 60 version conflicts, which is correct for stale edits |

  SQLite showed no failures, so the repository's default tests cannot catch this.
- **Impact:** The UI edit fails with a server error after about one second. No data is corrupted, because the losing transaction rolls back. The probe forces overlap on every round, so real frequency will be far lower. `add_subtask` has the same problem: 26 of 30 UI edits of the parent task deadlocked, and none did with the corrected lock.
- **Remediation:** Use `.with_for_update(key_share=True)` at `mcp/execution.py:78`. It still serializes MCP writes per user and does not block foreign key checks. The probe confirms it removes the deadlock.
- **Regression tests:** A PostgreSQL test that runs concurrent UI and MCP edits on one task and asserts no database errors. Repeat for `complete_task` and `add_subtask`.

#### MCP-02. No authorization provider selected and no real client connection tested

- **Severity:** High (readiness gap, not a code defect)
- **Files:** `mcp/auth.py:21-83`, `docs/mcp/operations.md`, `MCP_HANDOVER.md`
- **Explanation:** Requirement 25 says the work is complete only when "Claude can connect through an authenticated remote MCP connection". The handover states openly that this was not tested. The code also expects a specific provider shape:
  - `iss`, `sub`, `aud`, `client_id`, `exp`, `scope` and `token_type` must all be in the introspection response. RFC 7662 makes every one of these optional.
  - Grants are pinned to one `client_id`. Claude's documentation says dynamic registration creates a new client on every fresh connection, so a provider using it would lose access on reconnect.
  - No provider is named as compatible.
- **Evidence:** By inspection, plus [Claude's connector authentication page](https://claude.com/docs/connectors/building/authentication.md). The handover's callback URL matches that page.
- **Impact:** The OAuth path may fail at first use, with every token rejected as a plain 401.
- **Remediation:**
  1. Name one tested provider and record its exact settings.
  2. Require a pre-registered client or a client ID metadata document. State that dynamic registration does not work with pinned grants.
  3. Log which claim check failed, by claim name only.
  4. Consider the `los_` key for the first pilot. Claude's documentation lists fixed request headers for custom connectors on all plans, so the runbook's "key-enabled accounts" wording is out of date.
- **Regression tests:** Recorded introspection responses from the chosen provider. A manual staging checklist for connect, list, read, denied call, revoke and reconnect, with dated results.

### Medium

#### MCP-03. Database locks are held while waiting for Google

- **Severity:** Medium. Production runs PostgreSQL. It would be High on SQLite
- **Files:** `mcp/execution.py:61-79`, `mcp/execution.py:149-173`, `modules/calendar/service.py:159`, `modules/integrations/google_calendar/client.py:15`
- **Explanation:** `update_google_event` writes its receipt and locks the user and event rows, then calls Google inside the same transaction. The locks last for the whole call, up to the 15-second tool limit.
- **Evidence (reproduced):** Task creation during a simulated 7-second Google response.

  | Database | Same user | Another user |
  |---|---|---|
  | SQLite | **Fails after 5.2 s, `database is locked`** | **Fails after 5.2 s, `database is locked`** |
  | PostgreSQL | Waits 7.1 s, then succeeds | 0.1 s, not affected |

- **Impact:** A slow Google response stalls the owner's LifeOS writes. On SQLite it breaks writes for everyone, including background jobs. The tool is off by default.
- **Remediation:** Fixing MCP-01 also removes the same-user stall on PostgreSQL for unrelated records. With that fix, the same test finished in 0.07 s during a 5-second call. For SQLite, commit a "pending" receipt first, call Google without an open transaction, then finalize in a second transaction. Otherwise document the tool as PostgreSQL-only and refuse it on SQLite at startup.
- **Regression tests:** Slow mocked PATCH with a concurrent unrelated write that must finish promptly, on both databases.

#### MCP-04. Replayed receipts look like new successes

- **Severity:** Medium
- **Files:** `mcp/execution.py:157-169`, `mcp/registry.py:30-35`, `mcp/tools/productivity.py:98`
- **Explanation:** Receipts never expire, and a replay returns the stored result with no marker. Only the audit row records `replayed`. The assistant invents the operation keys, and readable keys such as `checkin-meditate` are likely to be reused.
- **Evidence (reproduced):**
  - Day 1 check-in with key K returned `completed_today: true`. Day 2 check-in with K returned the same `completed_today: true, streak: 1`. `list_habits` on day 2 showed `completed_today: false`.
  - Creating a task, deleting it in the UI, then repeating the create returned the old ID as a success. `get_task` on that ID returned `not_found`.
- **Impact:** The assistant truthfully relays a false result. This conflicts with the product goal "report successful or unsuccessful actions accurately".
- **Remediation:** Return replay status in every write result, for example `replayed: true` with the original timestamp. Include the resolved local date in the check-in fingerprint so a key reused on another day conflicts. Strengthen the key description to ask for a random value per operation.
- **Regression tests:** Same key on the next local day must not report success for that day. Every replay must be distinguishable from a first execution.

#### MCP-05. Anonymous traffic can lock out the real user

- **Severity:** Medium
- **Files:** `mcp/server.py:40-41`, `mcp/server.py:111-115`
- **Explanation:** One global limit of 600 requests per minute is consumed before authentication. The per-address limit is 180, so four addresses are enough to use it up. One IPv6 host normally controls far more than four.
- **Evidence (reproduced):** 800 anonymous requests from 8 addresses produced 600 `401` and 200 `429`. A valid key from a new address then got **429**.
- **Impact:** Cheap denial of service against MCP. The rest of LifeOS is not affected by this limiter.
- **Remediation:** Count failed or missing authentication in a separate bucket from authenticated traffic. Group IPv6 addresses by /64. Put a rate limit at the edge as the first line of defense. The runbook recommends one but its Caddy example has none.
- **Regression tests:** Exhaust the anonymous budget and assert a valid credential still succeeds.

#### MCP-06. Google edits overwrite changes made in Google since the last sync

- **Severity:** Medium (existing behavior, newly exposed to automation)
- **Files:** `modules/integrations/google_calendar/sync_service.py:311-329`, `mcp/tools/calendar.py:244`, `mcp/tools/calendar.py:273`
- **Explanation:** `push_update` always sends title, description, location, start and end, filling unchanged fields from the local copy. The `updated_at` check compares against the local row only, not Google's current version.
- **Evidence (reproduced):** A title-only edit sent `summary`, `description`, `location`, `start` and `end`. No ETag is used. The sync service documents this as "last write wins".
- **Impact:** If a meeting was moved in Google but not yet imported, asking the assistant to rename it moves it back. Attendees may be notified. The architecture document mentions the missing ETag but not that unrelated fields are overwritten.
- **Remediation:** Send only changed fields. Store Google's ETag on import and send `If-Match`, mapping a 412 response to a conflict. This also fixes the UI path.
- **Regression tests:** A title-only edit sends only `summary`. A changed remote ETag returns a conflict and leaves both sides unchanged.

#### MCP-07. All-day Google edits can gain a day when timezones differ

- **Severity:** Medium
- **Files:** `mcp/tools/calendar.py:207-213`, `modules/integrations/google_calendar/mapping.py` (`to_google_patch`), `modules/auth/models.py` (`timezone` defaults to `UTC`)
- **Explanation:** MCP requires all-day boundaries at midnight in the **profile** timezone. The Google mapping turns those instants into dates in the **Google calendar's** timezone.
- **Evidence (reproduced):** Profile UTC, calendar Asia/Kolkata. Moving a one-day event to 7 January sent start `2027-01-07` and exclusive end `2027-01-09`, a two-day event. The tool reported `patch_accepted`.
- **Impact:** Wrong dates written to Google and reported as success. It affects anyone whose profile is still on the UTC default, and travelers who change their profile timezone.
- **Remediation:** Accept plain dates for all-day events and build the boundaries in the calendar's timezone for Google events.
- **Regression tests:** All-day moves with the profile zone ahead of, behind and equal to the calendar zone.

#### MCP-08. Birthdays and all-day markers count as busy time

- **Severity:** Medium
- **Files:** `mcp/tools/calendar.py:185-204`, `modules/integrations/google_calendar/mapping.py` (`map_google_event`)
- **Explanation:** Every visible event blocks time, whatever its kind. Google's `transparency` field, which marks an event as free, is dropped during import.
- **Evidence (reproduced):** With one yearly birthday, a 9-hour working window returned `available: false` and no free slots.
- **Impact:** `check_availability` and `find_free_slots` are unusable on any day with a birthday, holiday or all-day reminder. The client instructions tell the assistant to check availability before every move.
- **Remediation:** Exclude `event_kind == "birthday"` from busy time. Import `transparency` and treat `transparent` as free. Until then, return all-day items separately so the assistant can judge them.
- **Regression tests:** A birthday does not block. A transparent all-day event does not block. An opaque one does.

#### MCP-09. Errors do not tell the assistant what to fix

- **Severity:** Medium
- **Files:** `mcp/execution.py:113-121`, `mcp/tools/calendar.py:207-213`, `mcp/tools/calendar.py:249-263`
- **Explanation:** Domain errors become a bare code. Hiding raw exception text is right, but adapter-raised errors are static and safe to explain. Cross-field validation errors return an empty field list.
- **Evidence (reproduced):**
  - Moving an event later by sending only `starts_at` returned `invalid_request` with no reason. The cause is that the old end is now before the new start.
  - A window over 32 days returned `invalid_arguments` with `fields: []`.
- **Impact:** "Move my dentist appointment to 4 PM", an example in the requirements, fails without a usable hint whenever the assistant omits `ends_at`.
- **Remediation:** Return a fixed reason code such as `end_before_start` or `window_over_32_days` with the field names. Consider keeping the duration when only `starts_at` is sent, and state the rule in the tool description.
- **Regression tests:** Assert a specific reason for each adapter-raised error. Cover a start-only move.

#### MCP-10. The quality gate never runs on the production database

- **Severity:** Medium
- **Files:** `tests/conftest.py:210-214`, `tests/test_mcp/test_contract.py:22-37`, `docs/mcp/README.md`, `code-quality.md`
- **Explanation:** Production runs PostgreSQL, as the owner confirmed. The handover's PostgreSQL run used a temporary override kept outside the repository, so nobody else can repeat it. `SELECT ... FOR UPDATE` does nothing on SQLite, so no repository test exercises the new locks. There is also no CI workflow, so every gate is manual.
- **Evidence:** MCP-01 and MCP-16 appear only on PostgreSQL while all 41 MCP tests pass on both databases.
- **Further gaps:** No test covers UI and MCP running together, replays across days, a rate limit exhausted by anonymous traffic, all-day Google edits or mixed timezones. The "positive case" check looks for a literal `call("...")` in test source and cannot judge what is asserted.
- **Remediation:** Let `test_database_url` read an environment variable, document the command, and run the MCP suite on PostgreSQL before release. Add a CI job if the project adopts CI.
- **Regression tests:** The PostgreSQL job is itself the regression test.

### Low

#### MCP-11. Habits, goals, routines and notes have no duplicate detection

- **Severity:** Low
- **Files:** `mcp/tools/productivity.py:92-129`, `mcp/tools/notes.py:37`
- **Explanation:** Only tasks and events return candidates. The others rely on the assistant checking first. Requirement 15 asks for candidate duplicates when uncertain.
- **Evidence (reproduced):** Two identical creations with different keys gave 2 habits, 2 goals and 2 notes, with no warning.
- **Impact:** Clutter that must be removed by hand, since MCP has no delete tools.
- **Remediation:** Reuse the task candidate pattern for active habits, goals and routines with the same name. Notes can reasonably stay exempt if documented.
- **Regression tests:** Same name with a new key returns `possible_duplicate`.

#### MCP-12. OAuth challenges omit scope information

- **Severity:** Low
- **Files:** `mcp/server.py:92-99`, `mcp/execution.py:105-106`
- **Explanation:** The [2025-11-25 authorization specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization.md) says servers SHOULD include `scope` in the 401 challenge and SHOULD answer insufficient scope with 403 and `error="insufficient_scope"`. This server sends neither. A missing scope returns HTTP 200 with a tool error.
- **Evidence:** By inspection. Claude's documentation also asks for `scope` on the 401.
- **Impact:** Clients cannot request extra permission automatically. Users must reconnect. Access control itself is not weakened.
- **Remediation:** Add `scope` to the challenge. Document the 403 deviation or implement it at the HTTP boundary.
- **Regression tests:** Assert `scope` in the 401 header.

#### MCP-13. Every policy change restarts LifeOS, and a bad policy stops it

- **Severity:** Low
- **Files:** `main.py:122-128`, `mcp/config.py:91-96`
- **Explanation:** The policy is loaded once at import. Revoking a key requires a file edit and a full restart. An invalid or missing file stops the whole application, not only MCP.
- **Evidence (reproduced):** With a missing policy file, uvicorn exited with code 1 and `/health` never answered. The deploy script's import check catches this only when that script is used.
- **Impact:** Revocation is slow at the moment it matters most. A typo in an optional feature's file takes down the product.
- **Remediation:** On invalid policy, log an error, leave MCP off and start LifeOS. That still fails closed. Optionally reload the policy when the file changes.
- **Regression tests:** The app starts with an invalid policy and `/mcp` returns 404.

#### MCP-14. Denied and failed calls are not in the audit table

- **Severity:** Low
- **Files:** `mcp/execution.py:142-173`
- **Explanation:** Audit rows are written only in the success transaction. Failures exist only as log lines. The runbook says so, but requirement 16 asks the audit trail to record outcome and sanitized error information.
- **Evidence (reproduced):** Two failed calls left zero audit rows.
- **Impact:** Probing by a compromised connector is visible only while system logs are kept.
- **Remediation:** Write a failure row in a separate short transaction after rollback. Limit its rate so failures cannot flood the table.
- **Regression tests:** A forbidden call creates one audit row with its outcome and no arguments.

#### MCP-15. Audit cleanup may never run

- **Severity:** Low
- **Files:** `main.py:75`
- **Explanation:** The job uses a 24-hour interval, so its first run is 24 hours after startup. Every restart resets that. Other daily purges in the project use a fixed time.
- **Evidence:** By inspection of `main.py:75` and `modules/integrations/scheduling/scheduler.py:343-357`.
- **Impact:** Audit rows outlive the configured retention on servers restarted daily.
- **Remediation:** Use a daily `CronTrigger` like the neighboring jobs.
- **Regression tests:** Assert the registered trigger type.

#### MCP-16. Some input is reported as an internal error on PostgreSQL

- **Severity:** Low
- **Files:** `mcp/registry.py:22-23`, `mcp/tools/tasks.py:25`
- **Explanation:** PostgreSQL text columns reject the NUL character, and the input models do not.
- **Evidence (reproduced):** A title containing `\u0000` gave `internal_error` on PostgreSQL and was saved on SQLite.
- **Impact:** Misleading error and noisy logs. The transaction rolls back safely.
- **Remediation:** Reject NUL in the shared `Input` model.
- **Regression tests:** A NUL in any string field returns `invalid_arguments`.

#### MCP-17. Subtasks are missing from task search and the briefing

- **Severity:** Low
- **Files:** `modules/tasks/repository.py:47-49`, `mcp/tools/tasks.py:110`, `mcp/tools/context.py:69-96`
- **Explanation:** `search_tasks`, the briefing and the weekly overview cover top-level tasks only. The guide says lists default to top-level tasks, but the tool descriptions, which are what the assistant reads, do not.
- **Evidence (reproduced):** A subtask due today gave 0 results in the briefing and in `search_tasks`, but 1 in `lifeos_search`.
- **Impact:** A due subtask is left out of "what is due today", and the assistant may create a duplicate.
- **Remediation:** Include subtasks with their parent ID, or state the limit in the tool descriptions and briefing output.
- **Regression tests:** A subtask due today appears in the briefing, or the response says subtasks are excluded.

#### MCP-18. Large records cannot be read, and the hint is wrong

- **Severity:** Low
- **Files:** `mcp/execution.py:31`, `mcp/execution.py:165-166`, `mcp/tools/tasks.py:115`
- **Explanation:** Results over 64 KiB fail with `result_too_large_reduce_limit`. `get_task` has no limit to reduce. Task descriptions created in the UI have no maximum length.
- **Evidence (reproduced):** A task with a 70,000-character description always failed. Without `get_task` the assistant cannot get the version needed to edit it.
- **Impact:** Such tasks cannot be changed through MCP.
- **Remediation:** Truncate long text fields and add a `truncated` flag.
- **Regression tests:** `get_task` on an oversized task returns the version and a truncated description.

### Informational

| ID | Severity | Observation, evidence and impact | Recommendation and test |
|---|---|---|---|
| MCP-19 | Informational | `mcp/auth.py:54` calls the OAuth provider on every request, with no cache and 8 connections. A provider outage stops MCP with 503, and random tokens each cause an outbound call. Revocation is immediate in exchange. By inspection. | Keep it for now. If latency matters, cache successes for under 60 seconds and test that revocation takes effect within that time. |
| MCP-20 | Informational | Python 3.10 reached end of life in October 2026, and `mcp` 2.x needs Python 3.11 or newer ([PyPI](https://pypi.org/project/mcp/): 2.4.0 is current, 1.30.0 is the newest 1.x). The pin is right for today's runtime but limits future updates. | Plan a runtime upgrade as separate work. Rerun the suite on the new version. |
| MCP-21 | Informational | `tools/list` with all 34 tools is 66.8 KB of JSON, about half of it output schemas (measured). Clients may load this into the model's context. | Enable only the domains you use. Add a size budget test if the catalog grows. |
| MCP-22 | Informational | Native event cancellation needs a hand-written approval with the event ID and exact revision, then two restarts. It is safe, but about 40 lines of policy, adapter and test code support something the UI does in one click. | Consider removing it until an in-app approval exists. |
| MCP-23 | Informational | `MCP_REQUIREMENT.md` is untracked, so the specification is missing from a fresh clone. `scripts/deploy.sh` assumes two uvicorn workers while the MCP runbook requires one. With two, rate limits double. After completing a shared task, a former assignee's retry returns `not_found` (documented and tested). | Commit the specification if it holds nothing private. Align the worker count. Consider returning "completed, access ended" on that retry. |

## 3. Requirements coverage

| § | Topic | Status | Notes |
|---|---|---|---|
| 1 | Product vision | Partial | Tools exist. No real client has used them (MCP-02) |
| 2, 20 | Repository analysis | Met | Inventory matches the code I checked |
| 3 | Architecture comparison | Met | Three options compared with clear reasons |
| 4, 5 | Principles and structure | Met | Thin adapters, no duplicated business logic |
| 6 | Protocol | Met | Official SDK, 2025-11-25 negotiated end to end |
| 7 | Registry | Met | `idempotentHint` is fixed to true rather than declared per tool, which is accurate today |
| 8 | Tasks | Mostly met | MCP-01, MCP-17, MCP-18 |
| 9 | Calendar and Google | Partial | MCP-03, MCP-06, MCP-07, MCP-08 |
| 10 | Other domains | Met | Sensible exclusions with reasons |
| 11 | Cross-domain tools | Mostly met | Section permissions enforced. Subtasks missing |
| 12 | Conversation workflow | Partial | Good guidance, weak error feedback (MCP-09) |
| 13 | Authentication and security | Partial | Strong code, unproven provider (MCP-02, MCP-05, MCP-12) |
| 14 | Privacy and approval | Met | Server-enforced. A `confirmed` argument is rejected |
| 15 | Idempotency | Partial | Durable and atomic. MCP-04, MCP-11 |
| 16 | Audit and observability | Partial | MCP-14, MCP-15 |
| 17 | Time handling | Mostly met | Daylight saving tested. MCP-07 |
| 18, 21 | Future features | Mostly met | Checklist and gates exist, but run only by hand |
| 19 | Performance | Partial | Shared pool and limits. No load test. MCP-03 |
| 22, 23 | Developer experience and rules | Met | Clear worked example, one shared checklist |
| 24 | Data integrity | Partial | Same services and events. MCP-01 affects the UI |
| 25 | Acceptance | **Not met** | Claude connection and concurrent updates are open |
| 26 | Deliverables | Met | All present |
| 27 | Long-term platform | Met | Reasonable base to build on |

## 4. Architecture assessment

**Embedding MCP in the FastAPI process is the right choice** for one maintainer on a 2 vCPU, 4 GB server. It keeps one transaction across the domain change, receipt and audit row, and it reuses existing events. In my run the process used 144 MB with MCP enabled and 109 MB without (one sample each, shortly after startup, on macOS). The cost is a shared failure domain, which MCP-03 and MCP-13 make worse than necessary.

**Strengths**

- Adapters call existing services. I found no direct writes to domain tables.
- Discovery and execution use the same permission check, so a cached tool list grants nothing.
- Adding a tool means one typed function and one registration line.
- Changes to existing services are small and mostly optional parameters.

**Concerns**

- The new row locks also apply to the UI's update paths for tasks and calendar events. The documents mention the locks but not this effect, which is half of MCP-01.
- One transaction per call suits local writes and does not suit external calls.

**Overengineering:** little. The only candidate for removal is the cancellation approval flow (MCP-22).

**ChatGPT and other clients:** nothing in the server is specific to Claude. The official Python client worked against a real server process. ChatGPT itself was not tested.

## 5. Security assessment

No authentication bypass, cross-user access, privilege escalation or secret exposure was found.

| Area | Result |
|---|---|
| Off by default | Confirmed. `/mcp`, `/mcp/ready` and the metadata path return 404 |
| Identity | From verified credentials only. Extra arguments such as `user_id` are rejected |
| Token checks | Issuer, audience, expiry, not-before, type, subject and client all enforced and tested |
| API keys | Stored as SHA-256, expiry mandatory, constant-time comparison |
| Least privilege | Domain, scope, write switch and per-tool opt-in all apply, including in combined tools |
| Transport | Plain HTTP, wrong host, unknown origin, query strings and large bodies rejected |
| Collaboration | Other users' tasks return `not_found`. An assignee cannot edit owner fields |
| Logging | No arguments, tokens or exception text in the paths reviewed |
| Receipts | Encrypted, and limited mostly to IDs and status |
| Availability | Weak. See MCP-03 and MCP-05 |

**Remaining risks**

- **Prompt injection.** Server instructions and tool descriptions call returned text untrusted, but only the client can act on that. Avoid giving one connector both sensitive reads and Google write access.
- **Stolen key.** A `los_` key works from anywhere until it expires or LifeOS restarts with a new policy. Keep expiry short.

## 6. Test execution results

All runs used Python 3.10 in a separate environment, on exported copies of the commits, with disposable databases. No production data, real vendor account or external assistant was used.

| Check | Result |
|---|---|
| Full backend suite at `0349ef0` | **1,470 passed, 82 skipped, 0 failed** in 581.7 s. Matches the handover's 1,468 plus the two tests it added later. Skips need a live judge, opt-in content checks, `pypdf` or LibreOffice |
| MCP suite on PostgreSQL 18.7 | **41 passed** in 71.7 s |
| The three edited test files at base `86bb3a6` | 10 failed, 95 passed. Confirms the handover: these failures existed before the MCP work |
| `ruff check app` and MCP format check | Passed |
| Catalog regeneration | No difference |
| `pip check` on installed packages | Compatible |
| Review probes | All completed. Results are in the findings. The scripts are not committed, because this stage delivers only a report |

**End-to-end run.** I started uvicorn with the runbook's options, a key-based policy and forwarded HTTPS headers, then connected with the official Python SDK client:

- Protocol `2025-11-25` was negotiated, and the policy exposed exactly 10 permitted tools.
- A repeated create returned the same result and left one task row.
- `/mcp/ready` returned 200 and plain HTTP returned 403.

**Handover claims checked**

| Claim | Result |
|---|---|
| 41 MCP tests pass on both databases | Confirmed |
| Baseline date-parsing failures were not caused by MCP | Confirmed |
| Concurrent creations with different keys do not duplicate | Confirmed. 6 parallel calls gave 1 task and 5 `possible_duplicate` |
| Failed Google updates leave the local event unchanged | Confirmed by the existing test |
| Concurrent updates are handled correctly | **Not confirmed on PostgreSQL.** See MCP-01 |

**Not tested:** live OAuth provider, Claude or ChatGPT, real Google or Telegram, Caddy, systemd, the VPS, load, and dependency vulnerability scanning. Frontend checks were not rerun, because the branch changes no frontend files.

## 7. Recommended order of work

| Order | Work | Findings |
|---|---|---|
| 1 | Change the user lock to `key_share=True`, with a PostgreSQL test | MCP-01, MCP-10 |
| 2 | Mark replays and include the date in check-in fingerprints | MCP-04 |
| 3 | Separate anonymous rate limits and add an edge limit | MCP-05 |
| 4 | Explain errors, and fix availability | MCP-08, MCP-09 |
| 5 | Connect Claude on staging and record the result | MCP-02 |
| 6 | Fix Google edits before enabling that tool | MCP-03, MCP-06, MCP-07 |
| 7 | Remaining Low items | MCP-11 to MCP-18 |

## 8. Production readiness

| Stage | Ready? | Conditions |
|---|---|---|
| Merge with MCP off | Yes | The existing suite passes, and the deadlock cannot occur because only MCP takes the conflicting user lock. Fixing MCP-01 first is still the safer order |
| Read-only pilot, one user | Yes, with conditions | Edge rate limit (MCP-05), a staging connection test (MCP-02), a short-lived key or verified OAuth, and only the `context`, `tasks` and `calendar` domains. Treat availability answers with care (MCP-08) |
| Task and native calendar writes | No | Fix MCP-01, MCP-04 and MCP-09, and pass the MCP suite on PostgreSQL |
| Google Calendar writes | No | Also fix MCP-03, MCP-06 and MCP-07 |

**Production database:** the owner confirmed on 2026-12-20 that production runs PostgreSQL. MCP-01 therefore applies directly and is the first fix. MCP-03 stays Medium: a slow Google call delays only the same user's writes, and the MCP-01 fix removes that delay for unrelated records. The SQLite results matter only for local development.
