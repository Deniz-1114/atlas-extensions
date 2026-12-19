from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from atlas_ext.errors import AtlasExtensionError
from atlas_ext.validation import load_json, load_schemas, validate_catalog, validate_manifest
from tests.support import EXAMPLE_PATH, REPO_ROOT, installable_example, load_example, unverified_example


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest_schema, cls.catalog_schema = load_schemas(REPO_ROOT)

    def validate(self, manifest: dict, *, files: bool = False) -> list[str]:
        return validate_manifest(manifest, manifest_path=EXAMPLE_PATH, schema=self.manifest_schema, check_local_files=files)

    def test_example_and_synthetic_installable_fixture(self) -> None:
        self.assertEqual(self.validate(load_example()), [])
        self.assertEqual(self.validate(installable_example(b"payload")), [])

    def test_unverified_policy_enforces_its_acknowledgement_choice(self) -> None:
        manifest = unverified_example()
        policy = manifest["unverifiedInstallation"]
        self.assertEqual(self.validate(manifest), [])
        policy["acknowledgementRequired"] = False
        policy.pop("confirmationPhrase")
        self.assertEqual(self.validate(manifest), [])
        policy["confirmationPhrase"] = "INSTALL SYNTHETIC UNVERIFIED"
        self.assertTrue(any("must omit confirmationPhrase" in issue for issue in self.validate(manifest)))
        policy["acknowledgementRequired"] = True
        policy.pop("confirmationPhrase")
        self.assertTrue(any("requires confirmationPhrase" in issue for issue in self.validate(manifest)))
        del policy["acknowledgementRequired"]
        self.assertTrue(any("requires confirmationPhrase" in issue for issue in self.validate(manifest)))

    def test_schema_rejects_unknown_property(self) -> None:
        manifest = load_example()
        manifest["unexpected"] = True
        self.assertTrue(self.validate(manifest))

    def test_blocked_manifest_must_be_inert(self) -> None:
        manifest = load_example()
        manifest["actions"]["start"]["enabled"] = True
        issues = self.validate(manifest)
        self.assertTrue(any("inert" in issue for issue in issues))

    def test_exact_pins_and_https_are_semantically_checked(self) -> None:
        manifest = load_example()
        manifest["dependencies"][0]["version"] = "latest"
        manifest["upstream"]["url"] = "https://user:pass@example.test/project"
        issues = self.validate(manifest)
        self.assertTrue(any("exact pin" in issue for issue in issues))
        self.assertTrue(any("credentials" in issue for issue in issues))

    def test_artifact_version_must_match_dependency(self) -> None:
        manifest = load_example()
        manifest["artifacts"][0]["version"] = "1.0.1"
        self.assertTrue(any("must exactly match" in issue for issue in self.validate(manifest)))

    def test_health_and_proxy_ports_must_be_declared(self) -> None:
        manifest = load_example()
        manifest["actions"]["healthCheck"]["url"] = "http://127.0.0.1:9998/health"
        self.assertTrue(any("port is not declared" in issue for issue in self.validate(manifest)))

    def test_supported_platform_requires_passed_evidence(self) -> None:
        manifest = load_example()
        manifest["status"] = "installable"
        manifest["platforms"][0]["support"] = "supported"
        issues = self.validate(manifest)
        self.assertTrue(any("supported requires" in issue for issue in issues))

    def test_duplicate_uninstall_paths_are_rejected(self) -> None:
        manifest = load_example()
        manifest["actions"]["uninstall"]["dataRemoval"]["paths"].append("${data}")
        self.assertTrue(any("duplicate persistent path" in issue for issue in self.validate(manifest)))

    def test_program_cannot_be_persistent_data(self) -> None:
        manifest = load_example()
        manifest["persistence"]["locations"].append({
            "name": "program", "path": "${program}", "preserveOnUninstall": False, "description": "bad",
        })
        self.assertTrue(any("cannot be declared" in issue for issue in self.validate(manifest)))

    @unittest.skipIf(os.name == "nt", "Creating symlinks requires additional Windows privilege")
    def test_package_file_symlink_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root.parent / f"{root.name}-outside.txt"
            outside.write_bytes(b"outside")
            self.addCleanup(outside.unlink, missing_ok=True)
            (root / "linked.txt").symlink_to(outside)
            manifest = load_example()
            manifest["packageFiles"].append({
                "id": "linked-package", "path": "linked.txt", "destination": "linked.txt",
                "sha256": hashlib.sha256(b"outside").hexdigest(), "license": "MIT",
                "reviewStatus": "proposed", "notes": "Synthetic symlink test.",
            })
            issues = validate_manifest(
                manifest, manifest_path=root / "manifest.json",
                schema=self.manifest_schema, check_local_files=True,
            )
            self.assertTrue(any("symbolic link" in issue for issue in issues), issues)

    def test_duplicate_json_keys_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "duplicate.json"
            path.write_text('{"id":"one","id":"two"}', encoding="utf-8")
            with self.assertRaises(AtlasExtensionError) as caught:
                load_json(path)
            self.assertEqual(caught.exception.code, "DUPLICATE_JSON_KEY")

    def test_non_object_and_nonfinite_json_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "bad.json"
            path.write_text('{"value":NaN}', encoding="utf-8")
            with self.assertRaises(AtlasExtensionError):
                load_json(path)

    def test_real_catalog_if_present(self) -> None:
        catalog_path = REPO_ROOT / "catalog.json"
        if not catalog_path.exists():
            self.skipTest("catalog has not been generated yet")
        catalog = load_json(catalog_path)
        issues = validate_catalog(
            catalog, repo_root=REPO_ROOT, catalog_schema=self.catalog_schema,
            manifest_schema=self.manifest_schema, check_local_files=True,
        )
        self.assertEqual(issues, [])

    def test_catalog_hash_and_metadata_mismatches_are_caught(self) -> None:
        catalog_path = REPO_ROOT / "catalog.json"
        if not catalog_path.exists():
            self.skipTest("catalog has not been generated yet")
        original = load_json(catalog_path)
        changed = copy.deepcopy(original)
        changed["extensions"][0]["manifestSha256"] = "0" * 64
        changed["extensions"][0]["name"] = "Wrong name"
        issues = validate_catalog(
            changed, repo_root=REPO_ROOT, catalog_schema=self.catalog_schema,
            manifest_schema=self.manifest_schema, check_local_files=True,
        )
        self.assertTrue(any("manifestSha256" in issue for issue in issues))
        self.assertTrue(any("name differs" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
