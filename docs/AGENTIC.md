# Agentic planner and reviewer

Powerdoze can use a chat-completions-compatible LLM for two controlled agentic steps:

1. **Planner:** proposes scoped intents from the assessment goal and authorization context.
2. **Reviewer:** summarizes captured evidence and operator-reviewed findings in the client report.

## Free and local setup

Powerdoze is distributed under the MIT License. You can run it without a paid LLM service by using Ollama locally:

```bash
ollama serve
ollama pull llama3.2
export POWERDOZE_LLM_PROVIDER=ollama
export POWERDOZE_LLM_URL=http://127.0.0.1:11434/api/chat
export POWERDOZE_LLM_MODEL=llama3.2
unset POWERDOZE_LLM_API_KEY
```

Keep Ollama bound to loopback. Local Ollama requests do not use an API key.

## Configuration

Set the LLM endpoint and optional credentials through environment variables:

```bash
export POWERDOZE_LLM_URL=https://your-llm-endpoint/v1/chat/completions
export POWERDOZE_LLM_MODEL=your-model-name
export POWERDOZE_LLM_API_KEY=your-api-key
export POWERDOZE_LLM_TIMEOUT=30
```

The API key is sent only in the Authorization header and is never written to the database or reports.

## Planner modes

Assessments accept `planner_mode`:

- `auto`: use the agentic planner when `POWERDOZE_LLM_URL` is configured; otherwise use the deterministic planner.
- `agentic`: require the agentic planner. If the model is unavailable or returns invalid output, Powerdoze records a deterministic fallback event.
- `deterministic`: always use the built-in planner.

Every agentic intent is validated before it is stored. Allowed tools are `scope_review`, `dns_lookup`, `http_probe`, `header_check`, `openapi_review`, and `graphql_introspection`. DNS hosts and HTTP URLs must remain inside the approved scope, and the scope review intent is always first.

## Evidence review

When an LLM is configured, report generation requests a JSON review containing a summary and recommendations. Review failures leave the deterministic report unchanged. The reviewer receives evidence summaries and operator-reviewed findings, not raw secrets.

## Safety and limitations

- Agentic output never bypasses scope checks, tool allowlists, or human approvals.
- The planner does not gain command execution, exploit, credential attack, or arbitrary code tools.
- The reviewer does not invent findings or claim untested capabilities.
- Agentic planning improves decomposition and review; it does not guarantee complete coverage or solve every CTF/XBOW lab.
- Use only authorized targets and keep LLM requests within your organization's data-handling policy.
