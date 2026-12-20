# LifeOS MCP remediation report

| | |
|---|---|
| Branch | `feature/lifeos-mcp` |
| Responds to | [MCP_REVIEW.md](MCP_REVIEW.md), findings MCP-01 to MCP-23 |
| Starting commit | `96857aa` |
| Date | 2026-12-20 |
| Production database | PostgreSQL, confirmed by the owner |

Paths are relative to `backend/app/` unless they start with `docs/`, `scripts/` or `MCP_`. `mcp/` is short for `modules/integrations/mcp/`. Tests without a file name are in `tests/test_mcp/test_regressions.py`, which has one section per finding.

**Independence note:** the same model wrote the review and these fixes. For that reason every fix is backed by a test that was shown to fail without it, or by a repeatable check, and the final verifier should not rely on this report alone.

## 1. Result

**The code is ready for final verification. It is not yet proven with a real Claude client**, so requirement 25 stays open (MCP-02).

| Status | Count | Findings |
|---|---|---|
| Fixed | 10 | MCP-01, 05, 07, 08, 10, 11, 14, 15, 16, 17 |
| Fixed, with part of the recommendation rejected | 7 | MCP-03, 04, 06, 09, 12, 13, 18 |
| Partly resolved, needs the owner | 2 | MCP-02, 23 |
| No change, with reasons | 4 | MCP-19, 20, 21, 22 |

No finding turned out to be false. Eight specific recommendations were rejected because they would add risk or complexity without enough benefit. They are listed in section 5.

## 2. High and Medium findings

### MCP-01. UI and MCP edits of one task deadlock on PostgreSQL

- **Status:** Fixed
- **Root cause:** MCP locked the user row with `FOR UPDATE` and then the task. The UI locks the task and then inserts rows whose foreign keys need a lock on the same user row. Each waited for the other.
- **Change:** The user lock is now `FOR NO KEY UPDATE`. It still makes one user's MCP writes run one at a time and no longer blocks foreign key checks.
- **Files:** `mcp/execution.py`
- **Evidence:** The review's stress test on PostgreSQL 18.7, 60 simultaneous edits of one task:

  | | UI edits that failed | Deadlocks |
  |---|---|---|
  | Before | 38 | 58 |
  | After | 0 | 0 |

- **Tests:** `test_ui_and_mcp_edits_of_one_task_do_not_deadlock` for update, complete and add subtask. It waits until PostgreSQL reports the MCP call as blocked, so it does not depend on timing luck. All three fail when the fix is removed.
- **Limitations:** These tests need PostgreSQL and are skipped without it.

### MCP-02. No authorization provider or real client tested

- **Status:** Partly resolved. Needs the owner
- **Root cause:** Choosing a provider and connecting Claude need accounts and a public staging server that are not part of this repository.
- **Changes:**
  - A rejected token now logs which checks failed, by claim name only. `grant` means the token is valid but its subject and client match no grant.
  - The runbook now rules out dynamic client registration and explains why it breaks pinned grants.
  - It recommends a `los_` key sent as a request header for the first pilot. Claude's documentation lists this for custom connectors on all plans.
  - It includes a staging checklist, clearly marked as not yet performed.
- **Files:** `mcp/auth.py`, `docs/mcp/operations.md`
- **Tests:** `test_rejected_tokens_name_the_failed_claims`
- **Limitations:** No provider is named, because none has been tested. Recorded provider responses, which the review suggested, can only be added once there is one. Required claims were not relaxed, because each one is a security check.

### MCP-03. Locks held while waiting for Google

