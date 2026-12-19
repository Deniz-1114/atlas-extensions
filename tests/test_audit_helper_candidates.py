import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("audit_helper_candidates", REPO_ROOT / "scripts" / "audit_helper_candidates.py")
audit = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = audit
spec.loader.exec_module(audit)


def load_manifest():
    return json.loads((REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json").read_text(encoding="utf-8"))


def reference(artifact_id="deno-windows-x64"):
    expected_sha256 = "a" * 64
    expected_size = 123
    reference_url = "https://api.github.com/repos/example/project/releases/tags/v1"
    if artifact_id == "deno-windows-x64":
        checked_in = json.loads((REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "helper-candidate-references.json").read_text(encoding="utf-8"))
        candidate = checked_in["candidates"][0]
        expected_sha256 = candidate["expectedSha256"]
        expected_size = candidate["expectedSize"]
        reference_url = candidate["referenceUrl"]
    return {
        "format": "atlas-helper-candidate-references-v1",
        "candidates": [{
            "artifactId": artifact_id,
            "expectedSha256": expected_sha256,
            "expectedSize": expected_size,
            "referenceType": audit.REFERENCE_TYPE,
            "referenceUrl": reference_url,
        }],
    }


class ReferenceTests(unittest.TestCase):
    def write_reference(self, root, document):
        path = root / "references.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def test_valid_reference(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = self.write_reference(Path(temporary), reference())
            self.assertEqual(audit.load_references(path)[0]["artifactId"], "deno-windows-x64")

    def test_rejects_non_https_credentials_and_fragment(self):
        for url in ("http://example.com/a", "https://user@example.com/a", "https://example.com/a#fragment"):
            document = reference()
            document["candidates"][0]["referenceUrl"] = url
            with self.subTest(url=url), tempfile.TemporaryDirectory() as temporary:
                with self.assertRaises(ValueError):
                    audit.load_references(self.write_reference(Path(temporary), document))

    def test_rejects_duplicate_ids_and_bad_digests(self):
        document = reference()
        document["candidates"].append(copy.deepcopy(document["candidates"][0]))
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                audit.load_references(self.write_reference(Path(temporary), document))
        document = reference()
        document["candidates"][0]["expectedSha256"] = "A" * 64
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(ValueError):
                audit.load_references(self.write_reference(Path(temporary), document))


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.manifest = self.root / "outside" / "manifest.json"
        self.manifest.parent.mkdir()
        self.document = load_manifest()
        self.manifest.write_text(json.dumps(self.document), encoding="utf-8")
        self.references = self.root / "references.json"
        self.references.write_text(json.dumps(reference()), encoding="utf-8")
        self.cache = self.root / "cache"

    def tearDown(self):
        self.temporary.cleanup()

    def expected_size(self):
        return json.loads(self.references.read_text(encoding="utf-8"))["candidates"][0]["expectedSize"]

    def successful_probe(self, *args, **kwargs):
        document = json.loads(self.references.read_text(encoding="utf-8"))["candidates"][0]
        artifact = next(item for item in self.document["artifacts"] if item["id"] == document["artifactId"])
        return mock.Mock(returncode=0, stdout=json.dumps({
            "ok": True,
            "manifestModified": False,
            "installationPermissionGranted": False,
            "candidate": {
                "referenceMatch": True,
                "sha256": document["expectedSha256"],
                "size": self.expected_size(),
                "manifestStatusUnchanged": artifact["verification"]["status"],
                "extractedFiles": ["bin/helper.exe", "LICENSE"],
            },
        }), stderr="")

    def test_matching_probe_leaves_manifest_and_does_not_grant_permission(self):
        before = self.manifest.read_bytes()
        with mock.patch.object(audit.subprocess, "run", side_effect=self.successful_probe) as run:
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        self.assertTrue(receipt["ok"])
        self.assertTrue(receipt["manifestUnchanged"])
        self.assertFalse(receipt["installationPermissionGranted"])
        self.assertEqual(before, self.manifest.read_bytes())
        command = run.call_args.args[0]
        self.assertIn("--extract", command)
        self.assertEqual(command[command.index("--cache") + 1], str(self.cache.resolve()))

    def test_probe_failure_is_not_a_pass(self):
        with mock.patch.object(audit.subprocess, "run", return_value=mock.Mock(
            returncode=1, stdout="", stderr=json.dumps({"error": {"code": "DOWNLOAD_FAILED"}})
        )):
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        self.assertFalse(receipt["ok"])
        self.assertEqual(receipt["candidates"][0]["error"]["code"], "DOWNLOAD_FAILED")

    def test_size_mismatch_is_not_a_pass(self):
        successful = json.loads(self.successful_probe().stdout)
        successful["candidate"]["size"] = self.expected_size() + 1
        with mock.patch.object(audit.subprocess, "run", return_value=mock.Mock(
            returncode=0,
            stdout=json.dumps(successful),
            stderr="",
        )):
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        self.assertFalse(receipt["ok"])
        self.assertEqual(receipt["candidates"][0]["error"]["code"], "RECOMPUTED_SIZE_MISMATCH")

    def test_success_receipt_is_compact_and_hash_bound(self):
        with mock.patch.object(audit.subprocess, "run", side_effect=self.successful_probe):
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        candidate = receipt["candidates"][0]
        self.assertNotIn("probe", candidate)
        self.assertNotIn("extractedFiles", candidate)
        self.assertEqual(candidate["extractedFileCount"], 2)
        self.assertRegex(candidate["extractedFilesSha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(candidate["actualSha256"], candidate["expectedSha256"])

    def test_reference_cannot_disagree_with_existing_metadata(self):
        with mock.patch.object(audit.subprocess, "run") as run:
            self.document["artifacts"][0]["sha256"] = "b" * 64
            self.manifest.write_text(json.dumps(self.document), encoding="utf-8")
            self.references.write_text(json.dumps(reference(self.document["artifacts"][0]["id"])), encoding="utf-8")
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        self.assertFalse(receipt["ok"])
        run.assert_not_called()

    def test_verified_artifact_is_not_reprobed(self):
        artifact = next(item for item in self.document["artifacts"] if item["id"] == "python-windows-x64")
        self.references.write_text(json.dumps(reference(artifact["id"])), encoding="utf-8")
        with mock.patch.object(audit.subprocess, "run") as run:
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        self.assertFalse(receipt["ok"])
        self.assertEqual(receipt["candidates"][0]["error"]["code"], "ARTIFACT_ALREADY_VERIFIED")
        run.assert_not_called()

    def test_live_publisher_reference_is_confirmed_before_probe(self):
        document = json.loads(self.references.read_text(encoding="utf-8"))["candidates"][0]

        def run(command, **kwargs):
            if command[0] == "gh":
                self.assertEqual(command[:4], ["gh", "api", "--hostname", "github.com"])
                return mock.Mock(returncode=0, stdout=json.dumps({"assets": [{
                    "name": "deno-x86_64-pc-windows-msvc.zip",
                    "digest": f"sha256:{document['expectedSha256']}",
                    "size": document["expectedSize"],
                }]}), stderr="")
            return self.successful_probe()

        with mock.patch.object(audit.subprocess, "run", side_effect=run) as mocked:
            receipt = audit.audit_candidates(
                self.repo, self.manifest, self.references, self.cache, confirm_references=True
            )
        self.assertTrue(receipt["ok"])
        self.assertTrue(receipt["livePublisherMetadataChecked"])
        self.assertTrue(receipt["candidates"][0]["publisherReferenceConfirmed"])
        self.assertEqual(mocked.call_count, 2)

    def test_live_publisher_mismatch_prevents_download(self):
        def run(command, **kwargs):
            self.assertEqual(command[0], "gh")
            return mock.Mock(returncode=0, stdout=json.dumps({"assets": [{
                "name": "deno-x86_64-pc-windows-msvc.zip",
                "digest": "sha256:" + "0" * 64,
                "size": self.expected_size(),
            }]}), stderr="")

        with mock.patch.object(audit.subprocess, "run", side_effect=run) as mocked:
            receipt = audit.audit_candidates(
                self.repo, self.manifest, self.references, self.cache, confirm_references=True
            )
        self.assertFalse(receipt["ok"])
        self.assertEqual(receipt["candidates"][0]["error"]["code"], "PUBLISHER_DIGEST_CHANGED")
        self.assertEqual(mocked.call_count, 1)

    def test_reference_for_another_release_prevents_metadata_query_and_download(self):
        document = json.loads(self.references.read_text(encoding="utf-8"))
        document["candidates"][0]["referenceUrl"] = "https://api.github.com/repos/example/other/releases/tags/v2.9.9"
        self.references.write_text(json.dumps(document), encoding="utf-8")
        with mock.patch.object(audit.subprocess, "run") as run:
            receipt = audit.audit_candidates(
                self.repo, self.manifest, self.references, self.cache, confirm_references=True
            )
        self.assertFalse(receipt["ok"])
        self.assertEqual(receipt["candidates"][0]["error"]["code"], "REFERENCE_ARTIFACT_MISMATCH")
        run.assert_not_called()

    def test_cache_cannot_be_inside_repository(self):
        with self.assertRaises(ValueError):
            audit.audit_candidates(self.repo, self.manifest, self.references, self.repo / "cache")

    def test_manifest_change_forces_failure(self):
        original = audit._sha256
        values = iter(["a" * 64, "b" * 64])
        with mock.patch.object(audit, "_sha256", side_effect=lambda path: next(values)), mock.patch.object(
            audit.subprocess, "run", side_effect=self.successful_probe
        ):
            receipt = audit.audit_candidates(self.repo, self.manifest, self.references, self.cache)
        self.assertFalse(receipt["ok"])
        self.assertFalse(receipt["manifestUnchanged"])
        self.assertEqual(original(self.manifest), hashlib.sha256(self.manifest.read_bytes()).hexdigest())


class MarkdownTests(unittest.TestCase):
    def test_receipt_is_fenced_and_contains_run_identity(self):
        receipt = {"format": audit.FORMAT, "ok": False, "candidates": []}
        text = audit.markdown_receipt(receipt, {
            "GITHUB_REPOSITORY": "example/repo",
            "GITHUB_RUN_ID": "42",
            "GITHUB_RUN_ATTEMPT": "2",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_SHA": "abc",
        })
        self.assertIn(audit.MARKER, text)
        self.assertIn("https://github.com/example/repo/actions/runs/42", text)
        self.assertIn('"ok": false', text)
        self.assertNotIn("support promoted: true", text.lower())


if __name__ == "__main__":
    unittest.main()
