"""Guarded HTTPS transport: public-DNS validation, no redirects, robots, pacing."""

from __future__ import annotations

import hashlib
import http.client
import ipaddress
import socket
import ssl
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


class ServerError(TransportError):
    """Raised on HTTP 5xx; one bounded retry is permitted (never for 429/robots)."""

    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"HTTP {status} for {url}")
        self.status = status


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


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection that connects to the pre-validated IP (closes the DNS
    rebinding window) while keeping SNI and certificate checks on the hostname."""

    def __init__(
        self, host: str, *, pinned_ip: str, context: ssl.SSLContext, timeout: float
    ) -> None:
        super().__init__(host, timeout=timeout, context=context)
        self._pinned_ip = pinned_ip
        self._ssl_context = context

    def connect(self) -> None:
        raw = socket.create_connection((self._pinned_ip, self.port), self.timeout)
        self.sock = self._ssl_context.wrap_socket(raw, server_hostname=self.host)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, pinned: dict[str, str], context: ssl.SSLContext) -> None:
        super().__init__(context=context)
        self._pinned = pinned
        self._ctx = context

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        hostname = urlsplit(req.full_url).hostname or ""
        pinned_ip = self._pinned.get(hostname)
        if pinned_ip is None:
            raise TransportError(f"No validated address pinned for host {hostname}")

        def factory(
            host: str,
            *,
            port: int | None = None,
            timeout: float = DEFAULT_TIMEOUT,
            source_address: tuple[str, int] | None = None,
            blocksize: int = 8192,
        ) -> _PinnedHTTPSConnection:
            del port, source_address, blocksize  # host string carries the port
            return _PinnedHTTPSConnection(
                host, pinned_ip=pinned_ip, context=self._ctx, timeout=timeout
            )

        return self.do_open(factory, req)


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
        self._pinned: dict[str, str] = {}
        context = ssl.create_default_context()
        self._opener = urllib.request.build_opener(
            _NoRedirect(), _PinnedHTTPSHandler(self._pinned, context)
        )

    def validate_host(self, url: str) -> str:
        """Require https and a hostname whose addresses are all public.

        The first validated address is pinned and used for the actual
        connection, so a post-validation DNS change cannot redirect the request.
        """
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
        self._pinned[host] = str(infos[0][4][0])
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
            if 500 <= exc.code <= 599:
                raise ServerError(url, exc.code) from exc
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
        try:
            return self._request(url, host)
        except ServerError:
            time.sleep(2.0)  # One bounded retry for transient 5xx only.
            return self._request(url, host)
