# Managed Agents — Event Types Reference

All events have an `id` (`sevt_...`), `type` (string), and `processed_at` (timestamp; `null`
if queued). Additional fields depend on the event type.

Source: `wave2_docs/managed_agents/events-and-streaming.md`,
`wave2_docs/python_api_ref/beta__sessions__events__stream.md`,
`wave2_docs/managed_agents/multi-agent.md`

---

## User Events (sent by client via `events.send`)

### `user.message`

Send a text message to the agent.

```json
{
  "type": "user.message",
  "content": [
    {"type": "text", "text": "Summarize the uploaded CSV file."}
  ]
}
```

```python
client.beta.sessions.events.send(
    session.id,
    events=[
        {
            "type": "user.message",
            "content": [{"type": "text", "text": "Hello, agent."}],
        }
    ],
)
```

---

### `user.interrupt`

Stop the agent's current work immediately.

```json
{"type": "user.interrupt"}
```

```python
client.beta.sessions.events.send(session.id, events=[{"type": "user.interrupt"}])
```

You can atomically interrupt and redirect in a single `events.send` call by batching
`user.interrupt` with a new `user.message`:
(ref: `wave2_docs/managed_agents/events-and-streaming.md`)

```python
client.beta.sessions.events.send(
    session.id,
    events=[
        {"type": "user.interrupt"},
        {
            "type": "user.message",
            "content": [{"type": "text", "text": "Stop that. Do this instead: ..."}],
        },
    ],
)
```

---

### `user.tool_confirmation`

Reply to an `agent.tool_use` event when a tool has `permission_policy: always_ask`.
Match on `tool_use_id`. Include `session_thread_id` if the `agent.tool_use` event had one
(sub-agent thread routing).

```json
{
  "type": "user.tool_confirmation",
  "tool_use_id": "toolu_01...",
  "result": "allow"
}
```

When denying, you can optionally include a `deny_message` that is forwarded to the agent
explaining why the tool call was rejected:

```json
{
  "type": "user.tool_confirmation",
  "tool_use_id": "toolu_01...",
  "result": "deny",
  "deny_message": "Destructive operations are not allowed in production."
}
```

```python
reply = {
    "type": "user.tool_confirmation",
    "tool_use_id": event.tool_use_id,
    "result": "allow",        # or "deny"
    # "deny_message": "reason",  # optional; forwarded to agent on deny
}
thread_id = getattr(event, "session_thread_id", None)
if thread_id:
    reply["session_thread_id"] = thread_id

client.beta.sessions.events.send(session.id, events=[reply])
```

**Handling `always_ask` in the event loop:**

When a tool has `permission_policy: always_ask`, the agent pauses and the session emits
`session.status_idle` with `stop_reason.type = "requires_action"` and
`stop_reason.requires_action.event_ids[]` listing the blocking event IDs
(`TODO(verify)`: exact `stop_reason` structure is inferred from SDK patterns).

```python
with client.beta.sessions.events.stream(session.id) as stream:
    client.beta.sessions.events.send(
        session.id,
        events=[{"type": "user.message",
                 "content": [{"type": "text", "text": "Delete /tmp/scratch.txt"}]}],
    )
    for event in stream:
        # requires_action is on agent.tool_use for always_ask tools;
        # session.status_idle also carries stop_reason.type="requires_action"
        if event.type == "agent.tool_use" and getattr(event, "requires_action", False):
            thread_id = getattr(event, "session_thread_id", None)
            reply = {
                "type": "user.tool_confirmation",
                "tool_use_id": event.tool_use_id,
                "result": "allow",   # or "deny"
                # "deny_message": "Not allowed in prod",  # optional; sent to agent on deny
            }
            if thread_id:
                reply["session_thread_id"] = thread_id
            client.beta.sessions.events.send(session.id, events=[reply])
        elif event.type == "session.status_idle":
            break
```

**Timeout behavior for unanswered confirmations:** If a `requires_action` tool confirmation
or custom tool result is never sent, the session remains in `idle` state indefinitely — it
will not time out or auto-cancel on its own. The session stays billable until archived.
`TODO(verify)`: the dataset does not document an automatic timeout for unanswered
`requires_action` events; this behavior is inferred from the session lifecycle model.
Always implement client-side timeouts to detect and handle stalled confirmation flows.

---

### `user.custom_tool_result`

Return the result of a `custom` tool call. Issued in response to an `agent.custom_tool_use`
(or `agent.tool_use`) event for a tool of type `custom`. Match on `custom_tool_use_id`.
(ref: `wave2_docs/python_api_ref/managed-agents__events-and-streaming.md` line 45)

