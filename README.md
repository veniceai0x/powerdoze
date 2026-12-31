# Powerdoze

[![CI](https://github.com/veniceai0x/powerdoze/actions/workflows/ci.yml/badge.svg)](https://github.com/veniceai0x/powerdoze/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

**Powerdoze is an authorized security-assessment platform for bug hunters and penetration testers.**

Powerdoze provides scoped planning, approval-gated workers, evidence capture, knowledge graphs, client remediation reports, and local accuracy benchmarks.

## Features

- Authorization metadata, default-deny scope, and per-intent approvals
- DNS resolution and bounded HTTP probing
- OpenAPI path and security review
- Read-only GraphQL introspection
- Security-header checks
- Asset and exploration knowledge graphs
- Bounded, approval-gated agentic follow-up loop
- Optional LLM planner and evidence reviewer with deterministic fallback
- Local Ollama support without a paid API key
- Operator-reviewed findings and client-ready Markdown reports
- Local benchmark framework and isolated XBOW provider
- FastAPI API, operator dashboard, SQLite persistence, and CI

## Safety

Powerdoze does not include C2, unrestricted exploitation, credential attacks, malware, or arbitrary command execution. Use it only against systems you own or have explicit written permission to test. Every tool repeats scope checks inside the worker, and new intents require operator approval.

## Quick start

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

## Docker

```bash
docker compose --profile build-only build worker
docker compose up -d --build app
```

The dashboard is loopback-only. Docker socket access is privileged and must be restricted to trusted operators.

## Create an assessment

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

Approve each intent, start the worker, and inspect the result:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/start
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/graph
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/report
```

## Documentation

- [Complete user guide](docs/USER_GUIDE.md)
- [Safe bug-hunting tools](docs/BUG_HUNTING.md)
- [Agentic planner and local models](docs/AGENTIC.md)
- [Agentic loop and knowledge graphs](docs/AGENTIC_GRAPHS.md)
- [Client authorization and reports](docs/CLIENT_REPORTS.md)
- [Architecture and security boundaries](docs/ARCHITECTURE.md)

## Benchmarks and tests

```bash
.venv/bin/python -m benchmark --output benchmark/results/baseline
pytest
```

The XBOW provider requires Docker and a separate CTF-capable agent. Use it only in isolated lab environments.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). For responsible vulnerability reporting, see [SECURITY.md](SECURITY.md).

## License

Powerdoze is available under the [MIT License](LICENSE).
