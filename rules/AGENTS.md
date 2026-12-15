# Meadow Agent Rules

Follow these rules whenever you manage Meadow machines, call models, or inspect keys and budgets.

## Credentials and Secrets

- Read `MEADOW_API_KEY` and optional `MEADOW_BASE_URL` (default `https://api.usemeadow.ai`) from the environment only.
- Never hardcode, print, echo, log, or commit `MEADOW_API_KEY`, provider API keys, SSH private keys, or signed URLs.
- Do not ask the user to paste secrets into chat. Tell them to export `MEADOW_API_KEY` or store provider credentials in their terminal or at `https://app.usemeadow.ai`.
- Never call `create_key`, `revoke_key`, or change stored provider keys or budgets unless the user explicitly asks. `create_key` is the only MCP tool that returns a secret once; prefer `meadow keys create` in the user's terminal when keeping secrets out of agent transcripts.

## Machines and Cost Safety

- Always use `/v1/machines` (and `meadow machine` / `meadow mcp` tools). Never call retired sandbox paths.
- Machines run in the user's provider account and bill until they end. Always set `timeout_seconds` on `create_machine` (or `--timeout` on `meadow machine create`).
- Dry-run expensive GPU or macOS routes first with `route_machine` or `meadow machine route`.
- Never opt into 24-hour dedicated macOS leases (`--allow-reserved-lease`) without explicit user approval. MCP `create_machine` intentionally excludes macOS lease purchase fields.
- Delete every temporary machine you create with `delete_machine` or `meadow machine delete`, even when an earlier step fails. Confirm `terminated` or `terminating`.
- Check `exit_code` on `exec_in_machine` and `meadow machine exec`. A non-zero remote exit code still succeeds at the HTTP layer.

## Models and Routing

- Discover available model IDs with `list_models` or `meadow models list` before picking a model.
- Use official SDKs with `MEADOW_API_KEY` for model calls:
  - OpenAI Chat Completions and Responses: `$MEADOW_BASE_URL/v1`
  - Anthropic Messages: `$MEADOW_BASE_URL` (no `/v1`)
  - Google GenAI: `$MEADOW_BASE_URL` with `api_version="v1beta"`
- Always pass an output token limit (`max_tokens`, `max_completion_tokens`, or `max_output_tokens`) on keys with spend or token limits.
- Respect zero data retention (ZDR): never attempt to disable ZDR on a ZDR project or key.

## Tool Selection and Error Reporting

- Prefer `meadow mcp` tools when the MCP server is connected. Use the `meadow` CLI or HTTP API for operations intentionally excluded from MCP (such as SSH access via `meadow machine ssh`, exposed port URLs via `meadow ports`, provider key writes via `meadow provider-keys set`, and `meadow code open`).
- Every Meadow error includes an HTTP status, `error.code`, and `x-request-id`. Always report both `code` and `request_id` when a step fails instead of working around it silently.