```json
{
  "type": "user.custom_tool_result",
  "custom_tool_use_id": "toolu_01...",
  "content": [
    {"type": "text", "text": "{\"temperature\": 72, \"condition\": \"sunny\"}"}
  ]
}
```

```python
result_event = {
    "type": "user.custom_tool_result",
    "custom_tool_use_id": event.tool_use_id,
    "content": [{"type": "text", "text": str(result_data)}],
}
thread_id = getattr(event, "session_thread_id", None)
if thread_id:
    result_event["session_thread_id"] = thread_id

client.beta.sessions.events.send(session.id, events=[result_event])
```

---

### `user.define_outcome`

Set a goal with an optional evaluation rubric. The agent starts working immediately and
iterates up to `max_iterations` times against the rubric.

```json
{
  "type": "user.define_outcome",
  "description": "Build a DCF model for Acme Corp in .xlsx",
  "rubric": {"type": "text", "content": "Must include DCF, sensitivity table, assumptions."},
  "max_iterations": 5
}
```

Alternative rubric as uploaded file:
```json
{"rubric": {"type": "file", "file_id": "file_..."}}
```

- `max_iterations` default: 3; max: 20.

---

## Agent Events (received from stream)

### `agent.message`

Text output from the agent. `content` is a list of blocks.

```json
{
  "id": "sevt_01...",
  "type": "agent.message",
  "content": [{"type": "text", "text": "I found 3 issues in your code."}],
  "processed_at": "2026-04-13T12:00:00Z"
}
```

```python
case "agent.message":
    for block in event.content:
        if block.type == "text":
            print(block.text, end="", flush=True)
```

---

### `agent.thinking`

Extended reasoning block. Contains the agent's internal reasoning. May be logged or
discarded depending on your observability needs.

```json
{
  "type": "agent.thinking",
  "thinking": "The user wants to analyze CSV data. I should first read the file..."
}
```

---

### `agent.tool_use`

Agent is about to call a tool. For `always_ask` tools this pauses execution; for
`always_allow` tools it is informational.

```json
{
  "type": "agent.tool_use",
  "tool_use_id": "toolu_01...",
  "name": "bash",
  "input": {"command": "ls /workspace"},
  "requires_action": true,
  "session_thread_id": "thread_01..."
}
```

- `requires_action: true` — client must send `user.tool_confirmation` to unblock.
- `session_thread_id` — present if event originates from a sub-agent thread; echo on reply.
- For `custom` tools: client must send `user.custom_tool_result`.

---

### `agent.custom_tool_use`

Custom tool invocations may arrive as this distinct event type (separate from `agent.tool_use`).
The payload is structurally identical to `agent.tool_use` but uses a different `type` string.
Handle both event types in your event loop when dispatching custom tool results.

(ref: `wave2_docs/managed_agents/observability.md` — jq filter includes `agent.custom_tool_use`
alongside `agent.tool_use` and `agent.mcp_tool_use`)

```json
{
  "type": "agent.custom_tool_use",
  "tool_use_id": "toolu_01...",
  "name": "get_city_time",
  "input": {"city": "Tokyo"},
  "session_thread_id": "thread_01..."
}
```

```python
case "agent.custom_tool_use":
    # Same dispatch as custom tools under agent.tool_use
    result = my_custom_handler(event.name, event.input)
    reply = {
        "type": "user.custom_tool_result",
        "custom_tool_use_id": event.tool_use_id,
        "content": [{"type": "text", "text": json.dumps(result)}],
    }
    thread_id = getattr(event, "session_thread_id", None)
    if thread_id:
        reply["session_thread_id"] = thread_id
    client.beta.sessions.events.send(session.id, events=[reply])
```

`TODO(verify)`: The exact conditions under which the API emits `agent.custom_tool_use` vs
`agent.tool_use` for custom tools are not explicitly documented. The observability.md jq filter
treats them as distinct event types. Defensive code should handle both.

---

### `agent.mcp_tool_use`

Agent called a tool from an MCP server. Structure is similar to `agent.tool_use`.

```json
{
  "type": "agent.mcp_tool_use",
  "tool_use_id": "toolu_01...",
  "name": "github__create_issue",
  "input": {"title": "Bug report", "body": "..."},
  "mcp_server_name": "github"
}
```

---

## Session Events

### `session.status_running`

Agent started processing (transitioned from idle or rescheduling).

```json
{"type": "session.status_running"}
```

---

### `session.status_idle`

Agent finished its current work. This is the primary break condition for the event loop.

```json
{"type": "session.status_idle"}
```

```python
case "session.status_idle":
    break
```

---

### `session.error`

An error occurred (e.g., MCP auth failure, tool execution error). Non-fatal by default for
MCP auth errors; session continues without the MCP server.

```json
{
  "type": "session.error",
  "error": {
    "type": "mcp_auth_error",
    "message": "Failed to authenticate with github MCP server."
  }
}
```

