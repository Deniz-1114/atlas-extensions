"""JSON Schema and semantic validation for manifests and the repository catalog."""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.parse
from pathlib import Path
from typing import Any, Mapping

from .actions import assert_installable, platform_key
from .artifacts import sha256_file, validate_download_url
from .errors import AtlasExtensionError, fail
from .paths import ROOT_NAMES, ensure_contained, validate_path_template, validate_relative_path

_TEMPLATE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")
_SECRET_NAME = re.compile(r"(PASSWORD|PASSWD|TOKEN|SECRET|PRIVATE|CREDENTIAL)")


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            fail("DUPLICATE_JSON_KEY", "Duplicate JSON object key", key=key)
        result[key] = value
    return result


def load_json(path: Path, *, maximum: int = 10 * 1024 * 1024) -> Any:
    path = Path(path)
    if path.stat().st_size > maximum:
        fail("JSON_TOO_LARGE", "JSON file exceeds the size limit", path=str(path))
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"invalid constant {value}")),
        )
    except AtlasExtensionError:
        raise
    except (OSError, UnicodeError, ValueError) as error:
        fail("INVALID_JSON", "Unable to read strict UTF-8 JSON", path=str(path), error=str(error))


def _schema_validate(instance: Any, schema: Mapping[str, Any], label: str) -> list[str]:
    try:
        import fastjsonschema
    except ImportError:
        fail(
            "VALIDATOR_MISSING",
            "Install the pinned validation dependency: python -m pip install --require-hashes -r requirements-dev.txt",
        )
    try:
        validate = fastjsonschema.compile(schema)
        validate(instance)
        return []
    except fastjsonschema.JsonSchemaValueException as error:
        path = "$" + "".join(f"[{part!r}]" if isinstance(part, str) else f"[{part}]" for part in error.path)
        return [f"{label}: {path}: {error.message}"]
    except fastjsonschema.JsonSchemaDefinitionException as error:
        return [f"{label}: invalid schema definition: {error}"]


def _unique(items: list[Mapping[str, Any]], key: str, label: str, issues: list[str]) -> dict[str, Mapping[str, Any]]:
    result: dict[str, Mapping[str, Any]] = {}
    for item in items:
        value = item.get(key)
        if value in result:
            issues.append(f"{label}: duplicate {key} {value!r}")
        else:
            result[value] = item
    return result


def _exact_version(value: str) -> bool:
    """Accept an exact numeric/PEP-440-like pin, never a range or symbolic ref."""
    return bool(re.fullmatch(r"v?[0-9][A-Za-z0-9._+!-]*", value))


def _https_url(value: str, issues: list[str], label: str) -> None:
    try:
        parsed = urllib.parse.urlsplit(value)
        _ = parsed.port
    except ValueError as error:
        issues.append(f"{label}: malformed URL: {error}")
        return
    if parsed.scheme != "https" or not parsed.hostname:
        issues.append(f"{label}: an absolute HTTPS URL with a host is required")
    if parsed.username or parsed.password or parsed.fragment or "\\" in value or any(ord(c) < 32 for c in value):
        issues.append(f"{label}: credentials, fragments, backslashes, and control characters are forbidden")


def _templates(value: str, issues: list[str], label: str) -> None:
    for name in _TEMPLATE.findall(value):
        if name not in ROOT_NAMES:
            issues.append(f"{label}: unknown template ${{{name}}}")
    if "${" in _TEMPLATE.sub("", value):
        issues.append(f"{label}: malformed template")


def _local_evidence(value: str, manifest_path: Path, issues: list[str], label: str, check_files: bool) -> None:
    if value.startswith("https://"):
        _https_url(value, issues, f"{label} evidence")
        return
    try:
        validate_relative_path(value, label=f"{label} evidence")
        if check_files:
            path = ensure_contained(manifest_path.parent, manifest_path.parent / value, label=f"{label} evidence")
            if not path.is_file():
                issues.append(f"{label}: evidence file does not exist: {value}")
    except AtlasExtensionError as error:
        issues.append(f"{label}: {error.message}; evidence must be an HTTPS URL or a safe manifest-relative file")


