"""Guarded HTTPS transport: public-DNS validation, no redirects, robots, pacing."""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urlsplit

USER_AGENT = "VessellFramework-GlobalCollection/1.0 (bounded research metadata collector)"
DEFAULT_MAX_BYTES = 2_000_000
DEFAULT_PACE_SECONDS = 6.0
DEFAULT_TIMEOUT = 20.0


class TransportError(RuntimeError):
    """Raised when a request is refused or fails; collection fails closed."""


class RateLimitError(TransportError):
    """Raised on HTTP 429; callers should stop hitting the host this run."""

    def __init__(self, url: str, host: str, retry_after: str | None) -> None:
        detail = f" (Retry-After: {retry_after})" if retry_after else ""
        super().__init__(f"HTTP 429 for {url}{detail}")
        self.host = host
        self.retry_after = retry_after


class RedirectError(TransportError):
    """Raised when a response redirects; content fetches never follow redirects."""

    def __init__(self, url: str, target: str, code: int) -> None:
        super().__init__(f"Redirect blocked ({code}) from {url} to {target}")
        self.target = target


@dataclass(frozen=True)
class FetchResult:
    """One completed HTTPS response with a byte-level hash."""

    url: str
    status: int
    body: bytes
    sha256: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> urllib.request.Request | None:
        raise RedirectError(req.full_url, newurl, code)


class SafeTransport:
    """HTTPS-only fetcher with host validation, robots checks, and pacing."""

    def __init__(
        self,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        pace_seconds: float = DEFAULT_PACE_SECONDS,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.max_bytes = max_bytes
        self.pace_seconds = pace_seconds
        self.timeout = timeout
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._opener = urllib.request.build_opener(_NoRedirect())

    def validate_host(self, url: str) -> str:
        """Require https and a hostname whose addresses are all public."""
        parts = urlsplit(url)
        if parts.scheme != "https":
            raise TransportError(f"Only https URLs are permitted: {url}")
        host = parts.hostname
        if not host:
            raise TransportError(f"URL has no hostname: {url}")
        try:
            infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        except OSError as exc:
            raise TransportError(f"DNS resolution failed for {host}: {exc}") from exc
        for info in infos:
            address = ipaddress.ip_address(str(info[4][0]))
            if not address.is_global:
                raise TransportError(f"Host {host} resolves to non-public address {address}.")
        return host

    def _robots_allowed(self, url: str, host: str) -> bool:
        parser = self._robots.get(host)
        if parser is None:
            parser = urllib.robotparser.RobotFileParser()
            robots_url = f"https://{host}/robots.txt"
            try:
                result = self._fetch_robots(robots_url, host)
                parser.parse(result.body.decode("utf-8", errors="replace").splitlines())
            except TransportError as exc:
                # 404 means no policy published; any other failure fails closed.
                if "HTTP 404" not in str(exc):
                    raise TransportError(f"robots.txt unavailable for {host}: {exc}") from exc
                parser.parse([])
            self._robots[host] = parser
        return parser.can_fetch(USER_AGENT, url)

    def _fetch_robots(self, robots_url: str, host: str) -> FetchResult:
        """Fetch robots.txt, following at most one same-host HTTPS redirect."""
        try:
            return self._request(robots_url, host)
        except RedirectError as exc:
            target = urlsplit(exc.target)
            if target.scheme == "https" and target.hostname == host:
                return self._request(exc.target, host)
            raise

    def _pace(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None:
            wait = self.pace_seconds - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def _request(self, url: str, host: str) -> FetchResult:
        self._pace(host)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                length = response.headers.get("Content-Length")
                if length is not None and int(length) > self.max_bytes:
                    raise TransportError(f"Response exceeds size cap: {url}")
                body = response.read(self.max_bytes + 1)
                if len(body) > self.max_bytes:
                    raise TransportError(f"Response exceeds size cap: {url}")
                status = int(response.status)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise RateLimitError(url, host, exc.headers.get("Retry-After")) from exc
            raise TransportError(f"HTTP {exc.code} for {url}") from exc
        except OSError as exc:
            raise TransportError(f"Request failed for {url}: {exc}") from exc
        if status == 202 and not body:
            raise TransportError(f"Deferred by server (HTTP 202, empty body) for {url}")
        return FetchResult(
            url=url, status=status, body=body, sha256=hashlib.sha256(body).hexdigest()
        )

    def fetch(self, url: str, *, respect_robots: bool = True) -> FetchResult:
        """Fetch one validated URL without redirects; robots is checked unless the
        source's operator explicitly documents that robots does not govern API use."""
        host = self.validate_host(url)
        if respect_robots and not self._robots_allowed(url, host):
            raise TransportError(f"robots.txt disallows fetching {url}")
        return self._request(url, host)
