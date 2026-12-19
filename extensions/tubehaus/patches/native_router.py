#!/usr/bin/env python3
"""Loopback-only native web router for the reduced TubeHaus Windows candidate.

Original Atlas adaptation code, distributed under AGPL-3.0 with TubeHaus.
It serves the exact upstream web assets and proxies API/media requests to the
TubeHaus Python server. It uses only the Python standard library and never
invokes a shell or another executable.
"""

from __future__ import annotations

import argparse
import email.utils
import http.client
import json
import math
import mimetypes
import os
import re
import urllib.parse
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOOPBACKS = {"127.0.0.1", "::1"}
LOCAL_HOSTS = LOOPBACKS | {"localhost"}
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "transfer-encoding", "upgrade",
}
SECURITY_HEADERS = {
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Permissions-Policy": "interest-cohort=(), browsing-topics=()",
}
MIME_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".wasm": "application/wasm",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
PAGE_EXACT = {"/", "/watch", "/results", "/shorts", "/playlist", "/settings"}
PAGE_PREFIXES = ("/shorts/", "/channel/", "/c/", "/user/", "/@", "/feed/", "/hashtag/")
FEED_API_PREFIXES = ("/feed/channel/", "/feed/playlist/", "/feed/private", "/feed/webhook/")
STATIC_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,254}")
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def _static_parts(candidate: str) -> list[str] | None:
    """Return safe portable asset segments, rejecting Windows path aliases and ADS."""
    if not candidate or len(candidate) > 4096 or candidate.endswith(("/", ".")) or "\\" in candidate or "\x00" in candidate:
        return None
    segments = candidate.split("/")
    if any(
        not STATIC_SEGMENT.fullmatch(segment)
        or segment.endswith(".")
        or segment.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES
        for segment in segments
    ):
        return None
    return segments


class ConfigurationError(ValueError):
    """The router configuration is unsafe or incomplete."""


