#!/usr/bin/env python3
"""Run the offline test suite, with actionable GitHub Actions annotations."""

from __future__ import annotations

import argparse
import os
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tools"))


def _annotation_value(value: str) -> str:
    """Escape a message for a GitHub workflow command, preserving its traceback."""
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


class ActionsTextTestResult(unittest.TextTestResult):
    """Text result that also exposes failures in the Actions annotations UI."""

    def _annotate(self, test: unittest.TestCase, error: tuple, label: str) -> None:
        if os.environ.get("GITHUB_ACTIONS") != "true":
            return
        traceback = self._exc_info_to_string(error, test)
        if len(traceback) > 12000:
            traceback = traceback[:12000] + "\n... traceback truncated ..."
        message = label + " " + test.id() + "\n" + traceback
        print(f"::error::{_annotation_value(message)}")

    def addError(self, test: unittest.TestCase, error: tuple) -> None:
        super().addError(test, error)
        self._annotate(test, error, "Test error:")

    def addFailure(self, test: unittest.TestCase, error: tuple) -> None:
        super().addFailure(test, error)
        self._annotate(test, error, "Test failure:")

    def addSubTest(self, test: unittest.TestCase, subtest: unittest.TestCase, error: tuple | None) -> None:
        super().addSubTest(test, subtest, error)
        if error is not None:
            label = "Subtest error:" if issubclass(error[0], Exception) and error[0] is not AssertionError else "Subtest failure:"
            self._annotate(subtest, error, label)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-v", "--verbose", action="count", default=1, help="Increase unittest verbosity")
    arguments = parser.parse_args()
    suite = unittest.defaultTestLoader.discover(
        start_dir=str(REPO_ROOT / "tests"), pattern="test*.py", top_level_dir=str(REPO_ROOT)
    )
    runner = unittest.TextTestRunner(verbosity=arguments.verbose, resultclass=ActionsTextTestResult)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
