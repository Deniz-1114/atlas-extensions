from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from atlas_ext.errors import AtlasExtensionError
from atlas_ext.runner import ProcessGroupRunner
from tests.support import load_example, make_roots


class FakeJob:
    def __init__(self) -> None:
        self.terminated = False
        self.closed = False

    def terminate(self) -> None:
        self.terminated = True

    def close(self) -> None:
        self.closed = True


class FakeProcess:
    pid = 1234

    def __init__(self) -> None:
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self) -> None:
        self.returncode = 0

    def kill(self) -> None:
        self.returncode = -1

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0  # simulated external Job Object termination
        return self.returncode


class RunnerTests(unittest.TestCase):
    def test_native_windows_is_required_before_plan_or_launch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            roots = make_roots(Path(temporary))
            with mock.patch("atlas_ext.runner.os.name", "posix"):
                with self.assertRaises(AtlasExtensionError) as caught:
                    ProcessGroupRunner(
                        load_example(), roots, os_name="windows", architecture="x64",
                    )
                self.assertEqual(caught.exception.code, "PLATFORM_UNSUPPORTED")

    def test_stop_terminates_and_closes_job_and_is_idempotent(self) -> None:
        runner = ProcessGroupRunner.__new__(ProcessGroupRunner)
        runner.manifest = load_example()
        runner.processes = {"demo-server": FakeProcess()}
        runner.log_paths = []
        runner.job = FakeJob()
        runner.health = None
        runner.closed = False
        result = runner.stop()
        self.assertTrue(result["ok"])
        self.assertEqual(result["method"], "windows-job-object")
        self.assertTrue(runner.job.terminated)
        self.assertTrue(runner.job.closed)
        self.assertFalse(result["processes"]["demo-server"]["running"])
        second = runner.stop()
        self.assertTrue(second["alreadyStopped"])

    @unittest.skipIf(os.name == "nt", "non-Windows refusal is tested on POSIX hosts")
    def test_non_windows_host_refuses_real_manifest_run(self) -> None:
        from atlas_ext.__main__ import main
        from tests.support import REPO_ROOT
        import io
        import json
        from contextlib import redirect_stderr

        with tempfile.TemporaryDirectory() as temporary:
            roots = make_roots(Path(temporary))
            arguments = [
                "--repo-root", str(REPO_ROOT), "run", "--manifest",
                str(REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json"),
                "--os", "windows", "--arch", "x64", "--smoke-once",
                "--accept-unverified", "INSTALL UNVERIFIED TUBEHAUS ON WINDOWS",
            ]
            for name, path in roots.items():
                arguments.extend((f"--{name}", str(path)))
            errors = io.StringIO()
            with redirect_stderr(errors):
                result = main(arguments)
            self.assertEqual(result, 1)
            self.assertEqual(json.loads(errors.getvalue())["error"]["code"], "PLATFORM_UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
