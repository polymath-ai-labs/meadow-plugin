---
name: meadow-machines
description: >-
  Manage isolated Meadow cloud machines across providers: dry-run routing,
  sizing, GPU and macOS placement, command execution, file transfer, SSH,
  snapshots, volumes, and cleanup. Use whenever creating, inspecting, or
  operating on Meadow machines.
---

# Meadow Machines

Use Meadow `/v1/machines` (via `meadow mcp` or the `meadow` CLI) to run isolated compute across your own provider keys.

## Workflow

1. **Check enabled features and providers first:** Call `get_current_key` (`GET /v1/key`) to inspect enabled feature flags and `list_providers` (`GET /v1/providers`) or `route_machine` (`meadow machine route`) before creating GPU, macOS, or specialized machines so you see eligible providers, hourly rates, and estimated spend holds.
2. **Create with a hard timeout:** Always set `timeout_seconds` on `create_machine` (or `--timeout` on `meadow machine create`) so forgotten machines stop automatically.
3. **Run commands and transfer files:** Use `exec_in_machine` (`meadow machine exec`) and `upload_file` / `download_file` (`meadow machine cp`).
4. **Always clean up:** Call `delete_machine` (`meadow machine delete`) in a cleanup step, even after failures. HTTP 204 (`terminated`) means deletion finished. HTTP 202 (`terminating`) means deletion was requested; wait for HTTP 204 or passive status `terminated` before assuming billing stopped. Minimum charges can still apply.

## Sizing and Routing

- **Size presets (`size` / `--size`):** `xs` (1 CPU / 2048 MB), `s` (2 / 4096), `m` (4 / 8192), `l` (8 / 16384), `xl` (16 / 32768), `xxl` (32 / 65536). Or pass explicit `cpu`, `memory_mb`, and `disk_mb`.
- **Provider selection:** Meadow tries `daytona` and `modal` by default. It registers 26 machine providers. Choose eligible providers with `provider_order` or `provider_only` in MCP, or `--provider` or `--body` in the CLI. Options include `digitalocean`, `runpod`, `lambda`, `beam`, `boxd`, and `byoc`. The reserved provider `boxesdev` has no public API yet.
- **Preview providers:** `aws`, `gcp`, `blacksmith`, and `starsling` return `403 feature_disabled` until enabled for your account or project. StarSling only supports CI. Use the `meadow-ci-runners` skill and `/v1/providers/starsling` routes.
- **Capacity queue (Preview):** Pass `queue_timeout_seconds` on `create_machine` or `--queue [duration]` on `meadow machine create` to wait in the opt-in capacity queue with zero spend hold until dispatch admission.
- **BYOC nodes (Preview):** Attach an interactive Linux or macOS host with `meadow machine attach` (commandless `meadow machine create --provider byoc --isolation host --timeout 600`), or enroll a persistent one-shot node via `meadow node join`, `meadow node approve`, `meadow node run`, `meadow node list`, and `meadow node revoke` and pass `--command '["true"]'` without `--workdir` (`meadow machine create --provider byoc --isolation host --command '["true"]' --timeout 600`).
- **Capabilities and isolation:** Filter with `capabilities` (for example `docker`, `desktop`, `pause`, `memory_pause`) and `isolation` (`container`, `gvisor`, `vm`, or owner-only `host` for BYOC).

## GPUs and macOS

- **GPUs:** Pass `gpu: {"type": ["H100", "L40S"], "count": 1}` in `create_machine` / `route_machine`, or `--gpu H100 --gpu L40S --gpu-count 1` in `meadow machine create` / `meadow machine route`. Append `!` (for example `H100!`) for an exact hardware pin.
- **macOS per-second vs 24h leases:** Short macOS jobs (`--os macos` or MCP `create_machine` with `os: "macos"`) route only to per-second Apple silicon cloud providers (`offstage`, `hyperbrowser`) by default. Bare `--os macos --isolation host` does not automatically pick a BYOC Mac. For guaranteed local Mac placement, pass `--provider byoc --isolation host` (`provider.only: ["byoc"]`). For paid cloud overflow from a BYOC Mac, pass explicit `provider.order: ["byoc", "<cloud>"]` and `provider.options.byoc.mode: "owned_first"`. Dedicated 24-hour Mac leases (`daytona`, `instabox`, `reserved_period_seconds: 86400`) are excluded unless the user explicitly opts in with `--allow-reserved-lease` via CLI or REST API. MCP `create_machine` accepts `os: "macos"` for per-second providers while deliberately excluding `allow_reserved_lease` and other 24-hour Mac lease purchase fields.

