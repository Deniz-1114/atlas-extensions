# TubeHaus v2.10.0 native Windows source audit

- Audit date: 2026-12-19.
- Exact tag: `v2.10.0`.
- Exact commit: `010a16779ef8a928e3b957e5b1d2cf02e5d258ba` (tag commit dated 2026-12-14T16:02:43+09:00).
- Upstream: https://github.com/biolend83/tubehaus/tree/010a16779ef8a928e3b957e5b1d2cf02e5d258ba
- Release: https://github.com/biolend83/tubehaus/releases/tag/v2.10.0 (published 2026-12-14T07:14:14Z).
- Release assets inspected: Tizen and webOS packages only; no native Windows **server** package. The separate Windows desktop app/MSI is not evidence for this server source.
- Execution host: Linux audit environment, not Windows. No clean-machine or native Windows test has run.

## Conclusion

The **full, unmodified TubeHaus server package is blocked for the proposed native Windows 10/11 x64 installation**. This conclusion is based on specific feature-path source defects and unreviewed runtime privileges, not on a claim that every Python route fails. A reduced core configuration with WARP, SABR, yt-dlp, FFmpeg, and live captions disabled remains **unverified**, not supported and not known to fail.

All actions in `tubehaus.manifest.json` are therefore disabled. A readable catalog entry is not install permission.

## Exact-tag findings

| Finding | Exact-tag evidence | Classification and consequence |
|---|---|---|
| POSIX deletion in offline-save error cleanup | `server/parts/offline_save.py:187-190` executes `subprocess.run(["rm", "-rf", d])` in `except Exception`. | Blocks reliable native-Windows offline-save failure cleanup unless adapted. The line is only on the failure path; it does not prove every offline save fails. The proposed isolated adaptation replaces it with `shutil.rmtree`. |
| POSIX temporary path and priority tool in live captions | `server/parts/live_captions.py:111-121` hard-codes `/var/tmp/tubehaus-cc-...` and launches `nice -n 10`. | Blocks the live-caption feature in a default native Windows installation without POSIX compatibility tools. It does not establish a core-route blocker. The proposed adaptation uses `HT_STATE` and Windows below-normal priority; behavior is untested. |
| Non-portable download default | `server/parts/base.py:91` defaults `HT_DOWNLOAD_DIR` to `/var/tmp/tubehaus-dl`. | A native package must explicitly set a per-user persistent path. This is configuration-fixable, not by itself proof that core routes fail. |
| WARP enabled by default in server source | `server/parts/base.py:78-83` defaults `HT_YT_PROXY` to `127.0.0.1:40000`, rotation to `1`, and SABR to `1`. `Dockerfile:38-42` also selects WARP. | Conflicts with the required Docker-free, WARP-free default. The proposed disabled configuration sets `HT_YT_PROXY=''`, `HT_WARP=0`, `HT_WARP_ROTATE=0`, and `HT_SABR=0`. Direct YouTube egress is untested and can be less reliable on some networks. WARP is not a dependency and must not be installed. |
| SABR temporary default needs context | `server/sabr/sabr.mjs:28` has a `/tmp/tubehaus-sabr` fallback, but `server/parts/engine_video.py:108-109` explicitly passes `HT_SABR_DIR=STATE/sabr` and `DENO_DIR=STATE/deno`. | Do **not** cite the fallback alone as the normal server-path Windows blocker. The actual server override and cache/data layout still require Windows testing. |
| Browser stale-process cleanup is platform-specific | `server/sabr/sabr.mjs:79-98` reads `/proc/<pid>/cmdline` before `Deno.kill`, and launches Chrome with `Deno.Command`. The `/proc` read is inside a broad `try/catch`. | On Windows the identity check can be skipped, leaving stale-profile cleanup unverified. `Deno.Command` itself is not evidence of failure. Starter-owned Job Object cleanup and a clean-profile restart test are required before enabling browser/SABR mode. |
| Broad runtime privileges | `server/parts/engine_video.py:116` starts SABR with Deno `--allow-all`; `server/sabr/botguard.mjs:352-356` starts child processes with `run -A`. | Security review blocker independent of OS. Narrow permissions and test the minimum required read/write/net/env/run/FFI access before installation can be trusted. |
| Web routing is external to the Python server | `deploy/Caddyfile.docker:143-168` serves `web/` and reverse-proxies other routes; `docker-compose.yml` defines Caddy, TubeHaus, and bgutil services. The web app uses same-origin API routes. | A native package must reproduce or replace this routing and authentication behavior. Caddy itself is not identified as a Windows blocker. No verified native routing configuration is claimed here. |
| Core implementation | `server/tubehaus_server.py:15-16` describes Python-standard-library core code and optional FFmpeg/yt-dlp/whisper tools; parts are loaded dynamically at lines 20-35. | Source inspection supports investigating a reduced core, but no native Windows core smoke test has run. Feasibility remains unverified. |

The audited `main` commit `b09049599d58de7ca831eee3cd6ea0202379f46b` was compared for the offline-save and live-caption lines; the same `rm -rf`, `/var/tmp`, and `nice` lines were still present at that specific commit. This is not a claim about any later unaudited commit.

## Required next step

Submit and review an upstream cross-platform patch for the two feature paths, replace broad Deno privileges with a tested minimum permission set, and produce a fully pinned dependency lock with payload-derived SHA-256 hashes. Then run the clean Windows procedure in `docs/smoke-tests/windows-clean-machine.md`, first with all optional features and WARP off, then each optional feature independently. Do not enable the manifest until exact-target evidence is attached and two reviewers approve the artifact and adaptation review.
