"""JSON-output command line interface for the Atlas extension helpers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .actions import assert_installable, plan_start, plan_stop
from .config import write_environment_config
from .errors import AtlasExtensionError, fail
from .install import install_manifest
from .lifecycle import health_check, stop_process_tree, uninstall_program
from .paths import validate_roots
from .runner import run_process_group
from .validation import load_json, load_schemas, validate_catalog, validate_manifest


def _default_repo() -> Path:
    return Path(__file__).resolve().parents[2]


def _roots(arguments: argparse.Namespace) -> dict[str, Path]:
    return validate_roots({
        "program": Path(arguments.program),
        "data": Path(arguments.data),
        "cache": Path(arguments.cache),
        "logs": Path(arguments.logs),
    })


def _add_roots(parser: argparse.ArgumentParser) -> None:
    for name in ("program", "data", "cache", "logs"):
        parser.add_argument(f"--{name}", required=True, help=f"Explicit Starter-owned {name} directory")


def _add_unverified_acknowledgement(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--accept-unverified",
        metavar="PHRASE",
        help="Exact manifest phrase acknowledging unverified support/review; never bypasses artifact hashes",
    )


def _manifest(arguments: argparse.Namespace) -> tuple[dict[str, Any], Path, dict[str, Any]]:
    repo = Path(arguments.repo_root).resolve()
    manifest_path = Path(arguments.manifest).resolve()
    manifest_schema, _ = load_schemas(repo)
    return load_json(manifest_path), manifest_path, manifest_schema


def _validated_manifest(arguments: argparse.Namespace) -> tuple[dict[str, Any], Path, dict[str, Any]]:
    manifest, path, schema = _manifest(arguments)
    issues = validate_manifest(manifest, manifest_path=path, schema=schema, check_local_files=True)
    if issues:
        fail("VALIDATION_FAILED", "Manifest validation failed", issues=issues)
    return manifest, path, schema


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atlas-extension", description="Fail-closed Atlas extension helpers")
    parser.add_argument("--repo-root", default=str(_default_repo()), help="Repository containing schema/ and catalog.json")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("validate", help="Validate catalog.json and every cataloged manifest")

    manifest_parser = commands.add_parser("validate-manifest", help="Validate one manifest")
    manifest_parser.add_argument("--manifest", required=True)

    for name in ("install", "configure", "plan-start", "plan-stop", "uninstall"):
        sub = commands.add_parser(name)
        sub.add_argument("--manifest", required=True)
        _add_roots(sub)
        if name in {"install", "configure", "plan-start", "plan-stop"}:
            sub.add_argument("--os", required=True, choices=["windows", "linux", "macos"])
            sub.add_argument("--arch", required=True, choices=["x64", "arm64"])
            _add_unverified_acknowledgement(sub)
        if name == "install":
            sub.add_argument("--update", action="store_true")
        if name == "uninstall":
            sub.add_argument("--delete-data", action="store_true")
            sub.add_argument("--confirmation", help="Exact data-deletion phrase from the manifest (not a credential)")

    health = commands.add_parser("health", help="Run the manifest's loopback JSON health check")
    health.add_argument("--manifest", required=True)
    health.add_argument("--os", required=True, choices=["windows", "linux", "macos"])
    health.add_argument("--arch", required=True, choices=["x64", "arm64"])
    _add_unverified_acknowledgement(health)

    run_parser = commands.add_parser("run", help="Run the installed process group in the foreground on native Windows")
    run_parser.add_argument("--manifest", required=True)
    _add_roots(run_parser)
    run_parser.add_argument("--os", required=True, choices=["windows", "linux", "macos"])
    run_parser.add_argument("--arch", required=True, choices=["x64", "arm64"])
    run_parser.add_argument("--smoke-once", action="store_true", help="Start, require health, stop the Job Object, and exit")
    _add_unverified_acknowledgement(run_parser)

    stop = commands.add_parser("stop-pid", help="Stop a Starter-verified Windows PID tree")
    stop.add_argument("--pid", required=True, type=int)
    stop.add_argument("--force", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)
    try:
        repo = Path(arguments.repo_root).resolve()
        if arguments.command == "validate":
            manifest_schema, catalog_schema = load_schemas(repo)
            catalog = load_json(repo / "catalog.json")
            issues = validate_catalog(
                catalog, repo_root=repo, catalog_schema=catalog_schema,
                manifest_schema=manifest_schema, check_local_files=True,
            )
            result = {"ok": not issues, "valid": not issues, "issues": issues, "extensionCount": len(catalog["extensions"])}
            print(json.dumps(result, indent=2))
            return 0 if not issues else 1
        if arguments.command == "validate-manifest":
            manifest, path, schema = _manifest(arguments)
            issues = validate_manifest(manifest, manifest_path=path, schema=schema, check_local_files=True)
            installable = not issues and manifest.get("status") == "installable"
            unverified_policy = manifest.get("unverifiedInstallation") or {}
            result = {
                "ok": not issues, "valid": not issues, "issues": issues,
                "id": manifest.get("id"), "status": manifest.get("status"),
                "installable": installable,
                "unverifiedAcknowledgementRequired": installable and bool(unverified_policy) and unverified_policy.get("acknowledgementRequired", True) is not False,
                "platforms": manifest.get("platforms"),
            }
            print(json.dumps(result, indent=2))
            return 0 if not issues else 1
        if arguments.command == "install":
            manifest, path, schema = _validated_manifest(arguments)
            receipt = install_manifest(
                manifest, manifest_path=path, schema=schema, roots=_roots(arguments),
                os_name=arguments.os, architecture=arguments.arch, updating=arguments.update,
                unverified_confirmation=arguments.accept_unverified,
            )
            print(json.dumps({"ok": True, "receipt": receipt}, indent=2))
            return 0
        if arguments.command == "configure":
            manifest, _, _ = _validated_manifest(arguments)
            roots = _roots(arguments)
            assert_installable(
                manifest, arguments.os, arguments.arch,
                unverified_confirmation=arguments.accept_unverified,
            )
            path = write_environment_config(manifest["actions"]["configure"], manifest, roots)
            print(json.dumps({"ok": True, "configuration": str(path)}, indent=2))
            return 0
        if arguments.command == "plan-start":
            manifest, _, _ = _validated_manifest(arguments)
            plans = plan_start(
                manifest, _roots(arguments), os_name=arguments.os, architecture=arguments.arch,
                allow_unresolved_secrets=True,
                unverified_confirmation=arguments.accept_unverified,
            )
            print(json.dumps({"ok": True, "processes": plans}, indent=2))
            return 0
        if arguments.command == "plan-stop":
            manifest, _, _ = _validated_manifest(arguments)
            print(json.dumps({"ok": True, "stop": plan_stop(
                manifest, os_name=arguments.os, architecture=arguments.arch,
                unverified_confirmation=arguments.accept_unverified,
            )}, indent=2))
            return 0
        if arguments.command == "health":
            manifest, _, _ = _validated_manifest(arguments)
            assert_installable(
                manifest, arguments.os, arguments.arch,
                unverified_confirmation=arguments.accept_unverified,
            )
            print(json.dumps(health_check(manifest["actions"]["healthCheck"]), indent=2))
            return 0
        if arguments.command == "uninstall":
            manifest, _, _ = _validated_manifest(arguments)
            result = uninstall_program(
                manifest, _roots(arguments), delete_data=arguments.delete_data,
                confirmation=arguments.confirmation,
            )
            print(json.dumps(result, indent=2))
            return 0
        if arguments.command == "run":
            manifest, _, _ = _validated_manifest(arguments)

            def ready(status: dict[str, Any]) -> None:
                print(json.dumps({"ok": True, "status": "running", "runner": status}), flush=True)

            result = run_process_group(
                manifest,
                _roots(arguments),
                os_name=arguments.os,
                architecture=arguments.arch,
                unverified_confirmation=arguments.accept_unverified,
                smoke_once=arguments.smoke_once,
                on_ready=ready,
            )
            print(json.dumps(result, indent=2))
            return 0 if result.get("ok") else 1
        if arguments.command == "stop-pid":
            print(json.dumps(stop_process_tree(arguments.pid, force=arguments.force), indent=2))
            return 0
        fail("INVALID_COMMAND", "Unknown command")
    except AtlasExtensionError as error:
        print(json.dumps({"ok": False, "error": error.as_dict()}, indent=2), file=sys.stderr)
        return 1
    except Exception as error:
        # Do not expose tracebacks or environment/secrets in normal CLI output.
        print(json.dumps({
            "ok": False,
            "error": {"code": "INTERNAL_ERROR", "message": "Unexpected helper failure; preserve logs and report this error", "details": {"type": type(error).__name__, "error": str(error)[:500]}},
        }, indent=2), file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
