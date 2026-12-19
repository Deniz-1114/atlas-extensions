#!/usr/bin/env python3
"""Check or execute a reviewed, hash-gated helper staging plan.

Default operation is check-only. Execution is external-temporary staging, never
installation: it requires a reviewed plan, two current independent reviews, a
complete GitHub Actions recompute receipt, exact size/hash pins, and an external
Windows Job supervisor. No shell, package manager, or lifecycle script is run.
"""

from __future__ import annotations

import argparse
import base64
import csv
from datetime import datetime
import hashlib
import hmac
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Any
import urllib.parse
import urllib.request
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import extract_archive  # noqa: E402
from atlas_ext.errors import AtlasExtensionError  # noqa: E402
from atlas_ext.install import apply_source_adaptation  # noqa: E402
from atlas_ext.paths import safe_join  # noqa: E402
from scripts.recompute_helper_inputs import (  # noqa: E402
    FORMAT as RECOMPUTE_FORMAT, InputError, _digest, _outside, _repo_file,
    load_register, recompute_one,
)

PLAN_FORMAT = "atlas-helper-staging-plan-v1"
REPOSITORY = "Deniz-1114/atlas-extensions"
SHA256 = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"[a-z0-9][a-z0-9-]{1,94}[a-z0-9]")
ACTIONS = {"extract", "extract-npm", "apply-adaptation", "build-bgutil-wheel", "copy-file", "audit-lifecycle", "run"}
ALLOWED_EXECUTABLES = {"node.exe", "cmake.exe", "ninja.exe", "clang.exe", "clang++.exe", "python.exe", "whisper-cli.exe", "caddy.exe"}
FORBIDDEN_ENV = re.compile(r"(?:TOKEN|SECRET|PASSWORD|PROXY|NODE_OPTIONS|PYTHONPATH|KEY)", re.I)
IMPLEMENTATION_PATHS = (
    ".github/workflows/helper-candidate-audit.yml",
    ".github/workflows/helper-infrastructure.yml",
    "extensions/tubehaus/patches/all-helpers/Caddyfile",
    "extensions/tubehaus/patches/all-helpers/helper_job_supervisor.py",
    "extensions/tubehaus/patches/all-helpers/helper_process.py",
    "extensions/tubehaus/patches/all-helpers/yt_dlp_launcher.py",
    "scripts/audit_helper_candidates.py",
    "scripts/execute_helper_plan.py",
    "scripts/probe_artifact_candidate.py",
    "scripts/recompute_helper_inputs.py",
    "tests/test_audit_helper_candidates.py",
    "tests/test_helper_infrastructure.py",
    "tests/test_probe_artifact_candidate.py",
)


class PlanError(ValueError):
    pass


def _relative(value: Any, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not value and not allow_empty) or "\\" in value or any(ord(c) < 32 for c in value):
        raise PlanError(f"Invalid {label}")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or (not allow_empty and value in ("", ".")):
        raise PlanError(f"Unsafe {label}")
    return path.as_posix()


