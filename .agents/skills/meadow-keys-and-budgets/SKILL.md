---
name: meadow-keys-and-budgets
description: >-
  Manage Meadow provider keys, least-privilege API keys, per-key spend and
  concurrency caps, project and account budgets, audit logs, and zero data
  retention (ZDR) attestations. Use whenever auditing access, setting limits,
  or enforcing ZDR hygiene.
---

# Meadow Keys, Budgets, and ZDR Hygiene

Enforce least privilege, bounded spend, and verifiable zero data retention across your Meadow projects.

## 1. Provider Keys (BYOK)

Provider credentials are write-only, verified against the upstream provider before saving, and encrypted at rest. Never paste provider keys into agent chat or pass them as CLI arguments.

```bash
# Store a provider key from stdin or a file (requires admin scope)
meadow provider-keys set openai --credentials-file ./openai.json
meadow provider-keys list
meadow provider-keys verify openai
```

- Up to 10 named keys per provider per project (`meadow provider-keys set-named`, `meadow provider-keys order`, `meadow provider-keys delete-named`).
- Provider key writes are intentionally excluded from `meadow mcp`.

## 2. Scoped Meadow API Keys

Inspect keys without exposing secrets:

- **MCP:** `get_current_key`, `list_keys`, `get_key`
- **CLI:** `meadow keys current`, `meadow keys list`, `meadow keys get`

Mint least-privilege keys in the user's terminal with `meadow keys create` so the returned secret never enters an agent transcript (only call MCP `create_key` if the user explicitly asks, and never repeat the returned secret):

```bash
meadow keys create \
  --project "$MEADOW_PROJECT_ID" \
  --name "ci-agent" \
  --scope models \
  --scope machines \
  --allowed-model claude-haiku-5-5 \
  --limit 25 \
  --model-limit 10 \
  --machine-limit 15 \
  --limit-reset daily \
  --limit-action stop_machines \
  --max-machines 5 \
  --default-output-cap 4096 \
  --expires-in 24h
```

Key guardrails to apply by default:

- **Minimal scopes:** Give only `models`, `machines`, or both. Reserve `admin` for human operators.
- **Spend caps and actions:** Set `--limit`, optional split `--model-limit` / `--machine-limit`, `--limit-reset` (`daily`, `weekly`, `monthly`), and `--limit-action` (`stop_machines` or `pause_machines` for machine spend).
- **Allowlists and expiry:** Restrict `--allowed-model`, `--allowed-provider`, `--allowed-machine-provider`, `--max-machines`, `--max-requests`, `--max-tokens`, and `--expires-in` / `--expires-at`.
- **Revocation:** `revoke_key` (`meadow keys revoke <key_id>`) revokes the key and every descendant key minted from it immediately. It cannot be undone.

## 3. Project and Account Budgets

Budgets track US dollar spend per project or across the account and emit `budget.threshold_crossed` webhooks and optional emails.

- **Read via MCP:** `get_account_budget`, `get_project_budget`, `get_usage`, `list_usage_requests`, `list_audit_logs`
- **Manage via CLI (`admin` scope):**

```bash
# Set an account budget with alerts
meadow budgets set --limit-usd 500 --reset-interval monthly --alert-at 50 --alert-at 75 --alert-at 100

# Set a hard project budget
meadow projects set-budget "$MEADOW_PROJECT_ID" --limit-usd 100 --reset-interval daily --hard-limit

# Inspect budgets and audit log
meadow budgets get
meadow projects budget "$MEADOW_PROJECT_ID"
meadow audit-log
```

Important budget behavior:

- `PUT` replaces the entire budget object. Omitting `--hard-limit` resets `hard_limit` to `false`.
- A hard budget rejects new calls and machine creates with `402 budget_exceeded` but never stops already-running machines. Use per-key `limit_action: "stop_machines"` when you need automatic shutdown.

## 4. Zero Data Retention (ZDR) Hygiene

- **Attest provider keys (Preview):** `meadow provider-keys set-zdr <provider> <name> --basis contract --covers all` records your provider ZDR attestation; Meadow verifies xAI and Bedrock settings automatically when permitted.
- **Enable ZDR:** Turn on `zdr: true` on a project (`PATCH /v1/projects/{project_id}`) or on a key (`meadow keys create` / `create_key` with `zdr: true`). ZDR only narrows downward: child keys and `model_access` keys inherit ZDR and cannot disable it (`403 zdr_change_refused`).
- **Audit trail:** Check `list_audit_logs` (`meadow audit-log`) to verify every key creation, revocation, budget edit, and ZDR attestation change.
