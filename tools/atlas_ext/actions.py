"""Semantic install gates and declarative process-plan rendering."""

from __future__ import annotations

import hmac
import os
import re
from pathlib import Path
from typing import Any, Mapping

from .errors import fail
from .paths import render_string, resolve_path_template, validate_roots

_ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")


def platform_key(os_name: str, architecture: str) -> str:
    return f"{os_name}-{architecture}"


def requires_unverified_acknowledgement(
    manifest: Mapping[str, Any], platform: Mapping[str, Any]
) -> bool:
    """Return whether the actual target/review state uses unverified mode."""
    platform_verified = (
        platform["support"] == "supported"
        and platform["verification"] == "passed"
        and bool(platform["evidence"])
    )
    review = manifest["security"]["trustReview"]
    reviewed = review["status"] == "reviewed" and len(review["reviewers"]) >= 2
    return not (platform_verified and reviewed)


def unverified_acknowledgement_required(
    manifest: Mapping[str, Any], platform: Mapping[str, Any]
) -> bool:
    """Return whether unverified mode also requires its exact typed phrase.

    The policy default remains phrase-required. An explicit false value is an
    owner-recorded opt-in without typed acknowledgement, not a support claim.
    """
    if not requires_unverified_acknowledgement(manifest, platform):
        return False
    policy = manifest.get("unverifiedInstallation") or {}
    return policy.get("acknowledgementRequired", True) is not False


def assert_installable(
    manifest: Mapping[str, Any],
    os_name: str,
    architecture: str,
    *,
    unverified_confirmation: str | None = None,
) -> None:
    """Enforce artifact/lifecycle gates and the declared unverified-install policy.

    Fully reviewed/supported targets need no acknowledgement. Unverified targets
    require an enabled owner policy and, by default, its exact phrase. A policy
    can explicitly record owner opt-in without typed acknowledgement; neither
    form promotes support status or bypasses payload verification.
    """
    if manifest.get("status") != "installable":
        fail(
            "EXTENSION_NOT_INSTALLABLE",
            "Extension is not installable. Read its status and blockers; do not bypass this gate.",
            extension=manifest.get("id"), status=manifest.get("status"),
            platforms=manifest.get("platforms"),
        )
    key = platform_key(os_name, architecture)
    platform = next(
        (item for item in manifest["platforms"] if platform_key(item["os"], item["architecture"]) == key),
        None,
    )
    if platform is None:
        fail("PLATFORM_UNSUPPORTED", "Extension does not declare this OS/architecture", platform=key)
    security = manifest["security"]
    if security["shellCommandsAllowed"]:
        fail("REVIEW_REQUIRED", "Catalog-supplied shell commands are forbidden")
    review = security["trustReview"]
    unverified_mode = requires_unverified_acknowledgement(manifest, platform)
    if unverified_mode:
        if platform["support"] == "blocked" or platform["verification"] in {"blocked", "failed"}:
            fail(
                "PLATFORM_NOT_VERIFIED",
                "Blocked or failed targets cannot use unverified installation",
                platform=key, support=platform["support"], verification=platform["verification"],
            )
        policy = manifest.get("unverifiedInstallation")
        if not policy or policy.get("enabled") is not True:
            fail(
                "PLATFORM_NOT_VERIFIED",
                "Target lacks passed evidence/review and declares no unverified-installation policy",
                platform=key, support=platform["support"], verification=platform["verification"],
            )
        if unverified_acknowledgement_required(manifest, platform):
            expected = str(policy.get("confirmationPhrase", ""))
            if not unverified_confirmation or not hmac.compare_digest(unverified_confirmation, expected):
                fail(
                    "UNVERIFIED_INSTALLATION_ACKNOWLEDGEMENT_REQUIRED",
                    "Exact typed acknowledgement is required; support and review remain unverified",
                    platform=key,
                    support=platform["support"],
                    verification=platform["verification"],
                    trustReview=review["status"],
                    requiredPhrase=expected,
                )
    compatibility = manifest["compatibility"]
    if (compatibility["atlas"] is not None or compatibility["starter"] is not None) and not compatibility["evidence"]:
        fail("COMPATIBILITY_EVIDENCE_REQUIRED", "Compatibility claims require evidence")
    actions = manifest["actions"]
    artifacts = {item["id"]: item for item in manifest["artifacts"]}
    selected_for_target = {
        artifact_id
        for transaction_name in ("install", "update")
        for artifact_id in actions[transaction_name]["artifactIds"]
        if key in artifacts[artifact_id]["platforms"]
    }
    for dependency in manifest["dependencies"]:
        used = selected_for_target.intersection(dependency["artifacts"])
        if (dependency["required"] or used) and dependency["status"] != "verified":
            fail(
                "DEPENDENCY_NOT_VERIFIED",
                "A required or selected dependency is not verified",
                dependency=dependency["id"], required=dependency["required"], selectedArtifacts=sorted(used),
            )
    for name in ("install", "configure", "start", "stop", "healthCheck", "update", "uninstall"):
        if not actions[name]["enabled"]:
            fail("LIFECYCLE_DISABLED", "A mandatory lifecycle action is disabled", action=name)
    for transaction_name in ("install", "update"):
        transaction = actions[transaction_name]
        _check_transaction(manifest, transaction, transaction_name, key, allow_unreviewed=unverified_mode)
        check_required_artifacts(manifest, key, transaction)
    if not any(process["enabled"] for process in actions["start"]["processes"]):
        fail("LIFECYCLE_DISABLED", "No start process is enabled", action="start")


