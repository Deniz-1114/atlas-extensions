from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from atlas_ext.actions import assert_installable
from atlas_ext.errors import AtlasExtensionError
from atlas_ext.install import install_manifest
from atlas_ext.validation import load_json, load_schemas, validate_manifest
from tests.support import REPO_ROOT, make_roots


class TubeHausPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.path = REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"
        cls.manifest = load_json(cls.path)
        cls.schema, _ = load_schemas(REPO_ROOT)

    def test_real_package_is_valid_blocked_and_inert(self) -> None:
        issues = validate_manifest(self.manifest, manifest_path=self.path, schema=self.schema, check_local_files=True)
        self.assertEqual(issues, [])
        self.assertEqual(self.manifest["status"], "blocked")
        self.assertTrue(all(not action["enabled"] for action in self.manifest["actions"].values()))
        self.assertTrue(all(not process["enabled"] for process in self.manifest["actions"]["start"]["processes"]))
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(self.manifest, "windows", "x64")
        self.assertEqual(caught.exception.code, "EXTENSION_NOT_INSTALLABLE")

    def test_real_install_is_refused_before_transport_or_writes(self) -> None:
        called = False
        def transport(artifact, destination) -> None:
            nonlocal called
            called = True
        with tempfile.TemporaryDirectory() as temporary:
            roots = make_roots(Path(temporary))
            with self.assertRaises(AtlasExtensionError) as caught:
                install_manifest(
                    self.manifest, manifest_path=self.path, schema=self.schema, roots=roots,
                    os_name="windows", architecture="x64", transport=transport,
                )
            self.assertEqual(caught.exception.code, "EXTENSION_NOT_INSTALLABLE")
            self.assertFalse(called)
            self.assertFalse(any(path.exists() for path in roots.values()))

    def test_no_warp_docker_or_compatibility_claim(self) -> None:
        dependency_ids = {item["id"] for item in self.manifest["dependencies"]}
        self.assertNotIn("warp", dependency_ids)
        self.assertNotIn("docker", dependency_ids)
        values = self.manifest["actions"]["configure"]["values"]
        self.assertEqual(values["HT_YT_PROXY"], "")
        self.assertEqual(values["HT_WARP"], "0")
        self.assertEqual(values["HT_WARP_ROTATE"], "0")
        self.assertEqual(values["HT_SABR"], "0")
        self.assertIsNone(self.manifest["compatibility"]["atlas"])
        self.assertIsNone(self.manifest["compatibility"]["starter"])

    def test_only_audit_evidence_is_marked_verified(self) -> None:
        statuses = {item["id"]: item["verification"]["status"] for item in self.manifest["artifacts"]}
        self.assertEqual(
            {key for key, value in statuses.items() if value == "verified"},
            {"tubehaus-source-v2-10-0", "yt-dlp-wheel", "bgutil-wheel", "bgutil-source-v2-0-2"},
        )
        self.assertEqual(
            {key for key, value in statuses.items() if value == "publisher-reported"},
            {"deno-windows-x64", "yt-dlp-windows-exe", "ffmpeg-windows-x64"},
        )

    def test_no_binary_or_android_aar_is_committed_in_package(self) -> None:
        forbidden = {".aar", ".apk", ".exe", ".dll", ".msi", ".ipk", ".zip", ".gz"}
        files = [path for path in (REPO_ROOT / "extensions" / "tubehaus").rglob("*") if path.is_file()]
        self.assertFalse([path for path in files if path.suffix.lower() in forbidden])
        self.assertTrue(all(path.stat().st_size < 1024 * 1024 for path in files))

    def test_windows_smoke_result_is_explicitly_not_run(self) -> None:
        result = load_json(REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "windows-smoke-not-run.json")
        self.assertEqual(result["status"], "not-run")
        self.assertFalse(result["passed"])
        self.assertFalse(result["cleanMachine"])
        self.assertIsNone(result["completedAt"])


if __name__ == "__main__":
    unittest.main()
