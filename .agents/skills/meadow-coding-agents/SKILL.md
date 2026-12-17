---
name: meadow-coding-agents
description: >-
  Run isolated coding agents on Meadow machines with meadow code, parallel
  agent conversations, interactive ADEs (VS Code, Cursor, T3 Code, Orca),
  project environment presets, and safe mode for third parties. Use whenever
  delegating coding tasks to remote machines or opening remote editors.
---

# Meadow Coding Agents and ADEs

Run coding agents inside isolated Meadow machines, connect local editors over managed SSH, and lock down third-party environments.

## 1. Run Remote Coding Tasks (`meadow code`)

`meadow code` packages your workspace, runs a coding task on any Meadow compute provider, and cleans up the machine when finished (unless `--keep` is set).

```bash
# Run with Meadow's built-in model loop on a medium machine
meadow code --size m --model claude-opus-5-5 "Fix the failing unit test"

# Pipe prompt from stdin to keep it out of shell history, apply diff to a local branch
printf '%s\n' "Add retry tests for 429 responses" | meadow code --size m --apply -

# Delegate to a guest coding agent with a stored sign-in
meadow code --agent claude-code --agent-sign-in work --keep "Refactor parser"

# Reconnect and reconcile after a disconnect
meadow code --resume <journal_id>
```

Key flags: `--size` (`xs` to `xxl`), `--image`, `--provider`, `--model`, `--agent` (`claude-code`, `codex`, `opencode`, `antigravity`), `--agent-sign-in`, `--machine` (reuse running machine), `--queue` (capacity queue timeout), `--keep`, `--apply`, `--resume`, `--timeout`, `--workdir`.

## 2. Parallel Agent Conversations (Preview)

Drive multiple concurrent coding agent threads inside one running machine:

```bash
meadow code prompt mch_... "Add unit tests" --new --harness claude --model claude-sonnet-4-6
meadow code conversations mch_...
meadow code steer mch_... "Use table-driven tests" --convo convo_...
meadow code interrupt mch_... --convo convo_...
meadow code events mch_... --follow --convo convo_... --after-seq 0
```

Default native batch CLIs (`claude --print`, `codex exec`, `opencode run`, `agy prompt`) return `400 unsupported` on mid-turn `meadow code steer`. Wait for the turn to complete and send a follow-up `meadow code prompt` instead.

For quick code execution in a machine's interpreter (Preview), use MCP `run_machine_code` and `list_machine_code_contexts` (or CLI `meadow code run` and `meadow code contexts`).

## 3. Interactive ADEs (`meadow ade` and `meadow code open`) (Preview)

`POST /v1/machines/{machine_id}/connections` is in Preview and off by default behind the `machine-connections` feature flag (returns `403 feature_disabled` until enabled for your account or project). `meadow code open` requires a running machine on a pinned native SSH provider (`modal` or `munito`) created with `--ssh`.

List active and paused machines across enabled providers, then wire a managed SSH alias for VS Code, Cursor, T3 Code, or Orca:

```bash
# Discover active machines across providers (pass --all for ended machines)
meadow ade list

# Dry-run planned SSH config without writing files or minting credentials
meadow code open mch_... --editor cursor --folder /workspace --dry-run

# Configure ~/.ssh/config atomically with mode 0600 keys and launch the editor
meadow code open mch_... --editor cursor --folder /workspace --launch
meadow code open mch_... --editor vscode --folder /workspace --launch
meadow code open mch_... --editor t3 --folder /workspace
meadow code open mch_... --editor orca --folder /workspace
```

- `meadow code proxy <machine_id>` runs as an OpenSSH `ProxyCommand` over Tier 1 native SSH or Tier 2 binary WebSocket relay (never a raw PTY, never credentials in URLs). Tier 2 binary WebSocket relay is in Preview and requires an active guest relay peer; `meadow code open` fails closed on pending relays or missing full host keys.
- Pass `--refresh` to `meadow code open` if a cached native SSH credential becomes stale after key rotation or resume.

## 4. Agent Sign-Ins and Machine Secrets

- Inspect stored sign-in and secret metadata (never values) via MCP `list_agent_credentials`, `list_machine_secrets`, and `list_egress_secrets`, or CLI `meadow agent-credentials list`, `meadow machine-secret list`, and `meadow egress-secrets list`.
- Sign in a coding agent privately via `meadow agent login <agent>` (or cancel with `meadow agent cancel`), or upload a local login with `meadow agent-credentials push <agent>`.
- Attach at create time (`agent`, `agent_sign_in`, `agents`, `machine_secrets`, `egress_secrets`) or to a running machine via MCP `attach_machine_agent_sign_in` and `attach_machine_secret` (CLI `meadow machine agent-sign-in`, `meadow machine machine-secret`).
- Prefer `egress_secrets` when possible: egress secret values are injected on outbound HTTPS headers by the provider and never enter the machine. Once a `machine_secret` is attached, the machine can no longer be snapshotted or forked.

## 5. Environments and Safe Mode for Third Parties (Preview)

Manage reusable project environment presets with `meadow env`:

```bash
meadow env list
meadow env create untrusted --safe-for-third-parties --default-ttl 1h
meadow env get untrusted
meadow env add-repo dev owner/repo --branch main
meadow env set dev --auto-extend true --max-auto-extend 4h
```

- `--safe-for-third-parties` on an environment (or `no_env: true` on `create_machine` / `--no-env` on `meadow machine create`) permanently withholds owner env vars, secret files, GitHub access, agent sign-ins, and repo setup scripts.
- For untrusted tasks, combine `no_env: true`, `private_owner_only` where needed, a short-lived `models`-only key (or `model_access` on `create_machine`), and `network.allow_domains` restricted to Meadow's API host.

## Model access and sign-ins

- On machine creation, use `--model-access '{"limit":5}'` for a machine-bound model key with a spend limit (Preview).
- Use `--agent` for one sign-in or `--agents` for a JSON array of one to three sign-ins.
- Check a stored sign-in with `meadow agent-credentials verify CREDENTIAL_ID`.
- Finish active turns before running `meadow machine agent-sign-in remove MACHINE_ID --agent claude-code`. Restart the agent afterward. Removal leaves copies and provider access intact.
