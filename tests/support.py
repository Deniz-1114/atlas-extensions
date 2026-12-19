from __future__ import annotations

import copy
import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_PATH = REPO_ROOT / "docs" / "examples" / "minimal.manifest.json"
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def load_example() -> dict[str, Any]:
    return json.loads(EXAMPLE_PATH.read_text(encoding="utf-8"))


def installable_example(payload: bytes = b"test") -> dict[str, Any]:
    """A synthetic gate fixture; its example.test evidence is not real evidence."""
    manifest = load_example()
    manifest["status"] = "installable"
    platform = manifest["platforms"][0]
    platform.update(
        support="supported", verification="passed",
        evidence=["https://example.test/evidence/synthetic-windows-smoke"],
        notes="Synthetic unit-test fixture only; not a real support claim.",
    )
    dependency = manifest["dependencies"][0]
    dependency.update(status="verified", evidence=["https://example.test/evidence/synthetic-dependency"])
    artifact = manifest["artifacts"][0]
    artifact.update(
        sha256=hashlib.sha256(payload).hexdigest(), size=len(payload),
        verification={
            "status": "verified", "method": "recomputed-sha256", "checkedAt": "2026-01-01",
            "evidence": ["https://example.test/evidence/synthetic-artifact"],
        },
    )
    for action in manifest["actions"].values():
        action["enabled"] = True
    manifest["actions"]["start"]["processes"][0]["enabled"] = True
    manifest["security"]["trustReview"] = {
        "status": "reviewed",
        "reviewers": ["Synthetic Reviewer One", "Synthetic Reviewer Two"],
        "evidence": ["https://example.test/evidence/synthetic-review"],
    }
    return manifest


def unverified_example(payload: bytes = b"test") -> dict[str, Any]:
    """Synthetic installable/unverified fixture with explicit typed consent."""
    manifest = installable_example(payload)
    manifest["platforms"][0].update(support="unverified", verification="not-run")
    manifest["security"]["trustReview"] = {
        "status": "proposed", "reviewers": [],
        "evidence": ["https://example.test/evidence/synthetic-unverified-review"],
    }
    manifest["unverifiedInstallation"] = {
        "enabled": True,
        "acknowledgementRequired": True,
        "confirmationPhrase": "INSTALL SYNTHETIC UNVERIFIED",
        "notes": "Synthetic unit-test fixture only; never a real support or review claim.",
    }
    return manifest


def make_roots(base: Path) -> dict[str, Path]:
    return {name: base / name for name in ("program", "data", "cache", "logs")}


def zip_bytes(members: dict[str, bytes], *, strip_name: str | None = None) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, data in members.items():
            info = zipfile.ZipInfo(name)
            # ZipInfo normalizes backslashes to forward slashes on Windows while
            # constructing the object. Restore the exact hostile archive name so
            # extraction tests exercise the same bytes on every host OS.
            info.filename = name
            info.orig_filename = name
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, data)
    return output.getvalue()


def tar_bytes(members: list[tuple[str, bytes, int]]) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as bundle:
        for name, data, kind in members:
            info = tarfile.TarInfo(name)
            if kind == "file":
                info.size = len(data)
                bundle.addfile(info, io.BytesIO(data))
            else:
                info.type = tarfile.SYMTYPE
                info.linkname = data.decode()
                bundle.addfile(info)
    return output.getvalue()


def artifact_for(payload: bytes, *, fmt: str = "zip") -> dict[str, Any]:
    return {
        "id": "test-artifact", "dependencyId": "demo-runtime", "version": "1.0.0",
        "url": "https://example.test/artifact", "allowedHosts": ["example.test"],
        "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload),
        "format": fmt, "destination": "out", "stripComponents": 0, "include": [],
        "maxExtractedBytes": max(1024, len(payload) * 4), "platforms": ["windows-x64"],
        "verification": {
            "status": "verified", "method": "recomputed-sha256", "checkedAt": "2026-01-01",
            "evidence": ["https://example.test/evidence/synthetic-artifact"],
        },
    }
