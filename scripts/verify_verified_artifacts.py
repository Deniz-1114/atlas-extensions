#!/usr/bin/env python3
"""Recompute every artifact marked verified; never treat skipped candidates as verified."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import extract_archive, http_fetch, verify_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError, fail  # noqa: E402
from atlas_ext.validation import load_json, load_schemas, validate_manifest  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json")
    parser.add_argument("--cache", type=Path, required=True, help="External artifact cache; must be outside the repository")
    parser.add_argument("--offline", action="store_true", help="Do not download; fail if a verified artifact is not cached")
    parser.add_argument("--no-extract", action="store_true", help="Only verify bytes, not defensive extraction")
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        cache = arguments.cache.expanduser().resolve(strict=False)
        if cache == repo or repo in cache.parents:
            fail("CACHE_INSIDE_REPOSITORY", "Artifact cache must be outside the Git repository")
        manifest_path = arguments.manifest.resolve()
        manifest_schema, _ = load_schemas(repo)
        manifest = load_json(manifest_path)
        issues = validate_manifest(manifest, manifest_path=manifest_path, schema=manifest_schema, check_local_files=True)
        if issues:
            fail("VALIDATION_FAILED", "Manifest is invalid", issues=issues)
        cache.mkdir(parents=True, exist_ok=True)
        verified: list[dict] = []
        skipped: list[dict] = []
        for artifact in manifest["artifacts"]:
            status = artifact["verification"]["status"]
            if status != "verified":
                skipped.append({"id": artifact["id"], "status": status, "downloaded": False})
                continue
            suffix = {"zip": ".zip", "tar.gz": ".tar.gz", "file": ".bin"}[artifact["format"]]
            destination = cache / f"{artifact['id']}{suffix}"
            if destination.exists():
                downloaded = False
            elif arguments.offline:
                fail("ARTIFACT_NOT_CACHED", "Offline verification requires the exact pinned artifact in cache", artifact=artifact["id"], path=str(destination))
            else:
                http_fetch(artifact, destination, timeout=120)
                downloaded = True
            receipt = verify_file(destination, artifact)
            result = {**receipt, "status": "verified", "downloaded": downloaded, "path": str(destination)}
            if not arguments.no_extract:
                with tempfile.TemporaryDirectory(prefix=f"{artifact['id']}-", dir=cache) as temporary:
                    result["extractedFiles"] = extract_archive(artifact, destination, Path(temporary))
            verified.append(result)
        print(json.dumps({
            "ok": True,
            "manifest": str(manifest_path),
            "extensionStatus": manifest["status"],
            "installationGateEvaluated": False,
            "installationPermissionGranted": False,
            "verified": verified,
            "skipped": skipped,
            "note": "Skipped publisher-reported/unverified artifacts are not verified. This script does not grant installation permission.",
        }, indent=2))
        return 0
    except AtlasExtensionError as error:
        print(json.dumps({"ok": False, "error": error.as_dict()}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
