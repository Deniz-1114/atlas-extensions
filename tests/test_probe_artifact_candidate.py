import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("probe_artifact_candidate", REPO_ROOT / "scripts" / "probe_artifact_candidate.py")
probe = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = probe
spec.loader.exec_module(probe)


class ProbeExtractionTests(unittest.TestCase):
    def test_real_zip_produces_count_and_relative_file_list_without_promotion(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as archive:
            archive.writestr("bin/helper.exe", b"fixture")
            archive.writestr("LICENSE.txt", b"license")
        data = payload.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        artifact = {
            "id": "candidate-windows-x64",
            "format": "zip",
            "size": len(data),
            "destination": "candidate",
            "stripComponents": 0,
            "include": [],
            "maxExtractedBytes": 1024,
            "verification": {"status": "unverified"},
        }
        manifest = {"artifacts": [artifact]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cache = root / "cache"
            (root / "manifest.json").write_text(json.dumps(manifest))

            def fake_fetch(_artifact, destination, **_kwargs):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)

            arguments = [
                "probe_artifact_candidate.py",
                "--manifest", str(root / "manifest.json"),
                "--artifact-id", artifact["id"],
                "--cache", str(cache),
                "--expected-sha256", digest,
                "--extract",
            ]
            stdout = io.StringIO()
            with mock.patch.object(probe, "load_schemas", return_value=({}, {})), \
                    mock.patch.object(probe, "load_json", return_value=manifest), \
                    mock.patch.object(probe, "validate_manifest", return_value=[]), \
                    mock.patch.object(probe, "http_fetch", side_effect=fake_fetch), \
                    mock.patch.object(sys, "argv", arguments), \
                    contextlib.redirect_stdout(stdout):
                result = probe.main()
            self.assertEqual(result, 0)
            receipt = json.loads(stdout.getvalue())
            self.assertTrue(receipt["ok"])
            self.assertFalse(receipt["manifestModified"])
            self.assertFalse(receipt["installationPermissionGranted"])
            self.assertEqual(receipt["candidate"]["extractedFileCount"], 2)
            self.assertEqual(receipt["candidate"]["extractedFiles"], ["candidate/LICENSE.txt", "candidate/bin/helper.exe"])
            self.assertEqual(receipt["candidate"]["manifestStatusUnchanged"], "unverified")


if __name__ == "__main__":
    unittest.main()
