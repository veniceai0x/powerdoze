# Agentic loop and knowledge graphs

Powerdoze now supports a bounded, approval-gated agentic loop and linked knowledge graphs.

## Knowledge graphs

The database maintains two linked graph structures:

- **Asset graph:** shared `host`, `ip`, and `endpoint` assets with parent-child relationships.
- **Exploration graph:** per-assessment `goal`, `intent`, `fact`, and `finding` nodes connected by `spawns`, `yields`, and `proves` relationships.
- **Anchors:** link exploration nodes to the assets they observed.

The dashboard **Graph** button and the API endpoint below return both graphs and their anchors:

```bash
curl -s http://127.0.0.1:8000/api/assessments/<assessment-id>/graph
```

## Bounded agentic loop

When an LLM is configured and the assessment uses `auto` or `agentic` planner mode:

1. The worker executes approved intents and records evidence.
2. The planner receives evidence summaries and existing intent status.
3. If follow-up intents are proposed, they are stored as pending approval and the assessment returns to `pending_approval`.
4. The operator approves or rejects the new intents and starts the worker again.
5. The loop stops after three follow-up rounds, on failure, cancellation, or when no follow-up is proposed.

Every follow-up intent still passes the same tool allowlist and scope validation. The loop never executes new intents without operator approval.

## Safety limits

- Maximum three follow-up rounds per assessment.
- No command execution, exploit, credential attack, or arbitrary code tools.
- LLM failures produce a warning event and the assessment completes with deterministic results.
- Graph data contains assessment metadata and evidence summaries; redact sensitive information before sharing it.