- **Status:** Fixed for PostgreSQL. The SQLite redesign is rejected
- **Root cause:** Google is called inside the open database transaction.
- **Change:** The MCP-01 lock change is enough on PostgreSQL. During the call the edited event stays locked and the same user's other MCP writes wait. Other UI writes continue.
- **Files:** `mcp/execution.py`, `docs/mcp/operations.md`
- **Evidence:** During a simulated 7-second Google call, the same user's unrelated UI write took 0.1 s. Before, it took 7.1 s.
- **Tests:** `test_slow_google_call_does_not_block_other_writes`
- **Rejected part:** Splitting the write into two transactions with a pending receipt. It would add a recovery state to every Google edit, only to help SQLite. Production uses PostgreSQL and the tool is off by default.
- **Limitations:** On SQLite a slow call still locks the whole database. The runbook says not to enable the tool there.

### MCP-04. Replayed receipts look like new successes

- **Status:** Fixed. Returning the original timestamp is rejected
- **Root cause:** A replay returned the stored result unchanged. Check-in receipts did not record which day they were for.
- **Changes:**
  - Every write result has `replayed`. Registration now fails for a write tool whose output lacks it.
  - Check-in results include `day`. Reusing the key on another local day returns a conflict with the reason `key_already_used_on_another_day`.
  - The key description and the client instructions ask for a fresh random key for each operation.
- **Files:** `mcp/registry.py`, `mcp/execution.py`, `mcp/tools/productivity.py`, `mcp/tools/tasks.py`, `mcp/tools/calendar.py`, `docs/mcp/README.md`
- **Tests:** `test_check_in_key_cannot_claim_another_day`, plus updated replay checks in `test_tasks.py`, `test_calendar.py` and `test_productivity.py`
- **Limitations:** A replay returns the result as first saved. If the record was later deleted, `replayed: true` is the signal to read it again. The original timestamp is not returned, because `replayed` and `day` cover the false-success cases.

### MCP-05. Anonymous traffic can lock out the real user

- **Status:** Fixed
- **Root cause:** Every request used the shared budget before its credential was checked.
- **Changes:**
  - API keys are checked locally first. Only a wrong key uses the shared budget.
  - OAuth tokens accepted in the last 10 minutes skip the shared budget. They are **still checked with the provider on every request**, so revocation stays immediate.
  - Unknown OAuth tokens must pass the shared budget before the provider is called, so a flood cannot be passed on to the provider.
  - IPv6 addresses are counted per /64 network.
- **Files:** `mcp/server.py`
- **Tests:** `test_anonymous_flood_does_not_lock_out_an_api_key`, `test_recognized_oauth_token_survives_flood_and_revocation_is_immediate`, `test_ipv6_hosts_share_one_network_bucket`
- **Correction to the review:** It noted that the Caddy example has no rate limit. Standard Caddy does not include one, so the runbook now lists the real options.
- **Limitations:** During an attack, a **new** OAuth connection may have to wait. An edge limit is still recommended.

### MCP-06. Google edits overwrite newer Google changes

- **Status:** Fixed for unrelated fields. ETag support is rejected
- **Root cause:** Every edit sent all fields, filled in from the local copy.
- **Changes:** Only fields that differ from the local copy are sent. This also covers the UI, whose form sends every field on save. An edit that changes nothing is not sent, and MCP reports it as `no_change`.
- **Files:** `modules/integrations/google_calendar/mapping.py`, `modules/integrations/google_calendar/sync_service.py`, `mcp/tools/calendar.py`
- **Evidence:** A title-only edit now sends `{"summary": "Renamed"}` and nothing else.
- **Tests:** `test_google_edit_sends_only_changed_fields`, `test_full_form_save_pushes_only_what_changed` (in `tests/test_google_calendar_sync.py`)
- **Rejected part:** Google ETags with `If-Match`.
  - The calendar sync documents "last write wins" as its policy. Changing that for the UI is a product decision.
  - Google's version tag covers the whole event, so unrelated updates could block edits until the next import, which runs every 30 minutes.
- **Limitations:** If the **same** field changed on both sides, the later edit still wins. The tool description says so. Start, end and all-day count as one unit.

### MCP-07. All-day Google edits can gain a day

