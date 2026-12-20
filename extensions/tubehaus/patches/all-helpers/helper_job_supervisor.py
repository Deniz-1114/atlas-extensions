#!/usr/bin/env python3
"""External Windows Job Object supervisor for proposed TubeHaus helpers.

The parent stays outside the Job and uses CreateProcessW directly so the initial
thread remains suspended until process assignment succeeds. No shell, elevation,
network configuration, package manager, or installation is performed here.
"""

import ctypes as _ctypes
import ctypes.wintypes as _wintypes
import json as _json
import os as _os
import re as _re
import secrets as _secrets
import subprocess as _subprocess
import sys as _sys

_EXTENDED_CLASS = 9
_KILL_ON_JOB_CLOSE = 0x00002000
_ACTIVE_PROCESS_LIMIT = 0x00000008
_PROCESS_MEMORY_LIMIT = 0x00000100
_JOB_MEMORY_LIMIT = 0x00000200
_UI_CLASS = 2
_UI_RESTRICTIONS = 0x0000009F  # handles, clipboard, system parameters, display settings, exit Windows
_PROCESS_MEMORY_BYTES = 2 * 1024**3
_JOB_MEMORY_BYTES = 4 * 1024**3
_CREATE_SUSPENDED = 0x00000004
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_NO_WINDOW = 0x08000000
_CREATE_UNICODE_ENVIRONMENT = 0x00000400
_STARTF_USESTDHANDLES = 0x00000100
_HANDLE_FLAG_INHERIT = 0x00000001
_INFINITE = 0xFFFFFFFF


class _BASIC(_ctypes.Structure):
    _fields_ = [
        ("PerProcessTimeLimit", _wintypes.LARGE_INTEGER),
        ("PerJobTimeLimit", _wintypes.LARGE_INTEGER),
        ("LimitFlags", _wintypes.DWORD),
        ("MinimumWorkingSetSize", _ctypes.c_size_t),
        ("MaximumWorkingSetSize", _ctypes.c_size_t),
        ("ActiveProcessLimit", _wintypes.DWORD),
        ("Affinity", _ctypes.c_size_t),
        ("PriorityClass", _wintypes.DWORD),
        ("SchedulingClass", _wintypes.DWORD),
    ]


class _UI(_ctypes.Structure):
    _fields_ = [("UIRestrictionsClass", _wintypes.DWORD)]


class _IO(_ctypes.Structure):
    _fields_ = [(name, _ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
    )]


class _EXTENDED(_ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BASIC), ("IoLimitFlags", _wintypes.DWORD),
        ("Reserved", _wintypes.DWORD), ("ProcessMemoryLimit", _ctypes.c_size_t),
        ("JobMemoryLimit", _ctypes.c_size_t), ("PeakProcessMemoryUsed", _ctypes.c_size_t),
        ("PeakJobMemoryUsed", _ctypes.c_size_t), ("Io", _IO),
    ]


class _STARTUPINFO(_ctypes.Structure):
    _fields_ = [
        ("cb", _wintypes.DWORD), ("lpReserved", _wintypes.LPWSTR),
        ("lpDesktop", _wintypes.LPWSTR), ("lpTitle", _wintypes.LPWSTR),
        ("dwX", _wintypes.DWORD), ("dwY", _wintypes.DWORD),
        ("dwXSize", _wintypes.DWORD), ("dwYSize", _wintypes.DWORD),
        ("dwXCountChars", _wintypes.DWORD), ("dwYCountChars", _wintypes.DWORD),
        ("dwFillAttribute", _wintypes.DWORD), ("dwFlags", _wintypes.DWORD),
        ("wShowWindow", _wintypes.WORD), ("cbReserved2", _wintypes.WORD),
        ("lpReserved2", _wintypes.LPBYTE), ("hStdInput", _wintypes.HANDLE),
        ("hStdOutput", _wintypes.HANDLE), ("hStdError", _wintypes.HANDLE),
    ]


class _PROCESS_INFORMATION(_ctypes.Structure):
    _fields_ = [
        ("hProcess", _wintypes.HANDLE), ("hThread", _wintypes.HANDLE),
        ("dwProcessId", _wintypes.DWORD), ("dwThreadId", _wintypes.DWORD),
    ]


