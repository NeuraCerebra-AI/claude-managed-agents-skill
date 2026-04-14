# Tools and MCP Connectors Reference

Source: `wave2_docs/managed_agents/tools.md`, `permission-policies.md`, `mcp-connector.md`

---

## Tool Types

Three tool types are available on agents:

### `agent_toolset_20260401`

Anthropic-managed bundled toolset (bash, file ops, web search, etc.). Configure with
`default_config` for global policy and `configs` for per-tool overrides.

```python
{
    "type": "agent_toolset_20260401",
    "default_config": {
        "enabled": True,          # optional; default true
        "permission_policy": {"type": "always_ask"},  # prompt user before every tool
    },
    "configs": [
        # per-tool override: name + optional enabled + optional permission_policy
        {"name": "bash", "enabled": True, "permission_policy": {"type": "always_ask"}},
    ],
}
```

### `custom`

User-defined tool the agent calls; your client supplies results.

```python
{
    "type": "custom",
    "name": "lookup_order",
    "description": "Retrieve order details by order ID",
    "input_schema": {
        "type": "object",
        "properties": {"order_id": {"type": "string"}},
        "required": ["order_id"],
    },
}
```

**Event type note:** Custom tool invocations may arrive as `agent.custom_tool_use` (distinct
from `agent.tool_use`). Handle both event types in your event loop — see
`references/event_types.md` for details.
(ref: `wave2_docs/managed_agents/observability.md` jq filter includes `agent.custom_tool_use`)

### `mcp_toolset`

Exposes tools from a named MCP server declared in `mcp_servers`.

```python
{
    "type": "mcp_toolset",
    "mcp_server_name": "github",           # matches a name in agent.mcp_servers
    "default_config": {
        "permission_policy": {"type": "always_allow"},
    },
}
```

---

## Permission Policies

`{"type": "always_allow"}` or `{"type": "always_ask"}`.

`always_ask` surfaces an `agent.tool_use` event with `requires_action: true`; client must
reply with `user.tool_confirmation`.

**`enabled` field:** Both `default_config` and per-tool `configs[]` entries include an
`enabled` boolean (default `true`) in API responses. Setting `"enabled": false` on a per-tool
config should disable that specific tool — `TODO(verify)`: the field appears in response shapes
but explicit input-side documentation is not in the dataset.

---

## MCP Server Declaration

(ref: `wave2_docs/managed_agents/mcp-connector.md`)

Declare MCP servers on the **agent** (name + URL only — auth credentials are supplied
separately via vaults at session creation):

```python
agent = client.beta.agents.create(
    name="GitHub Assistant",
    model="claude-sonnet-4-6",
    mcp_servers=[
        {"type": "url", "name": "github", "url": "https://api.githubcopilot.com/mcp/"},
    ],
    tools=[
        {"type": "agent_toolset_20260401"},
        {"type": "mcp_toolset", "mcp_server_name": "github"},
    ],
)
```

---

## MCP Auth at Session Creation

Supply auth at **session creation** via `vault_ids`:

```python
session = client.beta.sessions.create(
    agent=agent.id,
    environment_id=env.id,
    vault_ids=["vlt_..."],   # credentials the MCP server will receive
)
```

**MCP toolset default policy:** `mcp_toolset` defaults to `always_ask` unless you set an
explicit `default_config.permission_policy`.
(ref: `wave2_docs/managed_agents/mcp-connector.md`)

---

## MCP Auth Failure Behavior

Auth failure behavior: session creation succeeds even if vault credentials are invalid.
A `session.error` event with `type: "mcp_auth_error"` is emitted. Auth is retried on each
`status_idle → status_running` transition. Only remote streamable-HTTP MCPs are supported.
See `references/api_cheatsheet.md` § Vaults for vault creation and the credential population
gap (`TODO(verify)`).
