from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from atlas_ext.errors import AtlasExtensionError
from atlas_ext.lifecycle import health_check, stop_process_tree, uninstall_program
from atlas_ext.paths import validate_roots
from tests.support import load_example, make_roots


class HealthTests(unittest.TestCase):
    def run_server(self, body: bytes, status: int = 200, content_length: int | None = None):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass
            def do_GET(self) -> None:
                self.send_response(status)
                self.send_header("Content-Length", str(len(body) if content_length is None else content_length))
                self.end_headers()
                self.wfile.write(body)
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/health"

    def action(self, url: str) -> dict:
        return {
            "url": url, "timeoutMs": 2000, "maxResponseBytes": 1024,
            "expect": {"field": "ok", "equals": True},
        }

    def test_valid_json_health(self) -> None:
        result = health_check(self.action(self.run_server(b'{"ok":true}')))
        self.assertEqual(result, {"ok": True, "field": "ok", "value": True})

    def test_wrong_missing_and_oversized_responses_fail(self) -> None:
        for body in (b'{"ok":false}', b'{"other":true}', b'{"ok":true} trailing', b'{"ok":true,"ok":false}'):
            with self.subTest(body=body), self.assertRaises(AtlasExtensionError):
                health_check(self.action(self.run_server(body)))
        action = self.action(self.run_server(b'{"ok":true,"padding":"' + b'x' * 2048 + b'"}'))
        action["maxResponseBytes"] = 32
        with self.assertRaises(AtlasExtensionError):
            health_check(action)

    def test_non_loopback_url_is_rejected_without_network(self) -> None:
        for url in ("http://192.0.2.1/health", "http://127.0.0.1:bad/health"):
            with self.subTest(url=url), self.assertRaises(AtlasExtensionError) as caught:
                health_check(self.action(url))
            self.assertEqual(caught.exception.code, "UNSAFE_URL")


class UninstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.roots = validate_roots(make_roots(self.base))
        self.manifest = load_example()
        self.roots["program"].mkdir(parents=True)
        (self.roots["program"] / "program.exe").write_bytes(b"program")
        (self.roots["program"] / "atlas-extension-receipt.json").write_text(json.dumps({
            "format": "atlas-extension-receipt-v1", "id": "demo-extension", "version": "1.0.0",
        }), encoding="utf-8")
        for name in ("data", "cache", "logs"):
            self.roots[name].mkdir(parents=True)
            (self.roots[name] / "user.txt").write_text(name, encoding="utf-8")

    def test_uninstall_preserves_all_user_data_by_default(self) -> None:
        result = uninstall_program(self.manifest, self.roots)
        self.assertFalse(self.roots["program"].exists())
        self.assertEqual(result["removedData"], [])
        for name in ("data", "cache", "logs"):
            self.assertEqual((self.roots[name] / "user.txt").read_text(encoding="utf-8"), name)

    def test_data_delete_requires_exact_phrase(self) -> None:
        for confirmation in (None, "delete", "DELETE DEMO DATA "):
            with self.subTest(confirmation=confirmation), self.assertRaises(AtlasExtensionError) as caught:
                uninstall_program(self.manifest, self.roots, delete_data=True, confirmation=confirmation)
            self.assertEqual(caught.exception.code, "CONFIRMATION_REQUIRED")
            self.assertTrue(self.roots["program"].exists())
            self.assertTrue((self.roots["data"] / "user.txt").exists())

    def test_exact_phrase_deletes_only_declared_persistent_roots(self) -> None:
        outside = self.base / "outside.txt"
        outside.write_text("keep", encoding="utf-8")
        result = uninstall_program(
            self.manifest, self.roots, delete_data=True, confirmation="DELETE DEMO DATA",
        )
        self.assertFalse(self.roots["program"].exists())
        for name in ("data", "cache", "logs"):
            self.assertFalse(self.roots[name].exists())
        self.assertEqual(outside.read_text(encoding="utf-8"), "keep")
        self.assertEqual(len(result["removedData"]), 3)

    def test_receipt_is_mandatory(self) -> None:
        (self.roots["program"] / "atlas-extension-receipt.json").unlink()
        with self.assertRaises(AtlasExtensionError) as caught:
            uninstall_program(self.manifest, self.roots)
        self.assertEqual(caught.exception.code, "RECEIPT_REQUIRED")
        self.assertTrue((self.roots["program"] / "program.exe").exists())


class StopTests(unittest.TestCase):
    def test_windows_stop_uses_fixed_argv_and_no_shell(self) -> None:
        calls = []
        def runner(command, **kwargs):
            calls.append((command, kwargs))
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        result = stop_process_tree(123, platform="nt", force=True, runner=runner)
        self.assertTrue(result["ok"])
        self.assertEqual(calls[0][0], ["taskkill", "/PID", "123", "/T", "/F"])
        self.assertFalse(calls[0][1]["shell"])

    def test_invalid_pid_nonwindows_and_taskkill_failure(self) -> None:
        for pid in (0, -1, True, 1.5):
            with self.subTest(pid=pid), self.assertRaises(AtlasExtensionError):
                stop_process_tree(pid, platform="nt", runner=lambda *a, **k: None)
        with self.assertRaises(AtlasExtensionError):
            stop_process_tree(123, platform="posix")
        with self.assertRaises(AtlasExtensionError) as caught:
            stop_process_tree(123, platform="nt", runner=lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="denied"))
        self.assertEqual(caught.exception.code, "PROCESS_STOP_FAILED")


if __name__ == "__main__":
    unittest.main()
