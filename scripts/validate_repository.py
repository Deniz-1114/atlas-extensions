#!/usr/bin/env python3
"""Validate both JSON Schemas, catalog hashes/metadata, and every cataloged manifest."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.__main__ import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main(["--repo-root", str(REPO_ROOT), "validate"]))
