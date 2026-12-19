"""Hermetic behavioral tests for the adapted, reduced TubeHaus core.

Run through scripts/verify_tubehaus_adaptation.py --runtime-tests against a
temporary copy of the exact pinned source. No network or optional executable is
used. These tests are not clean-machine Windows acceptance evidence.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(os.environ.get("ATLAS_TUBEHAUS_ADAPTED_ROOT", ""))
if not ROOT:
    raise unittest.SkipTest("set ATLAS_TUBEHAUS_ADAPTED_ROOT to an adapted TubeHaus source root")

for _name in list(os.environ):
    if _name.startswith(("HT_", "TUBEHAUS_")):
        os.environ.pop(_name)
STATE = tempfile.mkdtemp(prefix="tubehaus-reduced-core-")
os.environ.update({
    "HT_STATE": STATE,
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
SPEC = importlib.util.spec_from_file_location("tubehaus_reduced_server", ROOT / "server" / "tubehaus_server.py")
assert SPEC and SPEC.loader
ts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ts)
VID = "jNQXAC9IVRw"


def load_server_with_environment(overrides: dict[str, str], state: str, remove: tuple[str, ...] = ()):
    """Import a fresh copy under a controlled environment without starting workers."""
    environment = os.environ.copy()
    for name in remove:
        environment.pop(name, None)
    environment.update({"HT_STATE": state, **overrides})
    spec = importlib.util.spec_from_file_location(
        "tubehaus_reduced_server_configuration_fixture", ROOT / "server" / "tubehaus_server.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, environment, clear=True):
        spec.loader.exec_module(module)
    return module


def tearDownModule() -> None:
    shutil.rmtree(STATE, ignore_errors=True)


class ReducedCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        ts.ytdl_jobs.clear()
        ts.LIVE_CACHE.clear()
        ts.LIVE_PULL.clear()
        ts.LIVE_CC.clear()
        ts.cap_fail.clear()
        self.temporary = tempfile.TemporaryDirectory(dir=STATE)
        self.addCleanup(self.temporary.cleanup)
        self.temp = Path(self.temporary.name)

    def test_default_configuration_is_direct_and_fail_closed(self) -> None:
        self.assertEqual(ts.YT_PROXY, "")
        self.assertFalse(ts.WARP_ENABLED)
        self.assertFalse(ts.WARP_ROTATE)
        self.assertEqual(ts.SABR, "0")
        self.assertEqual(ts.RA_AHEAD_S, 0)
        for name in ("YTDLP_ENABLED", "LIVE_STREAMS", "OFFLINE_SAVE", "LIVE_CAPTIONS", "EJS_ENABLED", "AUTO_SAVE"):
            self.assertFalse(getattr(ts, name), name)
        self.assertEqual(ts.LIVECC_ENGINES, {})
        self.assertEqual(ts.YTDL_DIR, os.path.join(STATE, "downloads"))
        health = ts.health()
        self.assertTrue(health["ok"])
        self.assertFalse(any(health["features"].values()))
        self.assertFalse(health["features"]["read_ahead"])
        self.assertFalse(health["keep_on_server"])

    def test_preserved_config_auth_fallback_is_explicit_not_acceptance_evidence(self) -> None:
        # Upstream environment values win, but an absent/empty setting falls back
        # to STATE/config.json. Characterize that update boundary without claiming
        # that persisted authentication or public-mode migration was accepted.
        with tempfile.TemporaryDirectory(dir=STATE) as state:
            config = Path(state) / "config.json"
            config.write_text(json.dumps({
                "HT_ACCOUNTS": "1", "HT_GUESTS": "1", "HT_PUBLIC_MODE": "0",
            }), encoding="utf-8")
            module = load_server_with_environment({}, state, remove=("HT_ACCOUNTS",))
            self.assertTrue(module.ACCOUNTS)
            self.assertTrue(module.GUESTS)
            self.assertFalse(module.PUBLIC_MODE)
            with mock.patch.dict(os.environ, {"HT_ACCOUNTS": ""}):
                self.assertEqual(module.env("HT_ACCOUNTS", "0"), "1")

    def test_public_config_without_admin_credential_locks_settings_and_save(self) -> None:
        with tempfile.TemporaryDirectory(dir=STATE) as state:
            config = Path(state) / "config.json"
            original = json.dumps({"HT_ACCOUNTS": "0", "HT_PUBLIC_MODE": "1"})
            config.write_text(original, encoding="utf-8")
            module = load_server_with_environment({}, state, remove=("HT_ACCOUNTS", "HT_ADMIN_TOKEN"))
            self.assertTrue(module.PUBLIC_MODE)
            self.assertFalse(module.ACCOUNTS)
            self.assertEqual(module.settings_access(None, None, "127.0.0.1"), "password")
            code, body = module.settings_save({"values": {"HT_PUBLIC_MODE": "1"}})
            self.assertEqual(code, 400)
            self.assertIn("settings password", body["error"])
            self.assertEqual(config.read_text(encoding="utf-8"), original)

    def test_overlong_admin_token_does_not_open_public_settings(self) -> None:
        token = "x" * 201
        with tempfile.TemporaryDirectory(dir=STATE) as state:
            Path(state, "config.json").write_text(json.dumps({
                "HT_ACCOUNTS": "0", "HT_PUBLIC_MODE": "1",
            }), encoding="utf-8")
            module = load_server_with_environment(
                {"HT_ADMIN_TOKEN": token}, state, remove=("HT_ACCOUNTS",),
            )
            self.assertFalse(module._token_opens())
            self.assertEqual(module.settings_access(None, token, "127.0.0.1"), "password")
            code, _ = module.settings_save({"values": {"HT_PUBLIC_MODE": "1"}})
            self.assertEqual(code, 400)

    def test_unsafe_bind_and_invalid_sabr_configuration_are_rejected_at_import(self) -> None:
        for overrides, message in (
            ({"HT_BIND": "0.0.0.0"}, "requires HT_BIND=127.0.0.1"),
            ({"HT_BIND": "localhost"}, "requires HT_BIND=127.0.0.1"),
            ({"HT_SABR": "yes"}, "HT_SABR must be 0, 1, first, or only"),
            ({"HT_READAHEAD": "1"}, "reduced core requires HT_READAHEAD=0"),
        ):
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory(dir=STATE) as state:
                with self.assertRaisesRegex(ValueError, message):
                    load_server_with_environment(overrides, state)

    def test_absolute_file_gate_rejects_relative_missing_and_non_executable_paths(self) -> None:
        executable = self.temp / ("tool.exe" if os.name == "nt" else "tool")
        executable.write_bytes(b"fixture")
        if os.name != "nt":
            executable.chmod(0o755)
        self.assertTrue(ts._absolute_file(str(executable)))
        self.assertFalse(ts._absolute_file("tool"))
        self.assertFalse(ts._absolute_file(str(self.temp / "missing")))
        if os.name != "nt":
            executable.chmod(0o644)
            self.assertFalse(ts._absolute_file(str(executable)))
        else:
            not_exe = self.temp / "tool.txt"
            not_exe.write_bytes(b"fixture")
            self.assertFalse(ts._absolute_file(str(not_exe)))

    def test_sabr_loop_and_connections_do_no_work_while_disabled(self) -> None:
        with mock.patch.object(ts, "_deno", side_effect=AssertionError("runtime lookup")), \
                mock.patch.object(ts.subprocess, "Popen") as popen:
            ts.sabr_loop()
            popen.assert_not_called()
        with mock.patch.object(ts.urllib.request, "urlopen") as urlopen:
            with self.assertRaisesRegex(RuntimeError, "SABR is disabled"):
                ts.sabr_get("/prepare?v=" + VID)
            urlopen.assert_not_called()
        with mock.patch.object(ts.subprocess, "run") as run:
            self.assertIsNone(ts.eng_sabr(VID))
            run.assert_not_called()

    def test_sabr_flag_alone_cannot_launch_an_unconfigured_deno(self) -> None:
        # Enabling SABR or installing Deno is outside the owner opt-in. The
        # upstream --allow-all path remains unapproved and is not exercised here.
        with mock.patch.object(ts, "SABR", "1"), \
                mock.patch.object(ts, "_deno", return_value=None), \
                mock.patch.object(ts.subprocess, "Popen") as popen:
            ts.sabr_loop()
            popen.assert_not_called()

    def test_disabled_caption_and_sabr_handlers_do_not_dispatch_helpers(self) -> None:
        with mock.patch.object(ts.subprocess, "run") as run, \
                mock.patch.object(ts.urllib.request, "urlopen") as urlopen, \
                mock.patch.object(ts, "get") as get:
            with self.assertRaisesRegex(RuntimeError, "captions are disabled"):
                ts.cap_direct(VID, "en")
            handler = object.__new__(ts.H)
            handler.path = "/companion/sabr?v=" + VID + "&itag=137"
            handler.headers = {}
            handler.send = mock.Mock(return_value="sent")
            self.assertEqual(handler.sabr_stream(), "sent")
            handler.send.assert_called_once_with(502, {"error": "No SABR stream"})
            run.assert_not_called()
            urlopen.assert_not_called()
            get.assert_not_called()

    def test_ejs_and_yt_dlp_fallbacks_return_before_process_or_network(self) -> None:
        with mock.patch.object(ts.subprocess, "run") as run, mock.patch.object(ts, "get") as get:
            self.assertIsNone(ts.eng_tv(VID))
            self.assertIsNone(ts.eng_age_ytdlp(VID))
            with self.assertRaisesRegex(RuntimeError, "EJS is disabled"):
                ts._ejs_run("solve", "{}", str(self.temp / "pre.js"))
            with self.assertRaisesRegex(RuntimeError, "live streams are disabled"):
                ts.resolve_master(VID)
            run.assert_not_called()
            get.assert_not_called()

    def test_enabled_ejs_uses_only_scoped_deno_permissions(self) -> None:
        runtime = str(self.temp / ("Deno.EXE" if os.name == "nt" else "Deno"))
        completed = subprocess.CompletedProcess([], 0, stdout="ok\n", stderr="")
        with mock.patch.object(ts, "EJS_ENABLED", True), \
                mock.patch.object(ts, "_js_runtime", return_value=runtime), \
                mock.patch.object(ts.subprocess, "run", return_value=completed) as run:
            self.assertEqual(ts._ejs_run("solve", "{}", str(self.temp / "pre.js")), "ok")
        argv = run.call_args.args[0]
        self.assertEqual(argv[0], runtime)
        self.assertIn(f"--allow-read={ts.EJS_DIR},{ts.EJS_STATE}", argv)
        self.assertIn(f"--allow-write={ts.EJS_STATE}", argv)
        self.assertNotIn("--allow-all", argv)
        self.assertNotIn("--allow-read", argv)
        self.assertNotIn("--allow-write", argv)
        self.assertEqual(argv[-3:], [ts.EJS_DIR, "solve", str(self.temp / "pre.js")])

    def test_caption_cache_remains_readable_but_stale_cache_cannot_spawn_yt_dlp(self) -> None:
        cache = Path(ts._cap_cache(VID, "en", False))
        cache.write_bytes(b"WEBVTT\n\n00:00.000 --> 00:01.000\ncached\n")
        with mock.patch.object(ts.subprocess, "run") as run:
            self.assertEqual(ts.cap_direct(VID, "en"), cache.read_bytes())
            run.assert_not_called()
        old = time.time() - ts.CAP_KEEP - 10
        os.utime(cache, (old, old))
        with mock.patch.object(ts.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "captions are disabled"):
                ts.cap_direct(VID, "en")
            run.assert_not_called()

    def test_offline_save_rejects_new_work_but_existing_job_can_be_kept(self) -> None:
        request = {"id": VID, "v": "137", "a": "140", "ext": "mp4"}
        with mock.patch.object(ts.threading, "Thread") as thread:
            code, body = ts.ytdl_start(request)
            self.assertEqual(code, 404)
            self.assertIn("disabled", body["error"])
            thread.assert_not_called()
        self.assertEqual(ts.ytdl_jobs, {})
        with self.assertRaisesRegex(RuntimeError, "Offline save is disabled"):
            ts._ytdl_run("missing", VID, "137", "140", "mp4", "x")

        source = self.temp / "finished.mp4"
        source.write_bytes(b"finished")
        key = (VID, "137", "140", "", "")
        ts.ytdl_jobs["done"] = {
            "key": key, "status": "done", "prog": {}, "name": "finished.mp4",
            "t": time.time(), "path": str(source), "size": source.stat().st_size,
        }
        code, body = ts.ytdl_start(request | {
            "keep": True,
            "meta": {"title": "Finished", "authorId": "UC" + "a" * 22, "len": "61"},
        })
        self.assertEqual((code, body), (200, {"job": "done"}))
        saved, content_type = ts.saved_file(VID)
        self.assertEqual(Path(saved).read_bytes(), b"finished")
        self.assertEqual(content_type, "video/mp4")

    def test_live_routes_and_thread_entry_points_fail_before_work(self) -> None:
        handler = object.__new__(ts.H)
        handler.path = f"/api/p/live/{VID}.m3u8"
        handler.send = mock.Mock(return_value="sent")
        self.assertEqual(handler.live(handler.path), "sent")
        handler.send.assert_called_once_with(404, {"error": "Live streams are disabled"})
        with mock.patch.object(ts.subprocess, "run") as run, mock.patch.object(ts.threading, "Thread") as thread:
            for call in (
                lambda: ts.live_entry(VID),
                lambda: ts.live_pull(VID, "137"),
                lambda: ts.LivePull(VID, "137"),
                lambda: ts.live_cc(VID),
                lambda: ts.LiveCaptioner(VID),
            ):
                with self.subTest(call=call), self.assertRaises(RuntimeError):
                    call()
            run.assert_not_called()
            thread.assert_not_called()

    def test_live_caption_and_pull_workers_still_require_yt_dlp_when_sabr_is_available(self) -> None:
        with mock.patch.object(ts, "LIVE_STREAMS", True), \
                mock.patch.object(ts, "LIVE_CAPTIONS", True), \
                mock.patch.object(ts, "LIVECC_ENGINES", {"whisper": "/fixture/whisper"}), \
                mock.patch.object(ts, "YTDLP_ENABLED", False), \
                mock.patch.object(ts.subprocess, "run") as run, \
                mock.patch.object(ts.threading, "Thread") as thread:
            for call in (
                lambda: ts.live_pull(VID, "137"),
                lambda: ts.LivePull(VID, "137"),
                lambda: ts.live_cc(VID),
                lambda: ts.LiveCaptioner(VID),
            ):
                with self.subTest(call=call), self.assertRaisesRegex(RuntimeError, "yt-dlp|Live captions"):
                    call()
            run.assert_not_called()
            thread.assert_not_called()

    def test_download_cleanup_is_contained_and_gc_uses_it(self) -> None:
        root = self.temp / "downloads"
        job = root / "job"
        job.mkdir(parents=True)
        (job / "partial").write_bytes(b"partial")
        with mock.patch.object(ts, "YTDL_DIR", str(root)):
            ts.remove_download_tree(str(job))
            self.assertFalse(job.exists())
            self.assertTrue(root.exists())
            for unsafe in (root, self.temp, root / ".." / "outside"):
                with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                    ts.remove_download_tree(str(unsafe))

            old_job = root / "old"
            old_job.mkdir()
            partial = old_job / "partial"
            partial.write_bytes(b"old")
            old = time.time() - 7300
            os.utime(partial, (old, old))
            os.utime(old_job, (old, old))
            ts.ytdl_gc()
            self.assertFalse(old_job.exists())

    def test_download_cleanup_allows_canonical_short_name_aliases(self) -> None:
        root = self.temp / "downloads"
        job = root / "job"
        job.mkdir(parents=True)
        (job / "partial").write_bytes(b"partial")
        real_realpath = os.path.realpath
        calls = 0

        def canonical_alias(value):
            nonlocal calls
            calls += 1
            if calls > 2:
                return real_realpath(value)
            text = os.fspath(value)
            drive, tail = os.path.splitdrive(text)
            return drive + os.sep + "canonical" + tail if drive else os.sep + "canonical" + text

        # The old per-component realpath==abspath comparison rejects this valid
        # alias. Canonical containment must compare both sides consistently.
        with mock.patch.object(ts, "YTDL_DIR", str(root)), \
                mock.patch.object(ts.os.path, "realpath", side_effect=canonical_alias):
            ts.remove_download_tree(str(job))
        self.assertGreaterEqual(calls, 2)
        self.assertFalse(job.exists())
        self.assertTrue(root.exists())

    def test_download_cleanup_rejects_a_reparse_point_without_deleting_it(self) -> None:
        root = self.temp / "downloads"
        job = root / "job"
        job.mkdir(parents=True)
        (job / "partial").write_bytes(b"partial")
        real_lstat = os.lstat

        def reparse_at_job(value):
            info = real_lstat(value)
            if os.path.abspath(value) == os.path.abspath(job):
                return mock.Mock(st_mode=info.st_mode, st_reparse_tag=1, st_file_attributes=0x400)
            return info

        with mock.patch.object(ts, "YTDL_DIR", str(root)), \
                mock.patch.object(ts.os, "lstat", side_effect=reparse_at_job):
            with self.assertRaisesRegex(ValueError, "unsafe download cleanup link"):
                ts.remove_download_tree(str(job))
        self.assertTrue(job.exists())
        self.assertEqual((job / "partial").read_bytes(), b"partial")

    @unittest.skipIf(os.name == "nt", "creating a symlink can require additional Windows privilege")
    def test_download_cleanup_refuses_symlinks_without_touching_the_target(self) -> None:
        root = self.temp / "downloads"
        root.mkdir()
        outside = self.temp / "outside"
        outside.mkdir()
        sentinel = outside / "keep"
        sentinel.write_bytes(b"keep")
        link = root / "link"
        link.symlink_to(outside, target_is_directory=True)
        with mock.patch.object(ts, "YTDL_DIR", str(root)):
            with self.assertRaises(ValueError):
                ts.remove_download_tree(str(link))
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertTrue(link.is_symlink())

    def test_main_starts_only_core_workers_and_closes_the_socket(self) -> None:
        instances = []

        class FakeServer:
            def __init__(self, *args):
                self.closed = False
                instances.append(self)

            def serve_forever(self):
                return None

            def server_close(self):
                self.closed = True

        with mock.patch.object(ts, "Server", FakeServer), \
                mock.patch.object(ts, "setup_init"), mock.patch.object(ts, "feed_load"), \
                mock.patch.object(ts, "log"), mock.patch.object(ts.threading, "Thread") as thread, \
                mock.patch.object(sys, "argv", ["tubehaus_server.py"]):
            self.assertEqual(ts.main(), 0)
        self.assertEqual(thread.call_count, 3)
        targets = {call.kwargs["target"] for call in thread.call_args_list}
        self.assertEqual(targets, {ts.yt_feed_loop, ts.mem_gc_loop, ts.stats_loop})
        self.assertNotIn(ts.sabr_loop, targets)
        self.assertNotIn(ts.ytdl_gc_loop, targets)
        self.assertNotIn(ts.autosave_loop, targets)
        self.assertEqual(len(instances), 1)
        self.assertTrue(instances[0].closed)

    def test_main_closes_the_socket_when_serving_raises(self) -> None:
        instances = []

        class FakeServer:
            def __init__(self, *args):
                self.closed = False
                instances.append(self)

            def serve_forever(self):
                raise RuntimeError("stop fixture")

            def server_close(self):
                self.closed = True

        with mock.patch.object(ts, "Server", FakeServer), \
                mock.patch.object(ts, "setup_init"), mock.patch.object(ts, "feed_load"), \
                mock.patch.object(ts, "log"), mock.patch.object(ts.threading, "Thread"), \
                mock.patch.object(sys, "argv", ["tubehaus_server.py"]):
            with self.assertRaisesRegex(RuntimeError, "stop fixture"):
                ts.main()
        self.assertEqual(len(instances), 1)
        self.assertTrue(instances[0].closed)


if __name__ == "__main__":
    unittest.main()
