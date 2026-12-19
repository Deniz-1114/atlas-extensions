"""Transactional, fail-closed extension installation and source adaptations."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

from .actions import (
    assert_installable,
    check_required_artifacts,
    platform_key,
    requires_unverified_acknowledgement,
    unverified_acknowledgement_required,
)
from .artifacts import copy_verified_file, extract_archive, http_fetch, verify_file
from .config import environment_config_bytes
from .errors import AtlasExtensionError, fail
from .paths import atomic_write, remove_tree, safe_join, validate_roots
from .validation import load_json, validate_manifest

Transport = Callable[[Mapping[str, Any], Path], None]
_TOTAL_BUDGET = 20 * 1024 * 1024 * 1024


def _default_transport(artifact: Mapping[str, Any], destination: Path) -> None:
    http_fetch(artifact, destination)


def _json_bytes(value: Mapping[str, Any]) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def apply_source_adaptation(
    adaptation_path: Path,
    program_root: Path,
    *,
    expected_id: str,
    upstream_commit: str,
) -> list[dict[str, str]]:
    """Apply exact, reviewed string replacements with before/after SHA-256 gates.

    This intentionally is not a general patch or script interpreter. Every target
    and every replacement is declared in a reviewed, hash-pinned JSON package file.
    """
    document = load_json(adaptation_path)
    if document.get("format") != "atlas-source-adaptation-v1":
        fail("INVALID_ADAPTATION", "Unknown source adaptation format")
    if document.get("id") != expected_id or document.get("upstreamCommit") != upstream_commit:
        fail("ADAPTATION_MISMATCH", "Adaptation id or upstream commit does not match the manifest")
    prepared: list[tuple[Path, bytes, dict[str, str]]] = []
    for target in document.get("targets", []):
        relative = target.get("path", "")
        path = safe_join(program_root, relative, label="adaptation target")
        if not path.is_file():
            fail("ADAPTATION_TARGET_MISSING", "Adaptation target is missing", path=relative)
        original = path.read_bytes()
        original_digest = hashlib.sha256(original).hexdigest()
        if original_digest != target.get("expectedSha256"):
            fail(
                "ADAPTATION_TARGET_MISMATCH",
                "Upstream target hash differs; refusing to apply an adaptation to unknown source",
                path=relative, expected=target.get("expectedSha256"), actual=original_digest,
            )
        text = original.decode("utf-8")
        for replacement in target.get("replacements", []):
            old, new = replacement.get("old", ""), replacement.get("new", "")
            count = text.count(old)
            if count != 1:
                fail("ADAPTATION_TARGET_MISMATCH", "Adaptation replacement must match exactly once", path=relative, matches=count)
            text = text.replace(old, new, 1)
        adapted = text.encode("utf-8")
        adapted_digest = hashlib.sha256(adapted).hexdigest()
        if adapted_digest != target.get("adaptedSha256"):
            fail("ADAPTATION_RESULT_MISMATCH", "Adapted target hash differs from reviewed metadata", path=relative)
        prepared.append((path, adapted, {"path": relative, "before": original_digest, "after": adapted_digest}))
    results = [item[2] for item in prepared]
    for path, data, _ in prepared:
        atomic_write(path, data, mode=0o644)
    return results


def _stage_config(action: Mapping[str, Any], manifest: Mapping[str, Any], roots: Mapping[str, Path]) -> tuple[Path, Path | None]:
    path, data = environment_config_bytes(action, manifest, roots)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary_path, 0o600)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    return path, temporary_path


def install_manifest(
    manifest: Mapping[str, Any],
    *,
    manifest_path: Path,
    schema: Mapping[str, Any],
    roots: Mapping[str, Path],
    os_name: str,
    architecture: str,
    updating: bool = False,
    transport: Transport | None = None,
    unverified_confirmation: str | None = None,
) -> dict[str, Any]:
    """Install/update with staging, verification, atomic swap, and rollback."""
    manifest_path = Path(manifest_path)
    issues = validate_manifest(manifest, manifest_path=manifest_path, schema=schema, check_local_files=True)
    if issues:
        fail("VALIDATION_FAILED", "Manifest validation failed; nothing was installed", issues=issues)
    roots = validate_roots(roots)
    assert_installable(manifest, os_name, architecture, unverified_confirmation=unverified_confirmation)
    target = platform_key(os_name, architecture)
    platform = next(
        item for item in manifest["platforms"]
        if platform_key(item["os"], item["architecture"]) == target
    )
    if not requires_unverified_acknowledgement(manifest, platform):
        installation_mode = "verified"
    elif unverified_acknowledgement_required(manifest, platform):
        installation_mode = "unverified-acknowledged"
    else:
        installation_mode = "unverified-owner-opt-in"
    action_name = "update" if updating else "install"
    transaction = manifest["actions"][action_name]
    artifacts = {item["id"]: item for item in manifest["artifacts"]}
    packages = {item["id"]: item for item in manifest["packageFiles"]}
    adaptations = {item["id"]: item for item in manifest["adaptations"]}
    declared = [artifacts[item] for item in transaction["artifactIds"]]
    # Transactions may list candidates for several targets. Only this target's
    # artifacts are downloaded; required-dependency coverage is checked below.
    selected = [artifact for artifact in declared if target in artifact["platforms"]]
    check_required_artifacts(manifest, target, transaction)
    if sum(item["maxExtractedBytes"] for item in selected) > _TOTAL_BUDGET:
        fail("INSTALL_TOO_LARGE", "Selected artifacts exceed the cumulative extraction budget")

    transport = transport or _default_transport
    program = roots["program"]
    receipt_path = program / "atlas-extension-receipt.json"
    if updating:
        if not receipt_path.is_file() or receipt_path.is_symlink():
            fail("RECEIPT_REQUIRED", "Update requires a genuine receipt from the existing installation; nothing was changed")
        previous = load_json(receipt_path)
        if (
            previous.get("format") != "atlas-extension-receipt-v1"
            or previous.get("id") != manifest["id"]
            or previous.get("platform") != target
        ):
            fail("RECEIPT_MISMATCH", "Update receipt does not match this extension and target; nothing was changed")
    elif program.exists() and any(program.iterdir()):
        fail(
            "INSTALL_EXISTS",
            "Program directory is non-empty; use the update operation after validating its receipt, or uninstall it first",
            path=str(program),
        )
    program.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{program.name}.staging-", dir=program.parent))
    staging_program = staging / "program"
    staging_program.mkdir()
    backup = program.parent / f".{program.name}.backup-{uuid.uuid4().hex}"
    config_backup: Path | None = None
    config_path: Path | None = None
    config_temporary: Path | None = None
    old_program = old_config = new_program = new_config = False
    warnings: list[str] = []
    verified: list[dict[str, Any]] = []
    adaptation_results: list[dict[str, Any]] = []
    try:
        # Fetch and verify every artifact before extracting any of them.
        for artifact in selected:
            destination = staging / "downloads" / f"{artifact['id']}.artifact"
            destination.parent.mkdir(parents=True, exist_ok=True)
            transport(artifact, destination)
            verified.append(verify_file(destination, artifact))
        for artifact in selected:
            archive = staging / "downloads" / f"{artifact['id']}.artifact"
            extract_archive(artifact, archive, staging_program)
        for package_id in transaction["packageFileIds"]:
            package = packages[package_id]
            source = manifest_path.parent / package["path"]
            destination = safe_join(staging_program, package["destination"], label="package file destination")
            copy_verified_file(source, destination, package["sha256"])
        for adaptation_id in transaction["adaptationIds"]:
            adaptation = adaptations[adaptation_id]
            package = packages[adaptation["packageFileId"]]
            adaptation_path = safe_join(staging_program, package["destination"], label="adaptation package")
            results = apply_source_adaptation(
                adaptation_path,
                staging_program,
                expected_id=adaptation_id,
                upstream_commit=manifest["upstream"]["commit"],
            )
            adaptation_results.append({"id": adaptation_id, "targets": results})

        if manifest["actions"]["configure"]["enabled"]:
            config_path, config_temporary = _stage_config(manifest["actions"]["configure"], manifest, roots)
            config_backup = config_path.parent / f".{config_path.name}.backup-{uuid.uuid4().hex}"

        receipt = {
            "format": "atlas-extension-receipt-v1",
            "id": manifest["id"],
            "version": manifest["version"],
            "installedAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            "manifestSha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "platform": target,
            "installationMode": installation_mode,
            "platformSupport": platform["support"],
            "platformVerification": platform["verification"],
            "trustReviewStatus": manifest["security"]["trustReview"]["status"],
            "operation": action_name,
            "artifacts": verified,
            "adaptations": adaptation_results,
            "configuration": manifest["actions"]["configure"]["path"] if config_path else None,
        }
        atomic_write(staging_program / "atlas-extension-receipt.json", _json_bytes(receipt), mode=0o600)

        if program.exists():
            if not program.is_dir() or program.is_symlink():
                fail("UNSAFE_INSTALL", "Existing program path is not a real directory", path=str(program))
            os.replace(program, backup)
            old_program = True
        if config_path and config_path.exists():
            os.replace(config_path, config_backup)
            old_config = True
        os.replace(staging_program, program)
        new_program = True
        if config_temporary and config_path:
            os.replace(config_temporary, config_path)
            new_config = True
            config_temporary = None
    except Exception as original:
        rollback_errors: list[str] = []

        def attempt_rollback(label: str, operation: Callable[[], None]) -> None:
            try:
                operation()
            except Exception as rollback_error:
                rollback_errors.append(f"{label}: {rollback_error}")

        # Attempt every restoration independently; one failure must not prevent
        # the other program/configuration paths from being restored.
        if new_config and config_path:
            attempt_rollback("remove new configuration", lambda: config_path.unlink(missing_ok=True))
        if old_config and config_path and config_backup:
            attempt_rollback("restore old configuration", lambda: os.replace(config_backup, config_path))
        if new_program:
            attempt_rollback("remove new program", lambda: remove_tree(program, allowed_parent=program.parent))
        if old_program:
            attempt_rollback("restore old program", lambda: os.replace(backup, program))
        if rollback_errors:
            fail(
                "ROLLBACK_FAILED",
                "Installation failed and automatic rollback also failed; preserve the backup paths and contact support",
                original=str(original), rollbackErrors=rollback_errors,
                programBackup=str(backup), configBackup=str(config_backup) if config_backup else None,
            )
        raise
    finally:
        # Cleanup must never turn a successful swap into a reported failure or
        # mask the actionable exception that triggered rollback.
        cleanup_warnings: list[str] = []
        if config_temporary and config_temporary.exists():
            try:
                config_temporary.unlink()
            except Exception as error:
                cleanup_warnings.append(f"Temporary configuration remains at {config_temporary}: {error}")
        if staging.exists():
            try:
                remove_tree(staging, allowed_parent=program.parent)
            except Exception as error:
                cleanup_warnings.append(f"Staging directory remains at {staging}: {error}")
        active_error = sys.exc_info()[1]
        if active_error is not None and cleanup_warnings:
            if isinstance(active_error, AtlasExtensionError):
                active_error.details.setdefault("cleanupWarnings", []).extend(cleanup_warnings)
            else:
                active_error.add_note("Cleanup warnings: " + " | ".join(cleanup_warnings))
        else:
            warnings.extend(cleanup_warnings)

    # The new installation is live. Backup-cleanup problems are warnings and do
    # not trigger a risky second swap.
    for path in (backup, config_backup):
        if path and path.exists():
            try:
                remove_tree(path, allowed_parent=path.parent)
            except Exception as error:
                warnings.append(f"Installation succeeded but old backup remains at {path}: {error}")
    receipt["warnings"] = warnings
    return receipt
