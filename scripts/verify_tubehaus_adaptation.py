#!/usr/bin/env python3
"""Verify TubeHaus adaptations against the exact pinned source ZIP.

By default this performs static hash application and Python compilation only.
``--runtime-tests`` additionally runs hermetic reduced-core/router tests and a
loopback integration smoke test. It never grants installation permission and
never substitutes for clean Windows 10/11 acceptance testing.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import http.client
import importlib.util
import json
import os
from pathlib import Path
import py_compile
import re
import subprocess
import sys
import tempfile
import threading
from typing import Iterator

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.artifacts import copy_verified_file, extract_archive, sha256_file, verify_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError, fail  # noqa: E402
from atlas_ext.install import apply_source_adaptation  # noqa: E402
from atlas_ext.validation import load_json, load_schemas, validate_manifest  # noqa: E402


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise RuntimeError(f"Unable to load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _run_process(command: list[str], *, cwd: Path, env: dict[str, str], label: str) -> dict:
    try:
        result = subprocess.run(
            command, cwd=cwd, env=env, capture_output=True, text=True, timeout=180, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"{label} timed out after 180 seconds") from error
    output = (result.stdout or "") + (result.stderr or "")
    print(f"----- {label} (exit {result.returncode}) -----\n{output}", flush=True)
    if result.returncode:
        raise RuntimeError(f"{label} failed with exit {result.returncode}\n{output}")
    executed = re.search(r"^Ran (\d+) tests?", output, re.MULTILINE)
    return {
        "exit": 0,
        "outputLines": len(output.splitlines()),
        **({"testsRun": int(executed.group(1))} if executed else {}),
    }


@contextmanager
def _reduced_environment(state: Path) -> Iterator[dict[str, str]]:
    previous = os.environ.copy()
    for name in list(os.environ):
        if name.startswith(("HT_", "TUBEHAUS_", "ATLAS_ROUTER_")):
            os.environ.pop(name)
    os.environ.update({
        "HT_STATE": str(state),
        "HT_BIND": "127.0.0.1",
        "HT_PORT": "0",
        "HT_PUBLIC_URL": "http://127.0.0.1:8080",
        "HT_YT_PROXY": "",
        "HT_WARP": "0",
        "HT_WARP_ROTATE": "0",
        "HT_WARP_CLI": "",
        "HT_SABR": "0",
        "HT_YTDLP_ENABLED": "0",
        "HT_YTDLP": "",
        "HT_FFMPEG": "",
        "HT_OFFLINE_SAVE": "0",
        "HT_AUTO_SAVE": "0",
        "HT_LIVE_CAPTIONS": "0",
        "HT_WHISPER_BIN": "",
        "HT_WHISPER_MODEL": "",
        "HT_LIVECC_ALT": "",
        "HT_EJS": "0",
        "HT_JS": "",
        "HT_DENO": "",
        "HT_ACCOUNTS": "0",
        "TUBEHAUS_AUTH": "auto",
        "NO_COLOR": "1",
    })
    try:
        yield os.environ.copy()
    finally:
        os.environ.clear()
        os.environ.update(previous)


def _request(port: int, method: str, path: str, *, body: bytes | None = None, headers: dict | None = None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        payload = response.read(2_000_001)
        if len(payload) > 2_000_000:
            raise RuntimeError(f"Unexpectedly large response from {path}")
        return response.status, {name.lower(): value for name, value in response.getheaders()}, payload
    finally:
        connection.close()


def _loopback_integration(adapted_root: Path, staged_router: Path, state: Path) -> dict:
    checks: dict[str, str] = {}
    with _reduced_environment(state) as environment:
        server_module = _load_module("tubehaus_adapted_integration_server", adapted_root / "server" / "tubehaus_server.py")
        router_module = _load_module("tubehaus_adapted_integration_router", staged_router)
        upstream = router = None
        upstream_thread = router_thread = None
        try:
            upstream = server_module.Server(("127.0.0.1", 0), server_module.H)
            upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
            upstream_thread.start()
            router = router_module.NativeRouterServer(router_module.RouterConfig(
                web_root=adapted_root / "web",
                upstream=f"http://127.0.0.1:{upstream.server_port}",
                port=0,
                auth_mode="auto",
                timeout_seconds=5,
            ))
            router_thread = threading.Thread(target=router.serve_forever, daemon=True)
            router_thread.start()

            status, _, payload = _request(router.server_port, "GET", "/api/p/health")
            health = json.loads(payload)
            assert status == 200 and health["ok"] is True
            assert not any(health["features"].values())
            checks["healthThroughRouter"] = "passed"

            status, headers, payload = _request(router.server_port, "GET", "/", headers={"Accept": "text/html"})
            assert status == 200 and b"<html" in payload.lower()
            assert headers.get("content-type", "").startswith("text/html")
            checks["pinnedIndexAndCookieAuthCheck"] = "passed"

            status, headers, payload = _request(router.server_port, "GET", "/y/main.js")
            assert status == 200 and payload and "javascript" in headers.get("content-type", "")
            checks["pinnedStaticAsset"] = "passed"

            status, _, payload = _request(
                router.server_port, "GET", "/results?search_query=fixture", headers={"Accept": "text/html"},
            )
            assert status == 200 and b"<html" in payload.lower()
            checks["htmlPageRoutingOnly"] = "passed"

            status, _, payload = _request(router.server_port, "GET", "/api/p/live/jNQXAC9IVRw.m3u8")
            assert status == 404 and b"disabled" in payload
            checks["disabledLiveRoute"] = "passed"

            body = json.dumps({"id": "jNQXAC9IVRw", "v": "137", "a": "140", "ext": "mp4"}).encode()
            status, _, payload = _request(
                router.server_port, "POST", "/api/p/yt/dl", body=body,
                headers={"Content-Type": "application/json"},
            )
            assert status == 404 and b"disabled" in payload
            checks["disabledOfflineSaveRoute"] = "passed"

            check_env = environment | {
                "ATLAS_ROUTER_WEB_ROOT": str(adapted_root / "web"),
                "ATLAS_ROUTER_UPSTREAM": "http://127.0.0.1:3010",
                "ATLAS_ROUTER_BIND": "127.0.0.1",
                "ATLAS_ROUTER_PORT": "8080",
                "TUBEHAUS_AUTH": "auto",
            }
            config_result = subprocess.run(
                [sys.executable, str(staged_router), "--check"],
                cwd=adapted_root, env=check_env, capture_output=True, text=True, timeout=30, check=False,
            )
            print(f"----- staged router --check (exit {config_result.returncode}) -----\n"
                  f"{config_result.stdout}{config_result.stderr}", flush=True)
            assert config_result.returncode == 0 and json.loads(config_result.stdout)["ok"] is True
            checks["stagedRouterConfiguration"] = "passed"
        finally:
            for server, thread in ((router, router_thread), (upstream, upstream_thread)):
                if server is not None:
                    server.shutdown()
                    server.server_close()
                if thread is not None:
                    thread.join(timeout=5)
                    assert not thread.is_alive()
    return {
        "checks": checks,
        "search": "not-run",
        "playback": "not-run",
        "restart": "not-run",
        "update": "not-run",
        "uninstall": "not-run",
        "cleanMachine": False,
        "nativeWindows": os.name == "nt",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="External cached TubeHaus source ZIP")
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json")
    parser.add_argument("--runtime-tests", action="store_true", help="Run hermetic behavioral and loopback tests")
    arguments = parser.parse_args()
    try:
        repo = REPO_ROOT.resolve()
        source = arguments.source.expanduser().resolve(strict=True)
        if source == repo or repo in source.parents:
            fail("SOURCE_INSIDE_REPOSITORY", "Use an external source cache; do not commit binary artifacts")
        manifest_path = arguments.manifest.resolve()
        manifest_schema, _ = load_schemas(repo)
        manifest = load_json(manifest_path)
        issues = validate_manifest(manifest, manifest_path=manifest_path, schema=manifest_schema, check_local_files=True)
        if issues:
            fail("VALIDATION_FAILED", "Manifest is invalid", issues=issues)
        artifact = next(item for item in manifest["artifacts"] if item["id"] == "tubehaus-source-v2-10-0")
        source_receipt = verify_file(source, artifact)
        packages = {item["id"]: item for item in manifest["packageFiles"]}
        results: list[dict] = []
        runtime: dict = {}
        with tempfile.TemporaryDirectory(prefix="tubehaus-adaptation-", dir=source.parent) as temporary:
            temporary_path = Path(temporary)
            program = temporary_path / "program"
            extract_archive(artifact, source, program)
            compiled = temporary_path / "compiled"
            compiled.mkdir()
            for index, adaptation in enumerate(manifest["adaptations"]):
                package = packages[adaptation["packageFileId"]]
                adaptation_path = manifest_path.parent / package["path"]
                targets = apply_source_adaptation(
                    adaptation_path,
                    program,
                    expected_id=adaptation["id"],
                    upstream_commit=manifest["upstream"]["commit"],
                )
                for target_index, target in enumerate(targets):
                    path = program / target["path"]
                    if path.suffix == ".py":
                        py_compile.compile(
                            str(path), cfile=str(compiled / f"{index}-{target_index}.pyc"), doraise=True,
                        )
                        target["pythonCompilation"] = "passed"
                results.append({"id": adaptation["id"], "status": adaptation["status"], "targets": targets})

            if arguments.runtime_tests:
                adapted_root = program / "tubehaus"
                router_package = packages["native-loopback-router"]
                staged_router = adapted_root / "atlas" / "native_router.py"
                copy_verified_file(
                    manifest_path.parent / router_package["path"], staged_router, router_package["sha256"],
                )
                py_compile.compile(str(staged_router), cfile=str(compiled / "native-router.pyc"), doraise=True)
                with _reduced_environment(temporary_path / "test-state") as environment:
                    environment["PYTHONPATH"] = str(repo / "tools")
                    environment["ATLAS_TUBEHAUS_ADAPTED_ROOT"] = str(adapted_root)
                    # The test module reads this variable at import time; set it before discovery.
                    runtime["reducedCoreTests"] = _run_process([
                        sys.executable, "-W", "error::ResourceWarning", "-m", "unittest", "discover",
                        "-s", str(repo / "extensions" / "tubehaus" / "tests"),
                        "-p", "test_reduced_core.py", "-v",
                    ], cwd=repo, env=environment, label="reduced-core behavioral tests")
                    environment["ATLAS_TUBEHAUS_ROUTER"] = str(staged_router)
                    runtime["routerTests"] = _run_process([
                        sys.executable, "-m", "unittest", "discover",
                        "-s", str(repo / "tests"), "-p", "test_native_router.py", "-v",
                    ], cwd=repo, env=environment, label="native router protocol tests")
                runtime["loopbackIntegration"] = _loopback_integration(
                    adapted_root, staged_router, temporary_path / "integration-state",
                )
        print(json.dumps({
            "ok": True,
            "verification": (
                "static-hash-application-compilation-and-hermetic-runtime-tests-passed"
                if arguments.runtime_tests else "static-hash-application-and-python-compilation-passed"
            ),
            "source": source_receipt,
            "manifestSha256": sha256_file(manifest_path),
            "packageFiles": [
                {"id": package["id"], "sha256": sha256_file(manifest_path.parent / package["path"])}
                for package in manifest["packageFiles"]
            ],
            "adaptations": results,
            "runtime": runtime,
            "runtimeTested": arguments.runtime_tests,
            "windowsTested": arguments.runtime_tests and os.name == "nt",
            "cleanWindowsAcceptanceTested": False,
            "installationPermissionGranted": False,
            "note": (
                "Temporary adapted sources were removed. Hermetic runtime tests are not real search/playback, "
                "independent review, dependency verification, or clean Windows 10/11 acceptance evidence."
                if arguments.runtime_tests else
                "Temporary adapted sources were removed. This does not test behavior, dependencies, or Windows compatibility."
            ),
        }, indent=2))
        return 0
    except (AtlasExtensionError, py_compile.PyCompileError, RuntimeError, OSError, ValueError, AssertionError) as error:
        if isinstance(error, AtlasExtensionError):
            payload = error.as_dict()
        else:
            payload = {"code": "ADAPTATION_VERIFICATION_FAILED", "message": str(error), "details": {}}
        print(json.dumps({"ok": False, "error": payload}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
