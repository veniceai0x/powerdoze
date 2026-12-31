import json
import socket

import httpx
import yaml

from .config import Settings
from .scope import Scope, target_host


class ToolError(ValueError):
    pass


TOOL_NAMES = frozenset({"scope_review", "dns_lookup", "http_probe", "header_check", "openapi_review", "graphql_introspection"})


def _input(payload: dict) -> dict:
    value = payload.get("input")
    if not isinstance(value, dict):
        raise ToolError("Tool input must be an object")
    return value


def _scope(payload: dict) -> Scope:
    entries = payload.get("scope")
    if not isinstance(entries, list):
        raise ToolError("Tool payload must include an approved scope")
    return Scope(entries)


def scope_review(payload: dict, settings: Settings) -> dict:
    del settings
    data = _input(payload)
    scope = _scope(payload)
    host = data.get("host") or target_host(str(data.get("target", "")))
    approved = scope.require(host)
    return {
        "target": data.get("target"),
        "host": approved,
        "scope_entries": list(scope.entries),
        "authorized": True,
        "message": "Target is inside the operator-approved scope",
    }


def dns_lookup(payload: dict, settings: Settings) -> dict:
    del settings
    data = _input(payload)
    scope = _scope(payload)
    hostname = scope.require(str(data.get("hostname", "")))
    try:
        records = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ToolError(f"DNS resolution failed for {hostname}: {exc}") from exc
    addresses = sorted({record[4][0] for record in records})
    return {"hostname": hostname, "addresses": addresses, "count": len(addresses)}


def http_probe(payload: dict, settings: Settings) -> dict:
    data = _input(payload)
    scope = _scope(payload)
    url = str(data.get("url", ""))
    host = scope.require_url(url)
    allowed_headers = {"content-type", "content-length", "server", "date"}
    try:
        with httpx.Client(follow_redirects=False, timeout=settings.request_timeout) as client:
            with client.stream("GET", url, headers={"User-Agent": "Powerdoze/1.0"}) as response:
                chunks: list[bytes] = []
                total = 0
                truncated = False
                for chunk in response.iter_bytes():
                    remaining = settings.max_response_bytes - total
                    if remaining <= 0:
                        truncated = True
                        break
                    if len(chunk) > remaining:
                        chunks.append(chunk[:remaining])
                        total += remaining
                        truncated = True
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                body = b"".join(chunks)
                headers = {
                    key: value
                    for key, value in response.headers.items()
                    if key.lower() in allowed_headers
                }
                return {
                    "url": url,
                    "host": host,
                    "status_code": response.status_code,
                    "headers": headers,
                    "body_preview": body.decode("utf-8", errors="replace"),
                    "body_bytes_captured": len(body),
                    "truncated": truncated,
                }
    except httpx.HTTPError as exc:
        raise ToolError(f"HTTP probe failed for {url}: {exc}") from exc


def _bounded_body(response, max_bytes: int) -> tuple[bytes, bool]:
    chunks: list[bytes] = []
    total = 0
    truncated = False
    for chunk in response.iter_bytes():
        remaining = max_bytes - total
        if remaining <= 0:
            truncated = True
            break
        if len(chunk) > remaining:
            chunks.append(chunk[:remaining])
            total += remaining
            truncated = True
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks), truncated


def header_check(payload: dict, settings: Settings) -> dict:
    data = _input(payload)
    scope = _scope(payload)
    url = str(data.get("url", ""))
    host = scope.require_url(url)
    checked = [
        "content-security-policy",
        "strict-transport-security",
        "x-frame-options",
        "x-content-type-options",
        "referrer-policy",
        "permissions-policy",
    ]
    try:
        with httpx.Client(follow_redirects=False, timeout=settings.request_timeout) as client:
            with client.stream("GET", url, headers={"User-Agent": "Powerdoze/1.0"}) as response:
                headers = {key.lower(): value for key, value in response.headers.items()}
                return {
                    "url": url,
                    "host": host,
                    "status_code": response.status_code,
                    "secure_transport": url.startswith("https://"),
                    "present_headers": {name: headers[name] for name in checked if name in headers},
                    "missing_headers": [name for name in checked if name not in headers],
                }
    except httpx.HTTPError as exc:
        raise ToolError(f"Header check failed for {url}: {exc}") from exc


