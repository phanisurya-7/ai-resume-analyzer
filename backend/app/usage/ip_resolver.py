"""Trusted proxy-aware client IP resolution and HMAC-SHA256 subject hashing."""

import hashlib
import hmac
import ipaddress

from fastapi import Request

from app.core.config import Settings, settings

_DEV_FALLBACK_HASH_SALT = b"resumeai-local-dev-rate-limit-salt"


class InvalidClientIPError(Exception):
    """Raised when client or forwarded proxy IP metadata is malformed or ambiguous."""


def _parse_networks(
    trusted_proxy_ips: list[str],
) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    return [ipaddress.ip_network(entry, strict=False) for entry in trusted_proxy_ips]


def _is_trusted_proxy(
    addr: ipaddress.IPv4Address | ipaddress.IPv6Address,
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> bool:
    return any(addr in network for network in networks)


def _parse_forwarded_chain(raw_header: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    if not raw_header or not raw_header.strip():
        raise InvalidClientIPError("Empty X-Forwarded-For header from trusted proxy.")

    addresses: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for part in raw_header.split(","):
        token = part.strip()
        if not token:
            raise InvalidClientIPError("Malformed X-Forwarded-For header segment.")
        try:
            addresses.append(ipaddress.ip_address(token))
        except ValueError as exc:
            raise InvalidClientIPError("Invalid IP address in X-Forwarded-For header.") from exc
    return addresses


def resolve_client_ip(
    request: Request,
    *,
    app_settings: Settings | None = None,
) -> str:
    """Resolve canonical client IP safely without trusting spoofed forwarded headers."""
    active_settings = app_settings or settings
    raw_peer = request.client.host if request.client is not None else None
    if not raw_peer or not raw_peer.strip():
        raise InvalidClientIPError("Missing direct peer address on incoming request.")

    peer_str = raw_peer.strip()
    if peer_str == "testclient":
        return "testclient"

    try:
        peer_addr = ipaddress.ip_address(peer_str)
    except ValueError as exc:
        raise InvalidClientIPError("Invalid direct peer IP address.") from exc

    trusted_networks = _parse_networks(active_settings.TRUSTED_PROXY_IPS)
    if not trusted_networks or not _is_trusted_proxy(peer_addr, trusted_networks):
        # Untrusted direct peers must never influence client identity via X-Forwarded-For.
        return peer_addr.compressed

    raw_xff_values = request.headers.getlist("x-forwarded-for")
    if not raw_xff_values:
        if active_settings.TRUSTED_PROXY_HOPS > 0:
            raise InvalidClientIPError("Missing X-Forwarded-For header from trusted proxy.")
        return peer_addr.compressed

    if any(not val.strip() for val in raw_xff_values):
        raise InvalidClientIPError("Empty X-Forwarded-For header from trusted proxy.")
    raw_xff = ", ".join(val.strip() for val in raw_xff_values)

    chain = _parse_forwarded_chain(raw_xff)
    hops = active_settings.TRUSTED_PROXY_HOPS

    if hops > 0:
        if len(chain) < hops:
            raise InvalidClientIPError("X-Forwarded-For chain shorter than TRUSTED_PROXY_HOPS.")
        # Direct peer already counts as hop 1; verify any additional skipped hops are trusted proxies.
        for proxy_hop_addr in chain[len(chain) - (hops - 1) :]:
            if not _is_trusted_proxy(proxy_hop_addr, trusted_networks):
                raise InvalidClientIPError("Ambiguous untrusted hop in X-Forwarded-For chain.")
        client_addr = chain[len(chain) - hops]
        return client_addr.compressed

    # When TRUSTED_PROXY_HOPS is 0 alongside TRUSTED_PROXY_IPS, peel trusted proxies from right.
    for candidate in reversed(chain):
        if not _is_trusted_proxy(candidate, trusted_networks):
            return candidate.compressed

    raise InvalidClientIPError("Forwarded chain contained only trusted proxy addresses.")


def _resolve_hash_salt(app_settings: Settings) -> bytes:
    if app_settings.RATE_LIMIT_HASH_SALT is not None:
        configured = app_settings.RATE_LIMIT_HASH_SALT.get_secret_value().strip()
        if configured:
            return configured.encode("utf-8")

    env_name = app_settings.ENVIRONMENT.strip().lower()
    if env_name in {"production", "prod", "staging"}:
        raise ValueError("RATE_LIMIT_HASH_SALT is required in production.")
    return _DEV_FALLBACK_HASH_SALT


def hash_client_ip(
    client_ip: str,
    *,
    app_settings: Settings | None = None,
) -> str:
    """Compute a deterministic HMAC-SHA256 hex digest for a resolved client IP."""
    active_settings = app_settings or settings
    salt = _resolve_hash_salt(active_settings)
    return hmac.new(salt, client_ip.encode("utf-8"), hashlib.sha256).hexdigest()


def resolve_client_ip_hash(
    request: Request,
    *,
    app_settings: Settings | None = None,
) -> str:
    """Resolve and HMAC-hash the client IP so raw addresses are never persisted."""
    active_settings = app_settings or settings
    client_ip = resolve_client_ip(request, app_settings=active_settings)
    return hash_client_ip(client_ip, app_settings=active_settings)
