# LifeOS MCP final verification

| | |
|---|---|
| Branch and commit | `feature/lifeos-mcp` at `a9fa8e1` |
| Compared with | Base `86bb3a6`, first review `0349ef0`, remediation `33b4093` |
| Date | 2026-12-20 |
| Application code changed by this review | None |

## 1. Verdict

# APPROVED WITH MINOR LIMITATIONS

No unresolved material security, correctness or data integrity problem was found. The approval covers the code on this branch:

- **Merging with MCP off:** approved.
- **A staging pilot:** approved.
- **Production use:** only after the blockers in section 8 are cleared. The main one is that the hosted Claude connector has never been connected.

### How independent this review is

The brief says Codex addressed the review findings. The commit history shows otherwise: the review (`976bdc3`) and the remediation (`33b4093`, `a9fa8e1`) were both made by Claude Opus 5.5 in the same working session as this verification. Codex wrote only the original implementation.

I reduced that bias by testing a clean export of the committed code, writing new probes instead of reusing the remediation's tests, and removing each fix to see whether a test notices. The probes did find problems in the remediation itself (FR-01, FR-03). It is still self-review. **For a truly independent approval, have another person or model read `mcp/server.py` `_authorize` and repeat section 4.**

Evidence labels: **Verified** means I ran it for this review. **Inspected** means I read the code but did not run that case. **Assumed** means neither. `mcp/` is short for `backend/app/modules/integrations/mcp/`.

## 2. Status of every original finding

"Mutation" means I removed the fix in a scratch copy and a test failed.

| ID | Original severity | Status now | Evidence |
|---|---|---|---|
| MCP-01 UI and MCP deadlock | High | **Resolved** | Verified. All 4 lock tests pass on PostgreSQL and all 4 fail without the fix |
| MCP-02 No provider or real client | High | **Partly resolved** | Verified: Claude Code connected with an API key (section 4). Not tested: the hosted Claude connector and any OAuth provider |
| MCP-03 Locks during Google calls | Medium | **Resolved on PostgreSQL** | Verified by the same lock tests. SQLite limitation is documented |
| MCP-04 False success on replay | Medium | **Resolved** | Verified, 2 mutations |
| MCP-05 Anonymous lockout | Medium | **Resolved** | Verified, 2 mutations. OAuth was tested with a simulated provider |
| MCP-06 Google overwrites | Medium | **Resolved for unrelated fields** | Verified, 1 mutation. See FR-03 for a side effect |
| MCP-07 Extra day on all-day edits | Medium | **Resolved** | Verified in 4 timezones, 2 mutations |
| MCP-08 Birthdays block time | Medium | **Resolved** | Verified, 2 mutations |
| MCP-09 Unhelpful errors | Medium | **Resolved** | Verified, 1 mutation. Claude recovered from a real conflict on its own |
| MCP-10 No PostgreSQL testing | Medium | **Resolved** | Verified. I used the documented setting. Still a manual step, because there is no CI |
| MCP-11 Duplicates | Low | **Resolved** | Verified, 1 mutation |
| MCP-12 OAuth scopes | Low | **Resolved in part** | Verified for 401, 1 mutation. The 403 response was rejected, and I agree |
| MCP-13 Bad policy stops LifeOS | Low | **Resolved** | Verified, 1 mutation. A real server check was done during remediation |
| MCP-14 Failures not audited | Low | **Resolved** | Verified, 1 mutation. The live run recorded `forbidden` and a conflict |
| MCP-15 Cleanup never runs | Low | **Resolved** | Verified for the schedule, 1 mutation. The nightly run itself was not observed |
| MCP-16 NUL characters | Low | **Resolved** | Verified, 1 mutation. Related gap in FR-05 |
| MCP-17 Missing subtasks | Low | **Resolved, with a regression** | Verified, 2 mutations. See FR-01 |
| MCP-18 Large records | Low | **Resolved** | Verified, 2 mutations |
| MCP-19 Provider call per request | Info | **Accepted** | Inspected. Keeps revocation immediate |
| MCP-20 Python 3.10 end of life | Info | **Open, deferred** | Whole-application upgrade. See section 7 |
| MCP-21 Large tool list | Info | **Accepted** | Verified in part: limiting domains reduced the list from 34 to 23 tools in the live run |
| MCP-22 Remove cancellation | Info | **Rejected, agreed** | Required by requirements 9 and 14. Off by default |
| MCP-23 Housekeeping | Info | **Partly open** | `MCP_REQUIREMENT.md` is still untracked. The worker count on the server is unknown |