- **Status:** Fixed
- **Root cause:** Days were checked in the profile timezone and converted in the Google calendar's timezone.
- **Change:** The requested local days are kept and rebuilt in the calendar's timezone before saving and sending.
- **Files:** `mcp/tools/calendar.py`, `modules/integrations/google_calendar/sync_service.py`
- **Tests:** `test_all_day_google_move_keeps_the_requested_day`, with the profile in UTC, Kolkata, New York and Auckland against a Kolkata calendar
- **Alternative not taken:** Separate date fields for all-day events. This fix needs no change to the tool's inputs.
- **Limitations:** The UI has the same weakness if the browser timezone differs from the Google calendar's. The server does not know the browser's timezone, so that needs a frontend change. See section 6.

### MCP-08. Birthdays and free events count as busy

- **Status:** Fixed
- **Root cause:** Availability ignored the event kind, and the import dropped Google's "Show as free" setting.
- **Changes:** The import stores `is_free`. Birthdays and free events no longer block time. Event results include `blocks_time`.
- **Files:** `modules/calendar/models.py`, `modules/calendar/schemas.py`, `modules/calendar/service.py`, `modules/calendar/sync_service.py`, `core/migrations.py`, `modules/integrations/google_calendar/mapping.py`, `modules/integrations/google_calendar/sync_service.py`, `mcp/tools/calendar.py`
- **Evidence:** The new column was added to an old-format table on both databases. Running the migration twice was safe, and the existing row read as not free.
- **Tests:** `test_birthdays_and_free_events_do_not_block_time`, `test_import_records_events_shown_as_free` (in `tests/test_google_calendar_sync.py`)
- **Limitations:** Existing Google events get the correct value at the next import. LifeOS's own all-day events still block the day, because LifeOS has no "free" setting for them.

### MCP-09. Errors do not say what to fix

- **Status:** Fixed. Automatic duration is rejected
- **Root cause:** Every refusal was reduced to one generic code.
- **Changes:** Refusals raised by the MCP layer carry a fixed `reason` and field names. Validation errors add fixed `reasons` codes. No record content or caller input is returned.
- **Files:** `mcp/errors.py` (new), `mcp/execution.py`, `mcp/tools/*.py`
- **Tests:** `test_errors_explain_what_to_fix`
- **Rejected part:** Keeping the duration when only `starts_at` is sent. The documented rule is that an omitted field stays unchanged, and silently moving the end breaks it. The error and the tool description now say to send both times.
- **Limitations:** Refusals from shared LifeOS services still return only the general code, because their text is not guaranteed to be safe.

### MCP-10. Tests never run on PostgreSQL

- **Status:** Fixed. CI not added
- **Root cause:** The test database was fixed to SQLite.
- **Changes:** Setting `TEST_POSTGRES_URL` runs the tests on PostgreSQL. Each test creates and drops its own database. The commands are in the guide, and the quality guide requires them for lock changes.
- **Files:** `tests/conftest.py`, `docs/mcp/README.md`, `code-quality.md`
- **Evidence:** See section 4.
- **Limitations:** The review asked for CI only "if the project adopts CI". The project has none, so the PostgreSQL run remains a manual step. The literal `call("...")` coverage check is unchanged, and the new regression tests fill the gaps the review named.

## 3. Low and informational findings

