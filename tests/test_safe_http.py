from __future__ import annotations

import socket
from urllib.request import Request

import pytest

from vessell.safe_http import _pin


def test_pin_rejects_non_global_literal_addresses() -> None:
    for host in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1"):
        with pytest.raises(ValueError, match="public"):
            _pin(Request(f"http://[{host}]/" if ":" in host else f"http://{host}/"), allow_loopback=False)


def test_loopback_mode_is_explicit_and_limited_to_loopback() -> None:
    request = _pin(Request("http://127.0.0.1:8765/health"), allow_loopback=True)
    assert request.pinned_address == "127.0.0.1"

    with pytest.raises(ValueError, match="public"):
        _pin(Request("http://127.0.0.1/"), allow_loopback=False)


def test_dns_results_must_all_be_public(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", 0)),
        ],
    )
    with pytest.raises(ValueError, match="public"):
        _pin(Request("https://example.test/"), allow_loopback=False)


def test_authorization_requires_tls_for_public_destinations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
        ],
    )
    request = Request(
        "http://example.test/",
        headers={"Authorization": "Bearer synthetic"},
    )
    with pytest.raises(ValueError, match="HTTPS"):
        _pin(request, allow_loopback=True)


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://user:password@example.test/",
        "https://example.test/#fragment",
    ],
)
def test_pin_rejects_non_http_or_credentialed_urls(url: str) -> None:
    with pytest.raises(ValueError, match="HTTP"):
        _pin(Request(url), allow_loopback=False)


def test_redirect_is_validated_before_private_destination_is_opened():
    from vessell.safe_http import _ValidatedRedirectHandler

    handler = _ValidatedRedirectHandler(allow_loopback=False)
    with pytest.raises(ValueError, match="public"):
        handler.redirect_request(Request("https://93.184.216.34/"), None, 302,
                                 "Found", {}, "http://169.254.169.254/")


def test_credential_bearing_redirects_are_rejected():
    from vessell.safe_http import _ValidatedRedirectHandler

    request = Request("https://93.184.216.34/", headers={"Authorization": "Bearer synthetic"})
    with pytest.raises(ValueError, match="credential-bearing"):
        _ValidatedRedirectHandler(allow_loopback=False).redirect_request(
            request, None, 302, "Found", {}, "https://1.1.1.1/")


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "http://169.254.169.254/", "https://example.test/",
    "http://127.0.0.1:8765/path", "http://127.0.0.1:8765/?query=1",
])
def test_verifier_client_rejects_non_loopback_origins(url):
    from vessell.app.client import VerifierClient

    with pytest.raises(ValueError, match="loopback"):
        VerifierClient(url)


def test_connection_uses_validated_address_without_resolving_original_host(monkeypatch):
    from vessell.safe_http import _PinnedHTTPConnection

    calls = []
    marker = object()
    monkeypatch.setattr(socket, "create_connection",
                        lambda address, timeout: calls.append((address, timeout)) or marker)
    connection = _PinnedHTTPConnection("example.test", "93.184.216.34", timeout=5)
    connection.connect()
    assert calls == [(("93.184.216.34", 80), 5)]
    assert connection.sock is marker


def test_safe_transport_disables_environment_proxy_routing(monkeypatch):
    from urllib.request import ProxyHandler

    from vessell import safe_http

    class Opener:
        def open(self, request, timeout):
            return request

    captured = []
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9999")
    monkeypatch.setattr(safe_http, "build_opener",
                        lambda *handlers: captured.extend(handlers) or Opener())
    request = safe_http.safe_urlopen("https://93.184.216.34/", timeout=5)
    assert request.pinned_address == "93.184.216.34"
    assert any(isinstance(handler, ProxyHandler) and handler.proxies == {} for handler in captured)
