from __future__ import annotations

import http.client
import importlib.util
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROUTER_PATH = Path(os.environ.get(
    "ATLAS_TUBEHAUS_ROUTER",
    Path(__file__).resolve().parents[1] / "extensions" / "tubehaus" / "patches" / "native_router.py",
))
ROUTER_SPEC = importlib.util.spec_from_file_location("native_router_under_test", ROUTER_PATH)
assert ROUTER_SPEC and ROUTER_SPEC.loader
native_router = importlib.util.module_from_spec(ROUTER_SPEC)
sys.modules[ROUTER_SPEC.name] = native_router
ROUTER_SPEC.loader.exec_module(native_router)
ConfigurationError = native_router.ConfigurationError
NativeRouterServer = native_router.NativeRouterServer
RouterConfig = native_router.RouterConfig


class UpstreamHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    auth_required = False
    requests: list[tuple[str, str]] = []

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _record(self) -> None:
        type(self).requests.append((self.command, self.path))

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or "0"))

    def _send(self, status: int, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:
        self._record()
        path = self.path.split("?")[0]
        if path == "/api/p/auth/check":
            if self.auth_required and self.headers.get("Cookie") != "session=ok":
                self._send(401, b'{"error":"sign in"}')
            else:
                self._send(204)
            return
        if path == "/api/p/health":
            self._send(200, b'{"ok":true}', {"Content-Type": "application/json"})
            return
        if path == "/range":
            self._send(206, b"data", {"Content-Range": "bytes 0-3/10", "Accept-Ranges": "bytes"})
            return
        if path == "/close":
            self.send_response(200)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b"close-delimited")
            self.close_connection = True
            return
        if path == "/headers":
            self._send(200, b"ok", {
                "Connection": "X-Remove", "X-Remove": "bad", "X-Keep": "good",
                "Referrer-Policy": "unsafe-url", "X-Content-Type-Options": "unsafe",
                "X-Frame-Options": "DENY", "Permissions-Policy": "interest-cohort=*",
            })
            return
        if path == "/duplicate-length":
            self.send_response(200)
            self.send_header("Content-Length", "1")
            self.send_header("Content-Length", "1")
            self.end_headers()
            self.wfile.write(b"x")
            self.close_connection = True
            return
        if path == "/chunked-and-length":
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Content-Length", "999")
            self.end_headers()
            self.wfile.write(b"4\r\ntest\r\n0\r\n\r\n")
            self.close_connection = True
            return
        if path == "/echo":
            body = self.command.encode() + b" " + self.path.encode() + b" " + self._body()
            self._send(200, body, {
                "X-Seen-Host": self.headers.get("Host") or "",
                "X-Seen-Forwarded": self.headers.get("X-Forwarded-For") or "",
            })
            return
        self._send(404, b"upstream missing")

    do_POST = do_GET
    do_HEAD = do_GET
    do_OPTIONS = do_GET


class NativeRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.web = base / "web"
        (self.web / "y").mkdir(parents=True)
        (self.web / "index.html").write_bytes(b"INDEX")
        (self.web / "y" / "auth.html").write_bytes(b"AUTH")
        (self.web / "y" / "app.js").write_bytes(b"JS")
        self.outside = base / "secret.txt"
        self.outside.write_bytes(b"SECRET")
        UpstreamHandler.auth_required = False
        UpstreamHandler.requests = []
        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), UpstreamHandler)
        self.upstream_thread = threading.Thread(target=self.upstream.serve_forever, daemon=True)
        self.upstream_thread.start()
        self.addCleanup(self._stop_upstream)
        self.router = self.start_router()

    def _stop_upstream(self) -> None:
        self.upstream.shutdown()
        self.upstream.server_close()
        self.upstream_thread.join(timeout=5)

    def start_router(self, **changes) -> NativeRouterServer:
        values = {
            "web_root": self.web,
            "upstream": f"http://127.0.0.1:{self.upstream.server_port}",
            "port": 0,
        }
        values.update(changes)
        router = NativeRouterServer(RouterConfig(**values))
        thread = threading.Thread(target=router.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self._stop_router, router, thread)
        return router

    @staticmethod
    def _stop_router(router: NativeRouterServer, thread: threading.Thread) -> None:
        router.shutdown()
        router.server_close()
        thread.join(timeout=5)

    def request(self, method: str, path: str, *, body: bytes | None = None, headers: dict[str, str] | None = None, router: NativeRouterServer | None = None):
        router = router or self.router
        connection = http.client.HTTPConnection("127.0.0.1", router.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        payload = response.read()
        return response.status, response.getheaders(), payload

    @staticmethod
    def header(headers: list[tuple[str, str]], name: str) -> str | None:
        return next((value for key, value in headers if key.lower() == name.lower()), None)

    def test_configuration_rejects_unsafe_or_incomplete_values(self) -> None:
        valid = {"web_root": self.web, "upstream": f"http://127.0.0.1:{self.upstream.server_port}"}
        for changes in (
            {"bind": "0.0.0.0"}, {"bind": "192.0.2.1"},
            {"upstream": "http://192.0.2.1:3010"}, {"upstream": "https://127.0.0.1:3010"},
            {"upstream": "http://user@127.0.0.1:3010"}, {"auth_mode": "basic"},
            {"web_root": self.web / "missing"}, {"web_root": Path("relative")},
            {"port": 65536}, {"max_body_bytes": 0}, {"timeout_seconds": True},
            {"timeout_seconds": float("nan")}, {"timeout_seconds": "60"},
            {"upstream": f"http://127.0.0.1:0"},
        ):
            with self.subTest(changes=changes), self.assertRaises((ConfigurationError, OSError)):
                RouterConfig(**(valid | changes)).validate()

    def test_static_pages_assets_head_and_security_headers(self) -> None:
        status, headers, body = self.request("GET", "/", headers={"Accept": "text/html"})
        self.assertEqual((status, body), (200, b"INDEX"))
        self.assertEqual(self.header(headers, "X-Frame-Options"), "SAMEORIGIN")
        self.assertIsNone(self.header(headers, "Server"))
        status, headers, body = self.request("HEAD", "/y/app.js")
        self.assertEqual((status, body), (200, b""))
        self.assertEqual(self.header(headers, "Content-Length"), "2")
        self.assertEqual(self.header(headers, "Content-Type"), "text/javascript; charset=utf-8")
        self.assertEqual(self.request("GET", "/login")[2], b"AUTH")
        self.assertIn(b"Disallow", self.request("GET", "/robots.txt")[2])

    def test_static_traversal_and_encoded_traversal_are_not_proxied(self) -> None:
        for path in ("/y/../secret.txt", "/y/%2e%2e/secret.txt", "/y/%2E%2E%2Fsecret.txt", "/y/..%5Csecret.txt"):
            with self.subTest(path=path):
                before = len(UpstreamHandler.requests)
                status, _, body = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"SECRET", body)
                self.assertEqual(len(UpstreamHandler.requests), before)

    def test_static_names_reject_windows_aliases_and_alternate_data_streams(self) -> None:
        self.assertEqual(
            native_router._static_parts("font/PretendardVariable.subset.0.woff2"),
            ["font", "PretendardVariable.subset.0.woff2"],
        )
        for candidate in (
            "", ".", "..", "../secret", "..\\secret", "/absolute", "trailing/",
            "app.js:stream", "app.js.", "NUL", "CON.txt", "COM1.js", "LPT9",
            ".hidden", "non-ascii-é.js", "bad segment.js", "a" * 256,
        ):
            with self.subTest(candidate=candidate):
                self.assertIsNone(native_router._static_parts(candidate))
        for path in ("/y/app.js%3Astream", "/y/%4EUL", "/y/CON.txt", "/y/app.js."):
            with self.subTest(path=path):
                before = len(UpstreamHandler.requests)
                self.assertEqual(self.request("GET", path)[0], 404)
                self.assertEqual(len(UpstreamHandler.requests), before)

    @unittest.skipIf(os.name == "nt", "Creating symlinks requires additional Windows privilege")
    def test_static_symlink_is_rejected(self) -> None:
        (self.web / "y" / "link.txt").symlink_to(self.outside)
        status, _, body = self.request("GET", "/y/link.txt")
        self.assertEqual(status, 404)
        self.assertNotIn(b"SECRET", body)

    def test_page_accept_and_feed_api_routing(self) -> None:
        self.assertEqual(self.request("GET", "/watch", headers={"Accept": "text/html"})[2], b"INDEX")
        status, _, body = self.request("GET", "/watch", headers={"Accept": "application/json"})
        self.assertEqual((status, body), (404, b"upstream missing"))
        status, _, body = self.request("GET", "/feed/channel/abc", headers={"Accept": "text/html"})
        self.assertEqual((status, body), (404, b"upstream missing"))
        status, _, body = self.request("GET", "/watch?classic=", headers={"Accept": "text/html"})
        self.assertEqual((status, body), (404, b"upstream missing"))

    def test_proxy_preserves_post_body_host_and_forwarding(self) -> None:
        host = f"localhost:{self.router.server_port}"
        status, headers, body = self.request(
            "POST", "/echo?q=1", body=b"payload",
            headers={"Host": host, "Content-Type": "text/plain", "X-Forwarded-For": "192.0.2.55"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, b"POST /echo?q=1 payload")
        self.assertEqual(self.header(headers, "X-Seen-Host"), host)
        self.assertEqual(self.header(headers, "X-Seen-Forwarded"), "127.0.0.1")

    def test_non_loopback_missing_and_duplicate_hosts_are_rejected_before_upstream(self) -> None:
        for host in ("attacker.example", "127.0.0.1:1", "user@127.0.0.1", "127.0.0.1/path"):
            with self.subTest(host=host):
                before = len(UpstreamHandler.requests)
                status, _, _ = self.request("GET", "/echo", headers={"Host": host})
                self.assertEqual(status, 400)
                self.assertEqual(len(UpstreamHandler.requests), before)
        for hosts in ((), (f"127.0.0.1:{self.router.server_port}",) * 2):
            with self.subTest(hosts=hosts):
                before = len(UpstreamHandler.requests)
                connection = http.client.HTTPConnection("127.0.0.1", self.router.server_port, timeout=5)
                self.addCleanup(connection.close)
                connection.putrequest("GET", "/echo", skip_host=True)
                for host in hosts:
                    connection.putheader("Host", host)
                connection.endheaders()
                response = connection.getresponse()
                response.read()
                self.assertEqual(response.status, 400)
                self.assertEqual(len(UpstreamHandler.requests), before)

    def test_authentication_json_cookie_and_html_redirect(self) -> None:
        UpstreamHandler.auth_required = True
        status, _, _ = self.request("GET", "/echo", headers={"Accept": "application/json"})
        self.assertEqual(status, 401)
        status, headers, _ = self.request("GET", "/watch?q=1", headers={"Accept": "text/html"})
        self.assertEqual(status, 302)
        self.assertEqual(self.header(headers, "Location"), "/login?r=%2Fwatch%3Fq%3D1")
        status, _, body = self.request("GET", "/echo", headers={"Cookie": "session=ok"})
        self.assertEqual((status, body), (200, b"GET /echo "))

    def test_range_and_connection_close_responses_are_streamed(self) -> None:
        status, headers, body = self.request("GET", "/range", headers={"Range": "bytes=0-3"})
        self.assertEqual((status, body), (206, b"data"))
        self.assertEqual(self.header(headers, "Content-Range"), "bytes 0-3/10")
        status, headers, body = self.request("GET", "/close")
        self.assertEqual((status, body), (200, b"close-delimited"))
        self.assertEqual(self.header(headers, "Connection"), "close")

    def test_ambiguous_upstream_framing_is_rejected_or_normalized(self) -> None:
        status, headers, body = self.request("GET", "/duplicate-length")
        self.assertEqual(status, 502)
        self.assertIn(b"framing", body)
        self.assertEqual(self.header(headers, "Connection"), "close")
        status, headers, body = self.request("GET", "/chunked-and-length")
        self.assertEqual((status, body), (200, b"test"))
        self.assertIsNone(self.header(headers, "Content-Length"))
        self.assertIsNone(self.header(headers, "Transfer-Encoding"))
        self.assertEqual(self.header(headers, "Connection"), "close")

    def test_connection_nominated_and_server_headers_are_removed(self) -> None:
        status, headers, body = self.request("GET", "/headers")
        self.assertEqual((status, body), (200, b"ok"))
        self.assertIsNone(self.header(headers, "X-Remove"))
        self.assertEqual(self.header(headers, "X-Keep"), "good")
        self.assertIsNone(self.header(headers, "Server"))
        for name, expected in {
            "Referrer-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "SAMEORIGIN",
            "Permissions-Policy": "interest-cohort=(), browsing-topics=()",
        }.items():
            values = [value for key, value in headers if key.lower() == name.lower()]
            self.assertEqual(values, [expected], name)

    def test_body_limit_and_chunked_requests_fail_before_upstream(self) -> None:
        limited = self.start_router(max_body_bytes=4)
        before = sum(path.startswith("/echo") for _, path in UpstreamHandler.requests)
        status, _, _ = self.request("POST", "/echo", body=b"12345", router=limited)
        self.assertEqual(status, 413)
        connection = http.client.HTTPConnection("127.0.0.1", self.router.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("POST", "/echo", body=iter([b"x"]), encode_chunked=True)
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 411)
        # Authentication subrequests are allowed; the rejected bodies never reach /echo.
        self.assertEqual(sum(path.startswith("/echo") for _, path in UpstreamHandler.requests), before)

    def test_duplicate_content_lengths_are_rejected(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.router.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.putrequest("POST", "/echo")
        connection.putheader("Content-Length", "1")
        connection.putheader("Content-Length", "1")
        connection.endheaders(b"x")
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 400)

    def test_router_responses_with_unread_body_framing_close_the_connection(self) -> None:
        embedded_request = b"GET /api/p/health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"
        for target, auth_required, expected_status in (
            ("/echo", True, 401),
            ("/y/app.js", False, 200),
        ):
            with self.subTest(target=target):
                UpstreamHandler.auth_required = auth_required
                UpstreamHandler.requests = []
                head = (
                    f"GET {target} HTTP/1.1\r\n"
                    f"Host: 127.0.0.1:{self.router.server_port}\r\n"
                    f"Content-Length: {len(embedded_request)}\r\n"
                    "Connection: keep-alive\r\n\r\n"
                ).encode("ascii")
                with socket.create_connection(("127.0.0.1", self.router.server_port), timeout=5) as connection:
                    connection.settimeout(5)
                    connection.sendall(head + embedded_request)
                    chunks = []
                    while True:
                        chunk = connection.recv(65536)
                        if not chunk:
                            break
                        chunks.append(chunk)
                response = b"".join(chunks)
                self.assertTrue(response.startswith(f"HTTP/1.1 {expected_status} ".encode()), response)
                self.assertIn(b"\r\nConnection: close\r\n", response)
                self.assertEqual(response.count(b"HTTP/1.1 "), 1, response)
                self.assertNotIn(b'{"ok":true}', response)
                self.assertNotIn("/api/p/health", [path for _, path in UpstreamHandler.requests])

    def test_unavailable_upstream_returns_502(self) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            unused_port = sock.getsockname()[1]
        router = self.start_router(upstream=f"http://127.0.0.1:{unused_port}", timeout_seconds=1)
        status, _, body = self.request("GET", "/echo", router=router)
        self.assertEqual(status, 502)
        self.assertIn(b"unavailable", body)


if __name__ == "__main__":
    unittest.main()
