# Meadow Agent Plugin (`meadow-plugin`)

Official plugin package for [Meadow](https://usemeadow.ai): BYOK model routing, isolated cloud machines, coding agents, ephemeral CI runners, and spend controls across your own provider keys.

One canonical Agent Skills source (`.agents/skills/`) powers native plugins for **Claude Code**, **Cursor**, **Codex**, and **Antigravity (AGY)** plus 1-click install configs for **VS Code / GitHub Copilot**, **OpenCode**, **Windsurf**, and `npx skills add`.

Plugin v0.1.4 tracks Meadow CLI v0.2.10. The `mdw` alias accepts the same commands.

## Prerequisites

1. Install the `meadow` CLI (includes `meadow mcp`):

   ```bash
   curl -fsSL https://usemeadow.ai/install.sh -o install.sh
   sh install.sh
   meadow version
   ```

2. Export your Meadow API key in your shell (never commit or paste keys into chat):

   ```bash
   export MEADOW_API_KEY="mdw_..."
   # Optional: defaults to https://api.usemeadow.ai
   export MEADOW_BASE_URL="https://api.usemeadow.ai"
   ```

   Use a least-privilege key (`machines`, `models`, or both). Omit `admin` unless you want your agent to inspect keys, budgets, or audit logs.

## Install

### Claude Code

Add the official Meadow marketplace and install the plugin:

```bash
/plugin marketplace add polymath-ai-labs/meadow-plugin
/plugin install meadow@meadow
```

Or add the MCP server alone:

```bash
claude mcp add meadow -- meadow mcp
```

### Cursor

- **1-click MCP install deeplink:** [Install Meadow MCP in Cursor](cursor://anysphere.cursor-deeplink/mcp/install?name=meadow&config=eyJjb21tYW5kIjoibWVhZG93IiwiYXJncyI6WyJtY3AiXX0%3D)
- **Full plugin (skills + MCP):** Clone or install `https://github.com/polymath-ai-labs/meadow-plugin` as a Cursor plugin (`.cursor-plugin/plugin.json` loads `./.agents/skills` and `./.cursor/mcp.json`).
- **Project MCP config (`.cursor/mcp.json`):**

  ```json
  {
    "mcpServers": {
      "meadow": {
        "command": "meadow",
        "args": ["mcp"]
      }
    }
  }
  ```

### Codex

Codex discovers `.agents/skills/` natively when this repository or its skills are installed. Register the MCP server with one command:

```bash
codex mcp add meadow -- meadow mcp
```

To install only the skills into your Codex environment:

```bash
npx skills add polymath-ai-labs/meadow-plugin
```

### Antigravity (AGY)

Install the native Antigravity plugin (`plugin.json`, `mcp_config.json`, `rules/AGENTS.md`, and `./.agents/skills`):

```bash
agy plugin install https://github.com/polymath-ai-labs/meadow-plugin
```

### VS Code / GitHub Copilot

- **1-click MCP install deeplink:** [Install Meadow MCP in VS Code](vscode:mcp/install?%7B%22name%22%3A%22meadow%22%2C%22type%22%3A%22stdio%22%2C%22command%22%3A%22meadow%22%2C%22args%22%3A%5B%22mcp%22%5D%7D)
- **Workspace config (`.vscode/mcp.json`):**

  ```json
  {
    "servers": {
      "meadow": {
        "type": "stdio",
        "command": "meadow",
        "args": ["mcp"]
      }
    }
  }
  ```

### OpenCode

OpenCode discovers `.agents/skills/` natively. Add Meadow to `opencode.json`:

```json
{
  "mcp": {
    "meadow": {
      "type": "local",
      "command": ["meadow", "mcp"]
    }
  }
}
```

### Windsurf

Add Meadow to `~/.codeium/windsurf/mcp_config.json`:

```json
{
  "mcpServers": {
    "meadow": {
      "command": "meadow",
      "args": ["mcp"]
    }
  }
}
```

### Any Agent Skills Client (`npx skills add`)

Install all five Meadow skills into any Agent Skills-compatible client:

```bash
npx skills add polymath-ai-labs/meadow-plugin
```

## Included Skills

All skills live once under `.agents/skills/`:

| Skill | What it covers |
| --- | --- |
| `meadow-machines` | Machine lifecycle, dry-run routing, sizing, GPUs, per-second macOS vs 24h leases, exec, files, SSH, snapshots, volumes, and cleanup. |
| `meadow-models` | BYOK model discovery, OpenAI/Anthropic/Gemini base URLs, provider routing, fallbacks, ZDR, and usage tracking. |
| `meadow-coding-agents` | `meadow code`, parallel conversations, interactive ADEs (`meadow ade list`, `meadow code open`), environments, and safe mode for third parties. |
| `meadow-ci-runners` | Ephemeral GitHub Actions runners (`meadow-small`, `meadow-medium`, `meadow-large`, `meadow-macos`, `meadow-gpu-*`), caches, and StarSling CI inspection. |
| `meadow-keys-and-budgets` | Provider keys, scoped Meadow API keys, per-key spend caps, project and account budgets, audit logs, and ZDR hygiene. |

## Security

- No API keys or provider credentials are stored in any manifest or config file. `meadow mcp` reads `MEADOW_API_KEY` and `MEADOW_BASE_URL` from your process environment at runtime.
- Destructive MCP tools (`exec_in_machine`, `delete_machine`, `revoke_key`, and file mutations) set MCP `destructiveHint` so your client prompts before running them.
- Routes that expose or accept secrets (SSH keys, port URLs, stored provider credentials) are excluded from `meadow mcp`; use the `meadow` CLI or REST API directly.

## Documentation

- [Meadow docs](https://docs.usemeadow.ai)
- [MCP server guide](https://docs.usemeadow.ai/sdk/mcp)
- [Use Meadow with your agent](https://docs.usemeadow.ai/agents)
- [OpenAPI 3.1 contract](https://api.usemeadow.ai/openapi.yaml)
