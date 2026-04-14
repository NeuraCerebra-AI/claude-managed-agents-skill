# Migration from Messages API to Managed Agents

Source: `wave2_docs/managed_agents/migration.md`

---

## Conceptual Shift

| Concept | Messages API | Managed Agents |
|---------|-------------|----------------|
| Session state | Caller maintains full history and re-sends each turn | Server owns thread; client only sends new events |
| Agent config | Inline in every request (`model`, `system`, `tools`) | Defined once as an `Agent` object; referenced by ID |
| Tool execution | Caller receives tool_use block; calls tool; sends result in next message | Same client-side loop for `custom` tools; `agent_toolset_20260401` tools execute server-side |
| Conversation context | Full message array sent each turn | Managed by session; client sends incremental events |
| Authentication | API key header on every request | API key header + beta header (SDK handles both) |

---

## Before: Messages API Pattern

```python
from anthropic import Anthropic
client = Anthropic()

messages = []

# Turn 1
messages.append({"role": "user", "content": "Write a Python script."})
response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=4096,
    system="You are a coding assistant.",
    messages=messages,
    tools=[{
        "name": "bash",
        "description": "Run bash commands",
        "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
    }],
)
messages.append({"role": "assistant", "content": response.content})

# Handle tool use
for block in response.content:
    if block.type == "tool_use":
        result = run_bash(block.input["command"])
        messages.append({
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": block.id, "content": result}],
        })
        # Call messages.create again with full updated messages array...
```

---

## After: Managed Agents Pattern

```python
from anthropic import Anthropic
client = Anthropic()

# One-time setup (do this once, reuse IDs)
agent = client.beta.agents.create(
    name="Task Runner",
    model="claude-sonnet-4-6",
    system="You are a coding assistant.",
    tools=[{"type": "agent_toolset_20260401"}],  # bash etc. run server-side
)

env = client.beta.environments.create(name="default")

# Per-job: create a session and stream events
session = client.beta.sessions.create(
    agent={"type": "agent", "id": agent.id, "version": agent.version},
    environment_id=env.id,
)

with client.beta.sessions.events.stream(session.id) as stream:
    client.beta.sessions.events.send(
        session.id,
        events=[{"type": "user.message",
                 "content": [{"type": "text", "text": "Write a Python script."}]}],
    )
    for event in stream:
        if event.type == "agent.message":
            for block in event.content:
                if block.type == "text":
                    print(block.text, end="")
        elif event.type == "session.status_idle":
            break
# No full context to maintain; no tool_use re-send loop for bundled tools
```

---

## Key Differences

### Tools

**Messages API:** Every tool must be declared in each request body. Client handles all tool
execution (even bash) and must send `tool_result` blocks.

**Managed Agents:** `agent_toolset_20260401` tools execute server-side in the container.
Client only needs to handle `custom` tool results and confirm `always_ask` tool calls.

### System Prompt

**Messages API:** Pass `system` in every `messages.create` call.

**Managed Agents:** Set `system` on the `Agent` once; it applies to every session referencing
that agent. Update it with `agents.update` to create a new version.

### Context / History

**Messages API:** Caller assembles and sends the full message array on every turn.

**Managed Agents:** Session server maintains thread history. Client only sends new events.

### Beta Header

**Messages API:** No beta header required for basic usage.

**Managed Agents:** `anthropic-beta: managed-agents-2026-04-01` required. The SDK sets it
automatically for `client.beta.*` calls — no manual header management needed.

### Versioning

**Messages API:** No concept of versioned agent config.

**Managed Agents:** Each `agents.update` call bumps the `version` integer. Pin a specific
version at session creation with `agent={"type":"agent","id":...,"version":N}`.

---

## When to Stay on Messages API

- You need fine-grained control over the full conversation context.
- You are building a simple single-turn or short-context application.
- You are not using stateful tool execution (bash, file ops, web search).
- You need features not yet available in Managed Agents (e.g., prompt prefilling,
  certain streaming patterns).

## When to Migrate to Managed Agents

- Long-running agentic tasks (multi-step, multi-tool workflows).
- You want server-managed context without sending full history each turn.
- You need reusable, versioned agent configurations across many sessions.
- You want server-side tool execution (bash, file ops) without client-side orchestration.
- You need multi-agent orchestration (`callable_agents`).
