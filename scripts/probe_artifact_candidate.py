#!/usr/bin/env python3
"""Download and recompute one unverified artifact without promoting its status.

The caller supplies an independent reference SHA-256 (for example, publisher
release metadata). A match is evidence about those exact bytes only; this script
never edits the manifest or grants installation permission.
"""

from __future__ import annotations

import argparse
import hmac
import json
from pathlib import Path
import re
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import extract_archive, http_fetch, sha256_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError, fail  # noqa: E402
from atlas_ext.validation import load_json, load_schemas, validate_manifest  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json")
    parser.add_argument("--artifact-id", required=True)
    parser.add_argument("--cache", type=Path, required=True, help="External artifact cache")
    parser.add_argument("--expected-sha256", required=True, help="Independent reference digest for comparison")
    parser.add_argument("--extract", action="store_true", help="Also defensively extract the matched payload")
    arguments = parser.parse_args()
    destination: Path | None = None
    try:
        repo = REPO_ROOT.resolve()
        cache = arguments.cache.expanduser().resolve(strict=False)
        if cache == repo or repo in cache.parents:
            fail("CACHE_INSIDE_REPOSITORY", "Artifact cache must be outside the Git repository")
        if not re.fullmatch(r"[0-9a-f]{64}", arguments.expected_sha256):
            fail("INVALID_REFERENCE_SHA256", "Expected SHA-256 must be 64 lowercase hexadecimal characters")
        manifest_path = arguments.manifest.resolve()
        manifest_schema, _ = load_schemas(repo)
        manifest = load_json(manifest_path)
        issues = validate_manifest(manifest, manifest_path=manifest_path, schema=manifest_schema, check_local_files=True)
        if issues:
            fail("VALIDATION_FAILED", "Manifest is invalid", issues=issues)
        manifest_digest = sha256_file(manifest_path)
        artifact = next((item for item in manifest["artifacts"] if item["id"] == arguments.artifact_id), None)
        if artifact is None:
            fail("ARTIFACT_NOT_FOUND", "Unknown artifact id", artifact=arguments.artifact_id)
        if artifact["verification"]["status"] == "verified":
            fail("ARTIFACT_ALREADY_VERIFIED", "Use verify_verified_artifacts.py for an already pinned artifact")
        cache.mkdir(parents=True, exist_ok=True)
        suffix = {"zip": ".zip", "tar.gz": ".tar.gz", "file": ".bin"}[artifact["format"]]
        destination = cache / f"{artifact['id']}{suffix}"
        http_fetch(artifact, destination, timeout=120)
        actual_size = destination.stat().st_size
        actual_digest = sha256_file(destination)
        if artifact["size"] is not None and actual_size != artifact["size"]:
            destination.unlink(missing_ok=True)
            fail("SIZE_MISMATCH", "Candidate size differs from its metadata", expected=artifact["size"], actual=actual_size)
        if not hmac.compare_digest(actual_digest, arguments.expected_sha256):
            destination.unlink(missing_ok=True)
            fail(
                "CHECKSUM_MISMATCH",
                "Candidate payload does not match the supplied independent reference; the download was removed",
                expected=arguments.expected_sha256,
                actual=actual_digest,
            )
        result = {
            "id": artifact["id"],
            "sha256": actual_digest,
            "size": actual_size,
            "referenceMatch": True,
            "manifestStatusUnchanged": artifact["verification"]["status"],
        }
        if arguments.extract:
            with tempfile.TemporaryDirectory(prefix=f"{artifact['id']}-probe-", dir=cache) as temporary:
                extraction_root = Path(temporary)
                extracted_count = extract_archive(artifact, destination, extraction_root)
                extracted_files = sorted(
                    path.relative_to(extraction_root).as_posix()
                    for path in extraction_root.rglob("*")
                    if path.is_file()
                )
                if len(extracted_files) != extracted_count:
                    fail("EXTRACTION_COUNT_MISMATCH", "Defensive extraction count differs from the extracted file listing")
                result["extractedFiles"] = extracted_files
                result["extractedFileCount"] = extracted_count
        manifest_modified = manifest_digest != sha256_file(manifest_path)
        if manifest_modified:
            fail("MANIFEST_CHANGED_DURING_PROBE", "The active manifest changed while the candidate was being probed")
        print(json.dumps({
            "ok": True,
            "candidate": result,
            "verification": "payload-sha256-recomputed-and-matched-supplied-reference",
            "manifestModified": manifest_modified,
            "manifestSha256": manifest_digest,
            "installationPermissionGranted": False,
            "note": "This probe does not promote the artifact, establish safety, or grant installation permission.",
        }, indent=2))
        return 0
    except AtlasExtensionError as error:
        print(json.dumps({"ok": False, "error": error.as_dict()}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
