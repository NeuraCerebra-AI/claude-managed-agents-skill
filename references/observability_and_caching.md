# Observability and Prompt Caching Reference

Source: `wave2_docs/managed_agents/observability.md`, `wave2_docs/api_core/prompt-caching.md`

---

## Span Events

(ref: `wave2_docs/managed_agents/observability.md`)

**Span events** emit timing and token usage per model request:

- `span.model_request_start` — a model request began (carries `model` name)
- `span.model_request_end` — a model request completed (carries `model_usage` with token counts)

Use both to measure per-request latency:

```python
import time
request_starts = {}   # span_id → timestamp

for event in stream:
    if event.type == "span.model_request_start":
        # TODO(verify): span_id field name is inferred — may be event.id in practice
        sid = getattr(event, "span_id", event.id)
        request_starts[sid] = time.time()
    elif event.type == "span.model_request_end":
        sid = getattr(event, "span_id", event.id)
        u = event.model_usage
        elapsed = time.time() - request_starts.pop(sid, time.time())
        print(f"input={u.input_tokens} output={u.output_tokens} elapsed={elapsed:.1f}s")
    elif event.type == "session.error":
        print(f"[{event.error.type}] {event.error.message}")
```

---

## Retrieving Past Events

```python
events = client.beta.sessions.events.list(
    session.id,
    order="asc",    # optional; "asc" or "desc" — TODO(verify): default order
    limit=100,      # optional; pagination size
)
for e in events.data:
    print(e.type, e.processed_at)
```

---

## Session-Level Usage

Cumulative totals across all model requests in the session:

```python
s = client.beta.sessions.retrieve(session.id)
print(s.usage.input_tokens, s.usage.output_tokens)
print(s.usage.cache_creation.ephemeral_5m_input_tokens)
print(s.usage.cache_creation.ephemeral_1h_input_tokens)
```

---

## Span-Level vs Session-Level

`span.model_request_end` events give per-request token breakdowns;
`session.retrieve().usage` gives the running total. You can verify consistency:
the sum of all `span.model_request_end` token counts should approximate the session-level
totals (`TODO(verify)`: exact equivalence is not confirmed — internal retries or context
compaction may cause slight differences).

---

## Console UI

The Anthropic Console (`console.anthropic.com`) provides a visual session timeline showing
per-event content, tool calls and results, timestamps, and token usage. Available to
workspace members with Developer or Admin roles. Useful for debugging event ordering and
inspecting tool inputs/outputs without writing custom logging.

---

## Prompt Caching in Long Sessions

(ref: `wave2_docs/api_core/prompt-caching.md`)

In Managed Agents, the platform manages prompt caching **automatically** for the session's
conversation history and system prompt. You do not manually attach `cache_control` blocks —
the server handles cache placement across model requests within the session.

**How it works internally** (you don't send this — the platform does):
the system applies two TTL tiers to model requests on your behalf:

- **5-minute TTL** (default) — `{"cache_control": {"type": "ephemeral"}}`
- **1-hour TTL** (2× creation cost) — `{"cache_control": {"type": "ephemeral", "ttl": "1h"}}`

Session `usage` breaks out cache tokens:

```
cache_creation.ephemeral_5m_input_tokens  — tokens written to 5-min cache
cache_creation.ephemeral_1h_input_tokens  — tokens written to 1-hr cache
cache_read_input_tokens                   — tokens read from cache (10% of base input price;
                                            ref: docs.anthropic.com/en/docs/build-with-claude/prompt-caching)
input_tokens                              — uncached input tokens
```

Minimum cacheable length varies by model (1024–4096 tokens). Below the threshold the request
succeeds but caching is silently skipped (`cache_creation_*` and `cache_read_*` will both be 0).
