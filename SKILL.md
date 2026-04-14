---
name: claude-managed-agents
description: Use when building, deploying, or operating Python applications on Anthropic's Managed Agents API (/v1/agents, /v1/sessions). Triggers on — Managed Agents, client.beta.agents, client.beta.sessions, managed-agents-2026-04-01 beta header, agent_toolset_20260401, session event streaming, multi-agent orchestration, callable_agents, agent skills attached to managed agents, MCP connectors via url, vault credentials for agents, environment_id, session resources, define_outcome, tool confirmation user.tool_confirmation, custom tools on agents, agent versioning, managed agents Python SDK.
version: 1.0.0
allowed-tools: Bash, Read, Write, Glob, Grep
---

# Claude Managed Agents — Python Integration Guide

Python-only reference for Anthropic's Managed Agents API. Every fact is traceable to
the local dataset at `session-2026-04-13_managed-agents-docs/`. Gaps are marked
`TODO(verify)`.

**Sections:** 1 Orientation · 2 Install + Auth · 3 Creating an Agent · 4 Tools ·
5 MCP Connectors · 6 Skills · 7 Environments and Vaults · 8 Sessions ·
9 Event Stream · 10 Multi-Agent · 11 Versioning · 12 Observability ·
13 Files API · 14 Prompt Caching · 15 Errors/Retries/Rate Limits · 16 E2E Example

---

## 1. Orientation

**Managed Agents vs plain Messages API**

| Dimension | Messages API | Managed Agents |
|-----------|-------------|----------------|
| State | Stateless (caller owns history) | Stateful sessions; server owns thread |
| Execution | Client sends full context each call | Hosted container; agent persists across turns |
| Communication | Request/response | Bidirectional event stream (SSE) |
| Configuration | Inline per-request | Reusable versioned Agent objects |

**Three primitives:**

- **Agent** — reusable, versioned configuration (model + system + tools + skills + MCP servers).
  Created once, referenced by ID. `version` starts at 1, increments on every `update`.
- **Environment** — container configuration (packages, networking). Decoupled from agent so
  one environment powers many agents.
- **Session** — live execution: agent + environment + optional resources + optional vault IDs.
  Has a status (`rescheduling | running | idle | terminated`) and an event stream.

**When to use Managed Agents vs Messages API:** Use Managed Agents for long-running
multi-tool tasks, server-managed context, and reusable agent configs. Stay on Messages API
for simple single-turn calls or when you need full context control.
See `references/migration_from_messages_api.md` for detailed guidance.

**Required beta header:** `anthropic-beta: managed-agents-2026-04-01`
The SDK sets it **automatically** for every `client.beta.*` call. You never need to pass it
manually when using the Python SDK.
(ref: `wave2_docs/managed_agents/agent-setup.md`)

**Default API version header:** `anthropic-version: 2023-06-01`

---

## 2. Install + Auth

```bash
pip install anthropic        # no minimum version documented in dataset
```

Anthropic also provides a CLI tool (`ant`) for managing agents from the terminal —
`TODO(verify)`: CLI coverage is limited in the dataset; see Anthropic docs for details.

```python
import os
from anthropic import Anthropic, AsyncAnthropic

# Sync client (most integrations)
client = Anthropic()  # reads ANTHROPIC_API_KEY from env automatically

# Explicit key
client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

# Async client (FastAPI, asyncio workflows)
aclient = AsyncAnthropic()

# Custom timeouts / retries
import httpx
from anthropic import Anthropic, DefaultHttpxClient
client = Anthropic(
    http_client=DefaultHttpxClient(
        timeout=httpx.Timeout(120.0, connect=10.0),
    ),
    max_retries=3,
)
```
(ref: `wave2_docs/python_sdk/client_setup.md`)

---

## 3. Creating an Agent

