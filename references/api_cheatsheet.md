# Managed Agents API — Python Endpoint Cheatsheet

All endpoints require `anthropic-beta: managed-agents-2026-04-01` (SDK sets automatically).
All endpoints require `anthropic-version: 2023-06-01` (SDK sets automatically).

---

## Agents (`client.beta.agents.*`)

| Method | HTTP | Endpoint | Key Params | Returns |
|--------|------|----------|-----------|---------|
| `create(**kw)` | POST | `/v1/agents` | `model`*, `name`* (1-256), `system` (<=100k), `tools` (<=128), `mcp_servers` (<=20), `skills` (<=20), `description` (<=2048), `metadata` (<=16 pairs), `callable_agents` | `BetaManagedAgentsAgent` |
| `list(**kw)` | GET | `/v1/agents` | `limit` (default 20, max 100), `page`, `created_at_gte` (datetime), `created_at_lte` (datetime), `include_archived` (bool, default false) | `SyncPageCursor[BetaManagedAgentsAgent]` |
| `retrieve(agent_id, *, version=N)` | GET | `/v1/agents/{id}` | `version` (optional int) | `BetaManagedAgentsAgent` |
| `update(agent_id, **kw)` | POST | `/v1/agents/{id}` | `version`* (current), `model`, `name`, `system`, `tools`, `mcp_servers`, `skills`, `description`, `metadata` (patch), `callable_agents` | `BetaManagedAgentsAgent` |
| `archive(agent_id)` | POST | `/v1/agents/{id}/archive` | — | `BetaManagedAgentsAgent` |
| `versions.list(agent_id, **kw)` | GET | `/v1/agents/{id}/versions` | `limit`, `page` | `SyncPageCursor[BetaManagedAgentsAgent]` |

**BetaManagedAgentsAgent fields:**
`id`, `type="agent"`, `name`, `model` (BetaManagedAgentsModelConfig: `{"id": "...", "speed": "standard"}`),
`system`, `description`, `tools`, `skills`, `mcp_servers`, `metadata`, `callable_agents`,
`version` (int, starts at 1), `created_at`, `updated_at`, `archived_at`.

`callable_agents` is accepted as **input** on `create`/`update`; `TODO(verify)` if present on response.

**Update semantics:**
- Scalar fields (`model`, `system`, `name`, `description`): replaced with new value; `system`/`description` clearable with `null`; `model`/`name` cannot be cleared.
- Array fields (`tools`, `mcp_servers`, `skills`, `callable_agents`): fully replaced; send `null` or `[]` to clear.
- `metadata`: patch (keys upserted; set value to `""` or `null` to delete a key; omit to preserve).
- No-op detection: if no change relative to current version, no new version is created.

---

## Sessions (`client.beta.sessions.*`)

| Method | HTTP | Endpoint | Key Params | Returns |
|--------|------|----------|-----------|---------|
| `create(**kw)` | POST | `/v1/sessions` | `agent`* (str or `{"type":"agent","id":...,"version":N}`), `environment_id`*, `title`, `metadata`, `resources`, `vault_ids` | `BetaManagedAgentsSession` |
| `list(**kw)` | GET | `/v1/sessions` | `limit`, `page` | `SyncPageCursor[BetaManagedAgentsSession]` |
| `retrieve(session_id)` | GET | `/v1/sessions/{id}` | — | `BetaManagedAgentsSession` |
| `update(session_id, **kw)` | POST | `/v1/sessions/{id}` | `title`, `metadata` (caveat: `vault_ids` appears in signature but is **not yet supported** — will be rejected) | `BetaManagedAgentsSession` |
| `archive(session_id)` | POST | `/v1/sessions/{id}/archive` | — | `BetaManagedAgentsSession` |

**BetaManagedAgentsSession fields:**
`id`, `type="session"`, `agent`, `environment_id`, `title`, `status`
(`rescheduling|running|idle|terminated`), `resources`, `vault_ids`, `metadata`,
`stats` (`active_seconds`, `duration_seconds`), `usage` (see below),
`created_at`, `updated_at`, `archived_at`.

**Usage fields:**
```
usage.input_tokens
usage.output_tokens
usage.cache_read_input_tokens
usage.cache_creation.ephemeral_5m_input_tokens
usage.cache_creation.ephemeral_1h_input_tokens
```

**Resource types in `resources[]`:**
```python
{"type": "file", "file_id": "file_...", "mount_path": "/workspace/data.csv"}
{"type": "memory_store", "memory_store_id": "mst_...", "access": "read_write", "prompt": "..."}
{"type": "github_repository", "url": "https://github.com/org/repo",
 "checkout": {"type": "branch", "name": "main"}}
```