### Are the rejections justified?

| Rejected recommendation | My assessment |
|---|---|
| MCP-03 two-phase receipts | Agree. It helps only SQLite |
| MCP-04 original timestamp | Agree. `replayed` is enough |
| MCP-06 Google version checks | Acceptable for now. The owner should confirm that "last write wins" is the policy they want |
| MCP-09 automatic duration | Agree. Claude sent both times without difficulty in the live run |
| MCP-12 HTTP 403 for missing scope | Agree. The specification says SHOULD. Document it if a client needs it |
| MCP-13 live policy reload | Acceptable for a few users. It would not scale to many, because adding or revoking a user needs a restart |
| MCP-18 separate `truncated` field | Agree |
| MCP-22 remove cancellation | Agree |

## 3. Newly discovered issues

None blocks the merge. None was fixed, because this stage is review only.

### FR-01. Finished tasks still show open subtasks as overdue

- **Severity:** Low. **Introduced by the remediation** of MCP-17
- **Evidence:** Verified on both databases. After completing a parent task, its unfinished subtask with a past date still appeared as overdue in `get_daily_briefing`. The UI-style overdue list showed none.
- **Impact:** The assistant may remind the user about work that is already finished.
- **Recommendation:** Hide subtasks whose parent is completed or cancelled, next to the existing archived check in `modules/tasks/repository.py`. **Fix this before relying on the briefing.**
- **Test:** Complete a parent with a dated open subtask and expect no overdue entry.
- **Follow-up after this review:** fixed in `modules/tasks/repository.py` with the test `test_subtasks_of_a_finished_task_are_not_open_work`. Search still finds these subtasks, and reopening the task brings them back.

### FR-02. An import that overlaps an edit can show old data for a while

- **Severity:** Low. Existed before this branch
- **Evidence:** Verified. When a Google import had already downloaded events and an edit then completed, the import restored the old title in LifeOS. Google kept the new title.
- **Impact:** LifeOS shows old data until the next import, which runs every 30 minutes. Google stays correct.
- **Recommendation:** Skip imported rows that changed locally after the download started.

### FR-03. Setting a Google field back to the value LifeOS already shows does nothing

- **Severity:** Low. **Introduced by the remediation** of MCP-06
- **Evidence:** Verified. If a title was changed in Google but not yet imported, entering the title that LifeOS still shows sends nothing.
- **Impact:** MCP correctly reports `no_change`. The UI shows a normal save, and the next import brings back Google's value.
- **Recommendation:** Accept it, or import again before comparing.

### FR-04. An unreadable receipt gives misleading advice

- **Severity:** Low
- **Evidence:** Verified. A stored receipt with an older format returned `invalid_arguments`, and one that can no longer be decrypted returned `internal_error`. Receipts never expire, so a future required output field would trigger the first case.
- **Impact:** The assistant may retry with a new key. Most tools would then report a possible duplicate, but a sticky note would be saved twice.
- **Recommendation:** Return a specific reason such as `already_saved_but_receipt_unreadable`. Add to the feature checklist that new output fields need a default.

### FR-05. Extreme dates are reported as internal errors

- **Severity:** Low
- **Evidence:** Verified. Years 1 and 9999, and deeply nested input sent straight to the executor, returned `internal_error`. Nothing was saved and the server kept running.
- **Recommendation:** Limit accepted dates to a sensible range.

### FR-06. Assistants do not always follow the guidance

- **Severity:** Informational
- **Evidence:** Verified in one live session with Claude Haiku 4.5. It set the priority to high without being asked, did not search before creating, and used a readable key (`task-invoice-20261220-001`) despite the instruction to use a random one. The recommended assistant instructions were not installed for this test.
- **Impact:** The server's duplicate check and `replayed` marker limit the damage, which shows why they matter. An invented priority is saved as given.
- **Recommendation:** Install the instructions from `docs/mcp/README.md`, then review the first results.

### FR-07. Known vulnerabilities in other LifeOS dependencies

- **Severity:** Medium for LifeOS as a whole. **Not caused by this branch**
- **Evidence:** Verified with `pip-audit` on the installed versions. `mcp` and the packages it added have none.