```python
from anthropic import Anthropic
client = Anthropic()

agent = client.beta.agents.create(
    model="claude-sonnet-4-6",          # required; str or {"id": "...", "speed": "standard"}
    name="Coding Assistant",             # required; 1-256 chars
    description="Writes and runs code", # optional; <=2048 chars
    system="You are a helpful coding assistant. Write clean, tested code.",  # <=100,000 chars
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {
                "permission_policy": {"type": "always_allow"},
            },
        },
        {
            "type": "custom",
            "name": "get_weather",
            "description": "Get current weather for a location",
            "input_schema": {
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "City name"},
                },
                "required": ["location"],
            },
        },
    ],
    mcp_servers=[
        {"type": "url", "name": "github", "url": "https://mcp.example.com/github"},
    ],
    skills=[
        {"type": "anthropic", "skill_id": "xlsx"},
        {"type": "custom", "skill_id": "skill_abc123", "version": "latest"},
    ],
    metadata={"team": "platform"},
)

print(agent.id)       # "agent_01..."
print(agent.version)  # 1
```

**Parameter limits, return fields, and update semantics:** see `references/api_cheatsheet.md` § Agents.

---

## 4. Tools

Three tool types: `agent_toolset_20260401` (bundled server-side tools), `custom` (client
supplies results), and `mcp_toolset` (exposes tools from a declared MCP server).

**Permission policies:** `{"type": "always_allow"}` or `{"type": "always_ask"}`.
`always_ask` pauses the agent and requires `user.tool_confirmation` from the client.

Full tool configuration details and examples: `references/tools_and_mcp.md`

---

## 5. MCP Connectors

Declare MCP servers on the agent (`mcp_servers`), supply auth via `vault_ids` at session
creation, and add `mcp_toolset` tools to expose them. Auth failures emit `session.error`
with `mcp_auth_error` (non-fatal; retried on each idle → running transition).
Full details: `references/tools_and_mcp.md`

---

## 6. Skills

(ref: `wave2_docs/managed_agents/skills.md`)

Attach at agent creation; max 20 per agent.

```python
skills=[
    {"type": "anthropic", "skill_id": "xlsx"},          # built-in Anthropic skill
    {"type": "custom", "skill_id": "skill_abc123"},      # user-uploaded skill
    {"type": "custom", "skill_id": "skill_abc123", "version": "latest"},
]
```

- `type: "anthropic"` — Anthropic-published skills (e.g., `xlsx`).
- `type: "custom"` — skills you have uploaded. `version: "latest"` is accepted.

Skills are loaded into the agent's context at session start and provide domain-specific
capabilities (e.g., spreadsheet generation, PDF creation). The agent invokes them
autonomously based on the task — no client-side action is needed.

---

## 7. Environments and Vaults

**Environments** configure the container (packages, networking):
(ref: `wave2_docs/python_api_ref/beta__environments__create.md`)

```python
env = client.beta.environments.create(
    name="python-data-analysis",
    description="Python env with data-analysis packages",
    config={
        "type": "cloud",         # only confirmed value; TODO(verify) if others exist
        "packages": {
            "type": "packages",    # TODO(verify): input-side shape inferred from response
            "pip": ["pandas", "numpy"],
            # also supported: "apt", "cargo", "gem", "go", "npm"
        },
        "networking": {
            "type": "limited",           # or "unrestricted" for full network access
            "allow_mcp_servers": False,
            "allow_package_managers": True,
            "allowed_hosts": ["api.example.com"],
        },
    },
)
# env.id looks like "env_011..."
# Other methods: list(), retrieve(id), update(id, ...), archive(id)
```

Full container specs, networking config, and environment reuse guidance:
`references/containers.md`

**Vaults** store credentials referenced at session creation:
(ref: `wave2_docs/python_api_ref/beta__vaults__create.md`)

```python
vault = client.beta.vaults.create(
    display_name="GitHub OAuth Credentials",   # 1-255 chars; required
    metadata={"environment": "production"},
)
# vault.id looks like "vlt_011..."
# Other methods: list(), retrieve(id), update(id, ...), archive(id)
```

Vault credential population (adding actual secrets to a vault) is not covered in the dataset.
`TODO(verify)`: check `/v1/vaults/{id}/credentials` or equivalent endpoint in the live docs.

---

## 8. Sessions

(ref: `wave2_docs/python_api_ref/beta__sessions__create.md`)

