# Multi-Agent Orchestration Reference

Source: `wave2_docs/managed_agents/multi-agent.md`

---

## Research Preview

Multi-agent is a Research Preview feature. Access may require enrollment; check the
Anthropic Console or contact your account team if `callable_agents` returns an error.
The SDK sets the required beta header automatically.

---

## Declaring Sub-Agents

Declare sub-agents at coordinator creation:

```python
coordinator = client.beta.agents.create(
    name="Engineering Lead",
    model="claude-sonnet-4-6",
    system="Coordinate engineering work. Delegate review and tests to sub-agents.",
    tools=[{"type": "agent_toolset_20260401"}],
    callable_agents=[
        {"type": "agent", "id": reviewer.id, "version": reviewer.version},
        {"type": "agent", "id": test_writer.id, "version": test_writer.version},
    ],
)
```

---

## Constraints

- One level deep only: sub-agents **cannot** call other agents.
- All agents share the container/filesystem but have isolated conversation contexts,
  tools, skills, and MCP servers.
- Sub-agents are resolved from the coordinator's config; no extra session params needed.

---

## Thread Routing in the Event Stream

```
session_thread_id present  → event from a sub-agent thread; echo on your reply
session_thread_id absent   → event from primary thread; reply without the field
Match on tool_use_id to pair requests ↔ responses
```

---

## Multi-Agent Event Types

| Event | Description |
|-------|-------------|
| `session.thread_created` | Coordinator spawned a new sub-agent thread |
| `session.thread_idle` | A sub-agent thread finished its current work |
| `agent.thread_message_sent` | Agent sent message to another thread (`to_thread_id`) |
| `agent.thread_message_received` | Agent received message from thread (`from_thread_id`) |

---

## Thread-Level APIs (REST only)

The platform exposes per-thread endpoints for multi-agent observability:
- `GET /v1/sessions/{id}/threads` — list all threads in a session
- `GET /v1/sessions/{id}/threads/{thread_id}/stream` — SSE stream for a specific thread
- `GET /v1/sessions/{id}/threads/{thread_id}/events` — paginated events for a thread

`TODO(verify)`: These endpoints appear in curl examples (`wave2_docs/managed_agents/multi-agent.md`)
but no Python SDK methods (`client.beta.sessions.threads.*`) are documented in the dataset.