def check_required_artifacts(
    manifest: Mapping[str, Any], target: str, transaction: Mapping[str, Any]
) -> None:
    """Require every applicable artifact of each required dependency in a transaction."""
    artifacts = {item["id"]: item for item in manifest["artifacts"]}
    selected = set(transaction["artifactIds"])
    for dependency in manifest["dependencies"]:
        if not dependency["required"]:
            continue
        applicable = {
            artifact_id for artifact_id in dependency["artifacts"]
            if target in artifacts[artifact_id]["platforms"]
        }
        if not applicable:
            fail(
                "DEPENDENCY_ARTIFACT_MISSING",
                "A required dependency has no artifact for this target",
                dependency=dependency["id"], platform=target,
            )
        missing = applicable - selected
        if missing:
            fail(
                "DEPENDENCY_ARTIFACT_MISSING",
                "The transaction omits required dependency artifacts for this target",
                dependency=dependency["id"], platform=target, artifacts=sorted(missing),
            )


def _check_transaction(
    manifest: Mapping[str, Any], transaction: Mapping[str, Any], action_name: str, target: str,
    *, allow_unreviewed: bool = False,
) -> None:
    artifacts = {item["id"]: item for item in manifest["artifacts"]}
    packages = {item["id"]: item for item in manifest["packageFiles"]}
    adaptations = {item["id"]: item for item in manifest["adaptations"]}
    for artifact_id in transaction["artifactIds"]:
        artifact = artifacts[artifact_id]
        if target not in artifact["platforms"]:
            continue
        verification = artifact["verification"]
        if verification["status"] != "verified" or verification["method"] != "recomputed-sha256" or not artifact["sha256"]:
            fail(
                "ARTIFACT_NOT_VERIFIED",
                "An enabled transaction references an artifact without recomputed SHA-256 verification",
                action=action_name, artifact=artifact_id, status=verification["status"],
            )
    for package_id in transaction["packageFileIds"]:
        if packages[package_id]["reviewStatus"] != "reviewed" and not allow_unreviewed:
            fail("REVIEW_REQUIRED", "An enabled transaction contains an unreviewed package file", packageFile=package_id)
    for adaptation_id in transaction["adaptationIds"]:
        adaptation = adaptations[adaptation_id]
        if (adaptation["status"] != "reviewed" or not adaptation["evidence"]) and not allow_unreviewed:
            fail("REVIEW_REQUIRED", "An enabled transaction contains an unreviewed adaptation", adaptation=adaptation_id)


