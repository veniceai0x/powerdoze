import socket

import httpx

from .config import Settings
from .scope import Scope, target_host


class ToolError(ValueError):
    pass


TOOL_NAMES = frozenset({"scope_review", "dns_lookup", "http_probe"})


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


def run_tool(tool: str, payload: dict, settings: Settings) -> dict:
    if tool not in TOOL_NAMES:
        raise ToolError(f"Unsupported tool: {tool}")
    handlers = {
        "scope_review": scope_review,
        "dns_lookup": dns_lookup,
        "http_probe": http_probe,
    }
    return handlers[tool](payload, settings)
