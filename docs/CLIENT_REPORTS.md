# Client authorization and reports

Powerdoze can produce a client-ready Markdown report from an assessment's authorization metadata, scope, approval history, evidence, and operator-reviewed findings.

## Authorization requirements

Only use Powerdoze against systems you own or have explicit written permission to test. Every assessment should include:

- The client or company name.
- The authorized security owner.
- An authorization statement and optional contract, SOW, or ticket reference.
- The exact approved scope.
- The rules of engagement.
- Optional validity dates for the authorization window.

The target must be inside the approved scope before a proposal is created, and every tool repeats the scope check inside the worker process. Per-intent approvals record the approver and decision time.

## Record a finding

Tool output is evidence, not automatic confirmation of a vulnerability. A security operator should review the evidence and record a finding with a title, severity, description, remediation, and optional linked intent:

```bash
curl -s -X POST http://127.0.0.1:8000/api/assessments/<assessment-id>/findings \
  -H 'Content-Type: application/json' \
  -d '{
    "title": "Exposed debug endpoint",
    "severity": "high",
    "description": "The approved probe exposed a debug endpoint with sensitive configuration.",
    "remediation": "Remove the debug endpoint and restrict access to authorized administrators.",
    "intent_id": "<intent-id>"
  }'
```

List findings with:

```bash
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/findings
```

## Generate a client report

```bash
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/report
```

The response contains the findings and a Markdown report with:

- Client, target, assessment ID, and status.
- Executive summary with severity counts.
- Authorization reference, validity window, approved scope, and rules of engagement.
- Planner/worker methodology and approval controls.
- Each finding with severity, status, evidence link, description, and remediation.
- Limitations and retesting guidance.

The dashboard also has a **Client report** button on each assessment.

## Reporting safety

- Include only evidence you are authorized to share with the client.
- Redact credentials, tokens, personal data, and other secrets before distributing a report.
- Do not present unreviewed tool output as a confirmed vulnerability.
- Validate remediation and retest only within the approved scope.
