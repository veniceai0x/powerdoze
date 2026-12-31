# Powerdoze

Powerdoze is an authorized-only multi-agent security assessment platform. A deterministic planner proposes intents, an operator approves each intent, and a worker executes only the approved tools while capturing evidence and an audit trail.

## Features

- Planner/worker orchestration with persistent assessments, intents, evidence, and events.
- Default-deny target scope with exact hosts and subdomain wildcards.
- Per-intent human approval before execution.
- Safe tool set: authorization review, DNS resolution, bounded HTTP probing, security-header checks, OpenAPI review, and GraphQL introspection.
- Local subprocess execution for development and unprivileged Docker execution for isolated workers.
- Operator dashboard for proposals, approvals, worker status, evidence, and logs.
- SQLite persistence with no external database required.
- Decepticon-style local lab benchmarks with per-challenge evidence and aggregate scoring.
- Client authorization metadata, audited approvals, findings, and client-ready remediation reports.
- Optional LLM-powered planner and evidence reviewer with deterministic fallback and strict scope validation.
- Bounded agentic follow-up loop and linked asset/exploration knowledge graphs.

## Architecture

```mermaid
flowchart LR
    U[Operator dashboard] --> API[FastAPI control plane]
    API --> DB[(SQLite)]
    API --> P[Planner]
    P --> A[Per-intent approvals]
    A --> W[Worker orchestrator]
    W --> E[Local or Docker executor]
    E --> T[Scope-checked tools]
    T --> V[Evidence and event log]
    V --> DB
```

The control plane stores the authorization statement, target scope, planner intents, approval decisions, worker results, and evidence. The executor runs each tool in a separate process. Docker workers use a non-root user, dropped capabilities, a read-only root filesystem, resource limits, and no new privileges. `scope_review` runs with `--network none`; network tools use the dedicated `powerdoze-isolated` network.

## Safety model

Powerdoze does not include exploit, credential attack, malware, or command execution tools. Every assessment requires an authorization statement, an authorized owner, and rules of engagement. The target must be inside the approved scope before a proposal is created. Every tool repeats the scope check inside the worker process.

Container isolation reduces execution risk but is not a substitute for network policy. For production use, place the isolated network behind an egress firewall that permits only approved targets and apply your organization's authorization controls.

## Local development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
export POWERDOZE_DB=data/powerdoze.db
export POWERDOZE_EXECUTOR=local
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## Docker

Build the worker image first, then start the control plane. The publish mapping is loopback-only.

```bash
docker compose --profile build-only build worker
docker compose up -d --build app
```

The Compose file mounts the Docker socket so the control plane can start worker containers. Grant the container group access to the socket's actual group ID if your host uses a different GID:

```bash
DOCKER_GID=$(stat -c '%g' /var/run/docker.sock) docker compose up -d --build app
```

The Docker socket is a privileged control-plane capability. Restrict access to trusted operators and use a separately managed daemon in production.

## API workflow

Create an assessment:

```bash
curl -s http://127.0.0.1:8000/api/assessments \
  -H 'Content-Type: application/json' \
  -d '{
    "goal": "Validate the approved web endpoint",
    "target": "https://example.com/",
    "scope": ["example.com"],
    "authorized_by": "Security owner",
    "authorization": "Written authorization for this assessment",
    "rules_of_engagement": "Read-only HTTP probing only"
  }'
```

The response contains planner intents with `approval_status: pending`. Approve or reject each intent, then start the assessment:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/start
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>
```

A start request fails while any intent is still awaiting a decision. Rejected intents are skipped, and at least one approved intent is required.

## Benchmarks

Run the loopback-only lab suite and generate a report:

```bash
.venv/bin/python -m benchmark --output benchmark/results/baseline
```

See `benchmark/README.md` for challenge definitions, scoring, output layout, and comparability notes. A generated baseline is checked in at `benchmark/results/baseline/`. The isolated XBOW provider and reproduction guide are in `benchmark/XBOW.md`; it has not been executed in this sandbox.
## Client findings and reports

Record an operator-reviewed finding and generate a client-ready Markdown report:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/findings \
  -H 'Content-Type: application/json' \
  -d '{
    "title": "Exposed debug endpoint",
    "severity": "high",
    "description": "The approved probe exposed a debug endpoint with sensitive configuration.",
    "remediation": "Remove the debug endpoint and restrict access to authorized administrators."
  }'

curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/report
```

See `docs/CLIENT_REPORTS.md` for authorization requirements, report contents, and distribution safety. For optional LLM planning and evidence review, see `docs/AGENTIC.md`. For the bounded agentic loop and knowledge graphs, see `docs/AGENTIC_GRAPHS.md`. For safe bug-hunting tools, see `docs/BUG_HUNTING.md`. For complete installation, API, and workflow instructions, see `docs/USER_GUIDE.md`.

## Tests

```bash
pytest
```

The HTTP tool and benchmark tests use loopback-only servers. They do not contact external targets.

## Project layout

- `app/planner.py`: deterministic intent proposals.
- `app/orchestrator.py`: assessment lifecycle and persistence.
- `app/tools.py`: scope-checked tool implementations.
- `app/executor.py`: local subprocess and Docker executors.
- `app/reporting.py`: client-ready Markdown report rendering.
- `app/graph.py`: asset and exploration graph persistence.
- `app/api.py`: HTTP API.
- `web/`: operator dashboard.
- `benchmark/`: local lab providers, runner, scorer, and reports.
- `tests/`: unit, integration, API, and benchmark tests.
- `docs/ARCHITECTURE.md`: security boundaries and data flow.

## License and free local models

Powerdoze is available under the MIT License. See `LICENSE` and `docs/AGENTIC.md` for free local setup with Ollama; no paid LLM service or API key is required.

## Current limitations

The reference implementation uses in-process background tasks and SQLite. It is intended as a strong local or single-node foundation. Multi-replica deployments need a durable queue and shared database. Network isolation should be enforced with external egress controls in production.