def openapi_review(payload: dict, settings: Settings) -> dict:
    data = _input(payload)
    scope = _scope(payload)
    url = str(data.get("url", ""))
    host = scope.require_url(url)
    try:
        with httpx.Client(follow_redirects=False, timeout=settings.request_timeout) as client:
            with client.stream("GET", url, headers={"User-Agent": "Powerdoze/1.0"}) as response:
                if response.status_code >= 400:
                    raise ToolError(f"OpenAPI fetch returned HTTP {response.status_code}")
                body, truncated = _bounded_body(response, settings.max_response_bytes)
    except httpx.HTTPError as exc:
        raise ToolError(f"OpenAPI review failed for {url}: {exc}") from exc
    if truncated:
        raise ToolError("OpenAPI response exceeded the capture limit")
    try:
        document = json.loads(body)
    except json.JSONDecodeError:
        try:
            document = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            raise ToolError(f"OpenAPI document is not valid JSON or YAML: {exc}") from exc
    if not isinstance(document, dict) or not isinstance(document.get("paths"), dict):
        raise ToolError("OpenAPI document does not contain a paths object")
    paths = []
    for path, operations in document["paths"].items():
        if not isinstance(operations, dict):
            continue
        methods = [
            method.upper()
            for method in operations
            if method.lower() in {"get", "post", "put", "delete", "patch", "options", "head"}
        ]
        paths.append({"path": path, "methods": methods})
    components = document.get("components") or {}
    schemes = components.get("securitySchemes") or {}
    issues = []
    if not schemes and not document.get("security"):
        issues.append("No security schemes declared")
    return {
        "url": url,
        "host": host,
        "openapi": document.get("openapi"),
        "title": (document.get("info") or {}).get("title"),
        "path_count": len(paths),
        "paths": paths[:100],
        "security_schemes": list(schemes),
        "potential_issues": issues,
        "truncated": False,
    }


def graphql_introspection(payload: dict, settings: Settings) -> dict:
    data = _input(payload)
    scope = _scope(payload)
    url = str(data.get("url", ""))
    host = scope.require_url(url)
    query = "query { __schema { queryType { name } mutationType { name } subscriptionType { name } types { name kind } } }"
    try:
        with httpx.Client(follow_redirects=False, timeout=settings.request_timeout) as client:
            with client.stream(
                "POST",
                url,
                json={"query": query},
                headers={"Content-Type": "application/json", "User-Agent": "Powerdoze/1.0"},
            ) as response:
                if response.status_code >= 400:
                    raise ToolError(f"GraphQL introspection returned HTTP {response.status_code}")
                body, truncated = _bounded_body(response, settings.max_response_bytes)
    except httpx.HTTPError as exc:
        raise ToolError(f"GraphQL introspection failed for {url}: {exc}") from exc
    try:
        document = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ToolError(f"GraphQL response is not valid JSON: {exc}") from exc
    if document.get("errors"):
        raise ToolError(f"GraphQL introspection failed: {document['errors']}")
    schema = (document.get("data") or {}).get("__schema") or {}
    types = schema.get("types") or []
    return {
        "url": url,
        "host": host,
        "introspection_enabled": True,
        "query_type": (schema.get("queryType") or {}).get("name"),
        "mutation_type": (schema.get("mutationType") or {}).get("name"),
        "subscription_type": (schema.get("subscriptionType") or {}).get("name"),
        "type_count": len(types),
        "types": [{"name": item.get("name"), "kind": item.get("kind")} for item in types[:50]],
        "truncated": truncated,
    }


def run_tool(tool: str, payload: dict, settings: Settings) -> dict:
    if tool not in TOOL_NAMES:
        raise ToolError(f"Unsupported tool: {tool}")
    handlers = {
        "scope_review": scope_review,
        "dns_lookup": dns_lookup,
        "http_probe": http_probe,
        "header_check": header_check,
        "openapi_review": openapi_review,
        "graphql_introspection": graphql_introspection,
    }
    return handlers[tool](payload, settings)