def _evidence(items: list[str], manifest_path: Path, issues: list[str], label: str, check_files: bool, *, required: bool = False) -> None:
    if required and not items:
        issues.append(f"{label}: evidence is required")
    for value in items:
        _local_evidence(value, manifest_path, issues, label, check_files)


def _loopback_url(value: str, issues: list[str], label: str) -> None:
    try:
        parsed = urllib.parse.urlsplit(value)
        _ = parsed.port
    except ValueError as error:
        issues.append(f"{label}: malformed URL: {error}")
        return
    if parsed.scheme not in {"http", "https"} or (parsed.hostname or "").lower() not in {"127.0.0.1", "localhost", "::1"}:
        issues.append(f"{label}: URL must use HTTP(S) on loopback")
    if parsed.username or parsed.password or parsed.fragment:
        issues.append(f"{label}: credentials and fragments are forbidden")


def validate_manifest(
    manifest: Mapping[str, Any],
    *,
    manifest_path: Path,
    schema: Mapping[str, Any],
    check_local_files: bool = True,
) -> list[str]:
    """Return all schema/semantic issues; an empty list means valid, not installable."""
    manifest_path = Path(manifest_path)
    issues = _schema_validate(manifest, schema, "manifest")
    if issues:
        return issues

    platform_pairs: set[str] = set()
    for platform in manifest["platforms"]:
        key = platform_key(platform["os"], platform["architecture"])
        if key in platform_pairs:
            issues.append(f"platform: duplicate target {key}")
        platform_pairs.add(key)
        _evidence(platform["evidence"], manifest_path, issues, f"platform {key}", check_local_files)
        if platform["support"] == "supported" and (manifest["status"] != "installable" or platform["verification"] != "passed" or not platform["evidence"]):
            issues.append(f"platform {key}: supported requires installable status, passed verification, and evidence")
        if platform["verification"] == "passed" and (manifest["status"] != "installable" or platform["support"] != "supported" or not platform["evidence"]):
            issues.append(f"platform {key}: passed verification requires installable/supported status and evidence")
        if platform["verification"] == "not-run" and platform["evidence"]:
            # Evidence of a not-run audit is useful, so this is intentionally allowed.
            pass
    unverified_policy = manifest.get("unverifiedInstallation")
    allows_unverified = bool(unverified_policy and unverified_policy.get("enabled") is True)
    if unverified_policy:
        acknowledgement_required = unverified_policy.get("acknowledgementRequired", True)
        phrase = unverified_policy.get("confirmationPhrase")
        if acknowledgement_required and not isinstance(phrase, str):
            issues.append("unverifiedInstallation: acknowledgementRequired=true requires confirmationPhrase")
        if not acknowledgement_required and "confirmationPhrase" in unverified_policy:
            issues.append("unverifiedInstallation: acknowledgementRequired=false must omit confirmationPhrase")
    if manifest["status"] == "installable" and not allows_unverified and not any(
        p["support"] == "supported" and p["verification"] == "passed" for p in manifest["platforms"]
    ):
        issues.append("status: installable requires passed platform evidence or an explicit unverified-installation policy")
    if manifest["status"] != "installable" and allows_unverified:
        issues.append("unverifiedInstallation: policy requires installable status")

    _https_url(manifest["upstream"]["url"], issues, "upstream.url")
    compatibility = manifest["compatibility"]
    if compatibility["atlas"] is not None and not _exact_version(compatibility["atlas"]):
        issues.append("compatibility.atlas: use an exact tested version or null")
    if compatibility["starter"] is not None and not _exact_version(compatibility["starter"]):
        issues.append("compatibility.starter: use an exact tested version or null")
    if compatibility["atlas"] is not None or compatibility["starter"] is not None:
        _evidence(compatibility["evidence"], manifest_path, issues, "compatibility", check_local_files, required=True)

    dependencies = _unique(manifest["dependencies"], "id", "dependency", issues)
    artifacts = _unique(manifest["artifacts"], "id", "artifact", issues)
    packages = _unique(manifest["packageFiles"], "id", "packageFile", issues)
    adaptations = _unique(manifest["adaptations"], "id", "adaptation", issues)

    for dependency in manifest["dependencies"]:
        label = f"dependency {dependency['id']}"
        _https_url(dependency["projectUrl"], issues, f"{label}.projectUrl")
        if not _exact_version(dependency["version"]):
            issues.append(f"{label}: version must be an exact pin")
        if not dependency["notes"].strip():
            issues.append(f"{label}: notes are required")
        _evidence(dependency["evidence"], manifest_path, issues, label, check_local_files, required=dependency["status"] == "verified")
        for artifact_id in dependency["artifacts"]:
            artifact = artifacts.get(artifact_id)
            if artifact is None:
                issues.append(f"{label}: unknown artifact {artifact_id}")
            elif artifact["dependencyId"] != dependency["id"]:
                issues.append(f"{label}: artifact {artifact_id} has a different dependencyId")
        if dependency["status"] == "verified":
            for artifact_id in dependency["artifacts"]:
                artifact = artifacts.get(artifact_id)
                if artifact and artifact["verification"]["status"] != "verified":
                    issues.append(f"{label}: verified dependency contains unverified artifact {artifact_id}")

    for artifact in manifest["artifacts"]:
        label = f"artifact {artifact['id']}"
        if not _exact_version(artifact["version"]):
            issues.append(f"{label}: version must be an exact pin")
        if artifact["dependencyId"] not in dependencies:
            issues.append(f"{label}: unknown dependencyId {artifact['dependencyId']}")
        elif artifact["version"] != dependencies[artifact["dependencyId"]]["version"]:
            issues.append(f"{label}: artifact version must exactly match its dependency version")
        try:
            validate_download_url(artifact["url"], set(artifact["allowedHosts"]))
        except AtlasExtensionError as error:
            issues.append(f"{label}: {error.message}")
        verification = artifact["verification"]
        status = verification["status"]
        _evidence(verification["evidence"], manifest_path, issues, label, check_local_files, required=status != "unverified")
        if status == "verified":
            if verification["method"] != "recomputed-sha256" or not verification["checkedAt"] or not artifact["sha256"] or artifact["size"] is None:
                issues.append(f"{label}: verified requires recomputed-sha256, date, digest, size, and evidence")
        elif status == "publisher-reported":
            if verification["method"] != "publisher-metadata" or not verification["checkedAt"] or not artifact["sha256"]:
                issues.append(f"{label}: publisher-reported requires publisher-metadata, date, and digest")
        else:
            if verification["method"] is not None or verification["checkedAt"] is not None or artifact["sha256"] is not None:
                issues.append(f"{label}: unverified artifacts must have null method/date/digest")
        if artifact["format"] == "file" and (artifact["stripComponents"] != 0 or artifact["include"]):
            issues.append(f"{label}: file format requires stripComponents=0 and include=[]")
        if artifact["size"] is not None and artifact["maxExtractedBytes"] < artifact["size"]:
            issues.append(f"{label}: maxExtractedBytes cannot be smaller than the pinned download size")
        try:
            validate_relative_path(artifact["destination"], label=label)
        except AtlasExtensionError as error:
            issues.append(f"{label}: {error.message}")
        for key in artifact["platforms"]:
            if key not in platform_pairs:
                issues.append(f"{label}: artifact target {key} is not declared by the manifest")

    for package in manifest["packageFiles"]:
        label = f"packageFile {package['id']}"
        try:
            validate_relative_path(package["path"], label=label)
            validate_relative_path(package["destination"], label=label)
        except AtlasExtensionError as error:
            issues.append(f"{label}: {error.message}")
            continue
        if check_local_files:
            try:
                source = ensure_contained(
                    manifest_path.parent, manifest_path.parent / package["path"], label=f"{label} source"
                )
            except AtlasExtensionError as error:
                issues.append(f"{label}: {error.message}")
                continue
            if not source.is_file():
                issues.append(f"{label}: file does not exist: {package['path']}")
            elif sha256_file(source) != package["sha256"]:
                issues.append(f"{label}: local SHA-256 differs from manifest")

    for adaptation in manifest["adaptations"]:
        label = f"adaptation {adaptation['id']}"
        if adaptation["packageFileId"] not in packages:
            issues.append(f"{label}: unknown packageFileId")
        if adaptation["upstreamCommit"] != manifest["upstream"]["commit"]:
            issues.append(f"{label}: adaptation must name the exact audited upstream commit")
        _evidence(adaptation["evidence"], manifest_path, issues, label, check_local_files, required=adaptation["status"] == "reviewed")

    actions = manifest["actions"]
    for transaction_name in ("install", "update"):
        transaction = actions[transaction_name]
        label = f"actions.{transaction_name}"
        for field, mapping in (("artifactIds", artifacts), ("packageFileIds", packages), ("adaptationIds", adaptations)):
            values = transaction[field]
            if len(values) != len(set(values)):
                issues.append(f"{label}.{field}: duplicates are forbidden")
            for value in values:
                if value not in mapping:
                    issues.append(f"{label}: unknown {field} entry {value}")
        for adaptation_id in transaction["adaptationIds"]:
            adaptation = adaptations.get(adaptation_id)
            if adaptation and adaptation["packageFileId"] not in transaction["packageFileIds"]:
                issues.append(f"{label}: adaptation package file {adaptation['packageFileId']} must also be installed")

    secret_names = set(manifest["environment"]["secrets"])
    variables = _unique(manifest["environment"]["variables"], "name", "environment variable", issues)
    if len(secret_names) != len(manifest["environment"]["secrets"]):
        issues.append("environment.secrets: duplicates are forbidden")
    for name in secret_names:
        variable = variables.get(name)
        if variable is None or not variable["secret"] or variable["value"] is not None:
            issues.append(f"environment secret {name}: must be declared with secret=true and value=null")
    for variable in manifest["environment"]["variables"]:
        name = variable["name"]
        if variable["secret"] and name not in secret_names:
            issues.append(f"environment {name}: secret variable is missing from secrets list")
        if variable["required"] and variable["value"] is None and not variable["secret"]:
            issues.append(f"environment {name}: required non-secret value cannot be null")
        if variable["value"] is not None:
            _templates(variable["value"], issues, f"environment {name}")
            if _SECRET_NAME.search(name) and variable["value"]:
                issues.append(f"environment {name}: possible credential material may not be stored in a manifest")

    configure = actions["configure"]
    try:
        validate_path_template(configure["path"], label="actions.configure.path")
    except AtlasExtensionError as error:
        issues.append(error.message)
    for name, value in configure["values"].items():
        if name not in variables:
            issues.append(f"actions.configure: undeclared environment variable {name}")
        if name in secret_names:
            issues.append(f"actions.configure: secret {name} cannot be written to configuration")
        _templates(value, issues, f"actions.configure.{name}")

    process_ids: set[str] = set()
    for process in actions["start"]["processes"]:
        label = f"process {process['id']}"
        if process["id"] in process_ids:
            issues.append(f"{label}: duplicate process id")
        process_ids.add(process["id"])
        for field in ("executable", "cwd"):
            try:
                validate_path_template(process[field], label=f"{label}.{field}")
            except AtlasExtensionError as error:
                issues.append(error.message)
        for argument in process["args"]:
            _templates(argument, issues, f"{label} argument")
        for name, value in process["env"].items():
            if name not in variables:
                issues.append(f"{label}: undeclared environment variable {name}")
            if isinstance(value, str):
                _templates(value, issues, f"{label}.{name}")
            elif value["secret"] not in secret_names:
                issues.append(f"{label}: undeclared secret {value['secret']}")
    if actions["start"]["group"] != actions["stop"]["group"]:
        issues.append("actions: start and stop groups must match")
    _loopback_url(actions["healthCheck"]["url"], issues, "actions.healthCheck")
    try:
        health_port = urllib.parse.urlsplit(actions["healthCheck"]["url"]).port
        if health_port is not None and health_port not in {port["port"] for port in manifest["ports"]}:
            issues.append("actions.healthCheck: URL port is not declared in ports")
    except ValueError:
        pass  # _loopback_url already reported the malformed URL.

    if manifest["status"] != "installable":
        for name, action in actions.items():
            if action["enabled"]:
                issues.append(f"actions.{name}: non-installable manifests must be inert (enabled=false)")
        for process in actions["start"]["processes"]:
            if process["enabled"]:
                issues.append(f"process {process['id']}: non-installable manifests must be inert")

    port_names: set[str] = set()
    port_values: set[tuple[str, int, str]] = set()
    for port in manifest["ports"]:
        label = f"port {port['name']}"
        if port["name"] in port_names:
            issues.append(f"{label}: duplicate name")
        port_names.add(port["name"])
        value = (port["host"], port["port"], port["protocol"])
        if value in port_values:
            issues.append(f"{label}: duplicate host/port/protocol")
        port_values.add(value)
        loopback = port["host"].lower() in {"127.0.0.1", "localhost", "::1"}
        if port["exposure"] == "loopback" and not loopback:
            issues.append(f"{label}: loopback exposure requires a loopback host")
        if port["exposure"] == "disabled" and port["required"]:
            issues.append(f"{label}: a required port cannot be disabled")
        if port["exposure"] in {"lan", "public"} and not all(word in port["notes"].lower() for word in ("firewall", "auth")):
            issues.append(f"{label}: LAN/public exposure notes must address firewall and auth")

    locations = _unique(manifest["persistence"]["locations"], "name", "persistent location", issues)
    for required_name in ("data", "cache", "logs"):
        if required_name not in locations:
            issues.append(f"persistence: missing {required_name} location")
    for location in manifest["persistence"]["locations"]:
        label = f"persistence {location['name']}"
        if location["name"] == "program":
            issues.append(f"{label}: program files cannot be declared as persistent user data")
        try:
            validate_path_template(location["path"], label=label)
            if not location["path"].startswith("${" + location["name"] + "}"):
                issues.append(f"{label}: path root must match location name")
        except AtlasExtensionError as error:
            issues.append(error.message)
        if location["name"] == "data" and not location["preserveOnUninstall"]:
            issues.append(f"{label}: user data must be preserved by default")
    removal = actions["uninstall"]["dataRemoval"]
    location_paths = {location["path"] for location in manifest["persistence"]["locations"]}
    if "${data}" not in removal["paths"]:
        issues.append("actions.uninstall: explicit data removal must include ${data}")
    seen_removal: set[str] = set()
    for value in removal["paths"]:
        folded = value.casefold()
        if folded in seen_removal:
            issues.append(f"actions.uninstall: duplicate persistent path {value}")
        seen_removal.add(folded)
        if value not in location_paths:
            issues.append(f"actions.uninstall: unknown persistent path {value}")
        try:
            validate_path_template(value, label="actions.uninstall")
        except AtlasExtensionError as error:
            issues.append(error.message)
    removal_values = list(removal["paths"])
    for index, left in enumerate(removal_values):
        for right in removal_values[index + 1:]:
            left_folded, right_folded = left.casefold().rstrip("/"), right.casefold().rstrip("/")
            if right_folded.startswith(left_folded + "/") or left_folded.startswith(right_folded + "/"):
                issues.append(f"actions.uninstall: nested removal paths are ambiguous: {left} and {right}")

    review = manifest["security"]["trustReview"]
    _evidence(review["evidence"], manifest_path, issues, "security.trustReview", check_local_files, required=review["status"] == "reviewed")
    if review["status"] == "reviewed" and len(review["reviewers"]) < 2:
        issues.append("security.trustReview: reviewed status requires at least two reviewers")
    if manifest["status"] == "installable" and not allows_unverified and review["status"] != "reviewed":
        issues.append("security.trustReview: installable manifest without an unverified policy requires reviewed status")

    for link in manifest["integration"]["links"]:
        if link["kind"] == "documentation":
            _https_url(link["url"], issues, f"link {link['label']}")
        else:
            _loopback_url(link["url"], issues, f"link {link['label']}")
    proxy = manifest["integration"]["reverseProxy"]
    if proxy is not None:
        if proxy["configPackageFileId"] not in packages:
            issues.append("integration.reverseProxy: unknown configPackageFileId")
        _loopback_url(proxy["listenUrl"], issues, "integration.reverseProxy.listenUrl")
        _loopback_url(proxy["upstreamUrl"], issues, "integration.reverseProxy.upstreamUrl")
        declared_ports = {port["port"] for port in manifest["ports"]}
        for field in ("listenUrl", "upstreamUrl"):
            try:
                port = urllib.parse.urlsplit(proxy[field]).port
                if port is not None and port not in declared_ports:
                    issues.append(f"integration.reverseProxy.{field}: URL port is not declared in ports")
            except ValueError:
                pass

    # Fully verified targets run the same gate used by installation. An
    # unverified policy is checked structurally here and enforces its declared
    # acknowledgement choice when an actual install/run command is invoked.
    if not issues and manifest["status"] == "installable" and not allows_unverified:
        for platform in manifest["platforms"]:
            if platform["support"] == "supported":
                try:
                    assert_installable(manifest, platform["os"], platform["architecture"])
                except AtlasExtensionError as error:
                    issues.append(f"install gate {platform_key(platform['os'], platform['architecture'])}: {error.message}")
    return issues