| ID | Status | Root cause and change | Files | Tests and limitations |
|---|---|---|---|---|
| MCP-11 | Fixed | Only tasks and events were checked for duplicates. Habits, goals and routines now return `possible_duplicate` for an active record with the same name, and accept `distinct_from`. One shared lookup replaces the task-only query | `core/name_match.py` (new), the repositories and services of `habits`, `goals`, `routines` and `tasks`, `mcp/tools/productivity.py` | `test_same_name_records_need_review`. Notes stay exempt, as the review allowed, because they have no identifying name |
| MCP-12 | Fixed in part | The 401 challenge now lists `scope`. HTTP 403 `insufficient_scope` is rejected, see section 5 | `mcp/server.py` | `test_challenge_lists_scopes` |
| MCP-13 | Fixed in part | The policy was loaded during import, so any error stopped LifeOS. Now MCP stays off, the error is logged and LifeOS starts. Live reload is rejected, see section 5 | `mcp/server.py`, `main.py` | `test_unusable_policy_disables_only_mcp`. On a real server with a missing policy, `/health` worked and `/mcp` returned 404. `/health` alone no longer proves that MCP is on, so the runbook says to check `/mcp/ready` |
| MCP-14 | Fixed | Failures rolled back together with their audit row. They are now saved in a short separate transaction, without content | `mcp/execution.py`, `mcp/models.py` | `test_failed_calls_are_audited_without_content`. The user rate limit bounds the volume, so no extra limiter was added. Requests without a known user appear only in the log |
| MCP-15 | Fixed | The 24-hour timer restarted with each deployment. Cleanup now runs daily at 00:09 IST | `mcp/server.py`, `main.py` | `test_audit_cleanup_runs_at_a_fixed_time` |
| MCP-16 | Fixed | Text was not checked for NUL. It is now refused before any database work | `mcp/execution.py` | `test_nul_is_refused_everywhere`. The code is `invalid_request`, not `invalid_arguments` as suggested, because it uses the shared refusal path |
| MCP-17 | Fixed | The shared task list returned top-level tasks only. Search, briefing and weekly overview now include subtasks with `parent_id`. Plain lists keep their default and gain `include_subtasks` | `modules/tasks/repository.py`, `service.py`, `schemas.py`, `mcp/tools/tasks.py`, `mcp/tools/context.py` | `test_subtasks_are_visible_in_search_and_briefings`. Subtasks of archived tasks stay hidden. UI lists are unchanged |
| MCP-18 | Fixed in part | One long text could exceed the result limit. Text over 8,000 characters is now shortened with a visible marker. Writes containing the marker are refused, so a shortened copy cannot replace the original | `mcp/execution.py` | `test_large_task_is_shortened_and_the_original_is_safe`. A marker is used instead of the suggested `truncated` flag, so one rule covers every tool. A task with several hundred subtasks can still exceed 64 KiB |
| MCP-19 | No change | Accurate. The review itself advised keeping it. Checking every request is what makes revocation immediate. MCP-05 now stops anonymous floods from reaching the provider | None | A provider outage still stops OAuth access. Keys keep working |
| MCP-20 | Deferred | Accurate. Upgrading Python affects the whole application and the server, so it needs its own project | None | `mcp` 1.30.0 stays pinned |
| MCP-21 | No change | Accurate. Enabling only the needed domains already reduces the list. The review asked for a size test only if the catalog grows, and it still has 34 tools | None | |
| MCP-22 | Rejected | Removing cancellation would drop a requested feature. Requirement 9 lists event cancellation, and requirement 14 asks for an enforceable approval mechanism | None | Still off by default and inconvenient by design |
| MCP-23 | Partly changed | See below | `mcp/tools/tasks.py` | `test_receipts_cannot_restore_lost_assignment_access` |

**MCP-23 details**

- **Specification file:** `MCP_REQUIREMENT.md` is still untracked. I saw no secrets in it, but it is the owner's file and the earlier handover left it out on purpose. Run `git add MCP_REQUIREMENT.md` to include it.
- **Worker count:** no code change. The only mention of two workers in `scripts/deploy.sh` is a comment. The real setting is in the server's systemd unit, which is not in the repository. The runbook states that limits apply per worker.
- **Former assignee retry:** it still returns `not_found`, because access has ended. It now adds the reason `already_saved_but_no_longer_visible`, so the assistant does not report a failure.

## 4. Verification

All runs used Python 3.10.12 in a separate environment and disposable databases.