def _sha(value: Any, label: str, *, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if not isinstance(value, str) or not SHA256.fullmatch(value):
        raise PlanError(f"Invalid {label}")
    return value


def _npm_selection(npm: dict[str, Any], selection: str) -> list[dict[str, Any]]:
    if selection not in {"build-windows-x64", "runtime-windows-x64"}:
        raise PlanError("Unknown npm selection")
    return [
        entry for entry in npm["entries"]
        if (entry["os"] is None or "win32" in entry["os"])
        and (entry["cpu"] is None or "x64" in entry["cpu"])
        and entry["libc"] is None
        and (selection == "build-windows-x64" or not entry["dev"])
    ]


def load_plan(repo: Path, plan_path: Path, register_path: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("format") != PLAN_FORMAT or plan.get("status") not in {"proposed", "reviewed"}:
        raise PlanError("Unsupported staging plan")
    if plan.get("repository") != REPOSITORY:
        raise PlanError("Plan repository is invalid")
    _sha(plan.get("activeManifestSha256"), "active manifest SHA-256")
    active_files = plan.get("activeFilesSha256")
    expected_active = {
        "extensions/tubehaus/tubehaus.manifest.json",
        "extensions/tubehaus/patches/native-windows-runtime.main-41edb3d.proposed.json",
        "extensions/tubehaus/patches/native_router.py",
    }
    if not isinstance(active_files, dict) or set(active_files) != expected_active:
        raise PlanError("Plan must pin exactly the three active reduced-core files")
    for relative, digest in active_files.items():
        _relative(relative, "active reduced-core path")
        _sha(digest, "active reduced-core SHA-256")
    if active_files["extensions/tubehaus/tubehaus.manifest.json"] != plan["activeManifestSha256"]:
        raise PlanError("Active manifest hash fields disagree")
    implementation = plan.get("implementationFilesSha256")
    if not isinstance(implementation, dict) or set(implementation) != set(IMPLEMENTATION_PATHS):
        raise PlanError("Plan must pin the exact helper implementation and test file set")
    for relative, digest in implementation.items():
        _relative(relative, "helper implementation path")
        _sha(digest, "helper implementation SHA-256")
    register, npm, _ = load_register(repo, register_path)
    if plan.get("inputRegisterRevision") != register["revision"]:
        raise PlanError("Plan input register revision is stale")
    primary = {entry["id"]: entry for entry in register["primaryInputs"]}
    npm_by_id = {entry["id"]: entry for entry in npm["entries"]}
    entries = {**primary, **npm_by_id}
    required = plan.get("requiredInputs")
    if not isinstance(required, list) or not required or len(set(required)) != len(required):
        raise PlanError("requiredInputs must be a nonempty unique list")
    for input_id in required:
        if input_id not in primary or not primary[input_id].get("selected"):
            raise PlanError(f"Required primary input is unknown or unselected: {input_id}")
    steps = plan.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 128:
        raise PlanError("Expected 1 to 128 staging steps")
    seen: set[str] = set()
    audit_indexes = [index for index, step in enumerate(steps) if isinstance(step, dict) and step.get("action") == "audit-lifecycle"]
    if len(audit_indexes) != 1:
        raise PlanError("Exactly one lifecycle audit step is required")
    audit_index = audit_indexes[0]
    referenced: set[str] = set()
    for index, step in enumerate(steps):
        if not isinstance(step, dict) or not isinstance(step.get("id"), str) or not ID.fullmatch(step["id"]) or step["id"] in seen:
            raise PlanError("Invalid or duplicate step id")
        seen.add(step["id"])
        action = step.get("action")
        if action not in ACTIONS:
            raise PlanError(f"Unsupported action: {action}")
        if action in {"extract-npm", "run"} and index < audit_index:
            raise PlanError("Lifecycle audit must precede extraction and execution")
        if action == "extract":
            input_id = step.get("input")
            if input_id not in primary:
                raise PlanError("extract requires a primary input")
            referenced.add(input_id)
            if primary[input_id]["format"] != step.get("format"):
                raise PlanError("Extract format differs from its input")
            _relative(step.get("destination"), "extract destination")
            if type(step.get("stripComponents")) is not int or step["stripComponents"] < 0:
                raise PlanError("Invalid stripComponents")
            if not isinstance(step.get("include"), list) or not all(isinstance(item, str) for item in step["include"]):
                raise PlanError("Invalid extraction include list")
            if primary[input_id]["format"] == "file" and (step["stripComponents"] != 0 or step["include"]):
                raise PlanError("File extraction requires stripComponents=0 and no includes")
            if type(step.get("maxExtractedBytes")) is not int or not 1 <= step["maxExtractedBytes"] <= 20 * 1024**3:
                raise PlanError("Invalid extraction budget")
            for key in ("expectedExtractedFileCount", "expectedExtractedBytes"):
                if step.get(key) is not None and (type(step[key]) is not int or step[key] <= 0):
                    raise PlanError(f"Invalid {key}")
            _sha(step.get("expectedExtractedFilesSha256"), "expected extraction listing", optional=True)
        elif action == "extract-npm":
            selected = _npm_selection(npm, step.get("selection"))
            if not selected:
                raise PlanError("Empty npm selection")
            _relative(step.get("destination"), "npm destination")
            referenced.update(entry["id"] for entry in selected)
        elif action == "copy-file":
            source = _relative(step.get("source"), "copy source")
            source_path = _repo_file(repo, source)
            _relative(step.get("destination"), "copy destination")
            if _digest(source_path) != step.get("sha256"):
                raise PlanError("Copy source does not match its pinned SHA-256")
            if type(step.get("executable")) is not bool:
                raise PlanError("copy-file executable flag must be boolean")
        elif action == "build-bgutil-wheel":
            input_id = step.get("input")
            if input_id != "bgutil-wheel-original":
                raise PlanError("bgutil wheel building requires the exact original wheel input")
            referenced.add(input_id)
            _relative(step.get("sourceRoot"), "bgutil source root")
            _relative(step.get("destination"), "bgutil wheel destination")
            _relative(step.get("pluginDestination"), "bgutil plugin destination")
            for key in ("expectedExtractedFileCount", "expectedExtractedBytes"):
                if step.get(key) is not None and (type(step[key]) is not int or step[key] <= 0):
                    raise PlanError(f"Invalid {key}")
            _sha(step.get("expectedExtractedFilesSha256"), "adapted wheel layout", optional=True)
            adaptation = _relative(step.get("adaptation"), "bgutil adaptation")
            if _digest(_repo_file(repo, adaptation)) != step.get("adaptationSha256"):
                raise PlanError("bgutil adaptation does not match its pinned SHA-256")
            adaptation_document = json.loads(_repo_file(repo, adaptation).read_text(encoding="utf-8"))
            if adaptation_document.get("id") != "bgutil-authenticated-loopback-2-0-2" or step.get("upstreamCommit") != adaptation_document.get("upstreamCommit"):
                raise PlanError("Invalid bgutil wheel adaptation identity")
            if adaptation_document.get("runtimeExcludedPaths") != [
                "server/src/generate_once.ts", "plugin/yt_dlp_plugins/extractor/getpot_bgutil_script.py",
            ]:
                raise PlanError("bgutil runtime exclusions are not exact")
            security_gate = adaptation_document.get("securityGate", "")
            if "remote interpreter" not in security_gate or "not a security sandbox" not in security_gate:
                raise PlanError("bgutil remote-interpreter security gate is missing")
            _sha(step.get("expectedWheelSha256"), "adapted wheel SHA-256", optional=True)
        elif action == "apply-adaptation":
            _relative(step.get("programRoot"), "program root", allow_empty=True)
            adaptation = _relative(step.get("adaptation"), "adaptation path")
            if _digest(_repo_file(repo, adaptation)) != step.get("adaptationSha256"):
                raise PlanError("Adaptation does not match its pinned SHA-256")
            adaptation_document = json.loads(_repo_file(repo, adaptation).read_text(encoding="utf-8"))
            if not re.fullmatch(r"[0-9a-f]{40}", step.get("upstreamCommit", "")) or adaptation_document.get("upstreamCommit") != step["upstreamCommit"]:
                raise PlanError("Adaptation upstream commit does not match the step")
            package_root = _relative(step.get("packageRoot"), "package root")
            package_root_path = (repo / package_root).resolve(strict=True)
            if repo not in package_root_path.parents or not package_root_path.is_dir():
                raise PlanError("Invalid package root")
        elif action == "audit-lifecycle":
            if step.get("execution") != "disabled-manual-extraction" or step.get("expectedInstallTimeScripts") != npm["installTimeScriptPackages"]:
                raise PlanError("Lifecycle audit does not match the exact npm install-time script set")
        elif action == "run":
            executable = _relative(step.get("executablePath"), "executable path")
            if PurePosixPath(executable).name.lower() not in ALLOWED_EXECUTABLES:
                raise PlanError("Executable is not in the reviewed staging allowlist")
            _sha(step.get("executableSha256"), "executable SHA-256", optional=True)
            _relative(step.get("cwd"), "run cwd")
            argv = step.get("argv")
            if not isinstance(argv, list) or not 1 <= len(argv) <= 64:
                raise PlanError("run requires 1 to 64 fixed arguments")
            if any(not isinstance(argument, str) or not argument or len(argument) > 4096 or any(ord(c) < 32 for c in argument) for argument in argv):
                raise PlanError("Unsafe fixed argument")
            basename = PurePosixPath(executable).name.lower()
            forbidden = {"-e", "--eval", "-p", "--print"} if basename == "node.exe" else {"-c", "--command"} if basename == "python.exe" else set()
            runtime_arguments = argv
            for index, argument in enumerate(argv):
                if not argument.startswith("-"):
                    runtime_arguments = argv[:index]
                    break
            lowered = [argument.lower() for argument in runtime_arguments]
            if forbidden.intersection(lowered) or any(argument.startswith(("--eval=", "--print=")) for argument in lowered):
                raise PlanError("Inline/eval execution is forbidden in runtime options")
            if type(step.get("timeoutSeconds")) is not int or not 1 <= step["timeoutSeconds"] <= 3600:
                raise PlanError("Invalid run timeout")
            env = step.get("env", {})
            paths = step.get("pathEntries", [])
            if not isinstance(env, dict) or not isinstance(paths, list):
                raise PlanError("Invalid run environment")
            for key, value in env.items():
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", key) or key.upper() in {"PATH", "TEMP", "TMP", "SYSTEMROOT", "WINDIR"} or FORBIDDEN_ENV.search(key) or not isinstance(value, str) or any(ord(c) < 32 for c in value):
                    raise PlanError("Unsafe run environment")
            if len({key.casefold() for key in env}) != len(env):
                raise PlanError("Unsafe case-insensitive duplicate run environment key")
            if not all(isinstance(value, str) for value in paths):
                raise PlanError("Invalid run path entries")
            for value in paths:
                _relative(value, "run path entry")
    if set(required) - referenced:
        raise PlanError("Declared required inputs are not referenced by a staging step")
    return plan, register, npm, entries


def _review_digest(plan: dict[str, Any]) -> str:
    content = {key: value for key, value in plan.items() if key != "independentReviews"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _review_gates(plan: dict[str, Any], plan_path: Path, register_path: Path, register: dict[str, Any], npm_path: Path, repo: Path) -> list[str]:
    gates: list[str] = []
    if plan["status"] != "reviewed":
        gates.append("plan is not reviewed")
    if plan.get("executionBlocked"):
        gates.append("plan declares unresolved execution blockers")
    if not register["pinsComplete"]:
        gates.append("one or more selected primary inputs lack a payload size")
    for relative, expected in plan["activeFilesSha256"].items():
        if _digest(_repo_file(repo, relative)) != expected:
            gates.append("active reduced-core file changed; revise and re-review the plan: " + relative)
    for relative, expected in plan["implementationFilesSha256"].items():
        if _digest(_repo_file(repo, relative)) != expected:
            gates.append("helper implementation changed; revise and re-review the plan: " + relative)
    plan_digest = _review_digest(plan)
    npm_digest = _digest(npm_path)
    reviews = plan.get("independentReviews")
    if not isinstance(reviews, list):
        reviews = []
        gates.append("independentReviews must be a list")
    reviewers: set[str] = set()
    for review in reviews:
        if not isinstance(review, dict):
            gates.append("invalid independent review")
            continue
        reviewer_value = review.get("reviewer", "")
        reviewer = reviewer_value if isinstance(reviewer_value, str) else ""
        commit_value = review.get("reviewedCommitSha256", "")
        commit = commit_value if isinstance(commit_value, str) else ""
        pull_request = review.get("pullRequest")
        review_id = review.get("reviewId")
        url_value = review.get("url", "")
        try:
            url = urllib.parse.urlsplit(url_value if isinstance(url_value, str) else "")
            port = url.port
        except ValueError:
            url = urllib.parse.urlsplit("")
            port = -1
        expected_path = f"/{REPOSITORY}/pull/{pull_request}"
        valid = (
            re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", reviewer) is not None
            and reviewer.lower() != "deniz-1114"
            and reviewer.lower() not in reviewers
            and type(pull_request) is int and pull_request > 0
            and type(review_id) is int and review_id > 0
            and re.fullmatch(r"[0-9a-f]{40}", commit) is not None
            and url.scheme == "https" and url.hostname == "github.com"
            and url.path.rstrip("/") == expected_path
            and not url.query and not url.fragment and not url.username and not url.password
            and port in (None, 443)
            and review.get("reviewedPlanSha256") == plan_digest
            and review.get("reviewedRegisterSha256") == _digest(register_path)
            and review.get("reviewedNpmInventorySha256") == npm_digest
        )
        if valid:
            reviewers.add(reviewer.lower())
        else:
            gates.append("independent review is invalid, duplicate, non-independent, or not current")
    if len(reviewers) < 2:
        gates.append("two distinct current independent trust reviews are required")
    for step in plan["steps"]:
        if step["action"] in {"apply-adaptation", "build-bgutil-wheel"}:
            adaptation_path = _repo_file(repo, step["adaptation"])
            adaptation_document = json.loads(adaptation_path.read_text(encoding="utf-8"))
            if adaptation_document.get("status") != "reviewed":
                gates.append(f"adaptation is not reviewed for {step['id']}")
        if step["action"] == "build-bgutil-wheel" and (step.get("expectedWheelSha256") is None or step.get("expectedExtractedFileCount") is None or step.get("expectedExtractedBytes") is None or step.get("expectedExtractedFilesSha256") is None):
            gates.append(f"adapted wheel hash or extracted layout is not pinned for {step['id']}")
        if step["action"] == "run" and step.get("executableSha256") is None:
            gates.append(f"executable hash is not pinned for {step['id']}")
        if step["action"] == "extract" and (
            step.get("expectedExtractedFileCount") is None or step.get("expectedExtractedBytes") is None
            or step.get("expectedExtractedFilesSha256") is None
        ):
            gates.append(f"extracted layout is not pinned for {step['id']}")
    if os.name != "nt":
        gates.append("execution requires Windows")
    if not os.environ.get("ATLAS_HELPER_JOB_NAME"):
        gates.append("external Windows Job supervisor is not present")
    return sorted(set(gates))


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):
        raise PlanError("GitHub review API redirects are forbidden")


def _fetch_github_review_page(pull_request: int, page: int) -> list[dict[str, Any]]:
    """Fetch one bounded review page from a fixed numeric API URL."""
    if type(pull_request) is not int or not 1 <= pull_request <= 2**31 - 1 or type(page) is not int or not 1 <= page <= 10:
        raise PlanError("Invalid GitHub review API identity")
    url = f"https://api.github.com/repos/{REPOSITORY}/pulls/{pull_request}/reviews?per_page=100&page={page}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "atlas-helper-review-verifier-2",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler())
    with opener.open(request, timeout=20) as response:
        if response.status != 200 or response.geturl() != url:
            raise PlanError("GitHub review API returned an unexpected response origin or status")
        data = response.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise PlanError("GitHub review API response exceeded 1 MiB")
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, list) or len(payload) > 100 or not all(isinstance(item, dict) for item in payload):
        raise PlanError("GitHub review API response is not a bounded review list")
    return payload


def _fetch_github_reviews(pull_request: int) -> list[dict[str, Any]]:
    reviews: list[dict[str, Any]] = []
    for page in range(1, 11):
        payload = _fetch_github_review_page(pull_request, page)
        reviews.extend(payload)
        if len(payload) < 100:
            return reviews
    raise PlanError("GitHub review history exceeds the 1,000-review verification bound")


def _review_recency_key(payload: dict[str, Any]) -> tuple[datetime, int]:
    submitted = payload.get("submitted_at")
    review_id = payload.get("id")
    if not isinstance(submitted, str) or type(review_id) is not int:
        raise PlanError("GitHub review lacks a numeric id or submission timestamp")
    try:
        parsed = datetime.fromisoformat(submitted[:-1] + "+00:00" if submitted.endswith("Z") else submitted)
    except ValueError as error:
        raise PlanError("GitHub review has an invalid submission timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise PlanError("GitHub review timestamp lacks a timezone")
    return parsed, review_id


def _external_review_gates(
    plan: dict[str, Any], register_path: Path, npm_path: Path, ancestor_commits: set[str],
) -> list[str]:
    """Verify current review decisions and bindings; human independence remains a trust decision."""
    gates: list[str] = []
    valid_reviewers: set[str] = set()
    if not isinstance(ancestor_commits, set) or any(
        not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None
        for commit in ancestor_commits
    ):
        return ["validated review-commit ancestry is required for GitHub review verification"]
    plan_digest = _review_digest(plan)
    register_digest = _digest(register_path)
    npm_digest = _digest(npm_path)
    reviews = plan.get("independentReviews")
    if not isinstance(reviews, list):
        return ["independentReviews must be a list for GitHub verification"]
    grouped: dict[int, list[dict[str, Any]]] = {}
    for review in reviews:
        if not isinstance(review, dict):
            gates.append("invalid review metadata during GitHub verification")
            continue
        pull_request = review.get("pullRequest")
        review_id = review.get("reviewId")
        reviewer = review.get("reviewer")
        if (
            type(pull_request) is not int or not 1 <= pull_request <= 2**31 - 1
            or type(review_id) is not int or review_id <= 0 or not isinstance(reviewer, str)
        ):
            gates.append("invalid numeric review identity during GitHub verification")
            continue
        grouped.setdefault(pull_request, []).append(review)
    for pull_request, metadata_reviews in sorted(grouped.items()):
        try:
            payloads = _fetch_github_reviews(pull_request)
            by_id: dict[int, dict[str, Any]] = {}
            latest_decisions: dict[str, tuple[tuple[datetime, int], dict[str, Any]]] = {}
            for payload in payloads:
                review_id = payload.get("id")
                if type(review_id) is not int or review_id in by_id:
                    raise PlanError("GitHub review list has a missing or duplicate numeric id")
                by_id[review_id] = payload
                recency = _review_recency_key(payload)
                user = payload.get("user")
                login = user.get("login") if isinstance(user, dict) else None
                state = payload.get("state")
                if not isinstance(login, str) or not login or not isinstance(state, str):
                    raise PlanError("GitHub review list has an invalid reviewer or state")
                if state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
                    folded = login.casefold()
                    if folded not in latest_decisions or recency > latest_decisions[folded][0]:
                        latest_decisions[folded] = (recency, payload)
            expected_pull_url = f"https://api.github.com/repos/{REPOSITORY}/pulls/{pull_request}"
            for review in metadata_reviews:
                review_id = review["reviewId"]
                reviewer = review["reviewer"]
                folded = reviewer.casefold()
                payload = by_id.get(review_id)
                if payload is None:
                    gates.append(f"GitHub review {review_id} is absent from the pull request review list")
                    continue
                user = payload.get("user")
                login = user.get("login") if isinstance(user, dict) else None
                commit = review.get("reviewedCommitSha256")
                body = payload.get("body")
                markers = ("ATLAS-TRUST-REVIEW-v1", plan_digest, register_digest, npm_digest, commit)
                association = payload.get("author_association")
                latest = latest_decisions.get(folded)
                valid = (
                    payload.get("pull_request_url") == expected_pull_url
                    and isinstance(login, str) and login.casefold() == folded
                    and folded != "deniz-1114" and login.casefold() != "deniz-1114"
                    and payload.get("state") == "APPROVED"
                    and latest is not None and latest[1] is payload
                    and isinstance(commit, str) and commit in ancestor_commits
                    and payload.get("commit_id") == commit
                    and isinstance(association, str)
                    and association in {"NONE", "CONTRIBUTOR", "COLLABORATOR", "MEMBER", "FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER"}
                    and isinstance(body, str)
                    and all(isinstance(marker, str) and marker in body for marker in markers)
                    and folded not in valid_reviewers
                )
                if valid:
                    valid_reviewers.add(folded)
                else:
                    gates.append(f"GitHub review {review_id} is not an approved, current, non-owner hash-bound review")
        except (OSError, ValueError, PlanError, json.JSONDecodeError) as error:
            gates.append(f"GitHub pull request {pull_request} review verification failed: {str(error)[:200]}")
    if len(valid_reviewers) < 2:
        gates.append("two verified distinct non-owner GitHub approvals are required")
    return sorted(set(gates))


def _receipt_gates(receipt_path: Path | None, plan: dict[str, Any], plan_path: Path, register_path: Path, npm_path: Path, expected_commit: str | None = None) -> list[str]:
    if receipt_path is None:
        return ["complete CI recompute receipt is required"]
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        register = json.loads(register_path.read_text(encoding="utf-8"))
        npm = json.loads(npm_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [f"invalid recompute receipt: {error}"]
    if not isinstance(receipt, dict):
        return ["invalid recompute receipt: expected an object"]
    ci = receipt.get("ci")
    expected_url = f"https://github.com/{REPOSITORY}/actions/runs/{ci.get('runId')}" if isinstance(ci, dict) else ""
    inputs = receipt.get("inputs")
    expected_entries = {
        entry["id"]: entry for entry in register["primaryInputs"] if entry["selected"]
    }
    expected_entries.update({entry["id"]: entry for entry in npm["entries"]})
    receipts_by_id = {}
    if isinstance(inputs, list):
        for item in inputs:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] not in receipts_by_id:
                receipts_by_id[item["id"]] = item
    inputs_exact = (
        isinstance(inputs, list) and len(inputs) == len(expected_entries)
        and set(receipts_by_id) == set(expected_entries)
        and all(
            item.get("ok") is True
            and type(expected_entries[input_id]["size"]) is int
            and expected_entries[input_id]["size"] > 0
            and item.get("actualSize") == expected_entries[input_id]["size"]
            and item.get("actualSha256") == expected_entries[input_id]["sha256"]
            and item.get("expectedSize") == expected_entries[input_id]["size"]
            and item.get("expectedSha256") == expected_entries[input_id]["sha256"]
            for input_id, item in receipts_by_id.items()
        )
    )
    checks = [
        receipt.get("format") == RECOMPUTE_FORMAT,
        receipt.get("ok") is True,
        receipt.get("scope") == "ci-payload-verification-no-execution",
        receipt.get("offline") is False,
        receipt.get("completeRegisterCoverage") is True,
        receipt.get("registerUnchanged") is True,
        receipt.get("manifestModified") is False,
        receipt.get("activeFilesModified") is False,
        receipt.get("activeFilesMatchPlan") is True,
        receipt.get("activeFilesSha256") == plan.get("activeFilesSha256"),
        receipt.get("planModified") is False,
        receipt.get("installationPermissionGranted") is False,
        receipt.get("supportPromoted") is False,
        receipt.get("registerSha256") == _digest(register_path),
        receipt.get("npmInventorySha256") == _digest(npm_path),
        receipt.get("planSha256") == _digest(plan_path),
        inputs_exact,
        isinstance(ci, dict) and re.fullmatch(r"[0-9a-f]{40}", ci.get("commitSha", "")) is not None,
        isinstance(ci, dict) and str(ci.get("runId", "")).isdigit(),
        isinstance(ci, dict) and str(ci.get("runAttempt", "")).isdigit(),
        isinstance(ci, dict) and ci.get("repository") == REPOSITORY,
        isinstance(ci, dict) and ci.get("runUrl") == expected_url,
        expected_commit is None or (isinstance(ci, dict) and ci.get("commitSha") == expected_commit),
    ]
    return [] if all(checks) else ["complete current GitHub Actions recompute receipt with every exact input result is required"]


def _verify_input(cache: Path, entry: dict[str, Any], npm: bool) -> dict[str, Any]:
    result = recompute_one(cache, entry, npm=npm, offline=True)
    if not result.get("ok"):
        raise PlanError(f"Input verification failed for {entry['id']}: {result.get('error')}")
    return result


def _merge_no_clobber(source: Path, destination: Path) -> None:
    """Merge a verified tree without overwriting anything; roll back only new paths."""
    if source.is_symlink() or not source.is_dir():
        raise PlanError("Verified extraction source is not a real directory")
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise PlanError("Extraction destination collides with a non-directory")
    source_paths = sorted(source.rglob("*"), key=lambda path: path.relative_to(source).as_posix())
    if any(path.is_symlink() for path in source_paths):
        raise PlanError("Symbolic link appeared in verified extraction")
    existing = {}
    if destination.exists():
        for path in destination.rglob("*"):
            relative = path.relative_to(destination).as_posix()
            existing[relative.casefold()] = (relative, path.is_dir())
    planned = []
    seen = {}
    for path in source_paths:
        relative = path.relative_to(source).as_posix()
        folded = relative.casefold()
        is_dir = path.is_dir()
        if folded in seen:
            raise PlanError("Case-colliding extraction output")
        seen[folded] = relative
        if folded in existing:
            old_relative, old_is_dir = existing[folded]
            if not old_is_dir or not is_dir or old_relative != relative:
                raise PlanError(f"Extraction collides with pre-existing path: {relative}")
        target = destination / relative
        if target.exists() or target.is_symlink():
            if not (is_dir and target.is_dir() and not target.is_symlink()):
                raise PlanError(f"Extraction destination already exists: {relative}")
        planned.append((path, target, relative, is_dir))
    created_files: list[Path] = []
    created_dirs: list[Path] = []

    def create_parents(directory: Path) -> None:
        missing = []
        current = directory
        while not current.exists():
            missing.append(current)
            if current.parent == current:
                raise PlanError("Extraction destination has no existing parent")
            current = current.parent
        if current.is_symlink() or not current.is_dir():
            raise PlanError("Extraction destination parent is not a real directory")
        for item in reversed(missing):
            item.mkdir()
            created_dirs.append(item)

    try:
        create_parents(destination)
        for path, target, relative, is_dir in planned:
            if is_dir:
                if not target.exists():
                    target.mkdir()
                    created_dirs.append(target)
                continue
            create_parents(target.parent)
            with path.open("rb") as input_file:
                with target.open("xb") as output_file:
                    # Journal the file as soon as it is created so a partial
                    # write is removed if copying or closing fails.
                    created_files.append(target)
                    shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
    except Exception as error:
        rollback_errors = []
        for path in reversed(created_files):
            try:
                path.unlink()
            except OSError as rollback_error:
                rollback_errors.append(str(rollback_error))
        for path in sorted(set(created_dirs), key=lambda item: len(item.parts), reverse=True):
            try:
                path.rmdir()
            except OSError as rollback_error:
                rollback_errors.append(str(rollback_error))
        outcome = "created paths rolled back" if not rollback_errors else "rollback incomplete"
        raise PlanError(f"Extraction merge failed; {outcome}: {error}; rollback errors: {rollback_errors}") from error


def _extract_verified(staging: Path, step: dict[str, Any], archive: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """Extract privately, verify the complete layout, then merge without clobbering."""
    destination = safe_join(staging, step["destination"], label="extract destination")
    artifact = {
        "format": entry["format"], "destination": step["destination"],
        "stripComponents": step["stripComponents"], "include": step["include"],
        "maxExtractedBytes": step["maxExtractedBytes"],
    }
    with tempfile.TemporaryDirectory(prefix=".atlas-extract-", dir=staging) as temporary:
        private = Path(temporary)
        count = extract_archive(artifact, archive, private)
        extracted = safe_join(private, step["destination"], label="private extract destination")
        if entry["format"] == "file":
            if not extracted.is_file() or extracted.is_symlink() or count != 1:
                raise PlanError("File extraction did not produce exactly one regular file")
            actual = (count, extracted.stat().st_size, _digest(extracted))
            expected = (step.get("expectedExtractedFileCount"), step.get("expectedExtractedBytes"), step.get("expectedExtractedFilesSha256"))
            if actual != expected:
                raise PlanError(f"File layout mismatch for {step['id']}")
            layout = {"fileCount": actual[0], "bytes": actual[1], "filesSha256": actual[2]}
            if destination.exists() or destination.is_symlink():
                raise PlanError("File extraction destination already exists")
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                with extracted.open("rb") as input_file, destination.open("xb") as output_file:
                    shutil.copyfileobj(input_file, output_file, length=1024 * 1024)
                if _digest(destination) != actual[2]:
                    raise PlanError("File merge digest mismatch")
            except Exception:
                destination.unlink(missing_ok=True)
                raise
        else:
            layout = _check_listing(extracted, step)
            before = _snapshot(destination) if destination.exists() else {}
            _merge_no_clobber(extracted, destination)
            merged = _check_listing(destination, step, before)
            if merged != layout:
                raise PlanError("Merged extraction layout differs from its private verification")
    return layout


def _snapshot(root: Path) -> dict[str, tuple[int, str]]:
    if not root.exists():
        return {}
    if not root.is_dir() or root.is_symlink():
        raise PlanError("Extraction destination is not a real directory")
    result = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise PlanError("Symbolic link appeared in staging")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = (path.stat().st_size, _digest(path))
    return result


def _check_listing(root: Path, step: dict[str, Any], before: dict[str, tuple[int, str]] | None = None) -> dict[str, Any]:
    before = before or {}
    after = _snapshot(root)
    if any(after.get(name) != value for name, value in before.items()):
        raise PlanError("Extraction modified a pre-existing file")
    names = sorted(set(after) - set(before))
    if len(names) != len(set(name.casefold() for name in names)):
        raise PlanError("Case-colliding extraction output")
    count = len(names)
    size = sum(after[name][0] for name in names)
    digest = hashlib.sha256(json.dumps(names, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    expected = (step.get("expectedExtractedFileCount"), step.get("expectedExtractedBytes"), step.get("expectedExtractedFilesSha256"))
    if expected != (count, size, digest):
        raise PlanError(f"Extracted layout mismatch for {step['id']}: expected {expected}, got {(count, size, digest)}")
    return {"fileCount": count, "bytes": size, "filesSha256": digest}


def _build_bgutil_wheel(repo: Path, staging: Path, cache: Path, step: dict[str, Any], applied: dict[str, dict[str, Any]], entries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build the declared HTTP-only wheel without importing or installing it."""
    entry = entries[step["input"]]
    verification = _verify_input(cache, entry, npm=False)
    adaptation_path = _repo_file(repo, step["adaptation"])
    document = json.loads(adaptation_path.read_text(encoding="utf-8"))
    integration = document.get("wheelIntegration")
    if (
        not isinstance(integration, dict)
        or integration.get("sourcePluginPath") != "plugin/yt_dlp_plugins/extractor/getpot_bgutil_http.py"
        or integration.get("wheelPluginPath") != "yt_dlp_plugins/extractor/getpot_bgutil_http.py"
        or integration.get("excludedWheelPaths") != ["yt_dlp_plugins/extractor/getpot_bgutil_script.py"]
        or not str(integration.get("recordRegeneration", "")).startswith("sha256-urlsafe-base64-no-padding; ZIP_STORED; deterministic 2020-02-02")
        or document.get("id") not in applied
    ):
        raise PlanError("bgutil wheel integration or adaptation order is not exact")
    source_relative = _relative(integration["sourcePluginPath"], "source plugin")
    wheel_plugin = _relative(integration["wheelPluginPath"], "wheel plugin")
    source_path = safe_join(safe_join(staging, step["sourceRoot"], label="bgutil source root"), source_relative, label="source plugin")
    plugin_bytes = source_path.read_bytes()
    target = next((item for item in document["targets"] if item["path"] == source_relative), None)
    if target is None or _digest(source_path) != target["adaptedSha256"]:
        raise PlanError("Adapted bgutil plugin does not match its reviewed hash")
    archive_path = cache / "primary" / "bgutil-wheel-original.zip"
    members: list[tuple[zipfile.ZipInfo, bytes]] = []
    with zipfile.ZipFile(archive_path) as original:
        infos = original.infolist()
        names = [info.filename for info in infos]
        if len(names) != len(set(names)) or names.count(wheel_plugin) != 1 or names.count(integration["excludedWheelPaths"][0]) != 1:
            raise PlanError("Original bgutil wheel layout is not unique and exact")
        record_names = [name for name in names if name.endswith(".dist-info/RECORD")]
        if len(record_names) != 1 or names[-1] != record_names[0] or sum(info.file_size for info in infos) > 100 * 1024 * 1024:
            raise PlanError("Original bgutil wheel RECORD or size gate failed")
        record_name = record_names[0]
        for info in infos:
            if info.filename in integration["excludedWheelPaths"] or info.filename == record_name:
                continue
            data = plugin_bytes if info.filename == wheel_plugin else original.read(info)
            members.append((info, data))
    record_buffer = io.StringIO(newline="")
    writer = csv.writer(record_buffer, lineterminator="\n")
    for info, data in members:
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        writer.writerow([info.filename, "sha256=" + digest, len(data)])
    writer.writerow([record_name, "", ""])
    record_bytes = record_buffer.getvalue().encode("utf-8")
    destination = safe_join(staging, step["destination"], label="adapted wheel destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise PlanError("Adapted wheel destination already exists")
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        with zipfile.ZipFile(temporary, "w") as output:
            for original_info, data in members:
                info = zipfile.ZipInfo(original_info.filename, (2020, 2, 2, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                output.writestr(info, data)
            info = zipfile.ZipInfo(record_name, (2020, 2, 2, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info, record_bytes)
        actual_digest = _digest(temporary)
        if actual_digest != step.get("expectedWheelSha256"):
            raise PlanError(f"Adapted wheel digest mismatch: expected {step.get('expectedWheelSha256')}, got {actual_digest}")
        # Re-read the result and independently verify every RECORD row.
        with zipfile.ZipFile(temporary) as built:
            if built.testzip() is not None or integration["excludedWheelPaths"][0] in built.namelist():
                raise PlanError("Adapted wheel CRC or exclusion validation failed")
            rows = list(csv.reader(io.StringIO(built.read(record_name).decode("utf-8"))))
            if len(rows) != len(built.namelist()):
                raise PlanError("Adapted wheel RECORD row count mismatch")
            for name, digest_field, size_field in rows:
                data = built.read(name)
                if name == record_name:
                    if digest_field or size_field:
                        raise PlanError("RECORD must have an empty self-hash and size")
                    continue
                expected_digest = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
                if digest_field != expected_digest or size_field != str(len(data)):
                    raise PlanError("Adapted wheel RECORD digest or size mismatch")
            if built.read(wheel_plugin) != plugin_bytes:
                raise PlanError("Adapted wheel plugin bytes changed during building")
        os.replace(temporary, destination)
        plugin_root = safe_join(staging, step["pluginDestination"], label="bgutil plugin destination")
        extraction_step = dict(step)
        extraction_step["destination"] = step["pluginDestination"]
        extraction_step["format"] = "zip"
        extraction_step["stripComponents"] = 0
        extraction_step["include"] = []
        extraction_step["maxExtractedBytes"] = 1024 * 1024
        layout = _extract_verified(staging, extraction_step, destination, {"format": "zip"})
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "input": verification, "wheelSha256": actual_digest, "wheelSize": destination.stat().st_size,
        "memberCount": len(members) + 1, "recordVerified": True, "layout": layout,
        "excludedPaths": integration["excludedWheelPaths"], "installed": False, "imported": False,
    }


def _apply_adaptation(repo: Path, staging: Path, step: dict[str, Any], applied: dict[str, dict[str, Any]], compiled: Path, upstream_commit: str) -> dict[str, Any]:
    adaptation_path = _repo_file(repo, step["adaptation"])
    document = json.loads(adaptation_path.read_text(encoding="utf-8"))
    package_root = (repo / step["packageRoot"]).resolve(strict=True)
    program_root = safe_join(staging, step["programRoot"], label="program root") if step["programRoot"] else staging
    if document.get("upstreamCommit") != upstream_commit or step.get("upstreamCommit") != upstream_commit:
        raise PlanError("Adaptation upstream commit does not match the reviewed plan")
    base = document.get("baseAdaptation")
    if base is not None:
        previous = applied.get(base.get("id"))
        if not previous or previous["sha256"] != base.get("sha256"):
            raise PlanError("Overlay base adaptation was not applied with the exact pinned hash")
    added = []
    for item in document.get("addedFiles", []):
        relative = _relative(item.get("path"), "added file destination")
        package_path = _relative(item.get("packagePath"), "added file package path")
        source = _repo_file(repo, f"{step['packageRoot']}/{package_path}")
        _sha(item.get("sha256"), "added file SHA-256")
        destination = safe_join(program_root, relative, label="added file")
        if destination.exists():
            raise PlanError("Added-file destination already exists")
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), item["sha256"]):
            raise PlanError("Added-file digest mismatch")
        destination.write_bytes(data)
        added.append(relative)
    targets = apply_source_adaptation(
        adaptation_path, program_root, expected_id=document.get("id", ""), upstream_commit=document.get("upstreamCommit", ""),
    )
    for index, relative in enumerate(added + [target["path"] for target in targets]):
        path = safe_join(program_root, relative, label="compilation input")
        if path.suffix == ".py":
            import py_compile
            py_compile.compile(str(path), cfile=str(compiled / f"adaptation-{len(applied)}-{index}.pyc"), doraise=True)
    receipt = {"id": document["id"], "sha256": _digest(adaptation_path), "targets": targets, "addedFiles": added}
    applied[document["id"]] = receipt
    return receipt


def _run_bounded(
    argv: list[str], *, cwd: Path, env: dict[str, str], timeout: int,
    allowed_exit_codes: frozenset[int] = frozenset({0}),
) -> dict[str, Any]:
    process = subprocess.Popen(
        argv, cwd=cwd, env=env, shell=False, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=(getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)) if os.name == "nt" else 0,
    )
    lines: list[str] = []
    failure: list[str] = []
    total = 0

    def read_output() -> None:
        nonlocal total
        try:
            while True:
                line = process.stdout.readline(4096)
                if not line:
                    return
                total += len(line)
                if total > 1024 * 1024 or len(line) > 4095:
                    failure.append("helper output exceeded the bounded receipt")
                    process.terminate()
                    return
                if len(lines) < 100:
                    lines.append(line.decode("utf-8", "replace").rstrip()[:300])
        except Exception as error:
            failure.append(str(error)[:200])
            process.terminate()
        finally:
            process.stdout.close()

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        raise PlanError("fixed-argv staging step timed out")
    finally:
        reader.join(timeout=5)
    if reader.is_alive() or failure:
        if process.poll() is None:
            process.kill()
        raise PlanError("; ".join(failure) or "output reader did not stop")
    if returncode not in allowed_exit_codes:
        raise PlanError(f"fixed-argv staging step exited {returncode}: {lines[-3:]}")
    return {"exitCode": returncode, "outputBytes": total, "outputLines": lines}



def _repository_state(repo: Path) -> tuple[str | None, list[str]]:
    """Return clean HEAD or a fail-closed gate; fixed git argv only."""
    env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "windir", "HOME", "USERPROFILE") if key in os.environ}
    try:
        head_result = _run_bounded(["git", "-C", str(repo), "rev-parse", "HEAD"], cwd=repo, env=env, timeout=15)
        lines = head_result["outputLines"]
        if len(lines) != 1 or not re.fullmatch(r"[0-9a-f]{40}", lines[0]):
            return None, ["clean repository HEAD could not be established"]
        head = lines[0]
        status = _run_bounded(
            ["git", "-C", str(repo), "status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none"],
            cwd=repo, env=env, timeout=15,
        )
        if status["outputBytes"] != 0:
            return None, ["execution requires a clean repository with no uncommitted or untracked files"]
        return head, []
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return None, ["clean repository HEAD check failed: " + str(error)[:300]]

def _review_commit_ancestors(repo: Path, plan: dict[str, Any], repository_head: str) -> tuple[set[str], list[str]]:
    """Return reviewed commits proven to be ancestors of clean HEAD, without network access."""
    if not isinstance(repository_head, str) or re.fullmatch(r"[0-9a-f]{40}", repository_head) is None:
        return set(), ["a clean lowercase HEAD is required for review ancestry verification"]
    reviews = plan.get("independentReviews")
    if not isinstance(reviews, list):
        return set(), ["independentReviews must be a list for review ancestry verification"]
    commits: set[str] = set()
    gates: list[str] = []
    for review in reviews:
        if not isinstance(review, dict):
            continue
        commit = review.get("reviewedCommitSha256")
        if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
            gates.append("independent review has an invalid reviewed commit")
        else:
            commits.add(commit)
    env = {key: os.environ[key] for key in ("PATH", "SystemRoot", "windir", "HOME", "USERPROFILE") if key in os.environ}
    ancestors: set[str] = set()
    for commit in sorted(commits):
        try:
            result = _run_bounded(
                ["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, repository_head],
                cwd=repo, env=env, timeout=15, allowed_exit_codes=frozenset({0, 1}),
            )
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            gates.append("reviewed commit ancestry check failed: " + str(error)[:200])
            continue
        if result["exitCode"] == 0:
            ancestors.add(commit)
        else:
            gates.append("reviewed commit is not an ancestor of clean HEAD: " + commit)
    return ancestors, sorted(set(gates))


def execute_plan(repo: Path, plan_path: Path, register_path: Path, receipt_path: Path, cache: Path, staging_parent: Path) -> dict[str, Any]:
    plan, register, npm, entries = load_plan(repo, plan_path, register_path)
    npm_path = _repo_file(repo, register["npmLock"]["path"])
    repository_head, repository_gates = _repository_state(repo)
    gates = _review_gates(plan, plan_path, register_path, register, npm_path, repo)
    gates.extend(repository_gates)
    gates.extend(_receipt_gates(receipt_path, plan, plan_path, register_path, npm_path, repository_head))
    ancestor_commits: set[str] = set()
    if repository_head is not None:
        ancestor_commits, ancestry_gates = _review_commit_ancestors(repo, plan, repository_head)
        gates.extend(ancestry_gates)
    if not gates:
        gates.extend(_external_review_gates(plan, register_path, npm_path, ancestor_commits))
    if gates:
        raise PlanError("Execution gates failed: " + "; ".join(gates))
    cache = _outside(repo, cache, "Verified input cache")
    staging_parent = _outside(repo, staging_parent, "Staging parent")
    staging_parent.mkdir(parents=True, exist_ok=True)
    # Load the reviewed query-only Job verification from the proposal package.
    helper_path = repo / "extensions" / "tubehaus" / "patches" / "all-helpers" / "helper_process.py"
    spec = importlib.util.spec_from_file_location("atlas_helper_job_gate", helper_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.enter_helper_job()
    results: list[dict[str, Any]] = []
    applied: dict[str, dict[str, Any]] = {}
    try:
        with tempfile.TemporaryDirectory(prefix="atlas-helper-staging-", dir=staging_parent) as temporary:
            staging = Path(temporary)
            compiled = staging / "compiled"
            compiled.mkdir()
            for step in plan["steps"]:
                action = step["action"]
                if action == "audit-lifecycle":
                    results.append({"id": step["id"], "action": action, "installTimeScripts": npm["installTimeScriptPackages"], "executedScripts": []})
                    continue
                if action == "extract":
                    entry = entries[step["input"]]
                    verification = _verify_input(cache, entry, npm=False)
                    suffix = {"zip": ".zip", "tar.gz": ".tar.gz", "file": ".bin"}[entry["format"]]
                    layout = _extract_verified(
                        staging, step, cache / "primary" / f"{entry['id']}{suffix}", entry,
                    )
                    results.append({"id": step["id"], "action": action, "input": verification, "layout": layout})
                    continue
                if action == "extract-npm":
                    selected = _npm_selection(npm, step["selection"])
                    extracted = []
                    for entry in selected:
                        verification = _verify_input(cache, entry, npm=True)
                        relative = f"{step['destination']}/{entry['packagePath']}"
                        package_step = {
                            "id": entry["id"], "destination": relative, "format": "tar.gz",
                            "stripComponents": 1, "include": [], "maxExtractedBytes": entry["extractedBytes"],
                            "expectedExtractedFileCount": entry["extractedFileCount"],
                            "expectedExtractedBytes": entry["extractedBytes"],
                            "expectedExtractedFilesSha256": entry["extractedFilesSha256"],
                        }
                        package_entry = {"format": "tar.gz"}
                        layout = _extract_verified(
                            staging, package_step, cache / "npm" / f"{entry['id']}.tgz", package_entry,
                        )
                        extracted.append({"id": entry["id"], "packagePath": entry["packagePath"], "input": verification, "layout": layout})
                    results.append({"id": step["id"], "action": action, "selection": step["selection"], "packageCount": len(extracted), "packages": extracted})
                    continue
                if action == "copy-file":
                    source = _repo_file(repo, step["source"])
                    data = source.read_bytes()
                    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), step["sha256"]):
                        raise PlanError("Copy source digest changed")
                    destination = safe_join(staging, step["destination"], label="copy destination")
                    if destination.exists():
                        raise PlanError("Copy destination already exists")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(data)
                    destination.chmod(0o755 if step["executable"] else 0o644)
                    results.append({"id": step["id"], "action": action, "sha256": step["sha256"], "size": len(data)})
                    continue
                if action == "build-bgutil-wheel":
                    results.append({"id": step["id"], "action": action, **_build_bgutil_wheel(repo, staging, cache, step, applied, entries)})
                    continue
                if action == "apply-adaptation":
                    results.append({"id": step["id"], "action": action, **_apply_adaptation(repo, staging, step, applied, compiled, step["upstreamCommit"])})
                    continue
                if action == "run":
                    executable = safe_join(staging, step["executablePath"], label="run executable")
                    if not executable.is_file() or executable.is_symlink() or _digest(executable) != step["executableSha256"]:
                        raise PlanError("Run executable is missing or differs from its exact hash")
                    cwd = safe_join(staging, step["cwd"], label="run cwd")
                    if not cwd.is_dir():
                        raise PlanError("Run cwd is missing")
                    temporary_dir = staging / "tmp"
                    temporary_dir.mkdir(exist_ok=True)
                    env = {key: os.environ[key] for key in ("SystemRoot", "windir") if key in os.environ}
                    env.update({"TEMP": str(temporary_dir), "TMP": str(temporary_dir), "PATH": os.pathsep.join(str(safe_join(staging, value, label="path entry")) for value in step.get("pathEntries", []))})
                    for key, value in step.get("env", {}).items():
                        env[key] = value.replace("${STAGING}", str(staging)).replace("${CACHE}", str(cache))
                    if len({key.casefold() for key in env}) != len(env):
                        raise PlanError("unsafe case-insensitive duplicate run environment key")
                    argv = [str(executable)] + [value.replace("${STAGING}", str(staging)).replace("${CACHE}", str(cache)) for value in step["argv"]]
                    results.append({"id": step["id"], "action": action, "argvSha256": hashlib.sha256(json.dumps(argv).encode()).hexdigest(), "result": _run_bounded(argv, cwd=cwd, env=env, timeout=step["timeoutSeconds"])})
            final_head, final_gates = _repository_state(repo)
            if final_gates or final_head != repository_head:
                raise PlanError("repository changed or became dirty during staging; temporary output is discarded")
            return {
                "format": "atlas-helper-staging-receipt-v1", "ok": True,
                "scope": "external-temporary-staging-only-no-installation",
                "planSha256": _digest(plan_path), "registerSha256": _digest(register_path),
                "steps": results, "installationPermissionGranted": False,
                "supportPromoted": False, "cleanWindowsAcceptance": False,
                "note": "Temporary staging was removed. This is not installation, real helper acceptance, independent review, or support evidence.",
            }
    finally:
        module.close_helper_job()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--register", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "evidence" / "all-helper-input-register.json")
    parser.add_argument("--receipt", type=Path, help="Complete CI input-recompute receipt; required for execution")
    parser.add_argument("--cache", type=Path, help="External verified input cache")
    parser.add_argument("--staging", type=Path, help="External temporary staging parent")
    parser.add_argument("--execute", action="store_true", help="Run the gated external staging plan; never installs")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--require-current-bindings", action="store_true",
        help="Fail static CI if active/implementation hashes or repository cleanliness are stale",
    )
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        plan_path = _repo_file(repo, arguments.plan.as_posix()) if not arguments.plan.is_absolute() else arguments.plan.resolve(strict=True)
        if repo not in plan_path.parents:
            raise PlanError("Plan must be a reviewed file inside the repository")
        register_path = arguments.register.resolve(strict=True)
        if repo not in register_path.parents:
            raise PlanError("Input register must be inside the repository")
        npm_path = _repo_file(repo, json.loads(register_path.read_text())["npmLock"]["path"])
        if arguments.execute:
            if not arguments.cache or not arguments.staging or not arguments.receipt:
                raise PlanError("--execute requires --cache, --staging, and --receipt")
            result = execute_plan(repo, plan_path, register_path, arguments.receipt.resolve(strict=True), arguments.cache, arguments.staging)
        else:
            plan, register, _, _ = load_plan(repo, plan_path, register_path)
            repository_head, repository_gates = _repository_state(repo)
            gates = _review_gates(plan, plan_path, register_path, register, npm_path, repo)
            gates.extend(repository_gates)
            gates.extend(_receipt_gates(arguments.receipt.resolve(strict=True) if arguments.receipt else None, plan, plan_path, register_path, npm_path, repository_head))
            gates.append("external GitHub review API verification has not run in static-check mode")
            if arguments.require_current_bindings:
                binding_gates = [
                    gate for gate in gates
                    if gate.startswith(("active reduced-core file changed;", "helper implementation changed;"))
                ]
                binding_gates.extend(repository_gates)
                if binding_gates:
                    raise PlanError("Current binding checks failed: " + "; ".join(sorted(set(binding_gates))))
            result = {
                "format": "atlas-helper-staging-check-v1", "ok": True,
                "scope": "static-check-only-no-execution", "planSha256": _digest(plan_path),
                "registerSha256": _digest(register_path), "npmInventorySha256": _digest(npm_path),
                "executionReady": not gates, "blockingGates": gates,
                "installationPermissionGranted": False, "supportPromoted": False,
            }
        if arguments.output:
            output = _outside(repo, arguments.output, "Staging receipt output")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
        return 0 if result.get("ok") else 1
    except (OSError, ValueError, AtlasExtensionError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": {"code": "HELPER_PLAN_FAILED", "message": str(error)[:1000]}}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
