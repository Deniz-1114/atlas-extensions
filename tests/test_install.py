from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from atlas_ext.errors import AtlasExtensionError
from atlas_ext.install import apply_source_adaptation, install_manifest
from atlas_ext.paths import validate_roots
from atlas_ext.validation import load_schemas
from tests.support import COMMIT, REPO_ROOT, installable_example, load_example, make_roots, unverified_example, zip_bytes


class InstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema, _ = load_schemas(REPO_ROOT)

    def test_blocked_install_fails_before_transport_or_writes(self) -> None:
        called = False
        def transport(artifact, destination) -> None:
            nonlocal called
            called = True
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = make_roots(base)
            with self.assertRaises(AtlasExtensionError) as caught:
                install_manifest(
                    load_example(), manifest_path=REPO_ROOT / "docs" / "examples" / "minimal.manifest.json",
                    schema=self.schema, roots=roots, os_name="windows", architecture="x64", transport=transport,
                )
            self.assertEqual(caught.exception.code, "EXTENSION_NOT_INSTALLABLE")
            self.assertFalse(called)
            self.assertFalse(any(path.exists() for path in roots.values()))

    def test_unverified_install_receipt_records_acknowledged_mode(self) -> None:
        payload = zip_bytes({"demo.exe": b"exe"})
        manifest = unverified_example(payload)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            receipt = install_manifest(
                manifest, manifest_path=path, schema=self.schema, roots=roots,
                os_name="windows", architecture="x64",
                transport=lambda artifact, destination: destination.write_bytes(payload),
                unverified_confirmation="INSTALL SYNTHETIC UNVERIFIED",
            )
            self.assertEqual(receipt["installationMode"], "unverified-acknowledged")
            self.assertEqual(receipt["platformSupport"], "unverified")
            self.assertEqual(receipt["platformVerification"], "not-run")
            self.assertEqual(receipt["trustReviewStatus"], "proposed")
            saved = json.loads((roots["program"] / "atlas-extension-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["installationMode"], "unverified-acknowledged")

    def test_owner_opt_in_update_accepts_prior_acknowledged_receipt_and_preserves_data(self) -> None:
        payload = zip_bytes({"demo.exe": b"exe"})
        manifest = unverified_example(payload)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            roots["data"].mkdir(parents=True)
            sentinel = roots["data"] / "user.txt"
            sentinel.write_text("keep", encoding="utf-8")
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            first = install_manifest(
                manifest, manifest_path=path, schema=self.schema, roots=roots,
                os_name="windows", architecture="x64",
                transport=lambda artifact, destination: destination.write_bytes(payload),
                unverified_confirmation="INSTALL SYNTHETIC UNVERIFIED",
            )
            self.assertEqual(first["installationMode"], "unverified-acknowledged")

            policy = manifest["unverifiedInstallation"]
            policy["acknowledgementRequired"] = False
            policy.pop("confirmationPhrase")
            manifest["version"] = "1.0.1"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            updated = install_manifest(
                manifest, manifest_path=path, schema=self.schema, roots=roots,
                os_name="windows", architecture="x64", updating=True,
                transport=lambda artifact, destination: destination.write_bytes(payload),
            )
            self.assertEqual(updated["installationMode"], "unverified-owner-opt-in")
            self.assertEqual(updated["operation"], "update")
            self.assertEqual(updated["version"], "1.0.1")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_verified_receipt_mode_ignores_unnecessary_acknowledgement(self) -> None:
        payload = zip_bytes({"demo.exe": b"exe"})
        manifest = installable_example(payload)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            receipt = install_manifest(
                manifest, manifest_path=path, schema=self.schema, roots=roots,
                os_name="windows", architecture="x64",
                transport=lambda artifact, destination: destination.write_bytes(payload),
                unverified_confirmation="not required for this reviewed target",
            )
            self.assertEqual(receipt["installationMode"], "verified")
            self.assertEqual(receipt["platformSupport"], "supported")
            self.assertEqual(receipt["platformVerification"], "passed")
            self.assertEqual(receipt["trustReviewStatus"], "reviewed")

    def test_install_and_update_are_transactional_and_preserve_data(self) -> None:
        first = zip_bytes({"demo.exe": b"first"})
        second = zip_bytes({"demo.exe": b"second"})
        manifest = installable_example(first)
        manifest["artifacts"][0]["destination"] = "runtime"
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            roots["data"].mkdir(parents=True)
            sentinel = roots["data"] / "user.txt"
            sentinel.write_text("keep", encoding="utf-8")
            manifest_path = base / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            def transport_for(payload: bytes):
                def transport(artifact, destination) -> None:
                    destination.write_bytes(payload)
                return transport

            receipt = install_manifest(
                manifest, manifest_path=manifest_path, schema=self.schema, roots=roots,
                os_name="windows", architecture="x64", transport=transport_for(first),
            )
            self.assertTrue(receipt["artifacts"][0]["sha256"] == hashlib.sha256(first).hexdigest())
            self.assertEqual((roots["program"] / "runtime" / "demo.exe").read_bytes(), b"first")
            config = roots["data"] / "config" / "environment.json"
            self.assertTrue(config.is_file())
            old_program = (roots["program"] / "runtime" / "demo.exe").read_bytes()
            old_config = config.read_bytes()

            # A bad update payload fails verification before the old install moves.
            manifest["artifacts"][0]["sha256"] = hashlib.sha256(second).hexdigest()
            manifest["artifacts"][0]["size"] = len(second)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(AtlasExtensionError) as caught:
                install_manifest(
                    manifest, manifest_path=manifest_path, schema=self.schema, roots=roots,
                    os_name="windows", architecture="x64", updating=True,
                    transport=transport_for(b"x" * len(second)),  # same size, wrong SHA-256
                )
            self.assertEqual(caught.exception.code, "CHECKSUM_MISMATCH")
            self.assertEqual((roots["program"] / "runtime" / "demo.exe").read_bytes(), old_program)
            self.assertEqual(config.read_bytes(), old_config)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

            install_manifest(
                manifest, manifest_path=manifest_path, schema=self.schema, roots=roots,
                os_name="windows", architecture="x64", updating=True, transport=transport_for(second),
            )
            self.assertEqual((roots["program"] / "runtime" / "demo.exe").read_bytes(), b"second")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_swap_failures_roll_back_program_and_configuration(self) -> None:
        for operation in ("program", "configuration"):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as temporary:
                base = Path(temporary)
                first = zip_bytes({"demo.exe": b"first"})
                second = zip_bytes({"demo.exe": b"second"})
                manifest = installable_example(first)
                manifest["artifacts"][0]["destination"] = "runtime"
                roots = validate_roots(make_roots(base))
                roots["data"].mkdir(parents=True)
                sentinel = roots["data"] / "user.txt"
                sentinel.write_text("keep", encoding="utf-8")
                manifest_path = base / "manifest.json"
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                install_manifest(
                    manifest, manifest_path=manifest_path, schema=self.schema, roots=roots,
                    os_name="windows", architecture="x64",
                    transport=lambda artifact, destination: destination.write_bytes(first),
                )
                program_file = roots["program"] / "runtime" / "demo.exe"
                config = roots["data"] / "config" / "environment.json"
                receipt_path = roots["program"] / "atlas-extension-receipt.json"
                old_config = config.read_bytes()
                old_receipt = receipt_path.read_bytes()

                manifest["artifacts"][0]["sha256"] = hashlib.sha256(second).hexdigest()
                manifest["artifacts"][0]["size"] = len(second)
                manifest["actions"]["configure"]["values"]["DEMO_MODE"] = "${data}/new-mode"
                for variable in manifest["environment"]["variables"]:
                    if variable["name"] == "DEMO_MODE":
                        variable["value"] = "${data}/new-mode"
                manifest["actions"]["start"]["processes"][0]["env"]["DEMO_MODE"] = "${data}/new-mode"
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

                target = roots["program"] if operation == "program" else config
                real_replace = os.replace
                failed = False
                def fail_once(source, destination) -> None:
                    nonlocal failed
                    if not failed and Path(destination) == target:
                        failed = True
                        raise OSError(f"simulated {operation} swap failure")
                    real_replace(source, destination)

                with mock.patch("atlas_ext.install.os.replace", side_effect=fail_once):
                    with self.assertRaises(OSError):
                        install_manifest(
                            manifest, manifest_path=manifest_path, schema=self.schema, roots=roots,
                            os_name="windows", architecture="x64", updating=True,
                            transport=lambda artifact, destination: destination.write_bytes(second),
                        )
                self.assertTrue(failed)
                self.assertEqual(program_file.read_bytes(), b"first")
                self.assertEqual(config.read_bytes(), old_config)
                self.assertEqual(receipt_path.read_bytes(), old_receipt)
                self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
                self.assertFalse(list(base.glob(".program.staging-*")))
                self.assertFalse(list(base.glob(".program.backup-*")))

    def test_transaction_filters_artifacts_for_the_target(self) -> None:
        windows_payload = zip_bytes({"demo.exe": b"windows"})
        linux_payload = zip_bytes({"demo.exe": b"linux"})
        manifest = installable_example(windows_payload)
        manifest["platforms"].append({
            "os": "linux", "architecture": "x64", "versions": ["12"],
            "support": "supported", "verification": "passed",
            "evidence": ["https://example.test/evidence/synthetic-linux-smoke"],
            "notes": "Synthetic unit-test fixture only.",
        })
        linux_artifact = copy.deepcopy(manifest["artifacts"][0])
        linux_artifact.update({
            "id": "demo-runtime-linux-x64", "platforms": ["linux-x64"],
            "sha256": hashlib.sha256(linux_payload).hexdigest(), "size": len(linux_payload),
        })
        manifest["artifacts"].append(linux_artifact)
        manifest["dependencies"][0]["artifacts"].append(linux_artifact["id"])
        for name in ("install", "update"):
            manifest["actions"][name]["artifactIds"].append(linux_artifact["id"])
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            calls: list[str] = []

            def transport(artifact, destination) -> None:
                calls.append(artifact["id"])
                destination.write_bytes(linux_payload if artifact["id"] == linux_artifact["id"] else windows_payload)

            install_manifest(
                manifest, manifest_path=path, schema=self.schema, roots=roots,
                os_name="linux", architecture="x64", transport=transport,
            )
            self.assertEqual(calls, [linux_artifact["id"]])
            self.assertEqual((roots["program"] / "runtime" / "demo.exe").read_bytes(), b"linux")

    def test_staging_cleanup_failure_does_not_reverse_success(self) -> None:
        payload = zip_bytes({"demo.exe": b"exe"})
        manifest = installable_example(payload)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with mock.patch("atlas_ext.install.remove_tree", side_effect=OSError("cleanup denied")):
                receipt = install_manifest(
                    manifest, manifest_path=path, schema=self.schema, roots=roots,
                    os_name="windows", architecture="x64",
                    transport=lambda artifact, destination: destination.write_bytes(payload),
                )
            self.assertTrue(receipt["warnings"])
            self.assertTrue((roots["program"] / "runtime" / "demo.exe").is_file())

    def test_staging_cleanup_failure_does_not_mask_checksum_error(self) -> None:
        payload = zip_bytes({"demo.exe": b"exe"})
        manifest = installable_example(payload)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with mock.patch("atlas_ext.install.remove_tree", side_effect=OSError("cleanup denied")):
                with self.assertRaises(AtlasExtensionError) as caught:
                    install_manifest(
                        manifest, manifest_path=path, schema=self.schema, roots=roots,
                        os_name="windows", architecture="x64",
                        transport=lambda artifact, destination: destination.write_bytes(b"x" * len(payload)),
                    )
            self.assertEqual(caught.exception.code, "CHECKSUM_MISMATCH")
            self.assertTrue(caught.exception.details["cleanupWarnings"])

    def test_nonempty_program_requires_receipt_and_update(self) -> None:
        payload = zip_bytes({"demo.exe": b"exe"})
        manifest = installable_example(payload)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            roots = validate_roots(make_roots(base))
            roots["program"].mkdir(parents=True)
            (roots["program"] / "unknown.txt").write_text("do not overwrite", encoding="utf-8")
            path = base / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(AtlasExtensionError) as caught:
                install_manifest(
                    manifest, manifest_path=path, schema=self.schema, roots=roots,
                    os_name="windows", architecture="x64", transport=lambda a, d: None,
                )
            self.assertEqual(caught.exception.code, "INSTALL_EXISTS")
            self.assertEqual((roots["program"] / "unknown.txt").read_text(encoding="utf-8"), "do not overwrite")
            with self.assertRaises(AtlasExtensionError) as caught:
                install_manifest(
                    manifest, manifest_path=path, schema=self.schema, roots=roots,
                    os_name="windows", architecture="x64", updating=True, transport=lambda a, d: None,
                )
            self.assertEqual(caught.exception.code, "RECEIPT_REQUIRED")


class AdaptationTests(unittest.TestCase):
    def document(self, source: bytes, adapted: bytes) -> dict:
        return {
            "format": "atlas-source-adaptation-v1", "id": "test-adaptation", "upstreamCommit": COMMIT,
            "targets": [{
                "path": "server/parts/example.py",
                "expectedSha256": hashlib.sha256(source).hexdigest(),
                "adaptedSha256": hashlib.sha256(adapted).hexdigest(),
                "replacements": [{"old": "old", "new": "new"}],
            }],
        }

    def test_exact_hash_gated_adaptation(self) -> None:
        source, adapted = b"before old after\n", b"before new after\n"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "server" / "parts" / "example.py"
            target.parent.mkdir(parents=True)
            target.write_bytes(source)
            path = root / "adaptation.json"
            path.write_text(json.dumps(self.document(source, adapted)), encoding="utf-8")
            result = apply_source_adaptation(path, root, expected_id="test-adaptation", upstream_commit=COMMIT)
            self.assertEqual(target.read_bytes(), adapted)
            self.assertEqual(result[0]["after"], hashlib.sha256(adapted).hexdigest())

    def test_unknown_upstream_hash_changes_nothing(self) -> None:
        source = b"before old after\n"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "server" / "parts" / "example.py"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"different upstream")
            path = root / "adaptation.json"
            path.write_text(json.dumps(self.document(source, b"before new after\n")), encoding="utf-8")
            with self.assertRaises(AtlasExtensionError) as caught:
                apply_source_adaptation(path, root, expected_id="test-adaptation", upstream_commit=COMMIT)
            self.assertEqual(caught.exception.code, "ADAPTATION_TARGET_MISMATCH")
            self.assertEqual(target.read_bytes(), b"different upstream")

    def test_replacement_must_match_exactly_once(self) -> None:
        source = b"old old"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "server" / "parts" / "example.py"
            target.parent.mkdir(parents=True)
            target.write_bytes(source)
            path = root / "adaptation.json"
            path.write_text(json.dumps(self.document(source, b"new new")), encoding="utf-8")
            with self.assertRaises(AtlasExtensionError):
                apply_source_adaptation(path, root, expected_id="test-adaptation", upstream_commit=COMMIT)
            self.assertEqual(target.read_bytes(), source)


if __name__ == "__main__":
    unittest.main()
