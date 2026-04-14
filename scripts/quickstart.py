"""
Managed Agents API — End-to-End Quickstart
==========================================
Demonstrates:
  1. Create an environment
  2. Create an agent with agent_toolset_20260401 + custom tool + MCP server
  3. Create a vault
  4. Create a session referencing agent + environment + vault
  5. Stream events; handle tool confirmation + custom tool result
  6. Break on session.status_idle
  7. Archive session and agent on exit

Usage:
    python quickstart.py
    python quickstart.py --dry-run     # print planned calls without hitting API
    ANTHROPIC_API_KEY=sk-ant-... python quickstart.py
"""

import argparse
import json
import os
import sys


def parse_args():
    parser = argparse.ArgumentParser(description="Managed Agents API quickstart")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned API calls without executing them",
    )
    return parser.parse_args()


def dry_run_mode():
    """Print the planned call sequence without touching the API."""
    steps = [
        "1. client.beta.environments.create(name='quickstart-env')",
        "2. client.beta.agents.create(",
        "     model='claude-sonnet-4-6',",
        "     name='Quickstart Agent',",
        "     tools=[agent_toolset_20260401 (always_ask), custom get_city_time],",
        "     mcp_servers=[{type: url, name: demo_mcp, url: https://demo.mcp.example.com/}]",
        "   )",
        "3. client.beta.vaults.create(display_name='quickstart-vault')",
        "4. client.beta.sessions.create(",
        "     agent={type: agent, id: <agent_id>, version: 1},",
        "     environment_id=<env_id>,",
        "     vault_ids=[<vault_id>],",
        "     title='Quickstart session',",
        "   )",
        "5. client.beta.sessions.events.stream(<session_id>)  [context manager]",
        "6. client.beta.sessions.events.send(<session_id>,",
        "     events=[{type: user.message, content: [{type: text, text: '...'}]}]",
        "   )",
        "7. for event in stream:",
        "     agent.tool_use (always_ask)   -> user.tool_confirmation",
        "     agent.tool_use (custom tool)   -> user.custom_tool_result",
        "     session.status_idle            -> break",
        "8. client.beta.sessions.archive(<session_id>)",
        "9. client.beta.agents.archive(<agent_id>)",
    ]
    print("=== DRY RUN — planned API calls ===")
    for step in steps:
        print(step)
    print("===================================")
    print("Set ANTHROPIC_API_KEY and run without --dry-run to execute.")


def get_city_time(city):
    """Stub implementation of the custom get_city_time tool."""
    times = {
        "New York": "2026-04-13T08:00:00-04:00",
        "London": "2026-04-13T13:00:00+01:00",
        "Tokyo": "2026-04-13T21:00:00+09:00",
    }
    return times.get(city, "2026-04-13T12:00:00Z")