```python
# Option A: bare string ID (pins latest version at session-creation time)
session = client.beta.sessions.create(
    agent="agent_01...",
    environment_id=env.id,
)

# Option B: versioned reference (pins exact version)
session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": agent.version},
    environment_id=env.id,           # required
    title="Analysis run #42",        # optional
    vault_ids=["vlt_..."],           # optional; MCP auth
    metadata={"run_id": "42"},       # optional; <=16 pairs
    resources=[
        {
            "type": "file",
            "file_id": "file_...",
            "mount_path": "/workspace/data.csv",
        },
        {
            "type": "memory_store",
            "memory_store_id": "mst_...",
            "access": "read_write",   # access level for this session
            "prompt": "User preferences. Check before starting.",  # injected into agent context
        },
        {
            "type": "github_repository",
            "url": "https://github.com/org/repo",
            "checkout": {"type": "branch", "name": "main"},
            # auth: via vault_ids; rotate later with resources.update(authorization_token=...)
        },
    ],
)
print(session.id)      # "sesn_011..."
print(session.status)  # "idle" | "rescheduling" | "running" | "terminated"
```

**Session lifecycle:** `idle` → `running` (on `events.send`) → `idle` (work done) → ...
Sessions can also transition to `rescheduling` (infrastructure preemption; auto-resumes)
or `terminated` (session ended permanently).

**`archive()` is available on all top-level resources:**
```python
client.beta.agents.archive(agent_id)
client.beta.sessions.archive(session_id)
client.beta.environments.archive(env_id)
client.beta.vaults.archive(vault_id)
```

**Archiving vs. deleting:** `archive()` soft-deletes a resource — it stops billing for
active sessions and hides the resource from default `list()` calls, but the data is
retained. Use `include_archived=True` on list calls to see archived resources.

Session stats, usage fields, list filters, resources CRUD, and update caveats:
`references/api_cheatsheet.md` § Sessions.

---

## 9. Event Stream

This is the central interaction pattern. Open the stream *before* sending events.
**Important:** If you send events before opening a stream, the agent will process them
but you will miss any events emitted before you connect. Always open the stream first.
(ref: `wave2_docs/managed_agents/events-and-streaming.md`,
`wave2_docs/python_api_ref/beta__sessions__events__stream.md`)

```python
with client.beta.sessions.events.stream(session.id) as stream:
    # Send after opening the stream context
    client.beta.sessions.events.send(
        session.id,
        events=[
            {
                "type": "user.message",
                "content": [{"type": "text", "text": "Write a hello world script."}],
            }
        ],
    )

    for event in stream:
        match event.type:    # match/case requires Python 3.10+; if/elif works too
            case "agent.message":
                for block in event.content:
                    if block.type == "text":
                        print(block.text, end="", flush=True)
            case "agent.thinking":
                pass   # extended reasoning; skip or log
            case "agent.tool_use":
                print(f"\n[Tool: {event.name}]")
            case "agent.custom_tool_use":
                print(f"\n[Custom Tool: {event.name}]")
                # handle same as agent.tool_use for custom tools
            case "agent.mcp_tool_use":
                print(f"\n[MCP Tool: {event.name} via {event.mcp_server_name}]")
            case "agent.tool_result" | "agent.mcp_tool_result":
                pass   # tool execution results; log or skip
            case "agent.thread_context_compacted":
                pass   # agent's context was compressed; long session
            case "session.status_running":
                pass   # agent started processing
            case "session.status_idle":
                break  # agent finished current work
            case "session.status_rescheduled":
                pass   # agent was rescheduled; will resume automatically
            case "session.status_terminated":
                print("\n[Session terminated]")
                break
            case "session.deleted":
                print("\n[Session deleted]")
                break
            case "session.error":
                print(f"\n[{event.error.type}] {event.error.message}")
                # mcp_auth_error is non-fatal — session continues without the MCP server
                if event.error.type != "mcp_auth_error":
                    break
            case "span.model_request_start":
                pass   # model request started; use with _end for latency
            case "span.model_request_end":
                pass   # token usage observability
```

