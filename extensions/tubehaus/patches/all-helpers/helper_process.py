# TubeHaus all-helper proposal: contained child processes and loopback bgutil.
# Loaded before "base" in the server's shared namespace. Original Atlas adaptation
# code, distributed under AGPL-3.0 with TubeHaus. Proposal only; not support evidence.

import ctypes as _helper_ctypes
import ctypes.wintypes as _helper_wintypes
import http.client as _helper_http_client
import json as _helper_json
import os as _helper_os
import re as _helper_re
import subprocess as _helper_subprocess
import threading as _helper_threading
import time as _helper_time

_HELPER_PROCESSES = set()
_HELPER_PROCESS_LOCK = _helper_threading.Lock()
_HELPER_STOPPING = False
_HELPER_JOB_HANDLE = None
_HELPER_CONTAINMENT = ""
_HELPER_PROCESS_MEMORY_BYTES = 2 * 1024**3
_HELPER_JOB_MEMORY_BYTES = 4 * 1024**3
_HELPER_UI_RESTRICTIONS = 0x0000009F
_HELPER_MAX_LOG_LINE_BYTES = 4095
_HELPER_MAX_LOG_TOTAL_BYTES = 1024 * 1024


class _HELPER_JOBOBJECT_BASIC_LIMIT_INFORMATION(_helper_ctypes.Structure):
    _fields_ = [
        ("PerProcessTimeLimit", _helper_wintypes.LARGE_INTEGER),
        ("PerJobTimeLimit", _helper_wintypes.LARGE_INTEGER),
        ("LimitFlags", _helper_wintypes.DWORD),
        ("MinimumWorkingSetSize", _helper_ctypes.c_size_t),
        ("MaximumWorkingSetSize", _helper_ctypes.c_size_t),
        ("ActiveProcessLimit", _helper_wintypes.DWORD),
        ("Affinity", _helper_ctypes.c_size_t),
        ("PriorityClass", _helper_wintypes.DWORD),
        ("SchedulingClass", _helper_wintypes.DWORD),
    ]


class _HELPER_UI(_helper_ctypes.Structure):
    _fields_ = [("UIRestrictionsClass", _helper_wintypes.DWORD)]


class _HELPER_IO_COUNTERS(_helper_ctypes.Structure):
    _fields_ = [(name, _helper_ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
    )]


class _HELPER_JOBOBJECT_EXTENDED_LIMIT_INFORMATION(_helper_ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _HELPER_JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoLimitFlags", _helper_wintypes.DWORD),
        ("Reserved", _helper_wintypes.DWORD),
        ("ProcessMemoryLimit", _helper_ctypes.c_size_t),
        ("JobMemoryLimit", _helper_ctypes.c_size_t),
        ("PeakProcessMemoryUsed", _helper_ctypes.c_size_t),
        ("PeakJobMemoryUsed", _helper_ctypes.c_size_t),
        ("Io", _HELPER_IO_COUNTERS),
    ]


def _helper_token():
    path = globals().get("BGUTIL_TOKEN_FILE", "")
    if (not path or not _helper_os.path.isabs(path) or _helper_os.path.islink(path)
            or _helper_os.path.realpath(path) != _helper_os.path.abspath(path)):
        raise RuntimeError("bgutil requires an absolute, non-link per-user token file")
    with open(path, encoding="ascii") as handle:
        token = handle.read().strip()
    if not _helper_re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise RuntimeError("bgutil token file must contain one 32-byte base64url token")
    return token


