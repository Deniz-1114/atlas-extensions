from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from atlas_ext.actions import assert_installable, plan_start, plan_stop, render_process_action
from atlas_ext.config import environment_config_bytes, render_configuration
from atlas_ext.errors import AtlasExtensionError
from atlas_ext.paths import validate_roots
from tests.support import installable_example, load_example, make_roots, unverified_example


class ActionAndConfigTests(unittest.TestCase):
    def test_blocked_example_is_valid_but_not_installable(self) -> None:
        manifest = load_example()
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(manifest, "windows", "x64")
        self.assertEqual(caught.exception.code, "EXTENSION_NOT_INSTALLABLE")

    def test_synthetic_installable_fixture_passes_gate(self) -> None:
        manifest = installable_example()
        assert_installable(manifest, "windows", "x64")
        with self.assertRaises(AtlasExtensionError):
            assert_installable(manifest, "linux", "x64")

    def test_unverified_install_requires_exact_acknowledgement(self) -> None:
        manifest = unverified_example()
        for phrase in (None, "wrong"):
            with self.subTest(phrase=phrase), self.assertRaises(AtlasExtensionError) as caught:
                assert_installable(manifest, "windows", "x64", unverified_confirmation=phrase)
            self.assertEqual(caught.exception.code, "UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED")
        assert_installable(
            manifest, "windows", "x64",
            unverified_confirmation="INSTALL SYNTHETIC UNVERIFIED",
        )

    def test_explicit_owner_opt_in_can_omit_typed_acknowledgement(self) -> None:
        manifest = unverified_example()
        policy = manifest["unverifiedInstallation"]
        policy["acknowledgementRequired"] = False
        policy.pop("confirmationPhrase")
        assert_installable(manifest, "windows", "x64")

    def test_unverified_acknowledgement_never_bypasses_artifact_hashes(self) -> None:
        manifest = unverified_example()
        manifest["artifacts"][0]["verification"].update(status="publisher-reported", method="publisher-metadata")
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(
                manifest, "windows", "x64",
                unverified_confirmation="INSTALL SYNTHETIC UNVERIFIED",
            )
        self.assertEqual(caught.exception.code, "ARTIFACT_NOT_VERIFIED")

    def test_blocked_or_failed_platform_cannot_use_unverified_policy(self) -> None:
        for support, verification in (("blocked", "blocked"), ("unverified", "failed")):
            for acknowledgement_required in (True, False):
                manifest = unverified_example()
                manifest["platforms"][0].update(support=support, verification=verification)
                policy = manifest["unverifiedInstallation"]
                policy["acknowledgementRequired"] = acknowledgement_required
                phrase = "INSTALL SYNTHETIC UNVERIFIED" if acknowledgement_required else None
                if not acknowledgement_required:
                    policy.pop("confirmationPhrase")
                with self.subTest(
                    support=support, verification=verification,
                    acknowledgementRequired=acknowledgement_required,
                ), self.assertRaises(AtlasExtensionError) as caught:
                    assert_installable(
                        manifest, "windows", "x64", unverified_confirmation=phrase,
                    )
                self.assertEqual(caught.exception.code, "PLATFORM_NOT_VERIFIED")

    def test_publisher_hash_does_not_pass_install_gate(self) -> None:
        manifest = installable_example()
        artifact = manifest["artifacts"][0]
        artifact["verification"]["status"] = "publisher-reported"
        artifact["verification"]["method"] = "publisher-metadata"
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(manifest, "windows", "x64")
        self.assertEqual(caught.exception.code, "ARTIFACT_NOT_VERIFIED")

    def test_selected_optional_dependency_must_also_be_verified(self) -> None:
        manifest = installable_example()
        manifest["dependencies"][0]["required"] = False
        manifest["dependencies"][0]["status"] = "unverified"
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(manifest, "windows", "x64")
        self.assertEqual(caught.exception.code, "DEPENDENCY_NOT_VERIFIED")

    def test_required_dependency_artifact_cannot_be_omitted(self) -> None:
        manifest = installable_example()
        manifest["actions"]["update"]["artifactIds"] = []
        with self.assertRaises(AtlasExtensionError) as caught:
            assert_installable(manifest, "windows", "x64")
        self.assertEqual(caught.exception.code, "DEPENDENCY_ARTIFACT_MISSING")

    def test_other_target_artifact_does_not_block_this_target(self) -> None:
        manifest = installable_example()
        manifest["platforms"].append({
            "os": "linux", "architecture": "x64", "versions": ["12"],
            "support": "unverified", "verification": "not-run", "evidence": [],
            "notes": "Synthetic non-target fixture only.",
        })
        other_artifact = copy.deepcopy(manifest["artifacts"][0])
        other_artifact.update({
            "id": "demo-runtime-linux-x64", "dependencyId": "demo-runtime-linux",
            "platforms": ["linux-x64"], "sha256": None,
            "verification": {"status": "unverified", "method": None, "checkedAt": None, "evidence": []},
        })
        other_dependency = copy.deepcopy(manifest["dependencies"][0])
        other_dependency.update({
            "id": "demo-runtime-linux", "required": False, "status": "unverified",
            "artifacts": [other_artifact["id"]], "evidence": [],
        })
        manifest["artifacts"].append(other_artifact)
        manifest["dependencies"].append(other_dependency)
        for name in ("install", "update"):
            manifest["actions"][name]["artifactIds"].append(other_artifact["id"])
        assert_installable(manifest, "windows", "x64")

    def test_process_plan_uses_argv_no_shell_and_target_windows_job(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = validate_roots(make_roots(Path(temporary)))
            roots["program"].mkdir(parents=True)
            executable = roots["program"] / "runtime" / "demo.exe"
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b"test")
            manifest = installable_example()
            manifest["actions"]["start"]["processes"][0]["args"] = ["--literal", "; calc", "${data}/a path"]
            plans = plan_start(manifest, roots, os_name="windows", architecture="x64", allow_unresolved_secrets=True)
            self.assertFalse(plans[0]["shell"])
            self.assertTrue(plans[0]["windowsJobObjectRequired"])
            self.assertIn("; calc", plans[0]["argv"])
            self.assertNotIn("; calc", plans[0]["argv"][0])
            self.assertEqual(plan_stop(manifest, os_name="windows", architecture="x64")["method"], "starter-job-object")

    def test_secret_is_a_reference_until_starter_supplies_it(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = validate_roots(make_roots(Path(temporary)))
            manifest = load_example()
            variable = {"name": "DEMO_TOKEN", "value": None, "required": True, "secret": True, "description": "test"}
            manifest["environment"]["variables"].append(variable)
            manifest["environment"]["secrets"].append("DEMO_TOKEN")
            process = manifest["actions"]["start"]["processes"][0]
            process["env"]["DEMO_TOKEN"] = {"secret": "DEMO_TOKEN"}
            plan = render_process_action(process, manifest, roots, group="demo", allow_unresolved_secrets=True)
            self.assertEqual(plan["env"]["DEMO_TOKEN"], {"secret": "DEMO_TOKEN"})
            plan = render_process_action(process, manifest, roots, group="demo", secrets={"DEMO_TOKEN": "in-memory"})
            self.assertEqual(plan["env"]["DEMO_TOKEN"], "in-memory")
            with self.assertRaises(AtlasExtensionError) as caught:
                render_process_action(process, manifest, roots, group="demo", secrets={"DEMO_TOKEN": "a\x00b"})
            self.assertEqual(caught.exception.code, "UNSAFE_VALUE")
            with self.assertRaises(AtlasExtensionError):
                render_process_action(process, manifest, roots, group="demo")

    def test_optional_secret_is_omitted_when_not_supplied(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = validate_roots(make_roots(Path(temporary)))
            manifest = load_example()
            manifest["environment"]["variables"].append({
                "name": "DEMO_TOKEN", "value": None, "required": False, "secret": True, "description": "optional test secret",
            })
            manifest["environment"]["secrets"].append("DEMO_TOKEN")
            process = manifest["actions"]["start"]["processes"][0]
            process["env"]["DEMO_TOKEN"] = {"secret": "DEMO_TOKEN"}
            plan = render_process_action(process, manifest, roots, group="demo", secrets={})
            self.assertNotIn("DEMO_TOKEN", plan["env"])

    def test_configuration_is_json_and_never_contains_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = validate_roots(make_roots(Path(temporary)))
            manifest = load_example()
            path, data = environment_config_bytes(manifest["actions"]["configure"], manifest, roots)
            document = json.loads(data)
            self.assertEqual(path, roots["data"] / "config" / "environment.json")
            self.assertEqual(document["format"], "starter-environment-json-v1")
            self.assertNotIn("shell", data.decode())
            manifest["environment"]["secrets"].append("DEMO_MODE")
            with self.assertRaises(AtlasExtensionError):
                render_configuration({"DEMO_MODE": "x"}, roots, secret_names={"DEMO_MODE"})

    def test_newlines_and_unknown_templates_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = validate_roots(make_roots(Path(temporary)))
            for value in ("a\nb", "${unknown}", "a\x00b"):
                with self.subTest(value=value), self.assertRaises(AtlasExtensionError):
                    render_configuration({"DEMO_MODE": value}, roots)


if __name__ == "__main__":
    unittest.main()
