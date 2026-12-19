#!/usr/bin/env python3
"""Recompute pinned helper inputs without promotion, execution, or installation.

The register is immutable during a run. Downloads and npm tarballs are hashed as
bytes only: no package manager, lifecycle script, helper, or native build runs.
Use --offline to recompute an existing external cache without network access.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from typing import Any
import urllib.parse

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import http_fetch, sha256_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError  # noqa: E402

FORMAT = "atlas-helper-input-recompute-v1"
ID = re.compile(r"[a-z0-9][a-z0-9-]{1,94}[a-z0-9]")
SHA256 = re.compile(r"[0-9a-f]{64}")


class InputError(ValueError):
    pass


def _digest(path: Path) -> str:
    return sha256_file(path)


def _outside(repo: Path, value: Path, label: str) -> Path:
    path = value.expanduser().resolve(strict=False)
    if path == repo or repo in path.parents:
        raise InputError(f"{label} must be outside the Git repository")
    return path


def _repo_file(repo: Path, value: str) -> Path:
    relative = PurePosixPath(value)
    if relative.is_absolute() or ".." in relative.parts or "\\" in value:
        raise InputError("Repository evidence path must be a safe relative POSIX path")
    path = (repo / Path(*relative.parts)).resolve(strict=True)
    if path == repo or repo not in path.parents or not path.is_file():
        raise InputError("Repository evidence path does not identify a file inside the repository")
    return path


def _url(entry: dict[str, Any]) -> None:
    try:
        parsed = urllib.parse.urlsplit(entry.get("url", ""))
        port = parsed.port
    except ValueError as error:
        raise InputError(f"Invalid URL for {entry.get('id')}: {error}") from error
    hosts = entry.get("allowedHosts")
    if (
        parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
        or parsed.fragment or "\\" in entry["url"] or any(ord(c) < 32 for c in entry["url"])
        or not isinstance(hosts, list) or not hosts
        or not all(isinstance(host, str) and re.fullmatch(r"[a-z0-9.-]+", host) for host in hosts)
        or parsed.hostname.lower() not in hosts or len(set(hosts)) != len(hosts)
        or (port is not None and not 1 <= port <= 65535)
    ):
        raise InputError(f"Unsafe or inconsistent download pin for {entry.get('id')}")


def _common(entry: dict[str, Any], *, npm: bool = False) -> None:
    if not isinstance(entry.get("id"), str) or not ID.fullmatch(entry["id"]):
        raise InputError("Invalid helper input id")
    if entry.get("format") not in ({"zip", "tar.gz", "file"} if not npm else {"tar.gz"}):
        raise InputError(f"Invalid format for {entry['id']}")
    if type(entry.get("size")) is not int or entry["size"] <= 0:
        raise InputError(f"A positive payload-derived size is required for {entry['id']}")
    if not isinstance(entry.get("sha256"), str) or not SHA256.fullmatch(entry["sha256"]):
        raise InputError(f"Invalid SHA-256 for {entry['id']}")
    _url(entry)
    if npm:
        integrity = entry.get("integrity", "")
        if not isinstance(integrity, str) or not integrity.startswith("sha512-"):
            raise InputError(f"Invalid npm integrity for {entry['id']}")
        try:
            decoded = base64.b64decode(integrity[7:], validate=True)
        except ValueError as error:
            raise InputError(f"Invalid npm integrity for {entry['id']}") from error
        if len(decoded) != 64 or entry["allowedHosts"] != ["registry.npmjs.org"]:
            raise InputError(f"Invalid npm integrity or host for {entry['id']}")
        for key in ("dev", "optional", "hasInstallScript"):
            if type(entry.get(key)) is not bool:
                raise InputError(f"Invalid npm {key} flag for {entry['id']}")
        for key in ("os", "cpu", "libc"):
            value = entry.get(key)
            if value is not None and (
                not isinstance(value, list) or not value
                or not all(isinstance(item, str) and item for item in value)
            ):
                raise InputError(f"Invalid npm {key} platform constraint for {entry['id']}")
        for key in ("extractedFileCount", "extractedBytes", "maximumMemberBytes"):
            if type(entry.get(key)) is not int or entry[key] <= 0:
                raise InputError(f"Invalid npm archive {key} for {entry['id']}")
        if (
            entry["maximumMemberBytes"] > entry["extractedBytes"]
            or not isinstance(entry.get("extractedFilesSha256"), str)
            or not SHA256.fullmatch(entry["extractedFilesSha256"])
            or not isinstance(entry.get("archiveRoot"), str)
            or PurePosixPath(entry["archiveRoot"]).is_absolute()
            or len(PurePosixPath(entry["archiveRoot"]).parts) != 1
            or entry.get("packageJsonPath") != entry["archiveRoot"] + "/package.json"
        ):
            raise InputError(f"Invalid npm archive receipt for {entry['id']}")
        lifecycle = entry.get("lifecycleScripts")
        install_time = entry.get("installTimeScripts")
        if (
            not isinstance(lifecycle, dict) or not isinstance(install_time, dict)
            or not all(isinstance(key, str) and isinstance(value, str) and len(value) <= 4096 for key, value in lifecycle.items())
            or install_time != {key: value for key, value in lifecycle.items() if key in {"preinstall", "install", "postinstall"}}
            or entry["hasInstallScript"] != bool(install_time)
            or not isinstance(entry.get("packageJsonSha256"), str)
            or not SHA256.fullmatch(entry["packageJsonSha256"])
            or not isinstance(entry.get("packageJsonPath"), str)
            or ".." in PurePosixPath(entry["packageJsonPath"]).parts
        ):
            raise InputError(f"Invalid npm lifecycle metadata for {entry['id']}")


def load_register(repo: Path, path: Path) -> tuple[dict[str, Any], dict[str, Any], Path]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("format") != "atlas-helper-input-register-v1" or type(document.get("revision")) is not int:
        raise InputError("Unsupported helper input register")
    primary = document.get("primaryInputs")
    if not isinstance(primary, list) or not 1 <= len(primary) <= 64:
        raise InputError("Expected 1 to 64 primary inputs")
    seen: set[str] = set()
    incomplete: list[str] = []
    for entry in primary:
        if not isinstance(entry, dict) or type(entry.get("selected")) is not bool:
            raise InputError("Invalid primary input")
        if entry.get("id") in seen:
            raise InputError(f"Duplicate input id: {entry.get('id')}")
        seen.add(entry["id"])
        if entry.get("size") is None:
            incomplete.append(entry.get("id", "unknown"))
            # Validate all other fields while explicitly reporting the size gap.
            if not isinstance(entry.get("sha256"), str) or not SHA256.fullmatch(entry["sha256"]):
                raise InputError(f"Invalid SHA-256 for {entry['id']}")
            _url(entry)
            if entry.get("format") not in {"zip", "tar.gz", "file"}:
                raise InputError(f"Invalid format for {entry['id']}")
            continue
        _common(entry)
    lock = document.get("npmLock")
    if not isinstance(lock, dict) or not isinstance(lock.get("path"), str):
        raise InputError("Missing npm lock reference")
    npm_path = _repo_file(repo, lock["path"])
    if _digest(npm_path) != lock.get("sha256"):
        raise InputError("npm input inventory digest differs from the immutable register")
    npm = json.loads(npm_path.read_text(encoding="utf-8"))
    entries = npm.get("entries")
    if npm.get("format") != "atlas-helper-npm-inputs-v1" or not isinstance(entries, list):
        raise InputError("Unsupported npm input inventory")
    if lock.get("entryCount") != len(entries) or npm.get("entryCount") != len(entries) or not entries:
        raise InputError("npm input count mismatch")
    npm_seen: set[str] = set()
    paths: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise InputError("Invalid npm entry")
        _common(entry, npm=True)
        package_path = entry.get("packagePath", "")
        if (
            entry["id"] in npm_seen or package_path in paths
            or not package_path.startswith("node_modules/")
            or PurePosixPath(package_path).is_absolute()
            or ".." in PurePosixPath(package_path).parts
        ):
            raise InputError("Duplicate or unsafe npm entry")
        npm_seen.add(entry["id"])
        paths.add(package_path)
    if lock.get("totalBytes") != sum(entry["size"] for entry in entries):
        raise InputError("npm input byte total mismatch")
    install_time = {
        entry["packagePath"]: entry["installTimeScripts"] for entry in entries if entry["installTimeScripts"]
    }
    if (
        npm.get("lifecycleScriptPackageCount") != sum(bool(entry["lifecycleScripts"]) for entry in entries)
        or npm.get("installTimeScriptPackages") != install_time
        or lock.get("lifecycleScriptPackageCount") != npm.get("lifecycleScriptPackageCount")
        or lock.get("installTimeScriptPackages") != install_time
        or lock.get("archiveMetadataComplete") is not True
        or not isinstance(npm.get("platformSelection"), str)
    ):
        raise InputError("npm lifecycle/archive inventory mismatch")
    if document.get("pinsComplete") is not (not incomplete):
        raise InputError("pinsComplete does not match primary input size pins")
    return document, npm, npm_path


def _destination(cache: Path, entry: dict[str, Any], npm: bool) -> Path:
    suffix = ".tgz" if npm else {"zip": ".zip", "tar.gz": ".tar.gz", "file": ".bin"}[entry["format"]]
    return cache / ("npm" if npm else "primary") / f"{entry['id']}{suffix}"


def recompute_one(cache: Path, entry: dict[str, Any], *, npm: bool, offline: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": entry["id"], "url": entry["url"], "expectedSize": entry["size"],
        "expectedSha256": entry["sha256"], "offline": offline,
        "registerStatusUnchanged": entry.get("verification", {}).get("status"),
    }
    if npm:
        result["expectedIntegrity"] = entry["integrity"]
        result["packagePath"] = entry["packagePath"]
    destination = _destination(cache, entry, npm)
    try:
        if destination.exists():
            if not offline or not destination.is_file() or destination.is_symlink():
                raise InputError("CACHE_EXISTS: online runs refuse to overwrite; offline cache files must be regular non-links")
            result["cacheReuse"] = True
        else:
            if offline:
                raise InputError("OFFLINE_INPUT_MISSING")
            artifact = {
                "url": entry["url"], "allowedHosts": entry["allowedHosts"],
                "size": entry["size"], "maxExtractedBytes": entry["size"],
            }
            http_fetch(artifact, destination, timeout=120)
            result["cacheReuse"] = False
        actual_size = destination.stat().st_size
        actual_digest = _digest(destination)
        result.update({"actualSize": actual_size, "actualSha256": actual_digest})
        if actual_size != entry["size"]:
            raise InputError(f"SIZE_MISMATCH: expected {entry['size']}, got {actual_size}")
        if not hmac.compare_digest(actual_digest, entry["sha256"]):
            raise InputError("SHA256_MISMATCH")
        if npm:
            integrity = "sha512-" + base64.b64encode(hashlib.sha512(destination.read_bytes()).digest()).decode("ascii")
            result["actualIntegrity"] = integrity
            if not hmac.compare_digest(integrity, entry["integrity"]):
                raise InputError("SHA512_INTEGRITY_MISMATCH")
        result["ok"] = True
    except (InputError, AtlasExtensionError, OSError) as error:
        result.update({"ok": False, "error": str(error)[:500]})
        # A failed new download is never left as seemingly reusable evidence.
        if not result.get("cacheReuse") and destination.exists():
            destination.unlink(missing_ok=True)
    return result



ACTIVE_REDUCED_CORE_PATHS = (
    "extensions/tubehaus/tubehaus.manifest.json",
    "extensions/tubehaus/patches/native-windows-runtime.main-41edb3d.proposed.json",
    "extensions/tubehaus/patches/native_router.py",
)


def _active_reduced_core_hashes(repo: Path) -> dict[str, str]:
    return {relative: _digest(_repo_file(repo, relative)) for relative in ACTIVE_REDUCED_CORE_PATHS}

def recompute(
    repo: Path, register_path: Path, cache: Path, *, input_ids: list[str],
    all_primary: bool, all_npm: bool, offline: bool,
    ci: bool = False, plan_path: Path | None = None,
) -> dict[str, Any]:
    if ci and (offline or plan_path is None or os.environ.get("GITHUB_ACTIONS") != "true"):
        raise InputError("CI receipts require GitHub Actions, online recompute, and an exact plan file")
    repo = repo.resolve()
    register_path = register_path.resolve(strict=True)
    cache = _outside(repo, cache, "Input cache")
    before_register = _digest(register_path)
    document, npm, npm_path = load_register(repo, register_path)
    before_npm = _digest(npm_path)
    active_before = _active_reduced_core_hashes(repo)
    plan_before = _digest(plan_path.resolve(strict=True)) if plan_path else None
    planned_active = None
    if plan_path:
        plan_document = json.loads(plan_path.resolve(strict=True).read_text(encoding="utf-8"))
        planned_active = plan_document.get("activeFilesSha256")
        if not isinstance(planned_active, dict) or planned_active.get(ACTIVE_REDUCED_CORE_PATHS[0]) != plan_document.get("activeManifestSha256"):
            raise InputError("Plan lacks exact active reduced-core file hashes")
    primary = {entry["id"]: entry for entry in document["primaryInputs"]}
    unknown = sorted(set(input_ids) - set(primary) - {entry["id"] for entry in npm["entries"]})
    if unknown:
        raise InputError("Unknown input ids: " + ", ".join(unknown))
    selected_primary = [entry for entry in document["primaryInputs"] if (all_primary and entry["selected"]) or entry["id"] in input_ids]
    npm_by_id = {entry["id"]: entry for entry in npm["entries"]}
    selected_npm = [entry for entry in npm["entries"] if all_npm or entry["id"] in input_ids]
    if not selected_primary and not selected_npm:
        raise InputError("Select at least one input, --all-primary, or --all-npm")
    incomplete = [entry["id"] for entry in selected_primary if entry["size"] is None]
    if ci and incomplete:
        results = []
        for entry in selected_primary:
            missing = entry["size"] is None
            results.append({
                "id": entry["id"], "url": entry["url"], "expectedSize": entry["size"],
                "expectedSha256": entry["sha256"], "offline": False, "ok": False,
                "error": ("SIZE_PIN_MISSING: refusing an unbounded download" if missing else
                          "NOT_RUN: complete primary size-pin preflight failed"),
            })
        results.extend({
            "id": entry["id"], "url": entry["url"], "expectedSize": entry["size"],
            "expectedSha256": entry["sha256"], "expectedIntegrity": entry["integrity"],
            "packagePath": entry["packagePath"], "offline": False, "ok": False,
            "error": "NOT_RUN: complete primary size-pin preflight failed",
        } for entry in selected_npm)
    else:
        results = [recompute_one(cache, entry, npm=False, offline=offline) for entry in selected_primary if entry["size"] is not None]
        results.extend(recompute_one(cache, entry, npm=True, offline=offline) for entry in selected_npm)
        for input_id in incomplete:
            entry = primary[input_id]
            results.append({
                "id": input_id, "url": entry["url"], "expectedSize": None,
                "expectedSha256": entry["sha256"], "offline": offline, "ok": False,
                "error": "SIZE_PIN_MISSING: refusing an unbounded download; revise the register with a bound and payload-derived size",
            })
    unchanged = before_register == _digest(register_path) and before_npm == _digest(npm_path)
    active_after = _active_reduced_core_hashes(repo)
    plan_after = _digest(plan_path.resolve(strict=True)) if plan_path else None
    planned_manifest = planned_active.get(ACTIVE_REDUCED_CORE_PATHS[0]) if isinstance(planned_active, dict) else None
    manifest_modified = active_before[ACTIVE_REDUCED_CORE_PATHS[0]] != active_after[ACTIVE_REDUCED_CORE_PATHS[0]] or (
        planned_manifest is not None and active_before[ACTIVE_REDUCED_CORE_PATHS[0]] != planned_manifest
    )
    active_modified = active_before != active_after or (
        planned_active is not None and active_before != planned_active
    )
    active_matches_plan = None if planned_active is None else active_before == planned_active
    plan_modified = plan_before is not None and plan_before != plan_after
    ci_receipt = None
    if ci:
        repository = os.environ.get("GITHUB_REPOSITORY", "")
        run_id = os.environ.get("GITHUB_RUN_ID", "")
        commit = os.environ.get("GITHUB_SHA", "")
        server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
        if (not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) or not run_id.isdigit()
                or not re.fullmatch(r"[0-9a-f]{40}", commit) or server != "https://github.com"):
            raise InputError("Invalid GitHub Actions receipt metadata")
        ci_receipt = {
            "repository": repository, "runId": run_id, "runAttempt": os.environ.get("GITHUB_RUN_ATTEMPT", ""),
            "commitSha": commit, "runUrl": f"{server}/{repository}/actions/runs/{run_id}",
        }
    all_selected = bool(results) and all(result["ok"] for result in results)
    return {
        "format": FORMAT,
        "ok": unchanged and not active_modified and not plan_modified and all_selected,
        "scope": "ci-payload-verification-no-execution" if ci else "local-byte-recompute-only-no-execution",
        "offline": offline,
        **({"ci": ci_receipt} if ci else {}),
        **({"planSha256": plan_before, "planModified": plan_modified} if plan_path else {}),
        "registerSha256": before_register,
        "registerRevision": document["revision"],
        "npmInventorySha256": before_npm,
        "registerUnchanged": unchanged,
        "manifestModified": manifest_modified,
        "activeFilesModified": active_modified,
        "activeFilesMatchPlan": active_matches_plan,
        "activeFilesSha256": active_before,
        "installationPermissionGranted": False,
        "supportPromoted": False,
        "completeRegisterCoverage": bool(all_primary and all_npm and not incomplete and not active_modified and not plan_modified and all_selected),
        "selectedInputCount": len(results),
        "passedInputCount": sum(result["ok"] for result in results),
        "inputs": results,
        "note": "A matching receipt establishes exact-byte equality only. It does not establish safety, Windows behavior, independent review, or installation permission.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "all-helper-input-register.json")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--input", action="append", default=[], dest="input_ids")
    parser.add_argument("--all-primary", action="store_true")
    parser.add_argument("--all-npm", action="store_true")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--ci-receipt", action="store_true", help="Bind an online full recompute to GitHub Actions and --plan")
    parser.add_argument("--plan", type=Path, help="Exact staging plan whose SHA-256 is bound into the receipt")
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        output = _outside(repo, arguments.output, "Receipt output")
        receipt = recompute(
            repo, arguments.register, arguments.cache, input_ids=arguments.input_ids,
            all_primary=arguments.all_primary, all_npm=arguments.all_npm, offline=arguments.offline,
            ci=arguments.ci_receipt, plan_path=arguments.plan,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "ok": receipt["ok"], "selectedInputCount": receipt["selectedInputCount"],
            "passedInputCount": receipt["passedInputCount"],
            "failedInputCount": receipt["selectedInputCount"] - receipt["passedInputCount"],
            "completeRegisterCoverage": receipt["completeRegisterCoverage"],
            "registerUnchanged": receipt["registerUnchanged"],
            "manifestModified": receipt["manifestModified"],
            "activeFilesModified": receipt["activeFilesModified"],
            "activeFilesMatchPlan": receipt["activeFilesMatchPlan"],
            "planModified": receipt.get("planModified"),
            "planSha256": receipt.get("planSha256"),
            "registerSha256": receipt["registerSha256"],
            "npmInventorySha256": receipt["npmInventorySha256"],
        }, indent=2))
        return 0 if receipt["ok"] else 1
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": {"code": "INPUT_RECOMPUTE_FAILED", "message": str(error)[:500]}}, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
