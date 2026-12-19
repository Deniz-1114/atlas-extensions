from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from atlas_ext.__main__ import main
from tests.support import REPO_ROOT


class CliTests(unittest.TestCase):
    def test_validate_manifest_distinguishes_valid_from_installable(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            result = main([
                "--repo-root", str(REPO_ROOT), "validate-manifest", "--manifest",
                str(REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"),
            ])
        document = json.loads(output.getvalue())
        self.assertEqual(result, 0)
        self.assertTrue(document["valid"])
        self.assertFalse(document["installable"])
        self.assertEqual(document["status"], "blocked")

    def test_blocked_health_command_fails_before_network(self) -> None:
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = main([
                "--repo-root", str(REPO_ROOT), "health", "--manifest",
                str(REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"),
                "--os", "windows", "--arch", "x64",
            ])
        document = json.loads(errors.getvalue())
        self.assertEqual(result, 1)
        self.assertFalse(document["ok"])
        self.assertEqual(document["error"]["code"], "EXTENSION_NOT_INSTALLABLE")


if __name__ == "__main__":
    unittest.main()
