from dataclasses import dataclass
from urllib.parse import urlparse

from .scope import Scope, ScopeError, target_host


@dataclass(frozen=True)
class IntentSpec:
    tool: str
    input: dict
    label: str


def plan_assessment(target: str, scope_entries: list[str]) -> list[IntentSpec]:
    scope = Scope(scope_entries)
    host = target_host(target)
    scope.require(host)
    specs = [
        IntentSpec(
            tool="scope_review",
            input={"target": target, "host": host},
            label="Verify authorization and target scope",
        )
    ]
    parsed = urlparse(target if "://" in target else "")
    if parsed.scheme in {"http", "https"}:
        scope.require_url(target)
        specs.append(
            IntentSpec(
                tool="http_probe",
                input={"url": target},
                label=f"Probe the approved {parsed.scheme.upper()} endpoint",
            )
        )
        specs.append(
            IntentSpec(
                tool="header_check",
                input={"url": target},
                label="Check security response headers",
            )
        )
        path = parsed.path.lower()
        if path.endswith((".yaml", ".yml", ".json")) or "openapi" in path:
            specs.append(
                IntentSpec(
                    tool="openapi_review",
                    input={"url": target},
                    label="Review the approved OpenAPI document",
                )
            )
        elif "graphql" in path:
            specs.append(
                IntentSpec(
                    tool="graphql_introspection",
                    input={"url": target},
                    label="Review the approved GraphQL schema",
                )
            )
        return specs
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ScopeError("Use a hostname or a full HTTP(S) URL as the target")
    specs.extend(
        [
            IntentSpec(
                tool="dns_lookup",
                input={"hostname": host},
                label=f"Resolve the approved host {host}",
            ),
            IntentSpec(
                tool="http_probe",
                input={"url": f"https://{host}"},
                label=f"Check the approved HTTPS endpoint for {host}",
            ),
            IntentSpec(
                tool="header_check",
                input={"url": f"https://{host}"},
                label="Check security response headers",
            ),
        ]
    )
    return specs
