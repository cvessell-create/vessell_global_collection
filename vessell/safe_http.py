"""HTTP client that pins requests to a validated public or loopback address."""

from __future__ import annotations

import ipaddress
import socket
import ssl
from functools import partial
from http.client import HTTPConnection, HTTPSConnection
from typing import Any
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)


def _resolve_address(hostname: str, *, allow_loopback: bool) -> str:
    try:
        addresses = [str(ipaddress.ip_address(hostname))]
    except ValueError:
        if hostname.lower() in {"localhost", "localhost.localdomain"}:
            if not allow_loopback:
                raise ValueError("Loopback HTTP destinations are not allowed.")
            addresses = ["127.0.0.1"]
        else:
            try:
                addresses = list(
                    dict.fromkeys(
                        str(result[4][0])
                        for result in socket.getaddrinfo(
                            hostname, None, type=socket.SOCK_STREAM
                        )
                    )
                )
            except OSError as error:
                raise ValueError(f"Unable to resolve HTTP host: {hostname}") from error
    if not addresses:
        raise ValueError(f"Unable to resolve HTTP host: {hostname}")
    for address in addresses:
        parsed = ipaddress.ip_address(address)
        if allow_loopback and parsed.is_loopback:
            continue
        if not parsed.is_global:
            raise ValueError("HTTP destination must resolve only to public addresses.")
    return addresses[0]


class _PinnedRequest(Request):
    def __init__(self, request: Request, address: str) -> None:
        super().__init__(
            request.full_url,
            data=request.data,
            headers=dict(request.headers),
            origin_req_host=request.origin_req_host,
            unverifiable=request.unverifiable,
            method=request.get_method(),
        )
        self.unredirected_hdrs = dict(request.unredirected_hdrs)
        self.pinned_address = address


def _pin(request: Request, *, allow_loopback: bool) -> _PinnedRequest:
    parsed = urlsplit(request.full_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise ValueError("Only absolute HTTP(S) URLs without credentials or fragments are allowed.")
    address = _resolve_address(
        parsed.hostname.lower(), allow_loopback=allow_loopback
    )
    if (
        request.get_header("Authorization")
        and parsed.scheme != "https"
        and not (allow_loopback and ipaddress.ip_address(address).is_loopback)
    ):
        raise ValueError("Authorization headers require HTTPS outside loopback.")
    return _PinnedRequest(request, address)


class _PinnedHTTPConnection(HTTPConnection):
    def __init__(self, host: str, pinned_address: str, **kwargs: Any) -> None:
        self._pinned_address = pinned_address
        super().__init__(host, **kwargs)

    def connect(self) -> None:
        self.sock = socket.create_connection(
            (self._pinned_address, self.port), self.timeout
        )


class _PinnedHTTPSConnection(HTTPSConnection):
    def __init__(
        self, host: str, pinned_address: str, context: ssl.SSLContext, **kwargs: Any
    ) -> None:
        self._pinned_address = pinned_address
        self._tls_context = context
        super().__init__(host, context=context, **kwargs)

    def connect(self) -> None:
        sock = socket.create_connection((self._pinned_address, self.port), self.timeout)
        self.sock = self._tls_context.wrap_socket(sock, server_hostname=self.host)


class _ValidatedRedirectHandler(HTTPRedirectHandler):
    def __init__(self, *, allow_loopback: bool) -> None:
        super().__init__()
        self.allow_loopback = allow_loopback

    def redirect_request(
        self,
        request: Request,
        file: Any,
        code: int,
        message: str,
        headers: Any,
        new_url: str,
    ) -> Request | None:
        if request.get_header("Authorization"):
            raise ValueError("Redirects for credential-bearing requests are not allowed.")
        redirected = super().redirect_request(
            request, file, code, message, headers, new_url
        )
        if redirected is None:
            return None
        return _pin(redirected, allow_loopback=self.allow_loopback)


class _PinnedHTTPHandler(HTTPHandler):
    def http_open(self, request: Request) -> Any:
        if not isinstance(request, _PinnedRequest):
            raise URLError("HTTP request was not validated.")
        return self.do_open(
            partial(_PinnedHTTPConnection, pinned_address=request.pinned_address),
            request,
        )


class _PinnedHTTPSHandler(HTTPSHandler):
    def __init__(self) -> None:
        self.tls_context = ssl.create_default_context()
        super().__init__(context=self.tls_context)

    def https_open(self, request: Request) -> Any:
        if not isinstance(request, _PinnedRequest):
            raise URLError("HTTPS request was not validated.")
        return self.do_open(
            partial(
                _PinnedHTTPSConnection, pinned_address=request.pinned_address
            ),
            request,
            context=self.tls_context,
            check_hostname=self.tls_context.check_hostname,
        )


def safe_urlopen(
    request: Request | str,
    *,
    timeout: float,
    allow_loopback: bool = False,
) -> Any:
    """Open a validated request, pinning DNS and revalidating each redirect."""
    if isinstance(request, str):
        request = Request(request)
    request = _pin(request, allow_loopback=allow_loopback)
    opener = build_opener(
        ProxyHandler({}),
        _ValidatedRedirectHandler(allow_loopback=allow_loopback),
        _PinnedHTTPHandler(),
        _PinnedHTTPSHandler(),
    )
    return opener.open(request, timeout=timeout)
