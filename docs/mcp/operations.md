# MCP deployment and operations

This is a rollout guide for an approved release. No public service or provider is provisioned by this repository. Keep the endpoint off until review, local tests and staging verification are complete. The existing deploy script pulls main. Do not use it to preview a feature branch.

## Quick setup

Enough for personal use with Claude. No policy file or OAuth provider is needed.

1. In backend/.env set `MCP_ENABLED=true` and `PUBLIC_BASE_URL=https://your-domain`, then restart LifeOS. In development leave PUBLIC_BASE_URL empty to use `http://127.0.0.1:8000`. Plain HTTP is accepted only for 127.0.0.1 and localhost.
2. In LifeOS open Integrations, find Claude (MCP), choose what Claude can see and create a key.
3. Copy the shown command into a terminal, or add the URL and header to a custom connector in Claude.

How these keys behave:

- The key is shown once and only its SHA-256 digest is stored, in the mcp_keys table. It expires after 30, 90 or 365 days.
- A key belongs to the user who created it and holds only the domains they ticked, plus the profile clock (context:read). It is read-only unless they allow changes. Scopes are fixed at creation. A new tool that needs only those scopes does become available to existing keys.
- Revoking takes effect on the next request in every worker, without a restart.
- Finance, health, jobs, Knowledge Notes, sticky notes and Q&A are marked private and are off until ticked. Their records go to Claude when it uses them. Q&A includes deep personal entries.
- Memory, Google event editing and cancellation are not offered.
- Keys created before an area was added do not include it. Create a new key, then revoke the old one.
- Tick only what you use. Each area adds its tools to what the client has to load.
- If MCP_CONFIG_FILE is also set, that policy supplies the origin and caps every user key. A broken file keeps MCP off.
- Any signed-in user of the server can create keys for their own data while MCP_ENABLED is true.
- Unrecognized keys share the anonymous request budget described under troubleshooting. A recognized one skips it for 10 minutes after its last use.

The rest of this guide covers the edge proxy, monitoring and the optional policy file.

## ChatGPT OAuth

The same `MCP_ENABLED` switch enables Claude keys and built-in ChatGPT OAuth. Each ChatGPT connection still requires explicit consent. Use it with the same public HTTPS origin for the LifeOS web app and MCP. The anonymous probe and OpenAI API billing are unrelated to this flow.

### Enable on a reviewed deployment

1. Ship backend and frontend together using the normal deployment process. The existing `python -m app.core.schema_bootstrap` step creates `mcp_chatgpt_clients` without rewriting any Claude keys. No new dependencies or separate process are required.
2. Set `MCP_ENABLED=true` and `PUBLIC_BASE_URL=https://lifeos.example.org` (substitute your origin, excluding /mcp), then restart LifeOS. If Claude already uses these settings, deploy the update with the existing environment. An operator file still caps permissions and takes precedence for the origin. When it specifies an external OAuth issuer, the local issuer stays off. Keep that issuer and follow its registration process.
3. Forward the exact paths below to LifeOS with the original Host and scheme. Keep query, credential and body logging disabled. GET `/mcp` without credentials must return 401 with a resource_metadata challenge. Check these URLs from outside the host.

```bash
base=https://lifeos.example.org
curl -i "$base/mcp"
curl -fsS "$base/.well-known/oauth-protected-resource/mcp"
curl -fsS "$base/.well-known/oauth-authorization-server"
```

The resource should be the exact server URL ending in /mcp. The issuer is the HTTPS origin. Expect S256, issuer identification, the Angular authorization page at /connect/chatgpt and POST /mcp/oauth/token. Proxies serving the SPA separately should send a no-referrer policy and prohibit framing on the authorization page. Do not cache that page, consent responses, registration or token responses.

### Connect a private ChatGPT account

Open LifeOS and ChatGPT in separate tabs. These steps use the built-in LifeOS issuer. Replace `https://lifeos.example.org` throughout with the public origin shown on your LifeOS card.

#### 1. Get the callback from ChatGPT

