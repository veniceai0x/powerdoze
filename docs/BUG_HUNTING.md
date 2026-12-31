# Safe bug-hunting tools

Powerdoze provides read-only, scope-checked tools for authorized bug hunting. It does not include exploit payloads, C2, credential attacks, or post-exploitation tools.

## Tools

| Tool | Purpose |
| --- | --- |
| `scope_review` | Verify that the target is inside the approved scope |
| `dns_lookup` | Resolve an approved hostname |
| `http_probe` | Capture bounded HTTP status, headers, and body evidence |
| `header_check` | Identify missing security response headers |
| `openapi_review` | Inventory OpenAPI paths, methods, and security declarations |
| `graphql_introspection` | Read a GraphQL schema through introspection |

Every tool repeats the scope check inside the worker. New intents always require operator approval.

## Planner behavior

- A web URL produces scope review, HTTP probing, and header checks.
- An OpenAPI URL also produces an OpenAPI review.
- A GraphQL URL also produces schema introspection.
- A hostname produces scope review, DNS resolution, HTTPS probing, and header checks.

## Example workflow

Create an assessment for an authorized OpenAPI target:

```bash
curl -s http://127.0.0.1:8000/api/assessments \
  -H 'Content-Type: application/json' \
  -d '{
    "goal": "Review the approved OpenAPI document",
    "target": "https://example.com/openapi.yaml",
    "scope": ["example.com"],
    "authorized_by": "Security owner",
    "authorization": "Written authorization for this assessment",
    "rules_of_engagement": "Read-only analysis only",
    "planner_mode": "auto"
  }'
```

Approve each proposed intent, start the worker, and inspect the result:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/start
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/graph
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/report
```

## Safety and accuracy

- Use only targets you own or have explicit written permission to test.
- Keep scanning low-volume and non-destructive.
- Do not use the tools for exploitation, credential attacks, or disruption.
- Validate accuracy against local labs with known expected results.
- No scanner can guarantee that every vulnerability has been found.