def run(client):
    """Execute the full Managed Agents quickstart flow."""
    env = agent = vault = session = None

    # --------------------------------------------------------------------------
    # 1. Create an environment
    # --------------------------------------------------------------------------
    print("[1/9] Creating environment...")
    env = client.beta.environments.create(
        name="quickstart-env",
        description="Quickstart demo environment",
    )
    print(f"      environment_id={env.id}")

    # --------------------------------------------------------------------------
    # 2. Create an agent
    #    - agent_toolset_20260401 with always_ask (triggers tool confirmation)
    #    - custom tool get_city_time (triggers custom tool result)
    #    - one MCP server declaration (no real auth needed for this demo)
    # --------------------------------------------------------------------------
    print("[2/9] Creating agent...")
    agent = client.beta.agents.create(
        model="claude-sonnet-4-6",
        name="Quickstart Agent",
        description="Demo agent for the Managed Agents quickstart",
        system=(
            "You are a helpful assistant. "
            "When asked about time in a city, use the get_city_time tool. "
            "When asked to run shell commands, use the bash tool (always_ask is set, "
            "so wait for user confirmation)."
        ),
        tools=[
            {
                "type": "agent_toolset_20260401",
                "default_config": {
                    "permission_policy": {"type": "always_ask"},
                },
            },
            {
                "type": "custom",
                "name": "get_city_time",
                "description": "Get the current local time for a given city.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "city": {
                            "type": "string",
                            "description": "City name, e.g. 'New York', 'London', 'Tokyo'",
                        }
                    },
                    "required": ["city"],
                },
            },
        ],
        mcp_servers=[
            {
                "type": "url",
                "name": "demo_mcp",
                "url": "https://demo.mcp.example.com/sse",
            }
        ],
        metadata={"purpose": "quickstart-demo"},
    )
    print(f"      agent_id={agent.id} version={agent.version}")

    # --------------------------------------------------------------------------
    # 3. Create a vault (stub — no real credentials added in this demo)
    # --------------------------------------------------------------------------
    print("[3/9] Creating vault...")
    vault = client.beta.vaults.create(
        display_name="quickstart-vault",
        metadata={"purpose": "demo"},
    )
    print(f"      vault_id={vault.id}")

    # --------------------------------------------------------------------------
    # 4. Create a session
    # --------------------------------------------------------------------------
    print("[4/9] Creating session...")
    session = client.beta.sessions.create(
        agent={"type": "agent", "id": agent.id, "version": agent.version},
        environment_id=env.id,
        vault_ids=[vault.id],
        title="Quickstart session",
        metadata={"demo": "true"},
    )
    print(f"      session_id={session.id} status={session.status}")

    # --------------------------------------------------------------------------
    # 5-7. Open event stream, send message, handle events
    # --------------------------------------------------------------------------
    print("[5/9] Opening event stream and sending user message...")
    print("      (press Ctrl-C to abort)\n")

    task = (
        "What time is it in Tokyo right now? "
        "After you tell me, run `echo hello` in bash."
    )

    # Track stats across the session
    custom_tool_calls = 0
    confirmations_sent = 0
    agent_messages = []

    with client.beta.sessions.events.stream(session.id) as stream:
        # Send the first user message *after* the stream context is open
        client.beta.sessions.events.send(
            session.id,
            events=[
                {
                    "type": "user.message",
                    "content": [{"type": "text", "text": task}],
                }
            ],
        )

        for event in stream:
            etype = event.type

            if etype == "agent.message":
                # Accumulate text output from the agent
                for block in event.content:
                    if hasattr(block, "text"):
                        agent_messages.append(block.text)
                        print(f"[agent.message] {block.text}")

            elif etype == "agent.thinking":
                # Extended reasoning — log at debug level
                print("[agent.thinking] (reasoning block received)")

            elif etype == "agent.tool_use":
                tool_name = event.name
                tool_use_id = event.tool_use_id
                thread_id = getattr(event, "session_thread_id", None)
                requires_action = getattr(event, "requires_action", False)
                print(f"[agent.tool_use] name={tool_name} requires_action={requires_action}")

                if tool_name == "get_city_time":
                    # Custom tool — return result directly
                    raw_input = getattr(event, "input", {})
                    # SDK may return a dict or Pydantic model; coerce to dict safely
                    if hasattr(raw_input, "get"):
                        city = raw_input.get("city", "Unknown")
                    elif hasattr(raw_input, "city"):
                        city = raw_input.city
                    else:
                        city = "Unknown"
                    result = get_city_time(city)
                    custom_tool_calls += 1
                    print(f"[client] Returning custom tool result for city={city}: {result}")

                    reply = {
                        "type": "user.custom_tool_result",
                        "custom_tool_use_id": tool_use_id,
                        "content": [{"type": "text", "text": json.dumps({"time": result})}],
                    }
                    if thread_id:
                        reply["session_thread_id"] = thread_id

                    client.beta.sessions.events.send(session.id, events=[reply])

                elif requires_action:
                    # Bundled tool with always_ask — send confirmation
                    confirmations_sent += 1
                    print(f"[client] Confirming tool: {tool_name}")

                    reply = {
                        "type": "user.tool_confirmation",
                        "tool_use_id": tool_use_id,
                        "result": "allow",
                    }
                    if thread_id:
                        reply["session_thread_id"] = thread_id

                    client.beta.sessions.events.send(session.id, events=[reply])

                else:
                    # Informational tool_use (always_allow) — no action needed
                    print(f"[client] Tool running autonomously: {tool_name}")

            elif etype == "agent.custom_tool_use":
                # Custom tool invocations may arrive as this distinct event type
                # (ref: observability.md jq filter). Handle same as custom branch above.
                tool_name = event.name
                tool_use_id = event.tool_use_id
                thread_id = getattr(event, "session_thread_id", None)
                print(f"[agent.custom_tool_use] name={tool_name}")

                if tool_name == "get_city_time":
                    raw_input = getattr(event, "input", {})
                    if hasattr(raw_input, "get"):
                        city = raw_input.get("city", "Unknown")
                    elif hasattr(raw_input, "city"):
                        city = raw_input.city
                    else:
                        city = "Unknown"
                    result = get_city_time(city)
                    custom_tool_calls += 1
                    print(f"[client] Returning custom tool result for city={city}: {result}")

                    reply = {
                        "type": "user.custom_tool_result",
                        "custom_tool_use_id": tool_use_id,
                        "content": [{"type": "text", "text": json.dumps({"time": result})}],
                    }
                    if thread_id:
                        reply["session_thread_id"] = thread_id

                    client.beta.sessions.events.send(session.id, events=[reply])

            elif etype == "agent.mcp_tool_use":
                print(f"[agent.mcp_tool_use] name={event.name}")

            elif etype == "session.status_running":
                print("[session.status_running]")

            elif etype == "session.status_idle":
                print("[session.status_idle] Agent finished.")
                break

            elif etype == "session.error":
                error = getattr(event, "error", event)
                print(f"[session.error] {error}")
                # MCP auth errors are non-fatal; others may warrant a break
                if getattr(error, "type", "") not in ("mcp_auth_error",):
                    break

            elif etype == "span.model_request_end":
                usage = getattr(event, "model_usage", None)
                if usage:
                    print(
                        f"[span.model_request_end] "
                        f"in={usage.input_tokens} out={usage.output_tokens}"
                    )

            elif etype == "session.thread_created":
                thread_id = getattr(event, "session_thread_id", "?")
                print(f"[session.thread_created] thread_id={thread_id}")

            elif etype == "session.thread_idle":
                thread_id = getattr(event, "session_thread_id", "?")
                print(f"[session.thread_idle] thread_id={thread_id}")

    print(
        f"\nSummary: custom_tool_calls={custom_tool_calls} "
        f"confirmations_sent={confirmations_sent} "
        f"agent_messages={len(agent_messages)}"
    )

    # --------------------------------------------------------------------------
    # 8. Retrieve final session usage
    # --------------------------------------------------------------------------
    print("[8/9] Retrieving final session usage...")
    final = client.beta.sessions.retrieve(session.id)
    u = final.usage
    print(
        f"      input={u.input_tokens} output={u.output_tokens} "
        f"cache_read={u.cache_read_input_tokens}"
    )

    # --------------------------------------------------------------------------
    # 9. Clean up — archive all resources
    # --------------------------------------------------------------------------
    print("[9/9] Archiving session, agent, environment, and vault...")
    if session:
        client.beta.sessions.archive(session.id)
    if agent:
        client.beta.agents.archive(agent.id)
    if vault:
        client.beta.vaults.archive(vault.id)
    if env:
        client.beta.environments.archive(env.id)
    print("      Done. All resources archived.")


def main():
    args = parse_args()

    if args.dry_run:
        dry_run_mode()
        return

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    try:
        from anthropic import (
            Anthropic,
            APIConnectionError,
            APIStatusError,
            AuthenticationError,
            BadRequestError,
            RateLimitError,
        )
    except ImportError:
        print("ERROR: anthropic package not installed. Run: pip install anthropic", file=sys.stderr)
        sys.exit(1)

    client = Anthropic(api_key=api_key)

    try:
        run(client)
    except AuthenticationError as exc:
        print(f"Authentication failed: {exc.message}", file=sys.stderr)
        sys.exit(1)
    except RateLimitError as exc:
        print(f"Rate limited: {exc.message}", file=sys.stderr)
        sys.exit(1)
    except BadRequestError as exc:
        print(f"Bad request: {exc.message}", file=sys.stderr)
        sys.exit(1)
    except APIConnectionError as exc:
        print(f"Network error: {exc}", file=sys.stderr)
        sys.exit(1)
    except APIStatusError as exc:
        print(f"API error {exc.status_code}: {exc.message}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted by user.")


if __name__ == "__main__":
    main()
