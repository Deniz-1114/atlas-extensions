from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from atlas_ext.__main__ import main
from tests.support import REPO_ROOT, unverified_example


class CliTests(unittest.TestCase):
    def test_validate_manifest_distinguishes_installable_from_supported(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            result = main([
                "--repo-root", str(REPO_ROOT), "validate-manifest", "--manifest",
                str(REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"),
            ])
        document = json.loads(output.getvalue())
        self.assertEqual(result, 0)
        self.assertTrue(document["valid"])
        self.assertTrue(document["installable"])
        self.assertFalse(document["unverifiedAcknowledgementRequired"])
        self.assertEqual(document["status"], "installable")
        self.assertEqual(document["platforms"][0]["support"], "unverified")
        self.assertEqual(document["platforms"][0]["verification"], "not-run")

    def test_phrase_required_policy_still_rejects_missing_acknowledgement_before_network(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "manifest.json"
            path.write_text(json.dumps(unverified_example()), encoding="utf-8")
            errors = io.StringIO()
            with mock.patch("atlas_ext.__main__.health_check") as health, redirect_stderr(errors):
                result = main([
                    "--repo-root", str(REPO_ROOT), "health", "--manifest", str(path),
                    "--os", "windows", "--arch", "x64",
                ])
        document = json.loads(errors.getvalue())
        self.assertEqual(result, 1)
        self.assertFalse(document["ok"])
        self.assertEqual(document["error"]["code"], "UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED")
        health.assert_not_called()

    @mock.patch("atlas_ext.__main__.health_check", return_value={"ok": True})
    def test_tubehaus_health_does_not_require_typed_acknowledgement(self, health) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            result = main([
                "--repo-root", str(REPO_ROOT), "health", "--manifest",
                str(REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"),
                "--os", "windows", "--arch", "x64",
            ])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue()), {"ok": True})
        health.assert_called_once()


if __name__ == "__main__":
    unittest.main()