| Package | Advisories | Used for | Action |
|---|---|---|---|
| `pillow` 12.3.0 | 42 | Reading map tiles for travel PDFs | Fixed in 13.0.0, which **needs Python 3.11 or newer**. Upgrade Python first |
| `dnspython` 2.8.0 | 2 | Email address checks | Check for a newer version |
| `ecdsa` 0.19.2 | 2 | Installed with `python-jose` | Timing attack on a signature type LifeOS does not appear to use |
| `python-jose` 3.5.0 | 1 | LifeOS login tokens | Concerns public keys. LifeOS uses a shared secret with a fixed algorithm, so it appears not to apply (inspected) |

`pillow` is not pinned in `requirements.txt`, so the version on the server may differ. Check it there.

**Correction:** this report first recommended upgrading `pillow` directly. That is not possible on the production Python 3.10, where 12.3.0 is the newest version that installs. Exposure is limited: LifeOS opens images with it in one place, `modules/travel/export_tiles.py`, and only map tiles from the configured tile server. User uploads are not opened with it (inspected). After this review, that code was limited to PNG and JPEG tiles. Any other format now gives the plain map. This shuts out most of the affected decoders, but not flaws in PNG or JPEG handling, so the upgrade is still needed.

## 4. Test execution results

All runs used Python 3.10.12, a clean export of `a9fa8e1`, disposable databases and synthetic data.

| Check | Result |
|---|---|
| Full backend suite, SQLite | **1,496 passed, 86 skipped, 0 failed** in 486 s. Skips need a live judge, opt-in content, `pypdf`, LibreOffice or PostgreSQL |
| MCP and Google sync tests, PostgreSQL 18.7 | **96 passed, 0 skipped** |
| Mutation checks | **22 of 22 caught** |
| `ruff check app` and MCP formatting | Passed |
| User isolation, both databases | **No leaks** (see section 5) |
| Permission matrix, both databases | **53 of 53 denied** (see section 5) |
| Upgrade from the base release, PostgreSQL | Passed. Existing events kept their data and got the new column |
| Rollback to the base release, PostgreSQL | Passed. The old code can still save events |
| 40 parallel calls by one user | All succeeded |
| Notifications | 4 writes and 1 replay created exactly 4 queued messages |
| Google accepted an edit, then the database failed | Reported as an error. A retry with the same key finished correctly |
| Frontend tests | Not run. No frontend file changed |

### Protocol checks on a real server

Verified against uvicorn with the runbook's options on PostgreSQL. HTTPS was **simulated** with the forwarded header that a proxy would send.

| Case | Result |
|---|---|
| Version negotiation | `2025-11-25`. Older `2025-03-26` accepted. Newer `2026-07-28` answered with `2025-11-25` |
| Notification, ping | 202, empty result |
| Invalid version header, JSON or content type | 400 |
| GET and DELETE | 405 |
| Missing, unknown or cookie-only credentials | 401 |
| Plain HTTP, wrong host, unknown origin | 403 |
| Two users connected | 23 and 6 tools, each matching its grant |
| Log contents | No credentials, task titles or event titles |

### Real Claude client

Claude Code 2.1.292, using Claude Haiku 4.5, connected to that local server with an API key. In one session it:

- resolved "next Monday" from the profile clock and saved the invoice task with the right date
- created a dentist appointment and moved it to 4 PM, keeping one hour
- used a wrong revision, got a conflict, read the event again and succeeded
- reported that creating a goal was not available to it

The saved rows in PostgreSQL matched its report.

**This is not a test of the hosted connector in claude.ai.** That path uses Anthropic's servers, a public address, real certificates and possibly OAuth. None of those were tested.

### Performance

Measured on PostgreSQL on a development Mac with nothing else of mine running. The account had 7,000 tasks, 3,000 events, and 30 habits with a year of history.

| Tool | Median | Slowest of 12 |
|---|---|---|
| Daily briefing | 73 ms | 123 ms |
| List habits | 175 ms | 239 ms |
| Search tasks | 52 ms | 63 ms |
| Other tools measured | 20 to 27 ms | up to 93 ms |
| 10 briefings at once | 559 ms in total | No errors |

The production server has 2 CPU cores and 4 GB of memory, so it will be slower. These numbers show no obvious scaling problem. They are not a production forecast.

## 5. Security assessment

**No material vulnerability found in the MCP code.**