---

## Session Events (`client.beta.sessions.events.*`)

| Method | HTTP | Endpoint | Key Params | Returns |
|--------|------|----------|-----------|---------|
| `stream(session_id)` | GET | `/v1/sessions/{id}/events/stream` | — | context manager; SSE stream |
| `send(session_id, events=[...])` | POST | `/v1/sessions/{id}/events` | `events` (list of event dicts) | `BetaManagedAgentsSendSessionEvents` |
| `list(session_id, **kw)` | GET | `/v1/sessions/{id}/events` | `limit`, `page`, `order` (`asc`/`desc`) | paginated event list |

---

## Environments (`client.beta.environments.*`)

| Method | HTTP | Endpoint | Key Params | Returns |
|--------|------|----------|-----------|---------|
| `create(**kw)` | POST | `/v1/environments` | `name`*, `config` (BetaCloudConfigParams), `description`, `metadata` | `BetaEnvironment` |
| `list(**kw)` | GET | `/v1/environments` | `limit`, `page` | paginated |
| `retrieve(env_id)` | GET | `/v1/environments/{id}` | — | `BetaEnvironment` |
| `update(env_id, **kw)` | POST | `/v1/environments/{id}` | `name`, `config`, `description`, `metadata` | `BetaEnvironment` |
| `archive(env_id)` | POST | `/v1/environments/{id}/archive` | — | `BetaEnvironment` |

**BetaEnvironment fields:**
`id` (`env_...`), `type="environment"`, `name`, `description`, `config`, `metadata`,
`created_at`, `updated_at`, `archived_at`.

---

## Vaults (`client.beta.vaults.*`)

| Method | HTTP | Endpoint | Key Params | Returns |
|--------|------|----------|-----------|---------|
| `create(**kw)` | POST | `/v1/vaults` | `display_name`* (1-255 chars), `metadata` | `BetaManagedAgentsVault` |
| `list(**kw)` | GET | `/v1/vaults` | `limit`, `page` | paginated |
| `retrieve(vault_id)` | GET | `/v1/vaults/{id}` | — | `BetaManagedAgentsVault` |
| `update(vault_id, **kw)` | POST | `/v1/vaults/{id}` | `display_name`, `metadata` | `BetaManagedAgentsVault` |
| `archive(vault_id)` | POST | `/v1/vaults/{id}/archive` | — | `BetaManagedAgentsVault` |

**BetaManagedAgentsVault fields:**
`id` (`vlt_...`), `type="vault"`, `display_name`, `metadata`,
`created_at`, `updated_at`, `archived_at`.

**Note:** Credential population within a vault is `TODO(verify)` — dataset has no coverage.

---

## Session Resources (`client.beta.sessions.resources.*`)

| Method | HTTP | Endpoint | Key Params | Returns |
|--------|------|----------|-----------|---------|
| `list(session_id, **kw)` | GET | `/v1/sessions/{id}/resources` | `limit` (max 1000), `page` | `SyncPageCursor[BetaManagedAgentsSessionResource]` |
| `retrieve(resource_id, *, session_id)` | GET | `/v1/sessions/{id}/resources/{rid}` | — | `BetaManagedAgentsFileResource` or `BetaManagedAgentsGitHubRepositoryResource` |
| `update(resource_id, *, session_id, authorization_token)` | POST | `/v1/sessions/{id}/resources/{rid}` | `authorization_token` (GitHub token rotation only) | same union type |
| `delete(resource_id, *, session_id)` | DELETE | `/v1/sessions/{id}/resources/{rid}` | — | `BetaManagedAgentsDeleteSessionResource` (`id`, `type="session_resource_deleted"`) |

**Note:** Only `github_repository` resources support `authorization_token` rotation via `update`.

---

## Files (`client.beta.files.*`)

| Method | Endpoint | Key Params | Returns |
|--------|----------|-----------|---------|
| `upload(file=<file-like>)` | POST `/v1/files` | `file` (binary file-like) | object with `.id`, `.filename` |
| `list(**kw)` | GET `/v1/files` | `limit`, `page` | iterable with `.id`, `.filename`, `.size` |
| `retrieve_metadata(file_id)` | GET `/v1/files/{id}` | — | object with `.mime_type` |
| `download(file_id)` | GET `/v1/files/{id}/content` | — | binary response; raw bytes in `.content` |
| `delete(file_id)` | DELETE `/v1/files/{id}` | — | object with `.id` |

**Files API constraints:**
- Maximum file size: 500 MB per file
- Organization-wide storage limit: 500 GB
- Uploaded files are mounted read-only into the session container at `mount_path` —
  the agent can read them, but cannot modify or re-download them via the Files API

