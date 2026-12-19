from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from atlas_ext import SCHEMA_VERSION
from atlas_ext.actions import assert_installable
from atlas_ext.errors import AtlasExtensionError
from atlas_ext.install import install_manifest
from atlas_ext.validation import load_json, load_schemas, validate_manifest
from tests.support import REPO_ROOT, make_roots


class TubeHausPackageTests(unittest.TestCase):
    PHRASE = "INSTALL UNVERIFIED TUBEHAUS ON WINDOWS"

    @classmethod
    def setUpClass(cls) -> None:
        cls.path = REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"
        cls.manifest = load_json(cls.path)
        cls.schema, _ = load_schemas(REPO_ROOT)

    def test_real_package_is_installable_but_explicitly_unverified(self) -> None:
        issues = validate_manifest(self.manifest, manifest_path=self.path, schema=self.schema, check_local_files=True)
        self.assertEqual(issues, [])
        self.assertEqual(self.manifest["schemaVersion"], SCHEMA_VERSION)
        self.assertEqual(self.manifest["status"], "installable")
        platform = self.manifest["platforms"][0]
        self.assertEqual(platform["support"], "unverified")
        self.assertEqual(platform["verification"], "not-run")
        self.assertTrue(all(action["enabled"] for action in self.manifest["actions"].values()))
        self.assertTrue(all(process["enabled"] for process in self.manifest["actions"]["start"]["processes"]))
        self.assertEqual(self.manifest["security"]["trustReview"]["status"], "proposed")
        self.assertEqual(self.manifest["security"]["trustReview"]["reviewers"], [])
        self.assertTrue(all(package["reviewStatus"] == "proposed" for package in self.manifest["packageFiles"]))
        for phrase in (None, "wrong"):
            with self.subTest(phrase=phrase), self.assertRaises(AtlasExtensionError) as caught:
                assert_installable(self.manifest, "windows", "x64", unverified_confirmation=phrase)
            self.assertEqual(caught.exception.code, "UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED")
        assert_installable(self.manifest, "windows", "x64", unverified_confirmation=self.PHRASE)

    def test_real_install_is_refused_without_acknowledgement_before_transport_or_writes(self) -> None:
        for phrase in (None, "wrong"):
            called = False
            def transport(artifact, destination) -> None:
                nonlocal called
                called = True
            with self.subTest(phrase=phrase), tempfile.TemporaryDirectory() as temporary:
                roots = make_roots(Path(temporary))
                with self.assertRaises(AtlasExtensionError) as caught:
                    install_manifest(
                        self.manifest, manifest_path=self.path, schema=self.schema, roots=roots,
                        os_name="windows", architecture="x64", transport=transport,
                        unverified_confirmation=phrase,
                    )
                self.assertEqual(caught.exception.code, "UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED")
                self.assertFalse(called)
                self.assertFalse(any(path.exists() for path in roots.values()))

    def test_acknowledgement_does_not_bypass_hashes_or_blocked_platforms(self) -> None:
        artifact_changed = copy.deepcopy(self.manifest)
        artifact = next(item for item in artifact_changed["artifacts"] if item["id"] == "python-windows-x64")
        artifact["verification"].update(status="publisher-reported", method="publisher-metadata")
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(artifact_changed, "windows", "x64", unverified_confirmation=self.PHRASE)
        self.assertEqual(caught.exception.code, "ARTIFACT_NOT_VERIFIED")
        for support, verification in (("blocked", "blocked"), ("unverified", "failed")):
            changed = copy.deepcopy(self.manifest)
            changed["platforms"][0].update(support=support, verification=verification)
            with self.subTest(support=support, verification=verification), self.assertRaises(AtlasExtensionError) as caught:
                assert_installable(changed, "windows", "x64", unverified_confirmation=self.PHRASE)
            self.assertEqual(caught.exception.code, "PLATFORM_NOT_VERIFIED")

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
            {"tubehaus-source-v2-10-0", "python-windows-x64", "yt-dlp-wheel", "bgutil-wheel", "bgutil-source-v2-0-2"},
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

    def test_reduced_core_transaction_excludes_optional_helpers_and_requires_acknowledgement(self) -> None:
        for action_name in ("install", "update"):
            action = self.manifest["actions"][action_name]
            self.assertEqual(action["artifactIds"], ["tubehaus-source-v2-10-0", "python-windows-x64"])
            self.assertEqual(
                action["packageFileIds"],
                ["tubehaus-agpl-license", "native-windows-adaptation", "native-loopback-router"],
            )
            self.assertTrue(action["enabled"])
        processes = self.manifest["actions"]["start"]["processes"]
        self.assertEqual({process["id"] for process in processes}, {"tubehaus-server", "native-router"})
        self.assertTrue(all(process["enabled"] for process in processes))
        values = self.manifest["actions"]["configure"]["values"]
        for name in ("HT_WARP_CLI", "HT_YTDLP", "HT_FFMPEG", "HT_LIVECC_ALT", "HT_JS", "HT_DENO"):
            self.assertEqual(values[name], "", name)
        for name in ("HT_YTDLP_ENABLED", "HT_OFFLINE_SAVE", "HT_AUTO_SAVE", "HT_LIVE_CAPTIONS", "HT_EJS"):
            self.assertEqual(values[name], "0", name)
        self.assertEqual(values["ATLAS_ROUTER_BIND"], "127.0.0.1")
        self.assertEqual(values["ATLAS_ROUTER_PORT"], "8086")
        self.assertEqual(values["ATLAS_ROUTER_UPSTREAM"], "http://127.0.0.1:3010")
        self.assertEqual(values["HT_PUBLIC_URL"], "http://127.0.0.1:8086")
        self.assertEqual(self.manifest["actions"]["healthCheck"]["url"], "http://127.0.0.1:8086/api/p/health")
        web_port = next(port for port in self.manifest["ports"] if port["name"] == "web-reverse-proxy")
        self.assertEqual(web_port["port"], 8086)
        self.assertEqual(web_port["host"], "127.0.0.1")

    def test_environment_declarations_match_the_process_configuration(self) -> None:
        values = self.manifest["actions"]["configure"]["values"]
        variables = {item["name"]: item for item in self.manifest["environment"]["variables"]}
        self.assertEqual(set(variables), set(values) | set(self.manifest["environment"]["secrets"]))
        for name, value in values.items():
            self.assertEqual(variables[name]["value"], value, name)
            self.assertFalse(variables[name]["secret"], name)
        processes = {item["id"]: item for item in self.manifest["actions"]["start"]["processes"]}
        server_env = processes["tubehaus-server"]["env"]
        self.assertFalse(any(name.startswith("ATLAS_ROUTER_") for name in server_env))
        for name, value in server_env.items():
            if not isinstance(value, dict):
                self.assertEqual(value, values[name], name)
        router_env = processes["native-router"]["env"]
        for name, value in router_env.items():
            if name != "NO_COLOR":
                self.assertEqual(value, values[name], name)

    def test_windows_smoke_result_is_explicitly_not_run(self) -> None:
        result = load_json(REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "windows-smoke-not-run.json")
        self.assertEqual(result["status"], "not-run")
        self.assertFalse(result["passed"])
        self.assertFalse(result["cleanMachine"])
        self.assertIsNone(result["completedAt"])
        ci = load_json(REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "windows-ci-install-run.json")
        self.assertTrue(ci["passed"])
        self.assertTrue(ci["actualWindowsExecution"])
        self.assertFalse(ci["cleanMachine"])
        self.assertFalse(ci["userPhysicalMachineAccess"])
        self.assertFalse(ci["supportPromoted"])
        self.assertEqual(ci["windows10Acceptance"], "not-run")
        self.assertEqual(ci["windows11Acceptance"], "not-run")
        report = load_json(REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "windows-port-8080-user-report.json")
        self.assertFalse(report["agentAccessedMachine"])
        self.assertEqual(report["result"], "failed")
        self.assertEqual(report["port"], 8080)
        self.assertEqual(report["osError"], "WinError 10013")
        self.assertEqual(report["requestedChange"], "Use port 8086 for now")


if __name__ == "__main__":
    unittest.main()
