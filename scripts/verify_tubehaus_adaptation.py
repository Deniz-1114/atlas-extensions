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
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Iterator
import urllib.parse

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

from atlas_ext.actions import render_process_action  # noqa: E402
from atlas_ext.artifacts import copy_verified_file, extract_archive, sha256_file, verify_file  # noqa: E402
from atlas_ext.errors import AtlasExtensionError, fail  # noqa: E402
from atlas_ext.install import apply_source_adaptation  # noqa: E402
from atlas_ext.paths import safe_join, validate_roots  # noqa: E402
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
        "HT_PUBLIC_URL": "http://127.0.0.1:8086",
        "HT_YT_PROXY": "",
        "HT_WARP": "0",
        "HT_WARP_ROTATE": "0",
        "HT_READAHEAD": "0",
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


def _request(
    port: int, method: str, path: str, *, body: bytes | None = None,
    headers: dict | None = None, timeout: float = 10,
):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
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
                "ATLAS_ROUTER_PORT": "8086",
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


def _log_tail(paths: list[Path]) -> str:
    sections = []
    for path in paths:
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            sections.append(f"----- {path.name} -----\n{text[-5000:]}")
    return "\n".join(sections)


def _stop_processes(processes: dict[str, subprocess.Popen]) -> dict[str, dict]:
    results: dict[str, dict] = {}
    errors: dict[str, str] = {}
    for name in ("native-router", "tubehaus-server"):
        process = processes.get(name)
        if process is None:
            continue
        try:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            results[name] = {"returnCode": process.returncode}
        except (OSError, subprocess.SubprocessError) as error:
            errors[name] = str(error)
            results[name] = {"error": str(error)}
    # Cleanup must not hide the original startup/HTTP failure.
    if errors and sys.exc_info()[0] is None:
        raise RuntimeError(f"Process cleanup failed: {errors}")
    return results


