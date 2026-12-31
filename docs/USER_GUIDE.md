# Powerdoze user guide

## Overview

Powerdoze is an authorized security-assessment platform for bug hunters and penetration testers. It provides scoped planning, approval-gated workers, evidence capture, knowledge graphs, findings, remediation reports, and local benchmarks.

## Installation

### Local

```bash
git clone https://github.com/veniceai0x/powerdoze.git
cd powerdoze
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
export POWERDOZE_DB=data/powerdoze.db
export POWERDOZE_EXECUTOR=local
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

### Docker

```bash
docker compose --profile build-only build worker
docker compose up -d --build app
```

The dashboard is loopback-only. Docker socket access is privileged and must be restricted to trusted operators.

## Dashboard workflow

1. Enter the goal, target, approved scope, and authorization details.
2. Select `auto`, `agentic`, or `deterministic` planner mode.
3. Create the proposal.
4. Approve or reject every intent.
5. Start the worker.
6. Inspect evidence, events, and the graph.
7. Record findings and generate the client report.

## API quick reference

- `GET /api/health`: service health.
- `POST /api/assessments`: create an assessment.
- `GET /api/assessments`: list assessments.
- `GET /api/assessments/{id}`: assessment details.
- `POST /api/assessments/{id}/intents/{intent-id}/approval`: approve or reject an intent.
- `POST /api/assessments/{id}/start`: start approved work.
- `POST /api/assessments/{id}/cancel`: cancel an assessment.
- `GET /api/assessments/{id}/graph`: asset and exploration graphs.
- `POST /api/assessments/{id}/findings`: record a finding.
- `GET /api/assessments/{id}/findings`: list findings.
- `GET /api/assessments/{id}/report`: generate a client report.

## Assessment creation

```bash
curl -s http://127.0.0.1:8000/api/assessments \
  -H 'Content-Type: application/json' \
  -d '{
    "goal": "Review the approved web endpoint",
    "target": "https://example.com/",
    "scope": ["example.com"],
    "authorized_by": "Security owner",
    "client_name": "Example Corp",
    "authorization_reference": "SOW-123",
    "authorization": "Written authorization for this assessment",
    "rules_of_engagement": "Read-only analysis only",
    "planner_mode": "auto"
  }'
```

Approve each intent:

```bash
curl -s -X POST \
  http://127.0.0.1:8000/api/assessments/<assessment-id>/intents/<intent-id>/approval \
  -H 'Content-Type: application/json' \
  -d '{"decision": "approved", "approver": "operator"}'
```

Start and inspect:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/start
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>
```

## Tools

- `scope_review`: authorization and target-scope verification.
- `dns_lookup`: approved hostname resolution.
- `http_probe`: bounded HTTP status, headers, and body evidence.
- `header_check`: missing security response headers.
- `openapi_review`: OpenAPI paths, methods, and security declarations.
- `graphql_introspection`: read-only GraphQL schema introspection.

All tools enforce scope inside the worker. No tool executes arbitrary commands or exploits.

## Agentic loop and graphs

When an LLM is configured and planner mode is `auto` or `agentic`, the worker can propose bounded follow-up intents after evidence is captured. New intents return to `pending_approval` and require operator approval. The loop stops after three follow-up rounds, on failure, cancellation, or when no follow-up is proposed.

The graph endpoint returns shared assets, per-assessment exploration nodes, relationships, and anchors:

```bash
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/graph
```

## Free local models

Powerdoze is MIT licensed. Local Ollama can be used without a paid API key:

```bash
ollama serve
ollama pull llama3.2
export POWERDOZE_LLM_PROVIDER=ollama
export POWERDOZE_LLM_URL=http://127.0.0.1:11434/api/chat
export POWERDOZE_LLM_MODEL=llama3.2
unset POWERDOZE_LLM_API_KEY
```

## Findings and client reports

Record an operator-reviewed finding:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/findings \
  -H 'Content-Type: application/json' \
  -d '{
    "title": "Missing security headers",
    "severity": "medium",
    "description": "The approved response lacked expected security headers.",
    "remediation": "Add CSP, HSTS, frame-boundary, and content-type protections."
  }'
```

Generate the report:

```bash
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/report
```

Redact credentials, tokens, personal data, and other secrets before sharing reports.

## Benchmarks and tests

```bash
.venv/bin/python -m benchmark --output benchmark/results/baseline
pytest
```

The XBOW provider requires Docker and a separate CTF-capable agent. It is intended only for isolated lab environments.

## Safety and limitations

- Use only authorized targets and keep activity within the approved scope.
- Background tasks are process-local; SQLite is intended for a single node.
- Docker socket access is privileged.
- Container isolation is not a replacement for egress firewall rules.
- Agentic output never bypasses scope checks or approvals.
- No tool can guarantee complete vulnerability coverage.