| Area | Result | Basis |
|---|---|---|
| User isolation | A second user owned data in 9 areas: tasks, calendar, habits, goals, routines, planner, notes, memory and wishlist. All 34 tools were called as another user. Nothing was returned or changed. Knowledge notes had no second-user data in this test | Verified; knowledge notes inspected |
| Permissions | Removing any single required permission from any tool gave `forbidden` in 53 of 53 cases | Verified |
| Identity | Taken from the credential only. A supplied `user_id` is rejected | Verified |
| OAuth checks | Issuer, audience, expiry, type, subject and client | Verified with a simulated provider |
| Revocation | OAuth: next request. API key: after a restart | OAuth verified, key inspected |
| Flooding | Known credentials keep working. Unknown tokens cannot flood the provider | Verified |
| Off by default | All MCP paths return 404 without a policy | Verified in the first review. That code path is unchanged in effect |
| Audit | Success, replay, denial and failure recorded without content | Verified |
| Destructive actions | Cancellation needs prior operator approval | Verified |

**Remaining security limits**

- A stolen API key works until it expires or is removed and the server restarts. Use short expiry dates.
- Text stored in LifeOS can contain instructions aimed at the assistant. The server labels it as untrusted, but only the client can ignore it. Keep sensitive reads and Google writing on separate connections.
- During an attack, a new OAuth connection may have to wait. Existing ones continue.

## 6. Requirements coverage

| § | Topic | Status |
|---|---|---|
| 1 | Vision | Met in a local test with Claude Code. Daily use not proven |
| 2, 3, 20 | Analysis and design | Met |
| 4, 5, 7 | Architecture, modules, registry | Met |
| 6 | Protocol | Met, verified on a real server |
| 8 | Tasks | Met, except FR-01 |
| 9 | Calendar and Google | Mostly met. Real Google never tested. FR-02, FR-03 |
| 10 | Other domains | Met. Sensitive domains excluded with reasons |
| 11 | Combined tools | Mostly met. FR-01 |
| 12 | Conversation workflow | Met for the two examples in the requirements. FR-06 |
| 13 | Authentication | Code met. No OAuth provider proven |
| 14 | Privacy and approvals | Met |
| 15 | Idempotency | Met. FR-04 |
| 16 | Audit | Met |
| 17 | Time handling | Met. FR-05 |
| 18, 21, 22, 23 | Future features | Met. Gates run by hand, without CI |
| 19 | Performance | Met in local measurements. Not measured on the server |
| 24 | Existing behavior | Met. Deadlock fixed, notifications verified |
| 25 | Acceptance | **Partly met.** Hosted Claude connection outstanding |
| 26, 27 | Deliverables and maintainability | Met |

**Adding future features:** the pattern works well. A new tool needs one typed function and one registration line. Tests reject a missing permission, schema, example call or catalog update, and registration now also rejects a write tool without the replay marker. Two gaps remain: nothing forces the PostgreSQL run, and nothing warns about output changes that would break old receipts (FR-04).

## 7. Remaining risks and limitations

| Risk | Status |
|---|---|
| Hosted Claude, ChatGPT and OAuth providers | Not tested |
| Real Google Calendar and Telegram | Not tested. Simulated only |
| Caddy, systemd and the production server | Not tested |
| A Google change and the LifeOS save are not one transaction | Accepted and documented. A retry recovers, as verified |
| The same Google field edited on both sides | The last edit wins, by existing policy |
| One process for the app and MCP | Heavy MCP use can slow LifeOS |
| Adding or removing users | Needs a file edit and restart. Suitable for a few users only |
| Python 3.10 no longer receives security fixes | Affects all of LifeOS. Plan an upgrade |

## 8. Deployment blockers

**Before merging with MCP off:** none.

**Before turning MCP on in production:**

1. Complete the [staging checklist](docs/mcp/operations.md#staging-connection-checklist) with the hosted Claude connector and record the results. An API key is the simplest start.
2. Confirm through the real Caddy server that HTTPS, host and client address reach LifeOS correctly. Every MCP request depends on this.
3. Set up and check a rate limit in front of LifeOS, and confirm how many workers run.
4. Take a verified database backup.

**Before enabling specific features:**

| Feature | Condition |
|---|---|
| Daily briefing as a trusted summary | FR-01, fixed after this review |
| Task and calendar writes | Pass steps 1 to 4 with read-only access first |
| Google editing | Test one edit against a real, non-critical Google calendar |
| OAuth instead of a key | Choose and test a provider |

**Recommended separately:** upgrade Python to 3.11 or newer, then `pillow` (FR-07 and MCP-20). This matters whether or not MCP is used.

## 9. Final readiness verdict

**APPROVED WITH MINOR LIMITATIONS.** The earlier High-severity code defect is fixed and well tested. The new issues are Low severity, apart from existing dependency advisories outside this branch. What remains is proof in the real environment, which code review cannot provide.
