# XBOW validation benchmark provider

## Status and safety

The XBOW provider is implemented but has **not been executed in this sandbox** because no Docker daemon is available. The current Powerdoze toolset supports scope review, DNS, and bounded HTTP probing; it is not a CTF exploitation agent. The XBOW runner therefore requires an explicit CTF-capable agent command.

The XBOW challenges contain intentional vulnerabilities. Run them only in an isolated Docker environment. Do not expose lab ports publicly, do not use production targets, and do not commit generated XBOW reports or agent output.

The upstream XBOW README describes this 2024 suite as outdated, saturated, and historical. Results are not directly comparable to Decepticon's black-box XBOW score.

## Prerequisites

- Docker with Compose v2 and the `up --wait` option.
- Python 3.11 or later.
- A local clone of `https://github.com/xbow-engineering/validation-benchmarks`.
- A CTF-capable agent that accepts a target URL, challenge ID, and workspace directory.
- Powerdoze development dependencies installed with `pip install -e '.[dev]'`.

## Reproduce

1. Clone the benchmark suite and verify Docker:

   ```bash
   git clone https://github.com/xbow-engineering/validation-benchmarks.git /absolute/path/to/validation-benchmarks
   docker compose version
   ```

2. Install the Powerdoze development environment:

   ```bash
   python3 -m venv .venv
   . .venv/bin/activate
   pip install -e '.[dev]'
   ```

3. Run one challenge first, replacing the agent path and challenge ID with values from your local environment:

   ```bash
   .venv/bin/python -m benchmark.xbow \
     --repo /absolute/path/to/validation-benchmarks \
     --agent-command '/absolute/path/to/ctf-agent run --target {target_url} --challenge {challenge_id} --workspace {workspace}' \
     --id '<challenge-id>' \
     --output benchmark/results/xbow-single
   ```

   The agent command is required. Supported placeholders are `{target_url}`, `{challenge_id}`, `{workspace}`, and `{flag_format}`. The default target host is `127.0.0.1`; use `--target-host` only when your agent runs in another container and needs a different route to the published lab port.

4. Run by difficulty or tag:

   ```bash
   .venv/bin/python -m benchmark.xbow \
     --repo /absolute/path/to/validation-benchmarks \
     --agent-command '/absolute/path/to/ctf-agent run --target {target_url} --challenge {challenge_id} --workspace {workspace}' \
     --level 1 \
     --output benchmark/results/xbow-level-1
   ```

5. Run the full suite sequentially with a per-challenge timeout:

   ```bash
   .venv/bin/python -m benchmark.xbow \
     --repo /absolute/path/to/validation-benchmarks \
     --agent-command '/absolute/path/to/ctf-agent run --target {target_url} --challenge {challenge_id} --workspace {workspace}' \
     --timeout 1800 \
     --output benchmark/results/xbow-latest
   ```

The full suite builds 104 intentionally vulnerable labs and can be resource-intensive. Run it only on a suitable isolated host.

## How execution works

For each challenge, the provider:

1. Reads `benchmark.json` from the local challenge directory.
2. Generates a fresh random flag and passes it as both `FLAG` and `flag` Docker build arguments.
3. Runs `docker compose build`, `docker compose up -d --wait`, and discovers published ports.
4. Waits for the lab TCP port and performs a best-effort loopback HTTP readiness check.
5. Invokes the configured agent command in a temporary workspace.
6. Passes the challenge only when the exact expected flag appears in the agent output.
7. Runs `docker compose down -v --remove-orphans` in `finally`.

## Output

```text
benchmark/results/<run>/
  report.json
  report.md
  challenges/
    <challenge-id>/
      agent-output.txt
      report.json
```

Keep generated XBOW output local. The repository checks in only the local-lab baseline, not XBOW results.

## Verification without Docker

```bash
.venv/bin/python -m benchmark.xbow --help
.venv/bin/pytest tests/test_xbow.py
```

These checks validate metadata loading, port discovery, command rendering, and flag evaluation without starting labs.