```bash
# Dry-run a price-sorted L4 GPU route
meadow machine route --gpu L4 --gpu-count 1 --provider '{"sort":"price"}'

# Dry-run a short per-second macOS route (excludes 24h leases)
meadow machine route --os macos --timeout-seconds 1800

# Create, run, copy, and delete a Linux machine
MACHINE_ID=$(meadow machine create --image python:3.12-slim --size s --timeout 600 --json | jq -r .id)
meadow machine exec "$MACHINE_ID" -- python -c 'print(6 * 7)'
meadow machine cp -r ./task "$MACHINE_ID":/work
meadow machine delete "$MACHINE_ID"
```

## MCP Tools vs CLI

| Task | MCP tool (`meadow mcp`) | CLI (`meadow`) |
| --- | --- | --- |
| Dry-run route | `route_machine` | `meadow machine route` |
| Create / list / inspect | `create_machine`, `list_machines`, `get_machine` | `meadow machine create`, `meadow machine list`, `meadow machine get`, `meadow machine status`, `meadow machine wait` |
| Pause / resume / fork | `pause_machine`, `resume_machine`, `fork_machine` | `meadow machine pause`, `meadow machine resume`, `meadow machine fork` |
| Delete | `delete_machine` | `meadow machine delete` |
| Run commands | `exec_in_machine`, `list_exec_ports` | `meadow machine exec`, `meadow execs get`, `meadow execs stdin`, `meadow execs kill` |
| Files | `upload_file`, `download_file`, `list_files`, `stat_file`, `make_directory`, `copy_file`, `move_file`, `delete_file`, `search_files`, `search_file_contents`, `find_in_files`, `bulk_read_files` | `meadow machine cp`, `meadow files list`, `meadow files read`, `meadow files write` |
| Logs and metrics | `get_machine_logs`, `get_machine_metrics` | `meadow machine logs`, `meadow machine metrics` |
| Snapshots and volumes | `create_snapshot`, `list_snapshots`, `get_snapshot`, `delete_snapshot`, `create_volume`, `list_volumes`, `get_volume`, `delete_volume` | `meadow snapshots create`, `meadow snapshots list`, `meadow volumes create`, `meadow volumes list` |
| Images | `create_image`, `list_images`, `get_image`, `delete_image`, `get_image_build_logs` | `meadow images build`, `meadow images list`, `meadow images delete` |
| SSH and exposed ports | Excluded from MCP (secret material) | `meadow machine ssh`, `meadow ports` |

## Guardrails

- **Non-zero exit codes:** `exec_in_machine` returns HTTP 200 even when the remote command fails. Always read `exit_code`.
- **Output truncation:** `exec_in_machine` caps `stdout` and `stderr` at the last 50,000 bytes (`stdout_truncated`, `stderr_truncated`), and `download_file` caps reads at 100,000 bytes (`truncated`). For large output, write to a file and copy it with `meadow machine cp`.
- **Background commands:** `exec_in_machine` with `background: true` returns an exec ID immediately; redirect output to a file or follow it with `meadow execs get <machine_id> <exec_id> --follow`.
- **Network rules:** Use `network: {"block_all": true}` or `network: {"allow_domains": [...]}` on create, or `meadow machine network` on a running machine.
- **SSH and ports:** Request `ssh: true` (`--ssh`) and `ports: [8000]` (`--port 8000`) at create time; they cannot be added later.
- **Passive polling:** Full `get_machine` (`meadow machine get`) resets the machine idle timer. Prefer `list_machines` or `meadow machine status` in polling loops to watch passively.

## Machine options

- Use `meadow machine create --capability docker` without an image or snapshot. Meadow skips defaults that lack Docker and starts the daemon before reporting the machine as running.
- For a custom image, `meadow images build --with-docker` installs Docker. Start the daemon separately on a supported machine.
- On create, use `--cost-tier cheap`, `balanced`, or `fast` to rank eligible providers. Use `--spread-providers` to try the least loaded first. Set `--max-per-provider` to cap active machines per provider in the project.
- With `--webhook-url`, select events with `--webhook-events running,failed,terminated`. Read the signing key with `--webhook-secret-env` or `--webhook-secret-file`.
- Use `meadow machine extend MACHINE_ID --by 2h` to add two hours. Check the extra spend hold and provider limit first.
- Preview the matches with `meadow machine delete --label job=build --dry-run`. Confirm the list before removing `--dry-run`.
- In Preview, use `meadow machine inbox` for private messages and `meadow bus` for project channels.