def _process_smoke(
    manifest: dict,
    program: Path,
    roots: dict[str, Path],
    *,
    external_runtime: bool,
) -> dict:
    """Launch the declared processes after explicit temporary test staging.

    This deliberately does not call the installation gate or claim Starter
    supervision. It is a real OS-process smoke test, not clean-machine acceptance.
    """
    roots = validate_roots(roots)
    for root in roots.values():
        root.mkdir(parents=True, exist_ok=True)
    plans: dict[str, dict] = {}
    disabled_launched: list[str] = []
    for process in manifest["actions"]["start"]["processes"]:
        plan = render_process_action(
            process,
            manifest,
            roots,
            group=manifest["actions"]["start"]["group"],
            must_exist=not external_runtime,
            target_os="windows" if os.name == "nt" else os.name,
        )
        if external_runtime:
            plan["argv"][0] = sys.executable
            if not Path(sys.executable).is_file() or not Path(plan["cwd"]).is_dir():
                raise RuntimeError("External runtime or rendered working directory is missing")
        if not process["enabled"]:
            disabled_launched.append(process["id"])
        plans[process["id"]] = plan
    if set(plans) != {"tubehaus-server", "native-router"}:
        raise RuntimeError(f"Unexpected process set: {sorted(plans)}")

    health_url = urllib.parse.urlsplit(manifest["actions"]["healthCheck"]["url"])
    router_port = health_url.port or (443 if health_url.scheme == "https" else 80)
    health_path = health_url.path or "/"
    if health_url.query:
        health_path += "?" + health_url.query
    upstream_port = int(plans["tubehaus-server"]["env"]["HT_PORT"])
    for port in {router_port, upstream_port}:
        if not 1 <= port <= 65535:
            raise RuntimeError(f"Invalid smoke-test port: {port}")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", port))

    base_environment = os.environ.copy()
    for name in list(base_environment):
        if name.startswith(("HT_", "TUBEHAUS_", "ATLAS_ROUTER_")):
            base_environment.pop(name)
    base_environment.update({
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
    })
    runtime_executable = plans["tubehaus-server"]["argv"][0]
    runtime_probe = subprocess.run(
        [
            runtime_executable,
            "-c",
            "import json,sqlite3,ssl,sys; print(json.dumps({'version':sys.version.split()[0],"
            "'openssl':ssl.OPENSSL_VERSION,'sqlite':sqlite3.sqlite_version}))",
        ],
        cwd=program,
        env=base_environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if runtime_probe.returncode:
        raise RuntimeError(
            f"Python runtime probe exited {runtime_probe.returncode}\n"
            f"{runtime_probe.stdout}{runtime_probe.stderr}"
        )
    runtime_info = json.loads(runtime_probe.stdout)

    def launch(attempt: int) -> tuple[dict[str, subprocess.Popen], list[Path]]:
        processes: dict[str, subprocess.Popen] = {}
        log_paths: list[Path] = []
        try:
            for name in ("tubehaus-server", "native-router"):
                plan = plans[name]
                log_path = roots["logs"] / f"{name}-{attempt}.log"
                log_paths.append(log_path)
                environment = base_environment.copy()
                environment.update(plan["env"])
                options = {}
                if os.name == "nt":
                    options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
                else:
                    options["start_new_session"] = True
                with log_path.open("wb") as output:
                    processes[name] = subprocess.Popen(
                        plan["argv"],
                        cwd=plan["cwd"],
                        env=environment,
                        stdin=subprocess.DEVNULL,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        shell=False,
                        **options,
                    )
            return processes, log_paths
        except Exception:
            _stop_processes(processes)
            raise

    def wait_for_health(processes: dict[str, subprocess.Popen], log_paths: list[Path]) -> dict:
        deadline = time.monotonic() + 90
        last_error = "no response"
        while time.monotonic() < deadline:
            for name, process in processes.items():
                if process.poll() is not None:
                    raise RuntimeError(
                        f"{name} exited with {process.returncode} before health passed\n"
                        f"{_log_tail(log_paths)}"
                    )
            try:
                status, _, payload = _request(router_port, "GET", health_path, timeout=1)
                document = json.loads(payload)
                if status == 200 and document.get("ok") is True:
                    return document
                last_error = f"HTTP {status}: {payload[:300]!r}"
            except (OSError, http.client.HTTPException, ValueError, RuntimeError) as error:
                last_error = str(error)
            time.sleep(0.25)
        raise RuntimeError(f"Timed out waiting for router health: {last_error}\n{_log_tail(log_paths)}")

    checks: dict[str, str] = {}
    attempts: list[dict] = []
    health: dict = {}
    config_path = roots["data"] / "state" / "config.json"
    preserved_fixture = {"HT_ACCOUNTS": "1", "HT_GUESTS": "1", "HT_PUBLIC_MODE": "0"}
    for attempt in (1, 2):
        if attempt == 1 and config_path.exists():
            raise RuntimeError("Clean-state process smoke unexpectedly started with config.json")
        processes, log_paths = launch(attempt)
        try:
            health = wait_for_health(processes, log_paths)
            if attempt == 1:
                status, _, payload = _request(upstream_port, "GET", "/api/p/health", timeout=5)
                direct_health = json.loads(payload)
                assert status == 200 and direct_health.get("ok") is True
                checks["directUpstreamHealth"] = "passed"
                checks["routerHealth"] = "passed"
                if any(health.get("features", {}).values()):
                    raise RuntimeError(f"Reduced-core health advertised enabled features: {health['features']}")
                checks["disabledFeatureHealth"] = "passed"

                status, headers, payload = _request(
                    router_port, "GET", "/", headers={"Accept": "text/html"}, timeout=5,
                )
                assert status == 200 and b"<html" in payload.lower()
                assert headers.get("content-type", "").startswith("text/html")
                checks["webIndex"] = "passed"

                status, headers, payload = _request(router_port, "GET", "/y/main.js", timeout=5)
                assert status == 200 and payload
                assert "javascript" in headers.get("content-type", "")
                checks["webStaticAsset"] = "passed"

                status, _, payload = _request(
                    router_port, "GET", "/api/p/live/jNQXAC9IVRw.m3u8", timeout=5,
                )
                assert status == 404 and b"disabled" in payload.lower()
                checks["disabledLiveRoute"] = "passed"

                body = json.dumps({"id": "jNQXAC9IVRw", "v": "137", "a": "140", "ext": "mp4"}).encode()
                status, _, payload = _request(
                    router_port,
                    "POST",
                    "/api/p/yt/dl",
                    body=body,
                    headers={"Content-Type": "application/json"},
                    timeout=5,
                )
                assert status == 404 and b"disabled" in payload.lower()
                checks["disabledOfflineSaveRoute"] = "passed"
            else:
                checks["processRestartHealth"] = "passed"
                status, _, payload = _request(router_port, "GET", "/api/p/auth/me", timeout=5)
                identity = json.loads(payload)
                assert status == 200 and identity.get("accounts") is True and identity.get("guests") is True
                checks["preservedConfigAuthMode"] = "passed"
                status, _, payload = _request(router_port, "GET", "/api/p/yt/lib", timeout=5)
                assert status == 401 and b"sign in" in payload.lower()
                checks["preservedConfigPersonalRouteRequiresSignIn"] = "passed"
        finally:
            stop_results = _stop_processes(processes)
        attempts.append({
            "attempt": attempt,
            "configuration": "clean-state" if attempt == 1 else "preserved-config-fixture",
            "health": True,
            "stop": stop_results,
        })
        if attempt == 1:
            # Non-secret fixture only: prove which upstream settings survive a
            # restart without calling this newer-version migration acceptance.
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(json.dumps(preserved_fixture), encoding="utf-8")
            if json.loads(config_path.read_text(encoding="utf-8")) != preserved_fixture:
                raise RuntimeError("Unable to stage the preserved-config process fixture")

    return {
        "checks": checks,
        "attempts": attempts,
        "runtimeSource": "ci-external-python" if external_runtime else "manifest-embedded-python",
        "runtime": runtime_info,
        "embeddedRuntimeTested": not external_runtime,
        "nativeWindows": os.name == "nt",
        "windowsVersion": str(sys.getwindowsversion()) if os.name == "nt" else None,
        "manifestStatus": manifest["status"],
        "disabledProcessesLaunchedForSmoke": disabled_launched,
        "search": "not-run",
        "playback": "not-run",
        "update": "not-run",
        "uninstall": "not-run",
        "gracefulStop": "not-run",
        "stopMethod": "test-harness terminate with kill fallback",
        "starterJobObjectTested": False,
        "cleanMachine": False,
        "persistedConfigurationAcceptance": "not-run",
        "installationPermissionGranted": False,
        "note": (
            "Real OS processes were launched from temporary manual staging. The second attempt uses a non-secret "
            "preserved-config fixture; this is not CLI installation, a newer-version migration, Starter Job Object "
            "supervision, real search/playback, or clean Windows 10/11 acceptance."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="External cached TubeHaus source ZIP")
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "extensions" / "tubehaus" / "tubehaus.manifest.json")
    parser.add_argument("--runtime-tests", action="store_true", help="Run hermetic behavioral and loopback tests")
    parser.add_argument("--process-smoke", action="store_true", help="Launch the declared server/router as real OS processes")
    runtime_group = parser.add_mutually_exclusive_group()
    runtime_group.add_argument("--python-archive", type=Path, help="Verified cached CPython archive for embedded-runtime smoke")
    runtime_group.add_argument("--external-runtime", action="store_true", help="Explicitly use CI's Python instead of the embedded runtime")
    arguments = parser.parse_args()
    if arguments.process_smoke and not (arguments.python_archive or arguments.external_runtime):
        parser.error("--process-smoke requires --python-archive or an explicit --external-runtime")
    if not arguments.process_smoke and (arguments.python_archive or arguments.external_runtime):
        parser.error("runtime selection options require --process-smoke")
    try:
        repo = REPO_ROOT.resolve()
        source = arguments.source.expanduser().resolve(strict=True)
        if source == repo or repo in source.parents:
            fail("SOURCE_INSIDE_REPOSITORY", "Use an external source cache; do not commit binary artifacts")
        python_archive = None
        if arguments.python_archive:
            python_archive = arguments.python_archive.expanduser().resolve(strict=True)
            if python_archive == repo or repo in python_archive.parents:
                fail("SOURCE_INSIDE_REPOSITORY", "Use an external Python cache; do not commit binary artifacts")
        manifest_path = arguments.manifest.resolve()
        manifest_schema, _ = load_schemas(repo)
        manifest = load_json(manifest_path)
        issues = validate_manifest(manifest, manifest_path=manifest_path, schema=manifest_schema, check_local_files=True)
        if issues:
            fail("VALIDATION_FAILED", "Manifest is invalid", issues=issues)
        artifact = next(
            item for item in manifest["artifacts"]
            if item["dependencyId"] == "tubehaus-server"
            and item["id"] in manifest["actions"]["install"]["artifactIds"]
        )
        source_receipt = verify_file(source, artifact)
        packages = {item["id"]: item for item in manifest["packageFiles"]}
        adaptations = {item["id"]: item for item in manifest["adaptations"]}
        transaction = manifest["actions"]["install"]
        results: list[dict] = []
        runtime: dict = {}
        python_receipt = None
        with tempfile.TemporaryDirectory(prefix="tubehaus-adaptation-", dir=source.parent) as temporary:
            temporary_path = Path(temporary)
            program = temporary_path / "program"
            extract_archive(artifact, source, program)
            if python_archive is not None:
                python_artifact = next(item for item in manifest["artifacts"] if item["id"] == "python-windows-x64")
                python_receipt = verify_file(python_archive, python_artifact)
                extract_archive(python_artifact, python_archive, program)
            # Stage the same declared package files as the install transaction.
            # This is temporary verification staging, not an installation-gate bypass.
            for package_id in transaction["packageFileIds"]:
                package = packages[package_id]
                copy_verified_file(
                    manifest_path.parent / package["path"],
                    safe_join(program, package["destination"], label="staged package file"),
                    package["sha256"],
                )
            compiled = temporary_path / "compiled"
            compiled.mkdir()
            for index, adaptation_id in enumerate(transaction["adaptationIds"]):
                adaptation = adaptations[adaptation_id]
                package = packages[adaptation["packageFileId"]]
                adaptation_path = safe_join(program, package["destination"], label="staged adaptation")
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

            adapted_root = program / "tubehaus"
            staged_router = adapted_root / "atlas" / "native_router.py"
            if arguments.runtime_tests or arguments.process_smoke:
                py_compile.compile(str(staged_router), cfile=str(compiled / "native-router.pyc"), doraise=True)
            if arguments.runtime_tests:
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
            if arguments.process_smoke:
                process_roots = validate_roots({
                    "program": program,
                    "data": temporary_path / "process-data",
                    "cache": temporary_path / "process-cache",
                    "logs": temporary_path / "process-logs",
                })
                runtime["processSmoke"] = _process_smoke(
                    manifest,
                    program,
                    process_roots,
                    external_runtime=arguments.external_runtime,
                )
        print(json.dumps({
            "ok": True,
            "verification": (
                "static-staging-hermetic-tests-and-real-process-smoke-passed"
                if arguments.process_smoke and arguments.runtime_tests else
                "static-staging-and-real-process-smoke-passed"
                if arguments.process_smoke else
                "static-hash-application-compilation-and-hermetic-runtime-tests-passed"
                if arguments.runtime_tests else "static-hash-application-and-python-compilation-passed"
            ),
            "source": source_receipt,
            "pythonSource": python_receipt,
            "manifestSha256": sha256_file(manifest_path),
            "packageFiles": [
                {"id": package["id"], "sha256": sha256_file(manifest_path.parent / package["path"])}
                for package in manifest["packageFiles"]
            ],
            "adaptations": results,
            "runtime": runtime,
            "runtimeTested": arguments.runtime_tests,
            "processSmokeTested": arguments.process_smoke,
            "windowsTested": (arguments.runtime_tests or arguments.process_smoke) and os.name == "nt",
            "cleanWindowsAcceptanceTested": False,
            "installationPermissionGranted": False,
            "note": (
                "Temporary adapted sources were removed. Process smoke is not CLI installation, Starter supervision, "
                "real search/playback, independent review, or clean Windows 10/11 acceptance."
                if arguments.process_smoke else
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
        if os.environ.get("GITHUB_ACTIONS") == "true":
            message = json.dumps(payload, separators=(",", ":"))
            message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::error::TubeHaus verifier failed: {message[:6000]}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