def enter_helper_job():
    """Verify the external supervisor's named Job; never contain ourselves here."""
    global _HELPER_JOB_HANDLE, _HELPER_CONTAINMENT
    if _HELPER_CONTAINMENT:
        return
    if _helper_os.name != "nt":
        raise RuntimeError("the all-helper proposal requires external Windows Job Object supervision")
    name = _helper_os.environ.get("ATLAS_HELPER_JOB_NAME", "")
    if not _helper_re.fullmatch(r"Local\\AtlasTubeHaus-[0-9a-f]{32}", name):
        raise RuntimeError("a per-session supervisor Job name is required")
    kernel32 = _helper_ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenJobObjectW.argtypes = [_helper_wintypes.DWORD, _helper_wintypes.BOOL, _helper_wintypes.LPCWSTR]
    kernel32.OpenJobObjectW.restype = _helper_wintypes.HANDLE
    kernel32.IsProcessInJob.argtypes = [_helper_wintypes.HANDLE, _helper_wintypes.HANDLE, _helper_wintypes.LPVOID]
    kernel32.QueryInformationJobObject.argtypes = [
        _helper_wintypes.HANDLE, _helper_wintypes.DWORD, _helper_wintypes.LPVOID,
        _helper_wintypes.DWORD, _helper_wintypes.LPVOID,
    ]
    kernel32.GetCurrentProcess.restype = _helper_wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [_helper_wintypes.HANDLE]
    handle = kernel32.OpenJobObjectW(0x0004, False, name)  # JOB_OBJECT_QUERY
    if not handle:
        raise RuntimeError("OpenJobObjectW failed: %d" % _helper_ctypes.get_last_error())
    try:
        inside = _helper_wintypes.BOOL(False)
        if not kernel32.IsProcessInJob(handle, kernel32.GetCurrentProcess(), _helper_ctypes.byref(inside)) or not inside.value:
            raise RuntimeError("server is not inside the supervisor Job")
        information = _HELPER_JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        returned = _helper_wintypes.DWORD(0)
        if not kernel32.QueryInformationJobObject(
                handle, 9, _helper_ctypes.byref(information), _helper_ctypes.sizeof(information), _helper_ctypes.byref(returned)):
            raise RuntimeError("QueryInformationJobObject failed: %d" % _helper_ctypes.get_last_error())
        flags = information.BasicLimitInformation.LimitFlags
        expected_flags = 0x00002000 | 0x00000008 | 0x00000100 | 0x00000200
        if (flags != expected_flags
                or information.BasicLimitInformation.ActiveProcessLimit != 18
                or information.ProcessMemoryLimit != _HELPER_PROCESS_MEMORY_BYTES
                or information.JobMemoryLimit != _HELPER_JOB_MEMORY_BYTES):
            raise RuntimeError("supervisor Job limits differ from the reviewed process/memory policy")
        ui = _HELPER_UI()
        if not kernel32.QueryInformationJobObject(
                handle, 2, _helper_ctypes.byref(ui), _helper_ctypes.sizeof(ui), _helper_ctypes.byref(returned)):
            raise RuntimeError("QueryInformationJobObject(UI) failed: %d" % _helper_ctypes.get_last_error())
        if ui.UIRestrictionsClass != _HELPER_UI_RESTRICTIONS:
            raise RuntimeError("supervisor Job UI restrictions differ from the reviewed policy")
    except Exception:
        kernel32.CloseHandle(handle)
        raise
    # This is only a query handle. The external supervisor retains the Job's
    # kill-on-close handle, so closing our handle cannot kill this server.
    _HELPER_JOB_HANDLE = (handle, kernel32)
    _HELPER_CONTAINMENT = "windows-job-externally-supervised-kill-on-close"


def close_helper_job():
    """Close only our query handle after direct children were terminated."""
    global _HELPER_JOB_HANDLE, _HELPER_CONTAINMENT
    handle, kernel32 = _HELPER_JOB_HANDLE or (None, None)
    _HELPER_JOB_HANDLE = None
    _HELPER_CONTAINMENT = ""
    if handle:
        kernel32.CloseHandle(handle)

def helper_environment(*, include_bgutil_token=False, configured_proxy=True):
    """Build a minimal environment instead of inheriting host helper settings."""
    state = _helper_os.path.abspath(globals()["STATE"])
    temporary = _helper_os.path.join(state, "tmp")
    cache = _helper_os.path.join(state, "cache")
    home = _helper_os.path.join(state, "home")
    local = _helper_os.path.join(state, "local")
    for directory in (temporary, cache, home, local):
        _helper_os.makedirs(directory, exist_ok=True)
    preserved = {}
    for key in ("SystemRoot", "windir", "PATHEXT"):
        value = _helper_os.environ.get(key)
        if value:
            preserved[key] = value
    executable_paths = []
    for key in ("YTDLP_PYTHON", "FFMPEG", "DENO_RUNTIME", "WHISPER_BIN", "BGUTIL_NODE", "CADDY_BIN"):
        value = globals().get(key, "")
        if value and _helper_os.path.isabs(value):
            executable_paths.append(_helper_os.path.dirname(value))
    preserved.update({
        "PATH": _helper_os.pathsep.join(dict.fromkeys(executable_paths)),
        "HOME": home,
        "USERPROFILE": home,
        "LOCALAPPDATA": local,
        "TEMP": temporary,
        "TMP": temporary,
        "XDG_CACHE_HOME": cache,
        "DENO_DIR": _helper_os.path.join(state, "deno"),
        "DENO_NO_UPDATE_CHECK": "1",
        "DENO_NO_PROMPT": "1",
        "NPM_CONFIG_CACHE": _helper_os.path.join(state, "npm-cache"),
        "NPM_CONFIG_UPDATE_NOTIFIER": "false",
        "NO_COLOR": "1",
        "NO_PROXY": "127.0.0.1,localhost,::1",
    })
    proxy = globals().get("YT_PROXY", "") if configured_proxy else ""
    if proxy:
        url = proxy if "://" in proxy else "http://" + proxy
        for key in ("HTTP_PROXY", "HTTPS_PROXY"):
            preserved[key] = url
    # NODE_OPTIONS, NODE_TLS_REJECT_UNAUTHORIZED, PYTHONPATH, YTDLP_NO_PLUGINS,
    # ALL_PROXY and every other inherited variable are deliberately absent.
    if include_bgutil_token:
        preserved["HT_BGUTIL_TOKEN"] = _helper_token()
    return preserved


