#!/usr/bin/env python3
"""Recompute helper candidates without promoting them or granting installation.

The fixed probe child compares each download with independent publisher reference
metadata and defensively extracts it. This runner only combines bounded receipts;
it never edits a manifest, selects an artifact, starts a helper, or uploads bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
import urllib.parse

REPO_ROOT = Path(__file__).resolve().parents[1]
FORMAT = "atlas-helper-candidate-audit-v1"
MARKER = "<!-- atlas-helper-candidate-audit -->"
REFERENCE_TYPE = "github-release-api-asset-digest"


class CandidateError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _outside_repo(repo: Path, path: Path, label: str) -> Path:
    resolved = path.expanduser().resolve(strict=False)
    if resolved == repo or repo in resolved.parents:
        raise ValueError(f"{label} must be outside the Git repository")
    return resolved


def load_references(path: Path) -> list[dict[str, Any]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("format") != "atlas-helper-candidate-references-v1":
        raise ValueError("Unsupported candidate-reference format")
    candidates = document.get("candidates")
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 16:
        raise ValueError("Expected between 1 and 16 candidate references")
    seen: set[str] = set()
    for candidate in candidates:
        artifact_id = candidate.get("artifactId")
        if not isinstance(artifact_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}[a-z0-9]", artifact_id):
            raise ValueError("Invalid candidate artifactId")
        if artifact_id in seen:
            raise ValueError(f"Duplicate candidate artifactId: {artifact_id}")
        seen.add(artifact_id)
        if not re.fullmatch(r"[0-9a-f]{64}", candidate.get("expectedSha256", "")):
            raise ValueError(f"Invalid expected SHA-256 for {artifact_id}")
        if type(candidate.get("expectedSize")) is not int or candidate["expectedSize"] <= 0:
            raise ValueError(f"Invalid expected size for {artifact_id}")
        if candidate.get("referenceType") != REFERENCE_TYPE:
            raise ValueError(f"Unsupported reference type for {artifact_id}")
        parsed = urllib.parse.urlsplit(candidate.get("referenceUrl", ""))
        if (
            parsed.scheme != "https"
            or parsed.hostname != "api.github.com"
            or not re.fullmatch(
                r"/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/releases/tags/[A-Za-z0-9_.-]+",
                parsed.path,
            )
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(f"Invalid GitHub release reference URL for {artifact_id}")
    return candidates


def _json_output(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{\n")
        if start < 0:
            return None
        try:
            value = json.loads(text[start:])
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def _bounded_error(payload: dict[str, Any] | None, returncode: int) -> dict[str, Any]:
    candidate = payload.get("error") if payload and isinstance(payload.get("error"), dict) else payload
    if not isinstance(candidate, dict):
        return {"code": "PROBE_FAILED", "returncode": returncode}
    result: dict[str, Any] = {"code": str(candidate.get("code", "PROBE_FAILED"))[:120]}
    for key in ("message", "expected", "actual", "status"):
        value = candidate.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            result[key] = value if not isinstance(value, str) else value[:500]
    return result


def _base_result(candidate: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    return {
        "artifactId": candidate["artifactId"],
        "expectedSha256": candidate["expectedSha256"],
        "expectedSize": candidate["expectedSize"],
        "referenceType": candidate["referenceType"],
        "referenceUrl": candidate["referenceUrl"],
        "manifestStatusUnchanged": artifact["verification"]["status"],
    }


def _confirm_publisher_reference(candidate: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    artifact_url = urllib.parse.urlsplit(artifact["url"])
    reference_url = urllib.parse.urlsplit(candidate["referenceUrl"])
    artifact_match = re.fullmatch(
        r"/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/releases/download/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
        artifact_url.path,
    )
    reference_match = re.fullmatch(
        r"/repos/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/releases/tags/([A-Za-z0-9_.-]+)",
        reference_url.path,
    )
    asset_name = Path(urllib.parse.unquote(artifact_url.path)).name
    if (
        artifact_url.scheme != "https"
        or artifact_url.hostname != "github.com"
        or artifact_match is None
        or reference_match is None
        or artifact_match.group(1, 2, 3) != reference_match.group(1, 2, 3)
        or artifact_match.group(4) != asset_name
        or not asset_name
        or artifact_url.query
        or artifact_url.fragment
    ):
        raise CandidateError("REFERENCE_ARTIFACT_MISMATCH", "Publisher reference and artifact do not identify the same release asset")
    try:
        completed = subprocess.run(
            ["gh", "api", "--hostname", "api.github.com", reference_url.path.lstrip("/")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CandidateError("PUBLISHER_REFERENCE_QUERY_FAILED", str(error)[:500]) from error
    if completed.returncode != 0:
        raise CandidateError("PUBLISHER_REFERENCE_QUERY_FAILED", completed.stderr[:500])
    try:
        release = json.loads(completed.stdout)
        assets = release["assets"]
        matches = [asset for asset in assets if asset.get("name") == asset_name]
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as error:
        raise CandidateError("INVALID_PUBLISHER_REFERENCE", "Release metadata did not contain an asset list") from error
    if len(matches) != 1:
        raise CandidateError("PUBLISHER_ASSET_NOT_UNIQUE", f"Expected one publisher asset named {asset_name}")
    asset = matches[0]
    digest = asset.get("digest")
    if digest != f"sha256:{candidate['expectedSha256']}":
        raise CandidateError("PUBLISHER_DIGEST_CHANGED", "Live publisher digest differs from the checked-in reference")
    if asset.get("size") != candidate["expectedSize"]:
        raise CandidateError("PUBLISHER_SIZE_CHANGED", "Live publisher size differs from the checked-in reference")
    return {
        "publisherReferenceConfirmed": True,
        "publisherAssetName": asset_name,
    }


def _probe(
    repo: Path,
    manifest: Path,
    cache: Path,
    candidate: dict[str, Any],
    artifact: dict[str, Any],
    *,
    confirm_reference: bool,
) -> dict[str, Any]:
    base = _base_result(candidate, artifact)
    if artifact["verification"]["status"] == "verified":
        return {**base, "ok": False, "error": {"code": "ARTIFACT_ALREADY_VERIFIED"}}
    if artifact.get("sha256") is not None and artifact["sha256"] != candidate["expectedSha256"]:
        return {**base, "ok": False, "error": {"code": "REFERENCE_DIGEST_DIFFERS_FROM_MANIFEST"}}
    if artifact.get("size") is not None and artifact["size"] != candidate["expectedSize"]:
        return {**base, "ok": False, "error": {"code": "REFERENCE_SIZE_DIFFERS_FROM_MANIFEST"}}
    if confirm_reference:
        try:
            base.update(_confirm_publisher_reference(candidate, artifact))
        except CandidateError as error:
            return {**base, "ok": False, "error": {"code": error.code, "message": error.message}}
    command = [
        sys.executable,
        str(repo / "scripts" / "probe_artifact_candidate.py"),
        "--manifest", str(manifest),
        "--artifact-id", candidate["artifactId"],
        "--cache", str(cache),
        "--expected-sha256", candidate["expectedSha256"],
        "--extract",
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {**base, "ok": False, "error": {"code": "PROBE_TIMEOUT"}}
    except OSError as error:
        return {**base, "ok": False, "error": {"code": "PROBE_START_FAILED", "message": str(error)[:500]}}
    payload = _json_output(completed.stdout)
    if completed.returncode == 0 and payload and payload.get("ok") is True:
        probe_candidate = payload.get("candidate") or {}
        actual_digest = probe_candidate.get("sha256")
        actual_size = probe_candidate.get("size")
        extracted = probe_candidate.get("extractedFiles")
        if payload.get("manifestModified") is not False or payload.get("installationPermissionGranted") is not False:
            return {**base, "ok": False, "error": {"code": "UNSAFE_PROBE_RECEIPT"}}
        if probe_candidate.get("referenceMatch") is not True:
            return {**base, "ok": False, "error": {"code": "REFERENCE_MATCH_NOT_REPORTED"}}
        if actual_digest != candidate["expectedSha256"]:
            return {**base, "ok": False, "error": {"code": "RECOMPUTED_DIGEST_MISMATCH", "actual": str(actual_digest)[:64]}}
        if type(actual_size) is not int or actual_size != candidate["expectedSize"]:
            bounded_actual = actual_size if type(actual_size) is int else str(actual_size)[:120]
            return {**base, "ok": False, "error": {"code": "RECOMPUTED_SIZE_MISMATCH", "actual": bounded_actual}}
        if probe_candidate.get("manifestStatusUnchanged") != artifact["verification"]["status"]:
            return {**base, "ok": False, "error": {"code": "MANIFEST_STATUS_CHANGED"}}
        if not isinstance(extracted, list) or not all(isinstance(item, str) for item in extracted):
            return {**base, "ok": False, "error": {"code": "EXTRACTION_NOT_REPORTED"}}
        normalized = sorted(extracted)
        extraction_digest = hashlib.sha256(
            json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return {
            **base,
            "ok": True,
            "actualSha256": actual_digest,
            "actualSize": actual_size,
            "referenceMatch": True,
            "defensiveExtractionPassed": True,
            "extractedFileCount": len(normalized),
            "extractedFilesSha256": extraction_digest,
            "installationPermissionGranted": False,
        }
    failure = _json_output(completed.stderr)
    return {
        **base,
        "ok": False,
        "error": _bounded_error(failure, completed.returncode),
    }


def audit_candidates(
    repo: Path,
    manifest: Path,
    references: Path,
    cache: Path,
    *,
    confirm_references: bool = False,
) -> dict[str, Any]:
    repo = repo.resolve()
    manifest = manifest.resolve(strict=True)
    references = references.resolve(strict=True)
    cache = _outside_repo(repo, cache, "Artifact cache")
    before = _sha256(manifest)
    document = json.loads(manifest.read_text(encoding="utf-8"))
    artifacts = {item["id"]: item for item in document["artifacts"]}
    candidates = load_references(references)
    results: list[dict[str, Any]] = []
    for candidate in candidates:
        artifact = artifacts.get(candidate["artifactId"])
        if artifact is None:
            results.append({
                "artifactId": candidate["artifactId"],
                "ok": False,
                "error": {"code": "ARTIFACT_NOT_FOUND"},
            })
            continue
        results.append(_probe(
            repo,
            manifest,
            cache,
            candidate,
            artifact,
            confirm_reference=confirm_references,
        ))
    after = _sha256(manifest)
    unchanged = before == after
    return {
        "format": FORMAT,
        "ok": unchanged and all(item["ok"] for item in results),
        "scope": "candidate-recompute-and-defensive-extract-only",
        "livePublisherMetadataChecked": confirm_references,
        "manifestSha256": before,
        "manifestUnchanged": unchanged,
        "manifestModified": not unchanged,
        "installationPermissionGranted": False,
        "supportPromoted": False,
        "candidates": results,
        "note": "Publisher-reference matching and defensive extraction do not promote an artifact, establish safety or Windows behavior, select a helper, or grant installation permission.",
    }


def markdown_receipt(receipt: dict[str, Any], context: dict[str, str]) -> str:
    repository = context.get("GITHUB_REPOSITORY", "")
    run_id = context.get("GITHUB_RUN_ID", "")
    run_url = f"https://github.com/{repository}/actions/runs/{run_id}" if repository and run_id else "not available"
    lines = [
        MARKER,
        "",
        "# TubeHaus helper candidate audit",
        "",
        "**Candidate recompute only — no artifact promotion, helper selection, installation permission, or support promotion.**",
        "",
        f"- Commit: `{context.get('GITHUB_SHA', 'not available')}`",
        f"- Run: [{run_id or 'not available'}]({run_url})" if run_id else "- Run: not available",
        f"- Attempt: `{context.get('GITHUB_RUN_ATTEMPT', 'not available')}`",
        f"- Event: `{context.get('GITHUB_EVENT_NAME', 'not available')}`",
        "",
        "```json",
        json.dumps(receipt, indent=2),
        "```",
        "",
    ]
    text = "\n".join(lines)
    if len(text) > 60000:
        raise ValueError("Receipt exceeds the PR comment limit; refusing to truncate evidence")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json")
    parser.add_argument("--references", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "helper-candidate-references.json")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown-output", type=Path)
    parser.add_argument("--confirm-publisher-references", action="store_true")
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        output = _outside_repo(repo, arguments.output, "Receipt output")
        markdown_output = _outside_repo(repo, arguments.markdown_output, "Markdown output") if arguments.markdown_output else None
        receipt = audit_candidates(
            repo,
            arguments.manifest,
            arguments.references,
            arguments.cache,
            confirm_references=arguments.confirm_publisher_references,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        if markdown_output:
            markdown_output.parent.mkdir(parents=True, exist_ok=True)
            markdown_output.write_text(markdown_receipt(receipt, dict(os.environ)), encoding="utf-8")
        print(json.dumps(receipt, indent=2))
        return 0 if receipt["ok"] else 1
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": {"code": "AUDIT_INPUT_FAILED", "message": str(error)[:500]}}, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
