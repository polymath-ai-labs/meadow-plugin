---
name: meadow-ci-runners
description: >-
  Configure ephemeral self-hosted GitHub Actions and Buildkite CI runners on
  Meadow machines using standard runner labels (meadow-small, meadow-medium,
  meadow-large, meadow-macos, meadow-gpu-*), caches, scoped CI keys, and
  StarSling CI inspection. Use whenever setting up or debugging CI on Meadow.
---

# Meadow CI Runners

Run one clean, ephemeral Meadow machine per CI job using `/v1/machines`, a single-use GitHub Actions JIT runner config, and guaranteed cleanup.

## 1. Standard CI Runner Labels

Keep repository workflow YAML provider-agnostic by mapping standard labels to explicit Meadow machine requests:

| Runner label | Meadow request fields | Notes |
| --- | --- | --- |
| `meadow-small` | `cpu: 2`, `memory_mb: 4096`, `disk_mb: 20480`, `capabilities: ["docker"]` | Unit tests and linters. |
| `meadow-medium` | `cpu: 4`, `memory_mb: 8192`, `disk_mb: 40960`, `capabilities: ["docker"]` | Standard build, test, and Docker jobs. |
| `meadow-large` | `cpu: 8`, `memory_mb: 16384`, `disk_mb: 81920`, `capabilities: ["docker"]` | Heavy compiles and multi-container tests. |
| `meadow-macos` | `os: "macos"`, `timeout_seconds: 1800` (no `allow_reserved_lease`) | Routes to per-second Apple silicon providers (`offstage`, `hyperbrowser`, or an enrolled `byoc` Mac Mini); excludes 24h leases unless explicitly opted in. |
| `meadow-gpu-t4` / `meadow-gpu-l4` / `meadow-gpu-l40s` / `meadow-gpu-a100` / `meadow-gpu-h100` / `meadow-gpu-b200` | `gpu: {"type": ["<GPU>"], "count": 1}`, `provider: {"sort": "price"}` | Multi-GPU jobs suffix `-x2`, `-x4`, or pin exact hardware with `!`. |

Add `isolation: "vm"` when a job requires a VM boundary instead of a container. Always dry-run new runner profiles first with `route_machine` (`meadow machine route`) and `list_providers`.

```bash
# Dry-run a price-sorted Docker-capable medium runner route
meadow machine route \
  --capability docker \
  --body '{"resources":{"cpu":4,"memory_mb":8192,"disk_mb":40960},"isolation":"vm","provider":{"sort":"price"},"timeout_seconds":3600}'
```

## 2. Scoped CI Keys and Safety Controls

Mint a dedicated `machines`-only key for your CI launcher so runner controllers cannot call models or perform admin actions:

```bash
meadow keys create \
  --project "$MEADOW_PROJECT_ID" \
  --name "github-ci-runners" \
  --scope machines \
  --machine-limit 100 \
  --limit-reset daily \
  --limit-action stop_machines \
  --max-machines 40
```

- Keep `MEADOW_API_KEY` and GitHub App credentials on the launcher only, never inside the runner machine.
- Pass `ACTIONS_RUNNER_INPUT_JITCONFIG` only in `POST /v1/machines/{machine_id}/exec` (`env`), never in `POST /v1/machines` `env` or snapshots.
- Set `Idempotency-Key` per job attempt and a hard `timeout_seconds` on every CI machine.
- Fail over across providers only while a job is `queued`. Never replay an `in_progress` job onto a second provider.
- Delete every runner machine in a `finally` block (`delete_machine` / `meadow machine delete`) and run a periodic sweeper using `list_machines` (`meadow machine list --status running --label role=ci-runner`).
- Observe lifecycle transitions with project webhooks or `GET /v1/machines/{machine_id}/events` (SSE), falling back to passive `meadow machine status` instead of active polling.

## 3. Warm Starts and Caches

- **Prebuilt cross-provider images:** Build once with `meadow images build` (`create_image` / `list_images` / `get_image_build_logs`) so jobs skip base toolchain installs.
- **Clean toolchain snapshots:** Bake base dependencies into a snapshot (`create_snapshot`, `meadow snapshots create`) without secrets or job workspaces, then boot with `snapshot_id`.
- **Volumes for trusted private CI caches:** Create project volumes (`create_volume`, `meadow volumes create`) and mount read-only or per-pipeline cache directories. Never share writable cache volumes across untrusted forks.

## 4. StarSling CI Inspection (Preview, Off by Default)

StarSling is a CI-only provider and is off by default (`403 feature_disabled` until enabled for your account or project). Do not route interactive `/v1/machines` creates to `starsling`.

Check features with `get_current_key` and availability with `list_providers`. Once enabled, use StarSling to inspect GitHub Actions runs, failures, timings, costs, and persistent disks.

- **MCP:** `list_star_sling_runs`, `get_star_sling_run`, `list_star_sling_jobs`, `get_star_sling_job`, `get_star_sling_logs`, `diagnose_star_sling_failure`, `get_star_sling_time`, `get_star_sling_top`, `get_star_sling_usage`, `get_star_sling_bill`, `list_star_sling_labels`, `list_star_sling_disks`, `delete_star_sling_disk`
- **CLI:** `meadow starsling runs`, `meadow starsling jobs`, `meadow starsling logs`, `meadow starsling why`, `meadow starsling time`, `meadow starsling usage`, `meadow starsling labels`, `meadow starsling disks`
