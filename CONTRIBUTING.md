# Contributing to Powerdoze

Thank you for contributing.

## Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## Development checks

```bash
pytest
python -m compileall -q app benchmark tests
node --check web/app.js
git diff --check
```

## Pull requests

- Keep changes focused and scoped.
- Add or update tests for behavior changes.
- Update documentation when user-facing behavior changes.
- Do not include credentials, tokens, private keys, client data, or exploit payloads.
- Use the pull request template and explain verification steps.

## Safety

Contributions must preserve authorization, default-deny scope checks, human approvals, and read-only tool boundaries. Do not add C2, unrestricted exploitation, credential attacks, or post-exploitation functionality.
