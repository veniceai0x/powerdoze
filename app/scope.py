import ipaddress
from urllib.parse import urlparse


class ScopeError(ValueError):
    pass


def normalize_host(value: str) -> str:
    host = value.strip().lower().rstrip(".")
    if not host:
        raise ScopeError("Host cannot be empty")
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    if any(char in host for char in "/:@[]"):
        raise ScopeError(f"Invalid host: {value}")
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ScopeError(f"Invalid host: {value}") from exc


def normalize_scope_entry(value: str) -> str:
    entry = value.strip().lower()
    if entry.startswith("*."):
        return "*." + normalize_host(entry[2:])
    return normalize_host(entry)


def target_host(target: str) -> str:
    value = target.strip()
    if not value:
        raise ScopeError("Target cannot be empty")
    parsed = urlparse(value if "://" in value else "//" + value)
    host = parsed.hostname
    if not host:
        raise ScopeError(f"Invalid target: {target}")
    return normalize_host(host)


class Scope:
    def __init__(self, entries: list[str]):
        if not entries:
            raise ScopeError("At least one scope entry is required")
        self.entries = tuple(normalize_scope_entry(entry) for entry in entries)

    def allows(self, host: str) -> bool:
        normalized = normalize_host(host)
        for entry in self.entries:
            if entry.startswith("*."):
                base = entry[2:]
                if normalized.endswith("." + base) and normalized != base:
                    return True
            elif normalized == entry:
                return True
        return False

    def require(self, host: str) -> str:
        normalized = normalize_host(host)
        if not self.allows(normalized):
            raise ScopeError(f"Host is outside the approved scope: {normalized}")
        return normalized

    def require_url(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise ScopeError("Only HTTP and HTTPS URLs are allowed")
        if parsed.username or parsed.password:
            raise ScopeError("URL credentials are not allowed")
        host = parsed.hostname
        if not host:
            raise ScopeError("URL must include a host")
        return self.require(host)