In **LifeOS → Integrations → ChatGPT (MCP)**, copy **Server URL**. In [ChatGPT Plugins](https://chatgpt.com/plugins), choose **+ → Add custom MCP server**.

| Field | Value |
| --- | --- |
| Name | LifeOS App |
| Description | Manage my LifeOS tasks and calendar |
| Icon | Leave blank for initial setup |
| Connection | Server URL |
| Server URL | Paste the card URL, e.g. `https://lifeos.example.org/mcp` |
| Authentication | OAuth |
| Advanced OAuth settings → Registration method | User-Defined OAuth Client |

Copy **Callback URL** from ChatGPT. Keep this form open.

#### 2. Create the client in LifeOS

On the ChatGPT card, enter a distinct name, paste the exact callback, select only the areas you need and choose an expiry. Start with writes unchecked. Choose **Create OAuth client**. Keep the one-time secret visible until you have copied it into ChatGPT. Never paste it into a chat, URL or screenshot.

Use a separate registration per account. A new exchange replaces the previous session for that registration.

#### 3. Finish Advanced OAuth settings in ChatGPT

| Field | Value |
| --- | --- |
| OAuth client ID and OAuth client secret | Copy the matching pair from LifeOS |
| Token endpoint auth method | `client_secret_basic` (LifeOS also accepts `client_secret_post`) |
| PKCE | Enable S256 if prompted |
| Default scopes | `lifeos` |
| Base scopes | `offline_access` for session renewal |
| Registration URL | Leave blank for this predefined client |
| OIDC | Leave disabled |

Keep the discovered endpoints. If discovery fails, run the deployment checks above. For manual entry use these values on your own origin.

| Field | Example |
| --- | --- |
| Auth URL | `https://lifeos.example.org/connect/chatgpt` |
| Token URL | `https://lifeos.example.org/mcp/oauth/token` |
| Authorization server base | `https://lifeos.example.org` |
| Resource | `https://lifeos.example.org/mcp` |

Review the warning and create the private plugin. Sign in to the same LifeOS account, check the name, areas, write access, expiry and renewal permission, then choose **Allow access** if correct. Click **Done** on the LifeOS card to clear the secret and refresh status.

#### 4. Verify a real tool call

Seeing **LifeOS App** under connected plugins confirms the listing. **Allow low-risk tools** controls approval prompts. LifeOS still enforces the permissions you granted.

In a new chat select **@LifeOS App** and try these prompts with the corresponding areas enabled.

- Clock — “Call lifeos_get_local_time now. Return the exact time and timezone from the tool.”
- Tasks — “Call lifeos_list_tasks and return only the total.”
- Sequential calls — “Call lifeos_get_local_time twice. Show both results separately.”

Check the tool activity in ChatGPT. On a systemd deployment, match the time, tool name and successful outcome for each call in the server log.

```bash
journalctl -u lifeos --since '10 minutes ago' --no-pager | grep mcp_call
```

Test writes only on a disposable staging account with writes explicitly enabled. Ask ChatGPT to create a uniquely named test task, then retrieve it in a new chat and compare its ID with the original result and the LifeOS UI. Remove the test task in LifeOS.

#### Callback mismatch and recovery

[OpenAI documents two callback formats](https://developers.openai.com/plugins/build/auth). A blank callback in LifeOS selects `https://chatgpt.com/connector_platform_oauth_redirect`. A specific connector may send `https://chatgpt.com/connector/oauth/{callback_id}` even when the form showed the first URL.

1. On the LifeOS error page, inspect only the `redirect_uri` parameter in the browser address bar. Decode URL escapes such as `%2F` to `/`. Keep the full authorization link private.
2. Verify the callback belongs to your ChatGPT connector on `https://chatgpt.com`. Create a replacement LifeOS client with that exact decoded URL, including the real callback ID. Each client allows one callback.
3. Update both credentials on the same ChatGPT connector. Start a fresh connection from ChatGPT instead of refreshing the old consent page. Verify execution and revoke the obsolete registration.

#### Revocation

Revoke an individual registration from the ChatGPT card. This removes its outstanding code and both tokens. Revoking a ChatGPT registration leaves Claude keys usable. Turning off `MCP_ENABLED` and restarting disables the built-in issuer and, unless an operator policy still allows them, personal keys. Revoke registrations before disabling to prevent reactivation.

The fixed `lifeos` scope represents the domains saved per registration, including the profile clock when permitted. `offline_access` enables refresh. Each code lasts two minutes and requires S256 PKCE. Access lasts at most 15 minutes. Refresh rotates both tokens and never extends the selected registration expiry. The token exchange requires the canonical resource for both grants. Missing, expired, replayed or mismatched credentials fail closed. Inspect sanitized registration, consent and token events and the existing execution audits. Do not publish a private registration or share its secret.

## Configure credentials

1. Choose a public HTTPS origin without a trailing slash. Use its exact `/mcp` URL as the OAuth resource. No query string, prefix rewrite, trailing slash or redirect is expected. Use a dedicated, least-privileged test user first. Verify the immutable LifeOS user ID through the existing authenticated profile. Check its timezone.
2. Store a UTF-8 JSON policy outside the repo, static directory and uploads. Restrict it to the service account, for example mode 0600. Keep backups private. Point `MCP_CONFIG_FILE` in backend/.env or the systemd environment at its absolute path. An unreadable file or an unknown property, tool, domain or scope turns MCP off and logs `MCP is disabled`. The rest of LifeOS still starts, so a healthy /health does not prove that MCP is on. Validate offline before restarting and check /mcp/ready afterwards. All policy edits, including revoking a key listed in the file, require a restart.
3. Prefer an external OAuth authorization server. Choose one supporting [MCP authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization), discoverable issuer metadata, exact redirect allowlists, authorization code with required S256 PKCE, consent, short-lived access tokens, revocation, secure refresh rotation, resource indicators and authenticated [RFC 7662 introspection](https://www.rfc-editor.org/rfc/rfc7662). Register the connector and a separate confidential introspection client. Pin the HTTPS issuer and introspection URL. Do not accept resource URLs or provider endpoints from tool arguments.
4. Configure the provider to issue access tokens for the full resource URL and to return active true, exact iss, aud string or array containing the resource, sub, client_id, integer exp, space-delimited scope and token_type Bearer. If present, nbf must be reached and token_use must be access or access_token. The provider must distinguish access tokens from ID and refresh tokens and support Basic client authentication on introspection. The endpoint is queried on each request with no token cache. An issuer that omits these required claims needs configuration before use. End-user subject and connector client ID together select the grant. Effective scopes are the intersection. Set the provider's scope defaults and consent screen to least privilege. Each rejected token logs an `mcp_token` event naming the failed claims, never their values. `grant` means the token is valid but its subject and client ID match no grant.
5. Use a pre-registered client, or a client ID metadata document whose client ID stays the same. Do not use dynamic client registration. [Claude registers a new client on every fresh connection](https://claude.com/docs/connectors/building/authentication.md) that way, so the pinned grant stops matching after a reconnect.

No provider has been tested with LifeOS yet. Record the first one that passes the staging checklist below.

Example read-only policy with illustrative values. Replace every placeholder privately.

```json
{
  "origin": "https://lifeos.example.org",
  "oauth": {
    "issuer": "https://identity.example.org",
    "introspection_url": "https://identity.example.org/oauth/introspect",
    "client_id": "lifeos-resource",
    "client_secret": "REPLACE_IN_PRIVATE_FILE"
  },
  "grants": [{
    "client_id": "registered-connector",
    "subject": "verified-provider-subject",
    "user_id": "existing-lifeos-user-id",
    "scopes": ["context:read", "tasks:read", "calendar:read"]
  }],
  "domains": ["context", "tasks", "calendar"],
  "disabled_tools": [],
  "sensitive_tools": [],
  "writes": false,
  "browser_origins": [],
  "requests_per_minute": 60,
  "audit_days": 30
}
```

### Optional static bearer key

This is the simplest first pilot, because it needs no OAuth provider. A connector that supports custom bearer headers can connect without an issuer. Use a new high-entropy key per connection. The `los_` prefix is reserved and prevents keys from being sent to introspection. Unlike OAuth, possession alone conveys the configured grants until expiry or removal. Generate the key locally in a private directory. This writes the key once to a new private file and prints only its digest.

```bash
umask 077
python3 - <<'PY'
import hashlib, secrets
key = "los_" + secrets.token_urlsafe(32)
with open("connector.key", "x", encoding="ascii") as target:
    target.write(key)
print(hashlib.sha256(key.encode()).hexdigest())
PY
```

Remove the oauth object for a key-only installation. Replace the example grant with one containing client_id (a unique connection label), user_id, scopes, key_sha256 (64 lowercase hex characters), and a required future expires_at such as an offset-aware ISO timestamp. Omit subject. Use a short expiry. Transfer the key into the connector's protected credential store, then remove the temporary copy securely. The operator file has no key-issuing route. Users create their own keys as described in Quick setup. Never paste a key into a URL, source, log or conversation.

### Policy changes

- Start with read-only scopes. Both the tool domain and each scoped domain must be enabled. The catalog shows required scope combinations. Disable an individual operation using its full name in disabled_tools. To cut off a data domain including aggregates remove the domain or its scope. Revoking a single list tool may leave other intentional reads of that domain available.
- For ordinary writes enable writes and grant the relevant read and write scopes. Restrict unused tools. Sensitive tools also need exact entries in sensitive_tools. Google editing needs lifeos_update_google_event, calendar:read, calendar:write, calendar:google_write and an existing writable two-way connection.
- Native cancellation is permanent. Keep it disabled. For an exceptional, reviewed single cancellation, grant calendar:read and calendar:cancel, opt in lifeos_cancel_event and writes, and add a cancellation object to that one grant. Set event_id and updated_at to the independently verified native event and its exact revision. Set expires_at a few minutes ahead. Use an operator-controlled deployment channel. After the operation remove approval and restart. Google, mirrored, immutable and recurring events are ineligible. A changed revision invalidates the approval. Deletion consumes the targeted ID. There is no general delete approval.
- Browser requests with Origin require an exact HTTPS browser_origins entry. Use the existing CORS allowlist as well for browser fetches. Server-to-server clients generally omit Origin. Reject unexpected origins without making the allowlist public or adding wildcards.

## Install and verify on staging before the VPS

Back up using [the recovery runbook](../../runProject.md#database-and-attachment-backups). Use an isolated database with vendor credentials disconnected. Keep the existing production secret and integration encryption key stable. Rotation without re-encryption can make receipts and vendor credentials unreadable.

```bash
cd backend
source .venv/bin/activate
python --version
python -m pip install -r requirements.txt
python -m pip check
python -m app.core.schema_bootstrap
python - <<'PY'
from app.core.config import get_settings
from app.modules.integrations.mcp.config import load_policy
from app.modules.integrations.mcp.tools import build_registry
policy = load_policy(get_settings().mcp_config_file)
registry = build_registry()
registry.validate_policy(policy)
print("Validated policy and", len(registry.tools), "tool definitions")
PY
```

Use the same working directory and service account as the unit. Verify Python 3.10.12. The bootstrap adds mcp_receipts, mcp_audit and mcp_keys plus an audit timestamp index even if MCP is off. No data backfill. The SDK is pinned in backend/requirements.txt. Keep production ENV, SECRET_KEY, INTEGRATION_ENC_KEY, secure cookies and the database URL configured per the main runbook.

Keep the current lifeos systemd service and unprivileged account. If necessary adapt these directives in a drop-in while retaining existing settings and paths. A changed ExecStart requires the empty reset line. One worker avoids multiplying jobs and rate limits.

```ini
[Service]
WorkingDirectory=/home/ubuntu/LifeOS/backend
Environment=MCP_CONFIG_FILE=/etc/lifeos/mcp.json
ExecStart=
ExecStart=/home/ubuntu/LifeOS/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-access-log
```

Keep the backend private. For the existing same-origin Caddy site, preserve normal routes and add the body matcher. Use exactly one reverse proxy for this site. Standard Caddy has no rate limiter. For an edge limit use a Caddy build with a rate limit module, the hosting firewall or a CDN. LifeOS also has its own limits, described under troubleshooting. Caddy terminates HTTPS and forwards Host and scheme to loopback. Do not trust proxy headers from arbitrary addresses. Set appropriate edge request timeouts and rate limits, including a slow-body timeout. Disable body, query and credential logging at all proxies. See [Caddy request limits](https://caddyserver.com/docs/caddyfile/directives/request_body) and [proxy headers](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

```caddyfile
lifeos.example.org {
    @assistant path /mcp /mcp/ready /mcp/oauth/token /connect/chatgpt /.well-known/oauth-authorization-server /.well-known/oauth-protected-resource /.well-known/oauth-protected-resource/mcp
    request_body @assistant {
        max_size 65536
    }
    header @assistant Cache-Control "no-store"
    reverse_proxy 127.0.0.1:8000
}
```

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl daemon-reload
sudo systemctl restart lifeos
sudo systemctl reload caddy
curl -fsS http://127.0.0.1:8000/health
curl -i https://lifeos.example.org/mcp
curl -fsS https://lifeos.example.org/.well-known/oauth-protected-resource/mcp
```

Expect a healthy backend and a 401 challenge. Metadata exists only for OAuth. Validate resource and issuer exactly. With a protected credential injection mechanism, verify authenticated GET /mcp/ready returns ready. Authenticated GET /mcp returns 405 because this stateless endpoint uses POST and JSON responses. Verify initialize, tools/list, one read and a denied call. In disposable staging enable one creation, retry with the same operation key and check a single row and outbox effect. Revoke the test grant and confirm denial. Confirm the UI, Google sync direction and notification preferences independently before enabling production writes.

## Client connections

**Claude** — Follow [Anthropic's remote connector instructions](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp). Use the exact public URL ending in /mcp. For OAuth choose your own registered connector client, allow `https://claude.ai/api/mcp/auth_callback` at the issuer, supply that connector's ID and secret when required and complete consent. Never give Claude the introspection secret. Alternatively add an `Authorization` request header with the value `Bearer los_...`, including the word Bearer. Claude's documentation lists [request headers](https://claude.com/docs/connectors/custom/add-unlisted.md#authenticate-with-request-headers) for custom connectors on all plans. Check tool permissions and start with read-only actions. Use the [assistant guidance](README.md#suggested-assistant-instructions).

**ChatGPT and Codex with an external issuer** — Follow [OpenAI's authentication guidance](https://developers.openai.com/plugins/build/auth). Copy the exact redirect URI and client ID shown for that surface. Configure authorization metadata, S256, resource indicators and issuer identification consistently. Account for CIMD, dynamic registration or a predefined client at the issuer. Add the actual issued client ID to the grant. Changes to registration can require updating that mapping. The server uses standard names and structured results. This does not guarantee app-directory eligibility, availability of write tools, deep research search/fetch support or client support for the negotiated version.

### Staging connection checklist

Not performed yet. Run it on staging with a dedicated user and record the date, client version and result of each step. Requirement 25 stays open until it passes.

| Step | Expected |
|---|---|
| Connect Claude with the key or the chosen OAuth provider | Connected. No `mcp_token` event |
| List tools | Only the granted tools |
| Read today's schedule and tasks | Matches the UI |
| Call a tool outside the grant | `forbidden`, with a matching audit row |
| Enable writes, create one task, then retry with the same key | One task. The second result has `replayed: true` |
| Edit that task in the UI and through Claude together | No server error |
| Disconnect and reconnect | Still works without changing the grant |
| Revoke the key or token | Next call returns 401 |

## Monitor, troubleshoot and roll back

- Review `journalctl -u lifeos`. Count mcp_auth invalid vs missing (discovery probes), mcp_token by rejected claim, mcp_limit, and mcp_call by outcome, operation and tool. Group durations by tool to track p95 and timeout trends. Investigate sustained denials, sudden volume, failed synchronization or outbox growth. The JSON payload follows the standard app log prefix. Restrict journal access and set host log retention separately.
- The mcp_audit table stores successes, replays, and denied or failed calls with correlation ID, timestamp, local user, client digest prefix, tool, operation, outcome, duration and, for successes, the entity ID. If the database is unavailable the failure is only in the log. Requests rejected before a user is known are also only in the log. APScheduler purges audit rows older than audit_days daily at 00:09 IST while enabled. Receipts are separate, encrypted and retained to prevent late duplicates. Monitor growth. Deleting receipts or restoring an older DB reopens replay risk.
- For example, run this aggregate in a restricted database session. It contains no returned user content.

```sql
SELECT tool, outcome, count(*) AS calls, avg(duration_ms) AS mean_ms, max(duration_ms) AS max_ms
FROM mcp_audit
GROUP BY tool, outcome
ORDER BY calls DESC;
```

| Observation | Action |
|---|---|
| 404 or SPA HTML | Check enabled policy, service revision, host, exact path, SPA routing and proxy rewrites. |
| 401 or no tools | Check expiration, provider availability, exact iss/aud/sub/client_id, effective scopes, domains and feature switches. Reconnect after grant changes. |
| 403, 413 or 429 | Verify scheme, host, Origin, absence of query, request size and credential mapping. Back off on rate limits. Limits are per worker process. Requests without a recognized credential share 600 per minute in total and 180 per source network (an IPv4 address or IPv6 /64). Recognized credentials skip those and use the user limit, 60 per minute by default. Keys listed in a policy file are always recognized unless MCP_ENABLED is on. An OAuth token or user key is recognized for 10 minutes after it was last accepted, so a new connection can still wait during an attack. |
| 503 | Check startup, both tables, DB pool, issuer and introspection credentials. Auth budget is 6 seconds and HTTPX uses 4-second timeouts with up to eight connections. |
| invalid_arguments or invalid_request | Correct the named fields using the reason codes. Each result JSON is capped at 64 KiB before transport wrapping. For result_too_large_reduce_limit lower the limit. |
| LifeOS works but /mcp returns 404 | Look for `MCP is disabled` in the log and fix the policy file. |
| possible_duplicate or conflict_refresh_before_retry | Inspect candidate IDs or reread current state. Never overwrite a concurrent change automatically. A changed request needs a new operation key after reviewing the old outcome. |
| rate_limited_retry_later or provider_unavailable | The news provider or its quota refused the call, or no news key is configured. Wait a minute, then check FreeNewsAPI in Integrations. |
| timeout_check_state, sync_failed_reconcile_before_retry or internal_error | The tool budget is 15 seconds. Check committed records and Google first. For local transport retries reuse the exact key and arguments. After possible Google acceptance reconcile via normal sync before deciding on another edit. Check provider status, event revision and after-commit delivery separately. |

**Google editing** — The call to Google happens inside the database transaction. On PostgreSQL the edited event stays locked and the same user's other MCP writes wait, for up to the 15-second tool budget. Other UI writes continue. Do not enable lifeos_update_google_event on SQLite, where the whole database would be locked for that time.

**Emergency disable** — Block the route at the edge, revoke provider access and refresh tokens or remove key grants, clear MCP_ENABLED and MCP_CONFIG_FILE in every applicable source and restart lifeos. Confirm denial and normal UI health. Roll back to the reviewed previous release if needed. Retain additive tables and restore credentials and DB together only after reconciliation. Task history can explain changes. It is not a complete undo log. Remote effects and permanent deletion may need manual recovery. Regularly review scopes, expiring approvals, SDK maintenance releases, provider credentials, certificate renewal and a private restore rehearsal.