def render_process_action(
    process: Mapping[str, Any],
    manifest: Mapping[str, Any],
    roots: Mapping[str, Path],
    *,
    group: str,
    secrets: Mapping[str, str] | None = None,
    allow_unresolved_secrets: bool = False,
    must_exist: bool = False,
    target_os: str | None = None,
) -> dict[str, Any]:
    """Return an argv plan; catalog strings are never interpreted by a shell."""
    roots = validate_roots(roots)
    executable = resolve_path_template(str(process["executable"]), roots, label=f"executable {process['id']}")
    cwd = resolve_path_template(str(process["cwd"]), roots, label=f"cwd {process['id']}")
    if must_exist and not executable.is_file():
        fail("EXECUTABLE_MISSING", "Planned executable is missing; install and verify the extension first", path=str(executable))
    if must_exist and not cwd.is_dir():
        fail("WORKING_DIRECTORY_MISSING", "Planned working directory is missing", path=str(cwd))
    args = [render_string(value, roots, label=f"argument for {process['id']}") for value in process["args"]]
    if any("\x00" in value for value in args):
        fail("UNSAFE_VALUE", "Process arguments cannot contain NUL")
    secret_names = set(manifest["environment"]["secrets"])
    environment: dict[str, Any] = {}
    for name, raw in process["env"].items():
        if not _ENV_NAME.fullmatch(name):
            fail("INVALID_ENVIRONMENT", "Invalid process environment name", name=name)
        if isinstance(raw, str):
            if "\x00" in raw:
                fail("UNSAFE_VALUE", "Environment values cannot contain NUL", name=name)
            environment[name] = render_string(raw, roots, label=f"environment {name}")
            continue
        secret_name = raw["secret"]
        if secret_name not in secret_names:
            fail("UNDECLARED_SECRET", "Process references a secret not declared by the manifest", name=secret_name)
        if secrets is not None and secret_name in secrets:
            value = secrets[secret_name]
            if not isinstance(value, str) or "\x00" in value:
                fail("UNSAFE_VALUE", "Injected secrets must be strings without NUL", name=secret_name)
            environment[name] = value
            continue
        variable = next(
            (item for item in manifest["environment"]["variables"] if item["name"] == secret_name),
            None,
        )
        if variable is None:
            fail("UNDECLARED_SECRET", "Secret list has no matching environment variable", name=secret_name)
        if not variable["required"]:
            # Optional secrets are omitted, not written as empty credentials.
            continue
        if allow_unresolved_secrets:
            environment[name] = {"secret": secret_name}
        else:
            fail("SECRET_REQUIRED", "Starter must supply this secret in memory", name=secret_name)
    return {
        "id": process["id"],
        "group": group,
        "argv": [str(executable), *args],
        "cwd": str(cwd),
        "env": environment,
        "shell": False,
        "windowsJobObjectRequired": (target_os or os.name) in {"windows", "nt"},
    }


def plan_start(
    manifest: Mapping[str, Any],
    roots: Mapping[str, Path],
    *,
    os_name: str,
    architecture: str,
    secrets: Mapping[str, str] | None = None,
    allow_unresolved_secrets: bool = False,
    unverified_confirmation: str | None = None,
) -> list[dict[str, Any]]:
    assert_installable(manifest, os_name, architecture, unverified_confirmation=unverified_confirmation)
    action = manifest["actions"]["start"]
    return [
        render_process_action(
            process, manifest, roots, group=action["group"], secrets=secrets,
            allow_unresolved_secrets=allow_unresolved_secrets, must_exist=True, target_os=os_name,
        )
        for process in action["processes"] if process["enabled"]
    ]


def plan_stop(
    manifest: Mapping[str, Any], *, os_name: str, architecture: str,
    unverified_confirmation: str | None = None,
) -> dict[str, Any]:
    """Return a stop descriptor. The Starter maps the group to its own Job Object."""
    assert_installable(manifest, os_name, architecture, unverified_confirmation=unverified_confirmation)
    action = manifest["actions"]["stop"]
    return {
        "group": action["group"],
        "graceSeconds": action["graceSeconds"],
        "method": "starter-job-object",
        "shell": False,
        "note": "Use only child handles owned by the Starter; never discover processes from catalog values.",
    }