def _kernel32():
    kernel = _ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [_wintypes.LPVOID, _wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = _wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [_wintypes.HANDLE, _wintypes.DWORD, _wintypes.LPVOID, _wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [_wintypes.HANDLE, _wintypes.HANDLE]
    kernel.TerminateJobObject.argtypes = [_wintypes.HANDLE, _wintypes.UINT]
    kernel.CreateProcessW.argtypes = [
        _wintypes.LPCWSTR, _wintypes.LPWSTR, _wintypes.LPVOID, _wintypes.LPVOID,
        _wintypes.BOOL, _wintypes.DWORD, _wintypes.LPVOID, _wintypes.LPCWSTR,
        _ctypes.POINTER(_STARTUPINFO), _ctypes.POINTER(_PROCESS_INFORMATION),
    ]
    kernel.ResumeThread.argtypes = [_wintypes.HANDLE]
    kernel.ResumeThread.restype = _wintypes.DWORD
    kernel.WaitForSingleObject.argtypes = [_wintypes.HANDLE, _wintypes.DWORD]
    kernel.WaitForSingleObject.restype = _wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes = [_wintypes.HANDLE, _ctypes.POINTER(_wintypes.DWORD)]
    kernel.TerminateProcess.argtypes = [_wintypes.HANDLE, _wintypes.UINT]
    kernel.GetStdHandle.argtypes = [_wintypes.DWORD]
    kernel.GetStdHandle.restype = _wintypes.HANDLE
    kernel.CreateFileW.argtypes = [
        _wintypes.LPCWSTR, _wintypes.DWORD, _wintypes.DWORD, _wintypes.LPVOID,
        _wintypes.DWORD, _wintypes.DWORD, _wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = _wintypes.HANDLE
    kernel.SetHandleInformation.argtypes = [_wintypes.HANDLE, _wintypes.DWORD, _wintypes.DWORD]
    kernel.CloseHandle.argtypes = [_wintypes.HANDLE]
    return kernel


def _error(kernel, operation):
    return RuntimeError(f"{operation} failed with Windows error {_ctypes.get_last_error()}")


def _valid_handle(handle):
    return handle not in (None, 0, _wintypes.HANDLE(-1).value)


def _environment_block(env):
    items = []
    seen = set()
    for key, value in env.items():
        if isinstance(key, str) and key.casefold() in seen:
            raise RuntimeError("duplicate case-insensitive supervised environment key")
        if isinstance(key, str):
            seen.add(key.casefold())
        if not _re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", key) or "=" in key:
            raise RuntimeError("invalid supervised environment key")
        if not isinstance(value, str) or any(ord(c) < 32 for c in value) or len(value) > 32768:
            raise RuntimeError("invalid supervised environment value")
        items.append((key, value))
    items.sort(key=lambda item: item[0].lower())
    return _ctypes.create_unicode_buffer("\0".join(f"{key}={value}" for key, value in items) + "\0\0")


def supervise(argv, *, cwd, env):
    """Run one fixed-argv child and return its exit code after tree cleanup."""
    if _os.name != "nt":
        raise RuntimeError("Windows Job Object supervision requires Windows")
    if not argv or not _os.path.isabs(argv[0]) or not _os.path.isfile(argv[0]):
        raise RuntimeError("supervisor requires an absolute existing executable")
    if not _os.path.isabs(cwd) or not _os.path.isdir(cwd):
        raise RuntimeError("supervisor requires an absolute existing cwd")
    if any(not isinstance(argument, str) or not argument or any(ord(c) < 32 for c in argument) for argument in argv):
        raise RuntimeError("supervisor arguments must be nonempty strings without controls")
    kernel = _kernel32()
    name = "Local\\AtlasTubeHaus-" + _secrets.token_hex(16)
    job = kernel.CreateJobObjectW(None, name)
    if not _valid_handle(job):
        raise _error(kernel, "CreateJobObjectW")
    process = _PROCESS_INFORMATION()
    nul = None
    thread_open = False
    process_open = False
    waited = False
    result = None
    try:
        information = _EXTENDED()
        information.BasicLimitInformation.LimitFlags = (
            _KILL_ON_JOB_CLOSE | _ACTIVE_PROCESS_LIMIT | _PROCESS_MEMORY_LIMIT | _JOB_MEMORY_LIMIT
        )
        information.BasicLimitInformation.ActiveProcessLimit = 18
        information.ProcessMemoryLimit = _PROCESS_MEMORY_BYTES
        information.JobMemoryLimit = _JOB_MEMORY_BYTES
        if not kernel.SetInformationJobObject(job, _EXTENDED_CLASS, _ctypes.byref(information), _ctypes.sizeof(information)):
            raise _error(kernel, "SetInformationJobObject")
        ui = _UI(_UI_RESTRICTIONS)
        if not kernel.SetInformationJobObject(job, _UI_CLASS, _ctypes.byref(ui), _ctypes.sizeof(ui)):
            raise _error(kernel, "SetInformationJobObject(UI restrictions)")
        nul = kernel.CreateFileW("NUL", 0x80000000 | 0x40000000, 1 | 2, None, 3, 0x80, None)
        if not _valid_handle(nul):
            raise _error(kernel, "CreateFileW(NUL)")
        startup = _STARTUPINFO()
        startup.cb = _ctypes.sizeof(startup)
        startup.dwFlags = _STARTF_USESTDHANDLES
        startup.hStdInput = nul
        output = kernel.GetStdHandle(-11)
        error = kernel.GetStdHandle(-12)
        startup.hStdOutput = output if _valid_handle(output) else nul
        startup.hStdError = error if _valid_handle(error) else nul
        for handle in {startup.hStdInput, startup.hStdOutput, startup.hStdError}:
            if not kernel.SetHandleInformation(handle, _HANDLE_FLAG_INHERIT, _HANDLE_FLAG_INHERIT):
                raise _error(kernel, "SetHandleInformation")
        child_env = dict(env)
        child_env["ATLAS_HELPER_JOB_NAME"] = name
        environment = _environment_block(child_env)
        command = _ctypes.create_unicode_buffer(_subprocess.list2cmdline(list(argv)))
        created = kernel.CreateProcessW(
            argv[0], command, None, None, True,
            _CREATE_SUSPENDED | _CREATE_NEW_PROCESS_GROUP | _CREATE_NO_WINDOW | _CREATE_UNICODE_ENVIRONMENT,
            environment, cwd, _ctypes.byref(startup), _ctypes.byref(process),
        )
        if not created:
            raise _error(kernel, "CreateProcessW")
        process_open = thread_open = True
        kernel.CloseHandle(nul)
        nul = None
        if not kernel.AssignProcessToJobObject(job, process.hProcess):
            raise _error(kernel, "AssignProcessToJobObject")
        if kernel.ResumeThread(process.hThread) == _INFINITE:
            raise _error(kernel, "ResumeThread")
        kernel.CloseHandle(process.hThread)
        thread_open = False
        if kernel.WaitForSingleObject(process.hProcess, _INFINITE) != 0:
            raise _error(kernel, "WaitForSingleObject")
        waited = True
        exit_code = _wintypes.DWORD(0)
        if not kernel.GetExitCodeProcess(process.hProcess, _ctypes.byref(exit_code)):
            raise _error(kernel, "GetExitCodeProcess")
        result = exit_code.value
        return result
    finally:
        cleanup_errors = []
        if process_open and not waited:
            kernel.TerminateProcess(process.hProcess, 1)
            kernel.WaitForSingleObject(process.hProcess, 10000)
        if thread_open:
            if not kernel.CloseHandle(process.hThread):
                cleanup_errors.append("CloseHandle(thread)")
        if process_open:
            if not kernel.CloseHandle(process.hProcess):
                cleanup_errors.append("CloseHandle(process)")
        if _valid_handle(nul) and not kernel.CloseHandle(nul):
            cleanup_errors.append("CloseHandle(NUL)")
        if not kernel.TerminateJobObject(job, 1):
            cleanup_errors.append("TerminateJobObject")
        if not kernel.CloseHandle(job):
            cleanup_errors.append("CloseHandle(job)")
        # Cleanup must not hide an earlier creation/execution exception.
        if cleanup_errors and _sys.exc_info()[0] is None:
            raise RuntimeError("supervisor cleanup failed: " + ", ".join(cleanup_errors))


def main(argv=None):
    arguments = list(_sys.argv[1:] if argv is None else argv)
    if len(arguments) < 4 or arguments[0] != "--cwd" or arguments[2] != "--":
        print("usage: helper_job_supervisor.py --cwd ABSOLUTE_DIR -- FIXED_ARGV...", file=_sys.stderr)
        return 2
    cwd, command = arguments[1], arguments[3:]
    if not _os.path.isabs(cwd) or not command or not _os.path.isabs(command[0]):
        print("cwd and executable must be absolute", file=_sys.stderr)
        return 2
    env = {key: _os.environ[key] for key in ("SystemRoot", "windir") if key in _os.environ}
    for key, value in _os.environ.items():
        if _re.fullmatch(r"HT_[A-Z0-9_]{1,64}", key) or key == "TUBEHAUS_AUTH":
            env[key] = value
    env["ATLAS_HELPER_SUPERVISOR"] = "1"
    try:
        result = supervise(command, cwd=cwd, env=env)
        print(_json.dumps({"ok": result == 0, "supervised": True, "returnCode": result}))
        return result
    except (OSError, RuntimeError, _subprocess.SubprocessError) as error:
        print(_json.dumps({"ok": False, "supervised": False, "error": str(error)[:500]}), file=_sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