MCP auth failures retry on the next `idle → running` transition.

---

### `session.thread_created` (multi-agent)

Coordinator spawned a new sub-agent thread.

```json
{
  "type": "session.thread_created",
  "session_thread_id": "thread_01...",
  "model": "claude-sonnet-4-6"
}
```

---

### `session.thread_idle` (multi-agent)

A sub-agent thread finished its current work.

```json
{
  "type": "session.thread_idle",
  "session_thread_id": "thread_01..."
}
```

---

## Span Events (observability)

### `span.model_request_start`

A model request started within the session.

```json
{
  "type": "span.model_request_start",
  "span_id": "span_01...",
  "model": "claude-sonnet-4-6"
}
```

`TODO(verify)`: `span_id` field name is not confirmed in any dataset source.

---

### `span.model_request_end`

A model request completed. Contains token usage for this individual request.

```json
{
  "type": "span.model_request_end",
  "span_id": "span_01...",
  "model_usage": {
    "input_tokens": 1024,
    "output_tokens": 256,
    "cache_read_input_tokens": 512,
    "cache_creation_input_tokens": 100
  },
  "processed_at": "2026-04-13T12:00:01Z"
}
```

```python
case "span.model_request_end":
    u = event.model_usage
    total_in += u.input_tokens
    total_out += u.output_tokens
```

`TODO(verify)`: `span_id` field name is unverified. `model_usage.input_tokens` and
`.output_tokens` are confirmed by `observability.md`. The `cache_read_input_tokens` and
`cache_creation_input_tokens` subfields are consistent with Anthropic conventions but not
confirmed for span-level events specifically in the dataset.

---

## Multi-Agent Additional Event Types

### `agent.thread_message_sent`

Coordinator sent a message to a sub-agent thread.

```json
{
  "type": "agent.thread_message_sent",
  "to_thread_id": "thread_01...",
  "content": [{"type": "text", "text": "Please review this PR."}]
}
```

### `agent.thread_message_received`

Coordinator received a message from a sub-agent thread.

```json
{
  "type": "agent.thread_message_received",
  "from_thread_id": "thread_01...",
  "content": [{"type": "text", "text": "Review complete. Found 2 issues."}]
}
```

---

## Additional Event Types (from SDK union)

The `BetaManagedAgentsSessionEvent` union in `beta__sessions__events__list.md` includes these
additional types not detailed above. They appear in the API type system but have limited
documentation in the dataset:

| SDK Type | Inferred `type` string |
|----------|----------------------|
| `BetaManagedAgentsAgentToolResultEvent` | `agent.tool_result` |
| `BetaManagedAgentsAgentMCPToolResultEvent` | `agent.mcp_tool_result` |
| `BetaManagedAgentsAgentThreadContextCompactedEvent` | `agent.thread_context_compacted` |
| `BetaManagedAgentsSessionStatusRescheduledEvent` | `session.status_rescheduled` |
| `BetaManagedAgentsSessionStatusTerminatedEvent` | `session.status_terminated` |
| `BetaManagedAgentsSessionDeletedEvent` | `session.deleted` |

`TODO(verify)`: These type strings are inferred from SDK class names. The dataset has no
payload examples or behavioral descriptions for these events.

---

## Event Metadata

- `id` — unique event ID (`sevt_...`)
- `processed_at` — server-side timestamp (RFC 3339); `null` if event is queued but not yet processed
- `session_thread_id` — present on events originating from sub-agent threads; must be echoed on client replies to route them back correctly

---

## Async Streaming

Use `AsyncAnthropic` for non-blocking event processing:

```python
from anthropic import AsyncAnthropic

client = AsyncAnthropic()

async with client.beta.sessions.events.stream(session.id) as stream:
    await client.beta.sessions.events.send(
        session.id,
        events=[{"type": "user.message",
                 "content": [{"type": "text", "text": "Hello"}]}],
    )
    async for event in stream:
        if event.type == "agent.message":
            for block in event.content:
                if block.type == "text":
                    print(block.text, end="", flush=True)
        elif event.type == "session.status_idle":
            break
```

---

## Input Parsing Gotcha

`event.input` may be a Python `dict` or a Pydantic model depending on the SDK version and
event type. Defensive code should handle both:

```python
raw_input = getattr(event, "input", {})
if hasattr(raw_input, "get"):          # dict
    location = raw_input.get("location", "")
elif hasattr(raw_input, "location"):   # Pydantic model
    location = raw_input.location
else:
    location = ""
```

---

## Streaming Caveat

Errors can occur *after* a 200 SSE response is opened. In-stream errors surface as
`session.error` events, not HTTP status codes or Python exceptions.
