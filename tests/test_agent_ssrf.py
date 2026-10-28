"""Network-free regressions for both root agent request boundaries."""

import importlib.util
import socket
import ssl
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request

import pytest

from vessell import safe_http

ROOT = Path(__file__).resolve().parents[1]


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load agent fixture")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


single = load("single_ssrf_fixture", "VesselFramework_SingleFile_EvilTwin_v0.2.py")
agent = load("agent_ssrf_fixture", "vesselframework_agent.py")


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "http://93.184.216.34/v1",
    "https://127.0.0.1/v1", "https://[::1]/v1", "https://10.0.0.1/v1",
    "https://169.254.169.254/latest", "https://100.64.0.1/v1",
    "https://[::ffff:127.0.0.1]/v1", "https://user:pass@93.184.216.34/v1",
    "https://93.184.216.34/v1#fragment", "https://93.184.216.34:0/v1",
])
def test_standalone_rejects_unsafe_endpoints_before_opening(monkeypatch, url):
    monkeypatch.setattr(single, "build_opener", lambda *_: pytest.fail("unsafe request opened"))
    with pytest.raises(ValueError):
        single._safe_urlopen(Request(url), timeout=1)


def test_standalone_rejects_mixed_public_private_dns(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", 0)),
    ])
    with pytest.raises(ValueError, match="public"):
        single._safe_urlopen(Request("https://fixture.test/v1"), timeout=1)


def test_standalone_pins_dns_disables_proxies_and_refuses_redirects(monkeypatch):
    resolutions = []
    handlers = []

    def resolve(*args, **kwargs):
        resolutions.append(args)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == "https://fixture.test/v1"
            assert request.data == b'{"messages":[]}'
            assert request.get_header("Authorization") == "Bearer synthetic-fixture"
            return request

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:9999")
    monkeypatch.setattr(single, "build_opener", lambda *items: handlers.extend(items) or Opener())
    request = single._safe_urlopen(Request(
        "https://fixture.test/v1", data=b'{"messages":[]}',
        headers={"Authorization": "Bearer synthetic-fixture"}), timeout=1)
    assert len(resolutions) == 1
    assert any(isinstance(item, ProxyHandler) and item.proxies == {} for item in handlers)
    assert all(item.address == "93.184.216.34" for item in handlers
               if isinstance(item, (single._PinnedHTTPHandler, single._PinnedHTTPSHandler)))
    redirect = next(item for item in handlers if isinstance(item, HTTPRedirectHandler))
    assert redirect.redirect_request(request, None, 302, "Found", {},
                                     "http://169.254.169.254/") is None


def test_standalone_tls_connects_to_pinned_ip_with_original_hostname(monkeypatch):
    calls = []
    raw_socket = object()
    tls_socket = object()

    class Context:
        def wrap_socket(self, sock, server_hostname):
            assert sock is raw_socket
            assert server_hostname == "fixture.test"
            return tls_socket

    monkeypatch.setattr(socket, "create_connection",
                        lambda address, timeout: calls.append(address) or raw_socket)
    connection = single._PinnedHTTPSConnection("fixture.test", "93.184.216.34",
                                               context=Context(), timeout=1)
    connection.connect()
    assert calls == [("93.184.216.34", 443)]
    assert connection.sock is tls_socket


@pytest.mark.parametrize("base", [
    "http://169.254.169.254/latest", "http://10.0.0.1/v1",
    "file:///etc", "https://user:pass@93.184.216.34/v1",
])
def test_root_model_client_rejects_metadata_and_private_destinations(base):
    # Loopback is intentionally supported for operator-configured local model servers.
    with pytest.raises(ValueError):
        agent.call_model([], "synthetic-model", base, "synthetic-fixture")


@pytest.mark.parametrize("module", [single, agent, safe_http])
def test_https_handlers_construct_real_verified_tls_connections(monkeypatch, module):
    request = Request("https://93.184.216.34/v1")
    if module is safe_http:
        handler = module._PinnedHTTPSHandler()
        request = module._pin(request, allow_loopback=False)
    else:
        handler = module._PinnedHTTPSHandler("93.184.216.34")

    def open_connection(factory, req, **kwargs):
        connection = factory(req.host, timeout=1, **kwargs)
        context = kwargs["context"]
        assert context.check_hostname
        assert context.verify_mode == ssl.CERT_REQUIRED
        return connection

    monkeypatch.setattr(handler, "do_open", open_connection)
    connection = handler.https_open(request)
    assert connection.host == "93.184.216.34"
