"""Native Windows foreground runner for declarative extension process groups."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
import subprocess
import time
from typing import Any, Callable, Mapping

from .actions import plan_start
from .errors import AtlasExtensionError, fail
from .lifecycle import health_check
from .paths import validate_roots


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
    )]


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _WinJob:
    """Small kernel32 Job Object wrapper with kill-on-close semantics."""

    _KILL_ON_JOB_CLOSE = 0x00002000
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9

    def __init__(self) -> None:
        if os.name != "nt":
            fail("PLATFORM_UNSUPPORTED", "Windows Job Objects require native Windows")
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        self._kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        self._kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        self._kernel32.SetInformationJobObject.restype = ctypes.c_int
        self._kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._kernel32.AssignProcessToJobObject.restype = ctypes.c_int
        self._kernel32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        self._kernel32.TerminateJobObject.restype = ctypes.c_int
        self._kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._kernel32.CloseHandle.restype = ctypes.c_int
        self.handle = self._kernel32.CreateJobObjectW(None, None)
        if not self.handle:
            fail("WINDOWS_JOB_OBJECT_FAILED", "CreateJobObjectW failed", error=ctypes.get_last_error())
        self.closed = False
        self.terminated = False
        information = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        information.BasicLimitInformation.LimitFlags = self._KILL_ON_JOB_CLOSE
        success = self._kernel32.SetInformationJobObject(
            self.handle,
            self._JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(information),
            ctypes.sizeof(information),
        )
        if not success:
            error = ctypes.get_last_error()
            self.close()
            fail("WINDOWS_JOB_OBJECT_FAILED", "SetInformationJobObject failed", error=error)

    def assign(self, process: subprocess.Popen) -> None:
        # Popen's Windows handle has the access needed for job assignment. The
        # reduced core starts no optional children before this immediate assign.
        if not self._kernel32.AssignProcessToJobObject(self.handle, process._handle):
            fail("WINDOWS_JOB_OBJECT_FAILED", "AssignProcessToJobObject failed", error=ctypes.get_last_error(), pid=process.pid)

    def terminate(self) -> None:
        if self.closed or self.terminated:
            return
        if not self._kernel32.TerminateJobObject(self.handle, 1):
            fail("WINDOWS_JOB_OBJECT_FAILED", "TerminateJobObject failed", error=ctypes.get_last_error())
        self.terminated = True

    def close(self) -> None:
        if not self.closed and self.handle:
            self._kernel32.CloseHandle(self.handle)
            self.closed = True

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


class ProcessGroupRunner:
    """Own a manifest's processes and their native Windows Job Object."""

    def __init__(
        self,
        manifest: Mapping[str, Any],
        roots: Mapping[str, Path],
        *,
        os_name: str,
        architecture: str,
        unverified_confirmation: str | None = None,
    ) -> None:
        if os_name != "windows" or os.name != "nt":
            fail("PLATFORM_UNSUPPORTED", "The foreground runner currently requires native Windows")
        self.manifest = manifest
        self.roots = validate_roots(roots)
        self.plans = plan_start(
            manifest,
            self.roots,
            os_name=os_name,
            architecture=architecture,
            unverified_confirmation=unverified_confirmation,
        )
        self.processes: dict[str, subprocess.Popen] = {}
        self.log_paths: list[Path] = []
        self.job: _WinJob | None = None
        self.health: dict[str, Any] | None = None
        self.closed = False

    def _log_tail(self) -> str:
        sections = []
        for path in self.log_paths:
            if path.is_file():
                sections.append(f"{path.name}:\n" + path.read_text(encoding="utf-8", errors="replace")[-3000:])
        return "\n".join(sections)

    def start(self) -> dict[str, Any]:
        if self.processes:
            fail("PROCESS_GROUP_RUNNING", "This runner already owns a process group")
        self.closed = False
        for name in ("data", "cache", "logs"):
            self.roots[name].mkdir(parents=True, exist_ok=True)
        self.job = _WinJob()
        try:
            for plan in self.plans:
                environment = os.environ.copy()
                for name in list(environment):
                    if name.startswith(("HT_", "TUBEHAUS_", "ATLAS_ROUTER_")):
                        environment.pop(name)
                environment.update(plan["env"])
                environment.update({"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})
                log_path = self.roots["logs"] / f"{plan['id']}.log"
                self.log_paths.append(log_path)
                with log_path.open("wb") as output:
                    process = subprocess.Popen(
                        plan["argv"],
                        cwd=plan["cwd"],
                        env=environment,
                        stdin=subprocess.DEVNULL,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        shell=False,
                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                    )
                self.processes[plan["id"]] = process
                self.job.assign(process)
            return self.status()
        except Exception:
            self.stop()
            raise

    def status(self) -> dict[str, Any]:
        return {
            "group": self.manifest["actions"]["start"]["group"],
            "url": self.manifest["actions"]["healthCheck"]["url"],
            "processes": {
                name: {"pid": process.pid, "running": process.poll() is None, "returnCode": process.poll()}
                for name, process in self.processes.items()
            },
            "health": self.health,
            "jobObject": True,
            "logPaths": [str(path) for path in self.log_paths],
        }

    def wait_healthy(self, timeout: float = 90) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        last_error = "no health response"
        while time.monotonic() < deadline:
            for name, process in self.processes.items():
                if process.poll() is not None:
                    fail(
                        "PROCESS_EXITED",
                        "A managed process exited before health passed",
                        process=name,
                        returnCode=process.returncode,
                        logs=self._log_tail(),
                    )
            try:
                self.health = health_check(self.manifest["actions"]["healthCheck"])
                return self.status()
            except AtlasExtensionError as error:
                last_error = error.message
            time.sleep(0.25)
        fail("HEALTH_CHECK_FAILED", "Timed out waiting for the managed process group", error=last_error, logs=self._log_tail())

    @property
    def running(self) -> bool:
        return any(process.poll() is None for process in self.processes.values())

    def stop(self) -> dict[str, Any]:
        if self.closed:
            return {"ok": True, "alreadyStopped": True, "method": "windows-job-object"}
        error: AtlasExtensionError | None = None
        job_terminated = False
        if self.job is not None:
            try:
                self.job.terminate()
                job_terminated = True
            except AtlasExtensionError as caught:
                error = caught
        for process in self.processes.values():
            try:
                if process.poll() is None and not job_terminated:
                    process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            except (OSError, subprocess.SubprocessError) as caught:
                if error is None:
                    error = AtlasExtensionError("PROCESS_STOP_FAILED", str(caught), {})
        if self.job is not None:
            self.job.close()
        self.closed = True
        result = {"ok": error is None, "method": "windows-job-object", "processes": self.status()["processes"]}
        if error is not None:
            result["error"] = error.as_dict()
        return result

    def close(self) -> None:
        if not self.closed:
            self.stop()


def run_process_group(
    manifest: Mapping[str, Any],
    roots: Mapping[str, Path],
    *,
    os_name: str,
    architecture: str,
    unverified_confirmation: str | None = None,
    smoke_once: bool = False,
    on_ready: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run in the foreground until Ctrl+C/child exit, or once for CI smoke."""
    runner = ProcessGroupRunner(
        manifest,
        roots,
        os_name=os_name,
        architecture=architecture,
        unverified_confirmation=unverified_confirmation,
    )
    ready: dict[str, Any] | None = None
    try:
        runner.start()
        ready = runner.wait_healthy()
        if on_ready is not None:
            on_ready(ready)
        if smoke_once:
            stopped = runner.stop()
            return {"ok": stopped["ok"], "mode": "smoke-once", "ready": ready, "stop": stopped}
        while True:
            for name, process in runner.processes.items():
                if process.poll() is not None:
                    fail(
                        "PROCESS_EXITED",
                        "A managed process exited; the remaining group was stopped",
                        process=name,
                        returnCode=process.returncode,
                        logs=runner._log_tail(),
                    )
            time.sleep(0.5)
    except KeyboardInterrupt:
        stopped = runner.stop()
        return {"ok": stopped["ok"], "mode": "interactive-stopped", "ready": ready, "stop": stopped}
    except Exception:
        runner.stop()
        raise
    finally:
        runner.close()
