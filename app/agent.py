import json

import httpx

from .config import Settings
from .models import AssessmentCreate, AssessmentDetail, FindingOut
from .planner import IntentSpec
from .scope import Scope, target_host
from .tools import TOOL_NAMES


class AgentError(ValueError):
    pass


def chat(messages: list[dict], settings: Settings) -> str:
    if not settings.llm_url:
        raise AgentError("LLM is not configured")
    headers = {"Content-Type": "application/json"}
    if settings.llm_provider == "ollama":
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "stream": False,
        }
    elif settings.llm_provider == "openai":
        if settings.llm_api_key:
            headers["Authorization"] = f"Bearer {settings.llm_api_key}"
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "temperature": 0.2,
        }
    else:
        raise AgentError(f"Unsupported LLM provider: {settings.llm_provider}")
    try:
        with httpx.Client(timeout=settings.llm_timeout) as client:
            response = client.post(settings.llm_url, json=payload, headers=headers)
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise AgentError(f"LLM request failed: {exc}") from exc
    try:
        data = response.json()
    except ValueError as exc:
        raise AgentError("LLM returned invalid JSON") from exc
    if settings.llm_provider == "ollama":
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise AgentError("Ollama response did not contain a message") from exc
    else:
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AgentError("LLM response did not contain a message") from exc
    if not isinstance(content, str) or not content.strip():
        raise AgentError("LLM returned an empty message")
    return content.strip()


def _json_content(content: str):
    text = content.strip()
    if text.startswith("```"):
        text = text.split("```", 1)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0]
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError as exc:
        raise AgentError("LLM did not return valid JSON") from exc


def plan_with_agent(data: AssessmentCreate, settings: Settings, context: dict | None = None, include_scope_review: bool = True) -> list[IntentSpec]:
    scope = Scope(data.scope)
    host = target_host(data.target)
    scope.require(host)
    prompt = {
        "goal": data.goal,
        "target": data.target,
        "scope": data.scope,
        "authorization": data.authorization,
        "rules_of_engagement": data.rules_of_engagement,
        "instructions": "Return only a JSON array of at most four actionable intents after the mandatory scope review. Use only scope_review, dns_lookup, http_probe, header_check, openapi_review, and graphql_introspection. Use openapi_review for OpenAPI documents, graphql_introspection for GraphQL endpoints, and header_check for security headers. Every target must be inside the approved scope. Do not include commands or exploits.",
    }
    if context:
        prompt["context"] = context
    content = chat(
        [
            {
                "role": "system",
                "content": "You are a security assessment planner. Return only valid JSON. Each intent must contain tool, input, and label. The scope_review intent is added by the platform.",
            },
            {"role": "user", "content": json.dumps(prompt)},
        ],
        settings,
    )
    parsed = _json_content(content)
    if not isinstance(parsed, list):
        raise AgentError("Planner response must be a JSON array")
    specs = []
    if include_scope_review:
        specs.append(
            IntentSpec(
                tool="scope_review",
                input={"target": data.target, "host": host},
                label="Verify authorization and target scope",
            )
        )
    for item in parsed:
        if not isinstance(item, dict):
            raise AgentError("Each planner intent must be an object")
        tool = str(item.get("tool", ""))
        if tool not in TOOL_NAMES:
            raise AgentError(f"Unsupported planner tool: {tool}")
        if tool == "scope_review":
            continue
        tool_input = item.get("input")
        if not isinstance(tool_input, dict):
            raise AgentError("Planner intent input must be an object")
        tool_input = dict(tool_input)
        if tool == "dns_lookup":
            tool_input["hostname"] = scope.require(str(tool_input.get("hostname", "")))
        elif tool == "http_probe":
            tool_input["url"] = scope.require_url(str(tool_input.get("url", "")))
        label = str(item.get("label") or tool)
        specs.append(IntentSpec(tool=tool, input=tool_input, label=label))
        if len(specs) >= 5:
            break
    if include_scope_review and len(specs) == 1:
        raise AgentError("Planner returned no actionable intents")
    if not include_scope_review and not specs:
        raise AgentError("Planner returned no follow-up intents")
    return specs


def review_assessment(detail: AssessmentDetail, findings: list[FindingOut], settings: Settings) -> str:
    prompt = {
        "goal": detail.goal,
        "target": detail.target,
        "status": detail.status,
        "scope": detail.scope,
        "evidence": [item.summary for item in detail.evidence],
        "findings": [
            {
                "title": finding.title,
                "severity": finding.severity,
                "remediation": finding.remediation,
            }
            for finding in findings
        ],
        "instructions": "Return only JSON with summary and recommendations. Do not invent findings or claim untested capabilities.",
    }
    content = chat(
        [
            {
                "role": "system",
                "content": "You are a security evidence reviewer. Summarize only the supplied evidence and operator-reviewed findings.",
            },
            {"role": "user", "content": json.dumps(prompt)},
        ],
        settings,
    )
    parsed = _json_content(content)
    if not isinstance(parsed, dict):
        raise AgentError("Reviewer response must be a JSON object")
    summary = str(parsed.get("summary", "")).strip()
    if not summary:
        raise AgentError("Reviewer returned an empty summary")
    recommendations = parsed.get("recommendations", [])
    if isinstance(recommendations, list) and recommendations:
        summary += "\n\nRecommended next steps:\n" + "\n".join(f"- {item}" for item in recommendations)
    return summary[:4000]
