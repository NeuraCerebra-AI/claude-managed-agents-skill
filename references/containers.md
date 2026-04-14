# Cloud Container Reference

Source: `wave2_docs/managed_agents/cloud-containers.md`

Cloud containers in Claude Managed Agents come pre-installed with a comprehensive set of
languages, databases, and utilities. The agent can use these immediately without any
installation steps.

---

## Container Specifications

| Property | Value |
|----------|-------|
| Operating system | Ubuntu 22.04 LTS |
| Architecture | x86_64 (amd64) |
| Memory | Up to 8 GB |
| Disk space | Up to 10 GB |
| Network | Disabled by default (enable in environment config) |

---

## Programming Languages

| Language | Version | Package manager(s) |
|----------|---------|-------------------|
| Python | 3.12+ | pip, uv |
| Node.js | 20+ | npm, yarn, pnpm |
| Go | 1.22+ | go modules |
| Rust | 1.77+ | cargo |
| Java | 21+ | maven, gradle |
| Ruby | 3.3+ | bundler, gem |
| PHP | 8.3+ | composer |
| C/C++ | GCC 13+ | make, cmake |

---

## Databases

| Database | Notes |
|----------|-------|
| SQLite | Pre-installed, available immediately for local use |
| PostgreSQL client (`psql`) | Client only; no server running by default |
| Redis client (`redis-cli`) | Client only; connect to external instances |

Database servers (PostgreSQL, Redis) are **not** running in the container by default.
Use SQLite for local storage; connect `psql`/`redis-cli` to external services.

---

## Pre-installed Utilities

**System tools:**
- `git` — version control
- `curl`, `wget` — HTTP clients
- `jq` — JSON processing
- `tar`, `zip`, `unzip` — archive tools
- `ssh`, `scp` — remote access (requires network enabled in environment config)
- `tmux`, `screen` — terminal multiplexers

**Development tools:**
- `make`, `cmake` — build systems
- `docker` — container management (limited availability)
- `ripgrep` (`rg`) — fast file search
- `tree` — directory visualization
- `htop` — process monitoring

**Text processing:**
- `sed`, `awk`, `grep` — stream editors
- `vim`, `nano` — text editors
- `diff`, `patch` — file comparison

---

## Networking

Network is **disabled by default**. An environment created without a `config` has no
network access — the agent cannot make HTTP calls or install packages at runtime.
To enable it, configure the environment's `networking` config object.

**`config.networking.type` values:**
- `"limited"` — allow specific hosts via `allowed_hosts`; control `allow_mcp_servers` and
  `allow_package_managers` individually.
- `"unrestricted"` — full network access (used in the official quickstart).

The `BetaCloudConfig` response shows the current networking config:

```json
{
  "type": "cloud",
  "networking": {
    "type": "limited",
    "allow_mcp_servers": false,
    "allow_package_managers": true,
    "allowed_hosts": ["api.example.com"]
  }
}
```

The `BetaCloudConfigParams` input shape is inferred from the response example in the API
ref — `TODO(verify)`: exact input-side constraints are not in the dataset, but the fields
above are confirmed in the response and accepted in the quickstart CLI example.

---

## Practical Notes

- Python 3.12 means `match/case` (3.10+), `tomllib` (3.11+), and f-string improvements
  are all available without installation.
- `uv` is available as a faster pip alternative for environment setup.
- `docker` is present but has limited availability — not suitable for Docker-in-Docker
  workflows without explicit enablement.
- The agent can install additional packages via `pip install`, `npm install`, etc. at
  runtime if the networking config permits package manager access.

---

## Environment Reuse

Environments are decoupled from agents — create one environment per package/network
profile and reuse it across many agents and sessions. There is no need to create a new
environment per session.
