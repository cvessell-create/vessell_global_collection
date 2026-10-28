import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from vessell.app.sources.cisa_kev import fetch_kev_catalog


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://93.184.216.34/catalog.json",
    "http://127.0.0.1/admin", "http://localhost/admin",
    "http://169.254.169.254/latest/meta-data/", "http://10.0.0.1/",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/",
    "https://user:pass@93.184.216.34/feed", "https://93.184.216.34/feed#fragment",
])
def test_kev_rejects_unsafe_urls_without_connecting(monkeypatch, url):
    monkeypatch.setattr(socket, "create_connection",
                        lambda *a, **k: pytest.fail("unsafe destination was opened"))
    with pytest.raises(ValueError):
        fetch_kev_catalog(url=url)


@pytest.mark.parametrize("addresses", [[], ["93.184.216.34", "192.168.1.1"]])
def test_kev_rejects_empty_or_mixed_dns_answers(monkeypatch, addresses):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))
        for address in addresses
    ])
    monkeypatch.setattr(socket, "create_connection",
                        lambda *a, **k: pytest.fail("unsafe DNS answer was opened"))
    with pytest.raises(ValueError):
        fetch_kev_catalog(url="https://fixture.test/feed")


@pytest.fixture
def public_feed(monkeypatch):
    """Route a validated public IP into a local test server, never the Internet."""
    requests = []
    connections = []
    catalog = {"catalogVersion": "fixture", "vulnerabilities": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, self.headers["Host"]))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                self.end_headers()
                return
            payload = json.dumps([] if self.path == "/array" else catalog).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    connect = socket.create_connection

    def pinned_connect(address, timeout):
        connections.append(address)
        assert address == ("93.184.216.34", 80)
        return connect(server.server_address, timeout=timeout)

    original_resolve = socket.getaddrinfo
    monkeypatch.setattr(socket, "create_connection", pinned_connect)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))
    ] if a[0] == "fixture.test" else original_resolve(*a, **k))
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    try:
        yield catalog, requests, connections
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_custom_public_kev_url_preserves_pinned_connection_and_host(public_feed):
    catalog, requests, connections = public_feed
    assert fetch_kev_catalog(url="http://fixture.test/feed", timeout=2) == catalog
    assert requests == [("/feed", "fixture.test")]
    assert connections == [("93.184.216.34", 80)]


def test_kev_redirect_to_metadata_is_not_followed(public_feed):
    _, requests, connections = public_feed
    with pytest.raises(ValueError, match="public"):
        fetch_kev_catalog(url="http://fixture.test/redirect", timeout=2)
    assert requests == [("/redirect", "fixture.test")]
    assert len(connections) == 1


def test_kev_non_object_response_is_explicit_error(public_feed):
    with pytest.raises(TypeError, match="JSON object"):
        fetch_kev_catalog(url="http://fixture.test/array", timeout=2)
