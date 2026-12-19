from __future__ import annotations

import hashlib
import http.server
import stat
import tempfile
import threading
import unittest
import zipfile
from contextlib import contextmanager
from unittest import mock
from pathlib import Path
from typing import Iterator

from atlas_ext.artifacts import (
    copy_verified_file, extract_archive, http_fetch, validate_download_url, verify_file,
)
from atlas_ext.errors import AtlasExtensionError
from tests.support import artifact_for, tar_bytes, zip_bytes


@contextmanager
def serve(handler: type[http.server.BaseHTTPRequestHandler]) -> Iterator[str]:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class QuietHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


class DownloadTests(unittest.TestCase):
    def test_url_allowlist_and_https_are_enforced(self) -> None:
        validate_download_url("https://example.test/a.zip", {"example.test"})
        for url, hosts in (
            ("http://example.test/a", {"example.test"}),
            ("https://other.test/a", {"example.test"}),
            ("https://user:pass@example.test/a", {"example.test"}),
            ("https://example.test/a#fragment", {"example.test"}),
        ):
            with self.subTest(url=url), self.assertRaises(AtlasExtensionError):
                validate_download_url(url, hosts)

    def test_successful_download_survives_and_verifies(self) -> None:
        payload = b"verified payload"
        class Handler(QuietHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        with serve(Handler) as base, tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "artifact.bin"
            artifact = artifact_for(payload, fmt="file")
            artifact["url"] = base + "/artifact"
            artifact["allowedHosts"] = ["127.0.0.1"]
            http_fetch(artifact, destination, allow_insecure_loopback=True)
            self.assertEqual(destination.read_bytes(), payload)
            result = verify_file(destination, artifact)
            self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())

    def test_preexisting_file_is_never_deleted_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "artifact.bin"
            destination.write_bytes(b"keep me")
            artifact = artifact_for(b"new", fmt="file")
            with self.assertRaises(AtlasExtensionError) as caught:
                http_fetch(artifact, destination)
            self.assertEqual(caught.exception.code, "DOWNLOAD_FAILED")
            self.assertEqual(destination.read_bytes(), b"keep me")

    def test_truncated_download_is_an_error_and_is_cleaned_up(self) -> None:
        class Handler(QuietHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b"short")
                self.close_connection = True
        with serve(Handler) as base, tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "artifact.bin"
            artifact = artifact_for(b"short", fmt="file")
            artifact["url"] = base + "/truncated"
            artifact["allowedHosts"] = ["127.0.0.1"]
            artifact["size"] = None
            artifact["maxExtractedBytes"] = 1000
            with self.assertRaises(AtlasExtensionError):
                http_fetch(artifact, destination, allow_insecure_loopback=True)
            self.assertFalse(destination.exists())

    def test_redirect_to_unapproved_host_is_rejected(self) -> None:
        class Handler(QuietHandler):
            def do_GET(self) -> None:
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{self.server.server_port}/payload")
                self.end_headers()
        with serve(Handler) as base, tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "artifact.bin"
            artifact = artifact_for(b"payload", fmt="file")
            artifact["url"] = base + "/redirect"
            artifact["allowedHosts"] = ["127.0.0.1"]
            with self.assertRaises(AtlasExtensionError) as caught:
                http_fetch(artifact, destination, allow_insecure_loopback=True)
            self.assertEqual(caught.exception.code, "UNSAFE_URL")
            self.assertFalse(destination.exists())

    def test_announced_oversize_is_rejected_before_creating_file(self) -> None:
        class Handler(QuietHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", "1001")
                self.end_headers()
        with serve(Handler) as base, tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "artifact.bin"
            artifact = artifact_for(b"x", fmt="file")
            artifact["url"] = base + "/large"
            artifact["allowedHosts"] = ["127.0.0.1"]
            artifact["size"] = None
            artifact["maxExtractedBytes"] = 1000
            with self.assertRaises(AtlasExtensionError) as caught:
                http_fetch(artifact, destination, allow_insecure_loopback=True)
            self.assertEqual(caught.exception.code, "SIZE_MISMATCH")
            self.assertFalse(destination.exists())

    def test_checksum_and_verification_status_are_mandatory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "artifact"
            path.write_bytes(b"actual")
            artifact = artifact_for(b"expect", fmt="file")  # same length, different digest
            with self.assertRaises(AtlasExtensionError) as caught:
                verify_file(path, artifact)
            self.assertEqual(caught.exception.code, "CHECKSUM_MISMATCH")
            artifact = artifact_for(b"actual", fmt="file")
            artifact["verification"]["status"] = "publisher-reported"
            with self.assertRaises(AtlasExtensionError) as caught:
                verify_file(path, artifact)
            self.assertEqual(caught.exception.code, "ARTIFACT_NOT_VERIFIED")


class ExtractionTests(unittest.TestCase):
    def extract(self, payload: bytes, artifact: dict, root: Path, fmt: str = "zip") -> int:
        archive = root / "archive"
        archive.write_bytes(payload)
        return extract_archive(artifact, archive, root / "program")

    def test_valid_zip_strip_and_include(self) -> None:
        payload = zip_bytes({"top/runtime/demo.exe": b"exe", "top/runtime/readme.txt": b"text"})
        artifact = artifact_for(payload)
        artifact.update(destination="out", stripComponents=1, include=["runtime/*.exe"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(self.extract(payload, artifact, root), 1)
            self.assertEqual((root / "program" / "out" / "runtime" / "demo.exe").read_bytes(), b"exe")
            self.assertFalse((root / "program" / "out" / "runtime" / "readme.txt").exists())

    def test_zip_traversal_and_absolute_paths_are_rejected(self) -> None:
        for name in ("../escape", "/absolute", "a\\b", "a/../../escape"):
            payload = zip_bytes({name: b"bad"})
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                with self.assertRaises(AtlasExtensionError):
                    self.extract(payload, artifact_for(payload), Path(temporary))

    def test_windows_name_normalization_cannot_hide_a_backslash(self) -> None:
        payload = zip_bytes({"a\\b": b"bad"})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "archive"
            archive.write_bytes(payload)
            # Simulate ZipInfo's Windows reader behavior on every test host:
            # filename is normalized, while orig_filename retains archive bytes.
            with mock.patch("zipfile.os.sep", "\\"):
                with zipfile.ZipFile(archive) as bundle:
                    member = bundle.infolist()[0]
                    self.assertEqual(member.filename, "a/b")
                    self.assertEqual(member.orig_filename, "a\\b")
                with self.assertRaises(AtlasExtensionError) as caught:
                    extract_archive(artifact_for(payload), archive, root / "program")
                self.assertEqual(caught.exception.code, "UNSAFE_PATH")

    def test_zip_symlink_is_rejected(self) -> None:
        output = __import__("io").BytesIO()
        with zipfile.ZipFile(output, "w") as bundle:
            info = zipfile.ZipInfo("link")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            bundle.writestr(info, b"target")
        payload = output.getvalue()
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(AtlasExtensionError) as caught:
                self.extract(payload, artifact_for(payload), Path(temporary))
            self.assertEqual(caught.exception.code, "UNSAFE_ARCHIVE")

    def test_case_collisions_are_rejected(self) -> None:
        payload = zip_bytes({"Same.txt": b"one", "same.txt": b"two"})
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(AtlasExtensionError) as caught:
                self.extract(payload, artifact_for(payload), Path(temporary))
            self.assertEqual(caught.exception.code, "ARCHIVE_INVALID")

    def test_extraction_budget_is_enforced(self) -> None:
        payload = zip_bytes({"large.bin": b"x" * 2048})
        artifact = artifact_for(payload)
        artifact["maxExtractedBytes"] = 1024
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(AtlasExtensionError) as caught:
                self.extract(payload, artifact, Path(temporary))
            self.assertEqual(caught.exception.code, "ARCHIVE_TOO_LARGE")

    def test_tar_links_are_rejected_and_regular_files_work(self) -> None:
        linked = tar_bytes([("link", b"target", "symlink")])
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(AtlasExtensionError):
                self.extract(linked, artifact_for(linked, fmt="tar.gz"), Path(temporary), fmt="tar.gz")
        regular = tar_bytes([("top/file.txt", b"ok", "file")])
        artifact = artifact_for(regular, fmt="tar.gz")
        artifact["stripComponents"] = 1
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(self.extract(regular, artifact, root, fmt="tar.gz"), 1)
            self.assertEqual((root / "program" / "out" / "file.txt").read_bytes(), b"ok")

    def test_repository_file_copy_checks_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.write_bytes(b"reviewed")
            destination = root / "dest"
            copy_verified_file(source, destination, hashlib.sha256(b"reviewed").hexdigest())
            self.assertEqual(destination.read_bytes(), b"reviewed")
            with self.assertRaises(AtlasExtensionError):
                copy_verified_file(source, root / "other", hashlib.sha256(b"wrong").hexdigest())


if __name__ == "__main__":
    unittest.main()