### Returning Custom Tool Results

When the agent calls a `custom` tool, the session emits `agent.custom_tool_use` (or
`agent.tool_use`) and pauses. Respond with `user.custom_tool_result`. **ID field naming:**
the *event* attribute is `event.tool_use_id`, but the *reply* key must be `custom_tool_use_id`
(not `tool_use_id`). Read from one name, write to the other:
(ref: `wave2_docs/python_api_ref/managed-agents__events-and-streaming.md` line 45)

```python
import json

for event in stream:
    if event.type in ("agent.custom_tool_use", "agent.tool_use") and event.name == "get_weather":
        weather_data = {"temperature": 72, "condition": "sunny"}
        thread_id = getattr(event, "session_thread_id", None)
        reply = {
            "type": "user.custom_tool_result",
            "custom_tool_use_id": event.tool_use_id,
            "content": [{"type": "text", "text": json.dumps(weather_data)}],
        }
        if thread_id:
            reply["session_thread_id"] = thread_id
        client.beta.sessions.events.send(session.id, events=[reply])
    elif event.type == "session.status_idle":
        break
```

Async streaming, always_ask detailed handling, define_outcome, interrupt, input parsing
gotcha, and timeout behavior: `references/event_types.md`

---

## 10. Multi-Agent Orchestration

Research Preview. Declare sub-agents via `callable_agents` at coordinator creation.
One level deep only — sub-agents cannot call other agents. All agents share the
container/filesystem but have isolated conversation contexts, tools, skills, and
MCP servers. Full details: `references/multi_agent.md`

---

## 11. Agent Versioning

(ref: `wave2_docs/python_api_ref/beta__agents__update.md`)

**Updating** generates a new version. Omitted fields are preserved. Array fields
(`tools`, `mcp_servers`, `skills`, `callable_agents`) are **fully replaced** when provided.

```python
updated = client.beta.agents.update(
    agent_id=agent.id,
    version=agent.version,   # required; prevents concurrent overwrites
    system="You are a helpful coding assistant. Always write tests.",
)
print(updated.version)  # previous + 1
```

**Metadata** is patch-merged: keys in the update are upserted; set a value to `""` (or `null`)
to delete a key; omit a key to preserve it.

**No-op detection:** if the update produces no change, no new version is created.

**Clearing array fields:** pass `tools=[]` (or `tools=null`) to explicitly remove all tools.
Same for `mcp_servers`, `skills`, and `callable_agents`. Omitting the field preserves it.

**Pin a version at session creation:**

```python
session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": 2},
    environment_id=env.id,
)
```

Bare string ID uses the latest version at session-creation time.

Listing agents/versions, pagination pattern, and confirmed 404 endpoints:
`references/api_cheatsheet.md`

---

## 12. Observability

`span.model_request_start` / `span.model_request_end` events give per-request latency
and token usage. `session.retrieve().usage` gives running totals. Console UI available
at `console.anthropic.com`. Full details: `references/observability_and_caching.md`

---

## 13. Files API

(ref: `wave2_docs/python_sdk/files_api.md`, `wave2_docs/api_core/files-api.md`)

```python
# Upload a file
with open("report.pdf", "rb") as f:
    uploaded = client.beta.files.upload(file=f)
file_id = uploaded.id

# List all uploaded files
for file in client.beta.files.list():
    print(file.id, file.filename, file.size)

# Get metadata (without downloading)
meta = client.beta.files.retrieve_metadata(file_id)
print(meta.mime_type)

# Download content
resp = client.beta.files.download(file_id)
with open("local_copy.pdf", "wb") as f:
    f.write(resp.content)

# Delete
client.beta.files.delete(file_id)
```

File size limits, mount behavior, and constraints: `references/api_cheatsheet.md` § Files.

---

## 14. Prompt Caching

Platform manages caching automatically for session history and system prompt (5-min and
1-hr TTL tiers). No client-side `cache_control` needed.
Full details: `references/observability_and_caching.md`

---

## 15. Errors, Retries, Rate Limits

(ref: `wave2_docs/python_sdk/client_setup.md`, `wave2_docs/api_core/api__errors.md`)