def validate_catalog(
    catalog: Mapping[str, Any],
    *,
    repo_root: Path,
    catalog_schema: Mapping[str, Any],
    manifest_schema: Mapping[str, Any],
    check_local_files: bool = True,
) -> list[str]:
    repo_root = Path(repo_root).resolve()
    issues = _schema_validate(catalog, catalog_schema, "catalog")
    if issues:
        return issues
    try:
        updated = dt.datetime.strptime(catalog["updatedAt"], "%Y-%m-%dT%H:%M:%SZ")
        if updated.tzinfo is not None:
            issues.append("catalog.updatedAt: must be a UTC timestamp ending in Z")
    except ValueError:
        issues.append("catalog.updatedAt: invalid calendar date/time")
    entries = _unique(catalog["extensions"], "id", "catalog entry", issues)
    catalog_paths: set[str] = set()
    for entry in catalog["extensions"]:
        label = f"catalog {entry['id']}"
        relative = entry["manifest"]
        if relative in catalog_paths:
            issues.append(f"{label}: duplicate manifest path")
        catalog_paths.add(relative)
        try:
            validate_relative_path(relative, label=label)
            path = ensure_contained(repo_root, repo_root / relative, label=label)
        except AtlasExtensionError as error:
            issues.append(f"{label}: {error.message}")
            continue
        if not path.is_file():
            issues.append(f"{label}: manifest does not exist")
            continue
        if sha256_file(path) != entry["manifestSha256"]:
            issues.append(f"{label}: manifestSha256 does not match file bytes")
        try:
            manifest = load_json(path)
        except AtlasExtensionError as error:
            issues.append(f"{label}: {error.message}")
            continue
        issues.extend(validate_manifest(manifest, manifest_path=path, schema=manifest_schema, check_local_files=check_local_files))
        expected = {
            "id": manifest["id"], "name": manifest["name"], "version": manifest["version"],
            "description": manifest["description"], "status": manifest["status"],
            "projectUrl": manifest["upstream"]["url"],
        }
        for key, value in expected.items():
            if entry[key] != value:
                issues.append(f"{label}: {key} differs from manifest")
        expected_platforms = [
            {key: platform[key] for key in ("os", "architecture", "support", "verification")}
            for platform in manifest["platforms"]
        ]
        if entry["platforms"] != expected_platforms:
            issues.append(f"{label}: platforms differ from manifest")
    if check_local_files:
        discovered = {
            path.relative_to(repo_root).as_posix()
            for path in (repo_root / "extensions").glob("*/*.manifest.json")
        }
        if discovered != catalog_paths:
            issues.append(f"catalog: manifest set differs from disk (missing={sorted(discovered - catalog_paths)}, stale={sorted(catalog_paths - discovered)})")
    return issues


def load_schemas(repo_root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    repo_root = Path(repo_root)
    return (
        load_json(repo_root / "schema" / "extension-manifest.v1.schema.json"),
        load_json(repo_root / "schema" / "catalog.v1.schema.json"),
    )
