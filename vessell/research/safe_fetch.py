"""DNS-pinned HTTPS retrieval for explicitly registered research sources."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import aiohttp
from aiohttp.abc import AbstractResolver, ResolveResult

from vessell.intake.store import (
    DEFAULT_DATABASE,
    get_source_policy,
    normalize_domain,
    reserve_host_request,
)

USER_AGENT = "VessellResearchBot/0.2"
MAX_BYTES = 8_000_000
MAX_ROBOTS_BYTES = 256_000
MAX_URL_LENGTH = 2_048
MAX_TIMEOUT_SECONDS = 60.0


class FetchError(RuntimeError):
    """Raised when a source cannot be retrieved within the declared policy."""


def validate_url(url: str) -> str:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        raise ValueError(f"URL must be between 1 and {MAX_URL_LENGTH} characters.")
    if any(ord(char) < 32 for char in url):
        raise ValueError("URL must not contain control characters.")
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise ValueError(f"Malformed URL: {error}") from error
    if (
        parsed.scheme.lower() != "https"
        or hostname is None
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.fragment
    ):
        raise ValueError(
            "Only credential-free HTTPS URLs on port 443 without fragments are allowed."
        )
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        try:
            canonical_host = normalize_domain(hostname)
        except ValueError as error:
            raise ValueError(f"URL hostname is invalid: {error}") from error
        if canonical_host == "localhost" or canonical_host.endswith((".localhost", ".local")):
            raise ValueError("Local hostnames are not permitted.")
        authority = canonical_host
    else:
        if not address.is_global:
            raise ValueError("URL destination must be a public IP address.")
        authority = f"[{address.compressed}]" if address.version == 6 else address.compressed
    return urlunsplit(("https", authority, parsed.path or "/", parsed.query, ""))


class PublicDNSResolver(AbstractResolver):
    """Resolve and reject any hostname with a non-global address answer."""

    async def resolve(
        self,
        host: str,
        port: int = 0,
        family: int = socket.AF_INET,
    ) -> list[ResolveResult]:
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            loop = asyncio.get_running_loop()
            try:
                answers = await loop.getaddrinfo(
                    host,
                    port,
                    family=family,
                    type=socket.SOCK_STREAM,
                )
            except OSError as error:
                raise OSError(f"DNS resolution failed for {host}: {error}") from error
            addresses = [
                (record_family, proto, str(sockaddr[0]))
                for record_family, _socktype, proto, _canonname, sockaddr in answers
            ]
        else:
            addresses = [
                (socket.AF_INET6 if literal.version == 6 else socket.AF_INET, 0, str(literal))
            ]
        if not addresses:
            raise OSError(f"DNS returned no addresses for {host}.")
        resolved: list[ResolveResult] = []
        seen: set[tuple[int, str]] = set()
        for record_family, proto, value in addresses:
            address = ipaddress.ip_address(value.split("%", 1)[0])
            if not address.is_global:
                raise OSError(f"DNS returned a non-public address for {host}: {address}.")
            key = (record_family, address.compressed)
            if key in seen:
                continue
            seen.add(key)
            resolved.append(
                {
                    "hostname": host,
                    "host": address.compressed,
                    "port": port,
                    "family": record_family,
                    "proto": proto,
                    "flags": socket.AI_NUMERICHOST,
                }
            )
        return resolved

    async def close(self) -> None:
        return None


@dataclass(frozen=True)
class FetchResult:
    requested_url: str
    final_url: str
    status: int
    content_type: str
    body: bytes
    sha256: str
    fetched_at: str
    source_tier: str


class SafeFetcher:
    """Fetch one reviewed URL; no crawling, authentication, or redirects."""

    def __init__(
        self,
        database: str | Path = DEFAULT_DATABASE,
        *,
        timeout_seconds: float = 12.0,
        max_bytes: int = MAX_BYTES,
    ) -> None:
        if not 0 < timeout_seconds <= MAX_TIMEOUT_SECONDS:
            raise ValueError(f"timeout_seconds must be in (0, {MAX_TIMEOUT_SECONDS}].")
        if type(max_bytes) is bool or not 1 <= max_bytes <= MAX_BYTES:
            raise ValueError(f"max_bytes must be between 1 and {MAX_BYTES}.")
        self.database = Path(database).expanduser()
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes

    async def _read_response(
        self,
        session: aiohttp.ClientSession,
        url: str,
        *,
        max_bytes: int,
        allowed_status: set[int],
        domain: str,
        delay_seconds: float,
    ) -> tuple[int, dict[str, str], bytes]:
        wait_seconds = reserve_host_request(self.database, domain, delay_seconds)
        if wait_seconds > 0:
            await asyncio.sleep(wait_seconds)
        try:
            async with session.get(url, allow_redirects=False, ssl=True) as response:
                if 300 <= response.status < 400:
                    raise FetchError(f"Redirect blocked for {url} (HTTP {response.status}).")
                if response.status not in allowed_status:
                    raise FetchError(f"HTTP {response.status} for {url}.")
                declared_length = response.headers.get("Content-Length")
                if declared_length is not None:
                    try:
                        declared_size = int(declared_length)
                    except ValueError as error:
                        raise FetchError("Response has an invalid Content-Length.") from error
                    if declared_size > max_bytes:
                        raise FetchError(f"Response exceeds the {max_bytes}-byte limit.")
                encoding = response.headers.get("Content-Encoding", "identity").lower()
                if encoding not in {"", "identity"}:
                    raise FetchError("Compressed response bodies are not accepted.")
                body = bytearray()
                async for chunk in response.content.iter_chunked(64 * 1024):
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise FetchError(f"Response exceeds the {max_bytes}-byte limit.")
                return response.status, dict(response.headers), bytes(body)
        except TimeoutError as error:
            raise FetchError(f"Request timed out for {url}.") from error
        except aiohttp.ClientError as error:
            raise FetchError(f"HTTPS request failed for {url}: {error}") from error

    async def fetch(self, url: str) -> FetchResult:
        checked_url = validate_url(url)
        parsed = urlsplit(checked_url)
        if parsed.hostname is None:
            raise ValueError("URL is missing a hostname.")
        policy = get_source_policy(self.database, parsed.hostname)
        max_bytes = min(self.max_bytes, int(policy["max_bytes"]))
        delay_seconds = float(policy["minimum_delay_seconds"])
        if parsed.hostname.count(":"):
            authority = f"[{parsed.hostname}]"
        else:
            authority = parsed.hostname
        robots_url = f"https://{authority}/robots.txt"
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        connector = aiohttp.TCPConnector(
            resolver=PublicDNSResolver(),
            use_dns_cache=False,
            limit=1,
        )
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={
                "Accept": "text/html, application/xhtml+xml, application/pdf, text/plain",
                "Accept-Encoding": "identity",
                "User-Agent": USER_AGENT,
            },
            trust_env=False,
            auto_decompress=False,
        ) as session:
            robots_status, _robots_headers, robots_body = await self._read_response(
                session,
                robots_url,
                max_bytes=MAX_ROBOTS_BYTES,
                allowed_status={200, 404},
                domain=str(policy["domain"]),
                delay_seconds=delay_seconds,
            )
            if robots_status == 200:
                parser = RobotFileParser(robots_url)
                parser.parse(robots_body.decode("utf-8", errors="replace").splitlines())
                if not parser.can_fetch(USER_AGENT, checked_url):
                    raise FetchError("robots.txt disallows this URL for VessellResearchBot.")
            status, headers, body = await self._read_response(
                session,
                checked_url,
                max_bytes=max_bytes,
                allowed_status={200},
                domain=str(policy["domain"]),
                delay_seconds=delay_seconds,
            )
        content_type = headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if not content_type or any(ord(char) < 32 for char in content_type):
            raise FetchError("Response has a missing or invalid Content-Type.")
        return FetchResult(
            requested_url=checked_url,
            final_url=checked_url,
            status=status,
            content_type=content_type,
            body=body,
            sha256=hashlib.sha256(body).hexdigest(),
            fetched_at=datetime.now(UTC).isoformat(),
            source_tier=str(policy["source_tier"]),
        )