**Exception hierarchy:**

```python
from anthropic import (
    Anthropic,
    APIError,              # base for all API errors
    APIConnectionError,    # network/transport failure
    APIStatusError,        # non-2xx HTTP response (base)
    AuthenticationError,   # 401
    BadRequestError,       # 400
    PermissionDeniedError, # 403
    NotFoundError,         # 404
    RateLimitError,        # 429
    InternalServerError,   # >=500
)

try:
    result = client.beta.agents.create(model="claude-sonnet-4-6", name="test")
except AuthenticationError as e:
    print("Invalid API key:", e.message)
except PermissionDeniedError as e:
    print("No permission:", e.message)
except NotFoundError as e:
    print("Not found:", e.message)
except RateLimitError as e:
    print("Rate limited:", e.message)
except BadRequestError as e:
    print("Bad request:", e.message)
except InternalServerError as e:
    print(f"Server error {e.status_code}:", e.message)
except APIConnectionError as e:
    print("Network error:", e)
except APIStatusError as e:
    print(f"HTTP {e.status_code}: {e.message}")
```

**SDK defaults:** 2 automatic retries with exponential backoff for transient failures
(connection errors, 408, 409, 429, >=500). Default timeout: 10 minutes.
Override: `Anthropic(max_retries=5, timeout=120.0)` or per-request with
`client.with_options(max_retries=0).beta.agents.create(...)`.
(ref: `wave2_docs/api_core/api__sdks-python.md`)

**Non-retryable states:** `requires_action` events (tool confirmations, custom tool calls)
must be surfaced to application logic — the SDK will not retry them.

HTTP status code table, rate limits, and request ID debugging:
`references/api_cheatsheet.md`

---

## 16. End-to-End Example

**Minimal working example** (create agent → session → send message → print response):

```python
from anthropic import Anthropic, AuthenticationError, APIConnectionError

client = Anthropic()

env = agent = session = None
try:
    env = client.beta.environments.create(name="minimal-env")
    agent = client.beta.agents.create(
        model="claude-sonnet-4-6",
        name="Minimal Agent",
        tools=[{"type": "agent_toolset_20260401"}],
    )
    session = client.beta.sessions.create(
        agent=agent.id, environment_id=env.id,
    )

    with client.beta.sessions.events.stream(session.id) as stream:
        client.beta.sessions.events.send(
            session.id,
            events=[{"type": "user.message",
                     "content": [{"type": "text", "text": "Hello!"}]}],
        )
        for event in stream:
            if event.type == "agent.message":
                for block in event.content:
                    if block.type == "text":
                        print(block.text, end="")
            elif event.type == "session.error":
                print(f"\n[{event.error.type}] {event.error.message}")
                if event.error.type != "mcp_auth_error":
                    break
            elif event.type == "session.status_idle":
                break
except AuthenticationError as e:
    print(f"Invalid API key: {e.message}")
except APIConnectionError as e:
    print(f"Network error: {e}")
finally:
    # Clean up even if the stream throws
    if session:
        client.beta.sessions.archive(session.id)
    if agent:
        client.beta.agents.archive(agent.id)
    if env:
        client.beta.environments.archive(env.id)
```

**Full example** — see `scripts/quickstart.py` for a comprehensive script that:
1. Creates an environment and agent (with `agent_toolset_20260401` + custom tool + MCP server)
2. Creates a vault and session
3. Streams events with tool-confirmation and custom-tool-result handling
4. Archives cleanly on exit
5. Supports `--dry-run` mode

---

## References

- `references/api_cheatsheet.md` — condensed endpoint × parameter table
- `references/event_types.md` — exhaustive event-type reference with example payloads
- `references/migration_from_messages_api.md` — migration guide from plain Messages API
- `references/containers.md` — container specs, networking, and environment configuration
- `references/tools_and_mcp.md` — tool type details and MCP connector setup
- `references/multi_agent.md` — multi-agent orchestration (callable_agents, thread routing)
- `references/observability_and_caching.md` — span events, session usage, and prompt caching