@dataclass(frozen=True)
class RouterConfig:
    web_root: Path
    upstream: str
    bind: str = "127.0.0.1"
    port: int = 8080
    auth_mode: str = "auto"
    max_body_bytes: int = 64 * 1024 * 1024
    timeout_seconds: float = 60.0

    def validate(self) -> "RouterConfig":
        if self.bind not in LOOPBACKS:
            raise ConfigurationError("The native router refuses every non-loopback bind address")
        if type(self.port) is not int or not 0 <= self.port <= 65535:
            raise ConfigurationError("Invalid router TCP port")
        if self.auth_mode not in {"auto", "accounts", "none"}:
            raise ConfigurationError("Only auto, accounts, and none authentication modes are supported; basic is not implemented")
        if type(self.max_body_bytes) is not int or not 1 <= self.max_body_bytes <= 64 * 1024 * 1024:
            raise ConfigurationError("Invalid router request-body limit")
        if (
            isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, (int, float))
            or not 1 <= self.timeout_seconds <= 300 or not math.isfinite(self.timeout_seconds)
        ):
            raise ConfigurationError("Invalid upstream timeout")
        supplied_root = self.web_root.expanduser()
        if not supplied_root.is_absolute():
            raise ConfigurationError("The web root must be an absolute path")
        if supplied_root.is_symlink():
            raise ConfigurationError("The web root itself must not be a symbolic link")
        root = supplied_root.resolve(strict=True)
        if not root.is_dir() or not (root / "index.html").is_file() or not (root / "y" / "auth.html").is_file():
            raise ConfigurationError("The pinned TubeHaus web root is incomplete")
        parsed = urllib.parse.urlsplit(self.upstream)
        try:
            port = parsed.port
        except ValueError as error:
            raise ConfigurationError("Invalid upstream port") from error
        if (
            parsed.scheme != "http" or (parsed.hostname or "") not in LOOPBACKS
            or not port or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ConfigurationError("Upstream must be a loopback HTTP origin without credentials, query, or base path")
        object.__setattr__(self, "web_root", root)
        return self


class NativeRouterServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def __init__(self, config: RouterConfig):
        self.router_config = config.validate()
        self.address_family = __import__("socket").AF_INET6 if ":" in config.bind else __import__("socket").AF_INET
        super().__init__((config.bind, config.port), RouterHandler)


def _connection_tokens(headers: list[tuple[str, str]]) -> set[str]:
    return {
        token.strip().lower()
        for name, value in headers if name.lower() == "connection"
        for token in value.split(",") if token.strip()
    }


class RouterHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30
    disable_nagle_algorithm = True

    @property
    def config(self) -> RouterConfig:
        return self.server.router_config  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: object) -> None:
        # Request URLs and headers can contain private library data or credentials.
        pass

    def do_GET(self) -> None:
        self._handle()

    def do_HEAD(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_OPTIONS(self) -> None:
        self._handle()

    def _begin(self, status: int) -> None:
        self._response_started = True
        self.send_response_only(status)
        self.send_header("Date", email.utils.formatdate(usegmt=True))
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)

    def _bytes(self, status: int, body: bytes = b"", content_type: str | None = None, headers: dict[str, str] | None = None) -> None:
        # Auth failures, static responses, and errors can precede body consumption.
        # Never let unread bytes become a second request on a persistent connection.
        if self.headers.get("Transfer-Encoding") or self.headers.get_all("Content-Length"):
            self.close_connection = True
        self._begin(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def _json(self, status: int, value: object) -> None:
        self._bytes(
            status, json.dumps(value, separators=(",", ":")).encode("utf-8"),
            "application/json; charset=utf-8", {"Cache-Control": "no-store"},
        )

    def _handle(self) -> None:
        self._response_started = False
        try:
            if not self._valid_host():
                self.close_connection = True
                self._json(400, {"error": "A single loopback Host header is required"})
                return
            path = urllib.parse.urlsplit(self.path).path
            if path == "/robots.txt":
                self._bytes(200, b"User-agent: *\nDisallow: /\n", "text/plain; charset=utf-8")
                return
            if self.config.auth_mode != "none" and self._needs_auth(path) and not self._authenticate():
                return
            if self.command in {"GET", "HEAD"} and self._static(path):
                return
            self._proxy()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except ValueError:
            self.close_connection = True
            if not self._response_started and not self.wfile.closed:
                try:
                    self._json(400, {"error": "Invalid request"})
                except OSError:
                    pass
        except (OSError, http.client.HTTPException, TimeoutError):
            self.close_connection = True
            if not self._response_started and not self.wfile.closed:
                try:
                    self._json(502, {"error": "The TubeHaus upstream is unavailable"})
                except OSError:
                    pass

    def _valid_host(self) -> bool:
        """Accept only this loopback origin, rejecting duplicate hosts and DNS rebinding."""
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1:
            return False
        try:
            parsed = urllib.parse.urlsplit("//" + hosts[0].strip())
            port = parsed.port
        except ValueError:
            return False
        hostname = (parsed.hostname or "").lower().rstrip(".")
        return (
            hostname in LOCAL_HOSTS and not (parsed.username or parsed.password)
            and parsed.path == "" and not parsed.query and not parsed.fragment
            and (port is None or port == self.server.server_port)  # type: ignore[attr-defined]
        )

    def _needs_auth(self, path: str) -> bool:
        return not (
            path in {"/signup", "/login", "/robots.txt", "/api/p/health"}
            or path.startswith("/y/") or path.startswith("/api/p/auth/")
        )

    def _authenticate(self) -> bool:
        status, _, connection = self._upstream_request(
            "GET", "/api/p/auth/check", body=None, auth_check=True,
        )
        connection.close()
        if status in {200, 204}:
            return True
        if status != 401:
            self._json(502, {"error": "The authentication check failed"})
            return False
        accept = self.headers.get("Accept") or ""
        if "text/html" in accept:
            destination = urllib.parse.quote(self.path, safe="")
            self._bytes(302, headers={"Location": "/login?r=" + destination, "Cache-Control": "no-store"})
        else:
            self._json(401, {"error": "Please sign in"})
        return False

    def _static(self, path: str) -> bool:
        relative: str | None = None
        if path in {"/signup", "/login"}:
            relative = "y/auth.html"
        elif path.startswith("/y/"):
            try:
                candidate = urllib.parse.unquote(path[len("/y/"):], errors="strict")
            except UnicodeError:
                candidate = ""
            if _static_parts(candidate) is not None:
                relative = "y/" + candidate
            else:
                self._json(404, {"error": "Not found"})
                return True
        elif self._is_page(path):
            relative = "index.html"
        if relative is None:
            return False
        try:
            root = self.config.web_root
            candidate_path = root / relative
            current = root
            for part in Path(relative).parts:
                current = current / part
                if current.is_symlink():
                    raise FileNotFoundError(relative)
            target = candidate_path.resolve(strict=True)
            target.relative_to(root)
            if not target.is_file():
                raise FileNotFoundError(relative)
            body = target.read_bytes()
        except (OSError, ValueError):
            self._json(404, {"error": "Not found"})
            return True
        content_type = MIME_TYPES.get(target.suffix.lower())
        if content_type is None:
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._bytes(200, body, content_type, {"Cache-Control": "no-cache"})
        return True

    def _is_page(self, path: str) -> bool:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=True)
        accept = self.headers.get("Accept") or ""
        return (
            "text/html" in accept and "classic" not in query
            and not path.startswith(FEED_API_PREFIXES)
            and (path in PAGE_EXACT or path.startswith(PAGE_PREFIXES))
        )

    def _read_body(self) -> bytes | None:
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            self._json(411, {"error": "A Content-Length request body is required"})
            return None
        lengths = self.headers.get_all("Content-Length") or []
        if len(lengths) > 1:
            self.close_connection = True
            self._json(400, {"error": "Multiple Content-Length headers are forbidden"})
            return None
        raw = lengths[0] if lengths else None
        try:
            length = int(raw or "0")
        except ValueError:
            self.close_connection = True
            self._json(400, {"error": "Invalid Content-Length"})
            return None
        if length < 0 or length > self.config.max_body_bytes:
            self.close_connection = True
            self._json(413, {"error": "Request body is too large"})
            return None
        body = self.rfile.read(length) if length else b""
        if len(body) != length:
            self.close_connection = True
            return None
        return body

    def _proxy(self) -> None:
        body = self._read_body()
        if body is None:
            return
        status, response, connection = self._upstream_request(self.command, self.path, body=body)
        if response is None:
            connection.close()
            self._json(502, {"error": "The TubeHaus upstream is unavailable"})
            return
        try:
            headers = response.getheaders()
            connection_tokens = _connection_tokens(headers)
            excluded = (
                HOP_BY_HOP | connection_tokens | {"server", "date"}
                | {name.lower() for name in SECURITY_HEADERS}
            )
            transferred = any(name.lower() == "transfer-encoding" for name, _ in headers)
            lengths = [
                value for name, value in headers
                if name.lower() == "content-length" and "content-length" not in connection_tokens
            ]
            if (
                100 <= status < 200 or len(lengths) > 1
                or any(re.fullmatch(r"[0-9]+", value.strip()) is None for value in lengths)
            ):
                self.close_connection = True
                self._json(502, {"error": "Invalid upstream response framing"})
                return
            self._begin(status)
            has_length = bool(lengths) and not transferred
            for name, value in headers:
                lower = name.lower()
                if lower in excluded or (lower == "content-length" and transferred):
                    continue
                self.send_header(name, value)
            must_close = transferred or (
                not has_length and self.command != "HEAD" and status not in {204, 205, 304}
            )
            if must_close:
                self.close_connection = True
                self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        finally:
            response.close()
            connection.close()

    def _upstream_request(self, method: str, path: str, *, body: bytes | None, auth_check: bool = False):
        parsed = urllib.parse.urlsplit(self.config.upstream)
        connection_class = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
        connection = connection_class(parsed.hostname, parsed.port, timeout=self.config.timeout_seconds)
        request_excluded = HOP_BY_HOP | _connection_tokens(list(self.headers.items())) | {"host", "content-length", "expect"}
        headers = {
            name: value for name, value in self.headers.items()
            if name.lower() not in request_excluded
        }
        original_host = self.headers.get("Host") or ""
        headers["Host"] = original_host
        # This router is the outermost trusted proxy; never trust a supplied forwarding chain.
        headers["X-Forwarded-For"] = self.client_address[0]
        headers["X-Forwarded-Host"] = original_host
        headers["X-Forwarded-Proto"] = "http"
        if auth_check:
            # Authentication checks never forward a request body or content headers.
            headers = {
                name: value for name, value in headers.items()
                if name.lower() in {"host", "cookie", "user-agent", "accept", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto"}
            }
            body = None
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if auth_check:
                with response:
                    response.read(65537)
                    status = response.status
                connection.close()
                return status, None, connection
            return response.status, response, connection
        except Exception:
            connection.close()
            raise


def _environment_config() -> RouterConfig:
    return RouterConfig(
        web_root=Path(os.environ.get("ATLAS_ROUTER_WEB_ROOT", "")),
        upstream=os.environ.get("ATLAS_ROUTER_UPSTREAM", "http://127.0.0.1:3010"),
        bind=os.environ.get("ATLAS_ROUTER_BIND", "127.0.0.1"),
        port=int(os.environ.get("ATLAS_ROUTER_PORT", "8080")),
        auth_mode=os.environ.get("TUBEHAUS_AUTH", "auto") or "auto",
        max_body_bytes=int(os.environ.get("ATLAS_ROUTER_MAX_BODY_BYTES", str(64 * 1024 * 1024))),
        timeout_seconds=float(os.environ.get("ATLAS_ROUTER_TIMEOUT_SECONDS", "60")),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate configuration and exit without listening")
    arguments = parser.parse_args()
    try:
        config = _environment_config().validate()
        if arguments.check:
            print(json.dumps({"ok": True, "bind": config.bind, "port": config.port, "upstream": config.upstream}))
            return 0
        server = NativeRouterServer(config)
    except (ConfigurationError, OSError, ValueError) as error:
        parser.exit(2, f"native router configuration error: {error}\n")
    print(f"TubeHaus native router on http://{config.bind}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