---

## Tool Type Quick-Reference

```python
# Bundled agent toolset
{"type": "agent_toolset_20260401"}
{"type": "agent_toolset_20260401",
 "default_config": {"enabled": True, "permission_policy": {"type": "always_allow"}},
 "configs": [{"name": "bash", "enabled": True, "permission_policy": {"type": "always_ask"}}]}

# Custom tool (client handles execution)
{"type": "custom", "name": "fn_name", "description": "...",
 "input_schema": {"type": "object", "properties": {...}, "required": [...]}}

# MCP toolset (references declared mcp_server)
{"type": "mcp_toolset", "mcp_server_name": "my_server",
 "default_config": {"permission_policy": {"type": "always_allow"}}}

# MCP server declaration (on agent, not tool)
{"type": "url", "name": "my_server", "url": "https://mcp.example.com/sse"}
```

---

## Permission Policy Values

```python
{"type": "always_allow"}   # tool runs without confirmation
{"type": "always_ask"}     # emits agent.tool_use; client must reply user.tool_confirmation
```

Applied at:
- `toolset["default_config"]["permission_policy"]` — default for all tools in the set
- `toolset["configs"][N]["permission_policy"]` — per-named-tool override

---

## Managed Agents Rate Limits

(ref: `wave2_docs/api_core/api__rate-limits.md`)
Separate from Messages API limits. Limits are per-organization.

| Endpoint category | Limit |
|-------------------|-------|
| Create (`POST /v1/agents`, `/v1/sessions`, `/v1/environments`, `/v1/vaults`, etc.) | 60 RPM |
| Read (`GET /v1/agents`, retrieve, list, stream, events, etc.) | 600 RPM |

429 response includes `retry-after` header (seconds). Token bucket algorithm — capacity
replenishes continuously. SDK auto-retries transient failures (default `max_retries=2`).

Key rate-limit response headers:
```
retry-after                              # seconds to wait before retrying
anthropic-ratelimit-requests-limit       # max requests in the rate-limit period
anthropic-ratelimit-requests-remaining   # requests remaining before 429
anthropic-ratelimit-requests-reset       # when the request limit resets (RFC 3339)
anthropic-ratelimit-tokens-limit         # max tokens allowed
anthropic-ratelimit-tokens-remaining     # tokens remaining (rounded to nearest 1000)
anthropic-ratelimit-tokens-reset         # when token limit resets
```

---

## Confirmed 404 Endpoints (do not exist)

- `versions.create` — new versions come from `agents.update`
- `versions.retrieve` — use `agents.retrieve(agent_id, version=N)`
- `/v1/sessions/{id}/stream` (alias) — `TODO(verify)`: not in `_failures.md`; `managed-agents__events-and-streaming.md` line 40 uses this URL. Canonical SDK path is `events/stream`.

---

## Pagination Pattern

Most `list()` methods return a `SyncPageCursor` with `.data` and `.next_page`
(exception: `files.list()` returns a simpler iterable — see Files section above).

```python
page = client.beta.agents.list(limit=20)
while True:
    for a in page.data:
        print(a.id, a.name)
    if not page.next_page:
        break
    page = client.beta.agents.list(limit=20, page=page.next_page)
```

---

## HTTP Status Codes

(ref: `wave2_docs/api_core/api__errors.md`)

| Code | Type | SDK Exception | Meaning |
|------|------|---------------|---------|
| 400 | `invalid_request_error` | `BadRequestError` | Malformed request or validation failure |
| 401 | `authentication_error` | `AuthenticationError` | Invalid or missing API key |
| 402 | `billing_error` | `APIStatusError` | Billing/payment issue |
| 403 | `permission_error` | `PermissionDeniedError` | Key lacks permission for the resource |
| 404 | `not_found_error` | `NotFoundError` | Agent/session/resource not found |
| 408 | `request_timeout` | `APIStatusError` | Request timed out (retryable) |
| 409 | `conflict_error` | `APIStatusError` | Conflict (e.g., concurrent update; retryable) |
| 413 | `request_too_large` | `APIStatusError` | Exceeds max request size (32 MB standard) |
| 429 | `rate_limit_error` | `RateLimitError` | Account hit rate limit |
| 500 | `api_error` | `InternalServerError` | Anthropic internal error |
| 504 | `timeout_error` | `InternalServerError` | Request timed out server-side |
| 529 | `overloaded_error` | `InternalServerError` | API temporarily overloaded |

---

## Debugging with Request IDs

Every API response includes a `request-id` header. Access it as `response._request_id`
in Python. Include when contacting support.
(ref: `wave2_docs/api_core/api__errors.md`)