def start_supervised(argv, *, env, cwd, name, input_bytes=None, separate_stderr=False, below_normal=False):
    """Start one fixed-argv child only inside the verified external Job."""
    global _HELPER_STOPPING
    if _HELPER_CONTAINMENT != "windows-job-externally-supervised-kill-on-close":
        raise RuntimeError("refusing to start an uncontained helper")
    if not isinstance(env, dict) or any(not isinstance(key, str) for key in env) or len({key.casefold() for key in env}) != len(env):
        raise RuntimeError("duplicate or invalid case-insensitive helper environment key")
    if _HELPER_STOPPING or not argv or not _helper_os.path.isabs(argv[0]) or not _helper_os.path.isfile(argv[0]):
        raise RuntimeError("helper is stopping or its executable is not an absolute file")
    if not _helper_os.path.isabs(cwd) or not _helper_os.path.isdir(cwd):
        raise RuntimeError("helper cwd must be an absolute existing directory")
    if input_bytes is not None and (not isinstance(input_bytes, bytes) or len(input_bytes) > 64 * 1024 * 1024):
        raise RuntimeError("helper input must be bytes bounded to 64 MiB")
    flags = 0
    if _helper_os.name == "nt":
        flags = getattr(_helper_subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(_helper_subprocess, "CREATE_NO_WINDOW", 0)
        if below_normal:
            flags |= getattr(_helper_subprocess, "CREATE_BELOW_NORMAL_PRIORITY_CLASS", 0)
    process = _helper_subprocess.Popen(
        list(argv), stdin=_helper_subprocess.PIPE if input_bytes is not None else _helper_subprocess.DEVNULL,
        stdout=_helper_subprocess.PIPE, stderr=_helper_subprocess.PIPE if separate_stderr else _helper_subprocess.STDOUT,
        cwd=cwd, env=dict(env), shell=False, creationflags=flags,
    )
    with _HELPER_PROCESS_LOCK:
        _HELPER_PROCESSES.add(process)
    return process


def run_supervised(argv, *, env, cwd, name, input_data=None, timeout=60, text=False,
                   max_output=1024 * 1024, below_normal=False):
    """Run a bounded child and return a CompletedProcess with bytes or text."""
    if isinstance(input_data, str):
        input_data = input_data.encode("utf-8")
    if input_data is not None and not isinstance(input_data, bytes):
        raise RuntimeError("helper input must be bytes or text")
    process = start_supervised(
        argv, env=env, cwd=cwd, name=name, input_bytes=input_data,
        separate_stderr=True, below_normal=below_normal,
    )
    outputs = {"stdout": bytearray(), "stderr": bytearray()}
    errors = []
    total = 0
    total_lock = _helper_threading.Lock()

    def read_stream(stream, key):
        nonlocal total
        try:
            while True:
                chunk = stream.read(4096)
                if not chunk:
                    return
                with total_lock:
                    remaining = max_output - total
                    outputs[key].extend(chunk[:max(0, remaining)])
                    total += len(chunk)
                    if total > max_output:
                        errors.append(name + " exceeded the bounded output budget")
                        process.terminate()
                        return
        except Exception as error:
            errors.append(name + " output reader failed: " + repr(error)[:120])
            process.terminate()
        finally:
            stream.close()

    def write_input():
        if input_data is None:
            return
        try:
            process.stdin.write(input_data)
        except BrokenPipeError:
            pass
        except Exception as error:
            errors.append(name + " input writer failed: " + repr(error)[:120])
            process.terminate()
        finally:
            try:
                process.stdin.close()
            except OSError:
                pass

    readers = [
        _helper_threading.Thread(target=read_stream, args=(process.stdout, "stdout"), daemon=True),
        _helper_threading.Thread(target=read_stream, args=(process.stderr, "stderr"), daemon=True),
    ]
    writer = _helper_threading.Thread(target=write_input, daemon=True)
    for thread in readers:
        thread.start()
    writer.start()
    try:
        returncode = process.wait(timeout=timeout)
    except _helper_subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=5)
        except _helper_subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        raise
    finally:
        for thread in readers + [writer]:
            thread.join(timeout=5)
        if any(thread.is_alive() for thread in readers + [writer]) and process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        for thread in readers + [writer]:
            thread.join(timeout=5)
        with _HELPER_PROCESS_LOCK:
            _HELPER_PROCESSES.discard(process)
    if any(thread.is_alive() for thread in readers + [writer]):
        raise RuntimeError(name + " pipe reader or writer did not stop")
    if errors:
        raise RuntimeError("; ".join(errors[:3]))
    stdout = bytes(outputs["stdout"])
    stderr = bytes(outputs["stderr"])
    if text:
        stdout = stdout.decode("utf-8", "replace")
        stderr = stderr.decode("utf-8", "replace")
    return _helper_subprocess.CompletedProcess(list(argv), returncode, stdout, stderr)