| Check | Result |
|---|---|
| Full backend suite, SQLite | **1,496 passed, 86 skipped, 0 failed** in 557.5 s. 26 more passes than before this work |
| MCP and Google sync tests, PostgreSQL 18.7 | **96 passed, 0 skipped** |
| Calendar, goals, habits, routines, search and task tests, PostgreSQL 18.7 | **36 passed** |
| Lock tests repeated five times, PostgreSQL | 4 passed every time |
| Mutation checks | **22 of 22 caught**. Each removes one fix in a scratch copy and confirms a test fails. They cover every finding with a code fix except MCP-10 and the new reason in MCP-23 |
| `ruff check app`, MCP format check, catalog check | Passed |
| Schema migration on an old-format table, both databases | Passed, and safe to repeat |
| Real uvicorn process with the official Python client | Protocol 2025-11-25, 10 permitted tools, a repeated create left one task and one `replayed` audit row |

- **Skipped tests:** the 82 skips from before, plus the 4 lock tests that need PostgreSQL.
- **After the full run:** only the setup of the deadlock tests changed. The MCP suite was then repeated on both databases (SQLite: 65 passed, 4 skipped).
- **Why that setup changed:** the mutation check showed that my first deadlock tests passed even without the fix. They were corrected, and all four lock tests now fail when the fix is removed.

**Not tested:** Claude, ChatGPT, a real OAuth provider, real Google or Telegram, Caddy, systemd, the VPS and load. Frontend tests were not run, because no frontend file changed.

## 5. Rejected recommendations

| Finding | Recommendation | Why it was rejected |
|---|---|---|
| MCP-03 | Two-phase receipts | Adds a recovery state only to help SQLite, which is not used in production |
| MCP-04 | Return the original timestamp | `replayed` and `day` already prevent the false success |
| MCP-06 | Google ETags | Changes a documented policy for the UI, and unrelated updates could block edits until the next import |
| MCP-09 | Keep the duration automatically | Breaks the rule that omitted fields stay unchanged |
| MCP-12 | HTTP 403 `insufficient_scope` | Needs the message body parsed before the SDK sees it. Grants are capped by the operator, so asking the user for more scope often could not succeed. The specification says SHOULD, not MUST |
| MCP-13 | Live policy reload | Optional in the review. A restart takes seconds, and reloading credentials in a running process adds its own risks. OAuth revocation is already immediate |
| MCP-18 | A `truncated` field | A marker in the text covers every tool and also protects against writing it back |
| MCP-22 | Remove cancellation | It is a stated requirement |

## 6. Compatibility and things to know

**Existing app behavior that changes**

- Saving a Google event in the UI sends only changed fields, and sends nothing if no Google field changed.
- Calendar and task list API responses gain the fields `is_free` and `parent_id`. Nothing was removed.
- The `calendar_events` table gains the `is_free` column through the normal startup migration.

**MCP contract changes** (MCP has not been released)

- All write results gain `replayed`. Check-ins gain `day`. Event details gain `blocks_time`. Google edits can return `no_change`.
- Creating a habit, goal or routine with a name already in use returns `possible_duplicate`.
- All changes are in the regenerated [catalog](docs/mcp/catalog.md).

**Found during this work**

- **Fixed:** an unknown profile timezone fell back to India time in MCP but to UTC in task and habit services. MCP now uses UTC too.
- **Not fixed, outside this scope:** the UI weakness described under MCP-07.

**If this branch was already run against a PostgreSQL development database:** the `mcp_audit.outcome` column must be widened, because new failure codes are longer than the old limit. Dropping the empty `mcp_audit` table and restarting is enough. Production is not affected, since the table does not exist there yet.

## 7. For the final verifier

1. Read `mcp/server.py` `_authorize` first. It is the most security-sensitive change.
2. Run the commands in the [guide](docs/mcp/README.md#feature-checklist), including the PostgreSQL step. Check that the MCP-01 and MCP-03 tests ran and were not skipped.
3. Review `modules/integrations/google_calendar/mapping.py`, because it changes what the UI sends to Google.
4. Keep MCP-02 open until the [staging checklist](docs/mcp/operations.md#staging-connection-checklist) has dated results.