def _consume_helper_output(process, name):
    """Bound line length and lifetime bytes; never print credentials or request data."""
    total = 0
    while True:
        # Accept at most 4095 bytes including a newline. Reading one extra byte
        # makes an overlong line detectable instead of silently truncating it.
        line = process.stdout.readline(_HELPER_MAX_LOG_LINE_BYTES + 1)
        if not line:
            return
        total += len(line)
        if len(line) > _HELPER_MAX_LOG_LINE_BYTES or total > _HELPER_MAX_LOG_TOTAL_BYTES:
            process.terminate()
            raise RuntimeError(name + " exceeded its bounded helper output budget")
        text = line.decode("utf-8", "replace").rstrip()
        if text:
            if text.startswith("[sabr]") and "listening on 127.0.0.1" in text:
                globals().get("_sabr", {})["ok"] = True
            log("helper", name + ": " + text[:300], every=30)

def bgutil_loop():
    """Keep only the authenticated numeric-loopback Node provider running."""
    if not globals().get("BGUTIL_ENABLED", False):
        return
    failures = 0
    while not _HELPER_STOPPING:
        started = _helper_time.time()
        process = None
        try:
            process = start_supervised(
                [BGUTIL_NODE, BGUTIL_MAIN, "--host", "127.0.0.1", "--port", "4416"],
                env=helper_environment(include_bgutil_token=True), cwd=BGUTIL_HOME, name="bgutil",
            )
            _consume_helper_output(process, "bgutil")
            process.wait(timeout=10)
        except Exception as error:
            if not _HELPER_STOPPING:
                log("helper", "bgutil stopped: " + repr(error)[:160], every=0)
        finally:
            if process is not None:
                with _HELPER_PROCESS_LOCK:
                    _HELPER_PROCESSES.discard(process)
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except _helper_subprocess.TimeoutExpired:
                        process.kill()
        failures = 0 if _helper_time.time() - started > 60 else failures + 1
        if not _HELPER_STOPPING:
            _helper_time.sleep(min(60, 2 ** min(failures, 6)))


def wait_for_bgutil(timeout=15.0):
    """Require an authenticated versioned /ping, not merely an open TCP port."""
    deadline = _helper_time.time() + timeout
    last_error = None
    while _helper_time.time() < deadline:
        connection = _helper_http_client.HTTPConnection("127.0.0.1", 4416, timeout=1)
        try:
            connection.request("GET", "/ping", headers={"Authorization": "Bearer " + _helper_token()})
            response = connection.getresponse()
            payload = response.read(4097)
            if response.status == 200 and len(payload) <= 4096:
                body = _helper_json.loads(payload.decode("utf-8"))
                if body.get("version") == BGUTIL_VERSION:
                    return True
                last_error = "unexpected bgutil version"
            else:
                last_error = "bgutil ping HTTP %d" % response.status
        except Exception as error:
            last_error = repr(error)[:160]
        finally:
            connection.close()
        _helper_time.sleep(0.1)
    raise RuntimeError("authenticated bgutil readiness failed: " + str(last_error))


def stop_supervised_processes():
    global _HELPER_STOPPING
    _HELPER_STOPPING = True
    with _HELPER_PROCESS_LOCK:
        processes = list(_HELPER_PROCESSES)
    for process in processes:
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
    for process in processes:
        try:
            process.wait(timeout=5)
        except (_helper_subprocess.TimeoutExpired, OSError):
            try:
                process.kill()
            except OSError:
                pass
    with _HELPER_PROCESS_LOCK:
        _HELPER_PROCESSES.difference_update(processes)
