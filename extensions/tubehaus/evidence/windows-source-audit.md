# TubeHaus v2.10.0 native Windows source audit

- Audit date: 2026-12-19.
- Exact tag: `v2.10.0`; exact commit: `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`.
- Upstream: https://github.com/biolend83/tubehaus/tree/010a16779ef8a928e3b957e5b1d2cf02e5d258ba
- Release: https://github.com/biolend83/tubehaus/releases/tag/v2.10.0
- Original execution host: Linux audit environment, not Windows. Later scoped real Windows CI results are recorded separately in `windows-ci-install-run.json`; no clean Windows 10/11 acceptance has run.

## Conclusion

The **full, unmodified TubeHaus server remains blocked** for the proposed native Windows 10/11 x64 installation because of specific feature-path defects, broad optional-helper privileges, and unverified dependencies.

A reduced-core package now exists: 14 hash-gated source targets with 52 replacements, plus a separate standard-library loopback router. Static application/compilation, hermetic tests, and scoped real Windows CI server/router/installer smoke pass as separately recorded. Scoped CI also passed a same-manifest update/restart and corrupt-update checksum refusal with prior bytes preserved; separate fault-injection tests cover swap rollback. The repository owner explicitly authorized an unverified per-user opt-in on 2026-12-19; this does **not** establish clean Windows 10/11 support, real search/playback, independent security review, newer-version migration, or real Starter compatibility.

The reduced-core lifecycle actions and both core processes are enabled under explicit owner opt-in without typed acknowledgement, as separately requested by the owner. The install/update transaction selects verified TubeHaus source, verified CPython, the AGPL license, the adaptation, and the router. Optional helper packages are not selected. Platform support remains `unverified`, clean-target verification remains `not-run`, and trust review remains `proposed`.

## Exact-tag findings and proposal disposition

Line references below describe the **unmodified exact tag**, not shifted adapted line numbers.

| Finding | Exact-tag evidence | Proposal disposition and remaining limit |
|---|---|---|
| POSIX deletion in offline-save error cleanup | `server/parts/offline_save.py:187-190` executes `subprocess.run(["rm", "-rf", d])` on the failure path. | Replaced with contained Python cleanup and a disabled-feature gate. Hermetic cleanup tests pass; real FFmpeg/offline behavior is not run. |
| POSIX deletion in saved-job garbage collection | `server/parts/saved.py:80-99` also executes `rm -rf` when expiring download directories. | Replaced with the same contained cleanup. Restart/GC behavior on Windows is not run. |
| POSIX temporary path and priority tool in live captions | `server/parts/live_captions.py:111-121` hard-codes `/var/tmp/...` and launches `nice -n 10`. | Uses `HT_STATE`, absolute tools, and Windows priority flags. Real FFmpeg/whisper/model behavior is not run; live captions remain off. |
| Non-portable download/state defaults | `server/parts/base.py` defaults downloads to `/var/tmp/tubehaus-dl` and state to `./state`. | Uses per-user state/download defaults; the manifest supplies explicit Atlas roots. Native path acceptance is not run. |
| POSIX `PATH` construction and by-name tools | `captions_ytdlp.py`, `engine_tv.py`, `offline_save.py`, and `live_captions.py` append `/usr/local/bin` or invoke FFmpeg by name. | Adapted calls use explicit absolute paths and unchanged environment rather than POSIX path lists. Actual DLL/dependency layouts remain unverified. |
| Optional routes/workers are not all fail-closed | Offline/live/caption/SABR-related call sites can be reached without one consistent feature boundary; normal `HT_SABR=0` alone does not guard every direct call. | Adds configuration, route, worker, pull-ahead, and caption gates plus default-disabled tests. This is not exhaustive proof for every future upstream route. |
| EJS runtime needs least-privilege review | `server/parts/engine_tv.py` can invoke Deno or Node; upstream Deno read/write grants are broad. `server/ejs/solve.js` reads solver files and writes preprocessed players. | Defaults off and proposes explicit Deno-only scoped read/write argv, tested with a mock. No real Deno/EJS challenge has run. |
| WARP/SABR enabled by default | `server/parts/base.py` defaults the WARP proxy, rotation, and SABR on; `Dockerfile` also selects WARP. | Direct egress and explicit opt-in gates are proposed; manifest values are off. Direct YouTube reliability is untested and WARP is not installed or accepted. |
| SABR temporary default needs context | `server/sabr/sabr.mjs` has a `/tmp` fallback, but `engine_video.py` explicitly passes `HT_SABR_DIR=STATE/sabr` and `DENO_DIR=STATE/deno`. | The fallback alone is not called the normal-path Windows blocker. Actual cache/data layout still needs Windows testing. |
| Browser stale-process cleanup is platform-specific | `server/sabr/sabr.mjs` reads `/proc/<pid>/cmdline` before `Deno.kill` and launches Chrome with `Deno.Command`. | Remains unresolved. Starter-owned Job Object cleanup and clean-profile restart tests are required before SABR/browser mode. |
| Broad runtime privileges | `server/parts/engine_video.py` starts SABR with Deno `--allow-all`; `server/sabr/botguard.mjs` starts child processes with `run -A`. | Still present behind manual opt-in and remains a security-review blocker. Reduced-core transaction does not select Deno/SABR/bgutil helpers. |
| Web routing is external to the Python server | `deploy/Caddyfile.docker` serves `web/` and reverse-proxies other routes; the web app uses same-origin API routes. | A separate original native router is loopback-tested and passed scoped real Windows CI smoke. It is not independently reviewed or clean-Windows-10/11 accepted; Caddy is not selected. |
| Core implementation | `server/tubehaus_server.py` loads standard-library Python parts and optional FFmpeg/yt-dlp/whisper tools. | Supports the reduced core only. Scoped native Windows CI core startup/health passed; clean Windows 10/11 and real search/playback have not run. |

The audited historical `main` commit `b09049599d58de7ca831eee3cd6ea0202379f46b` was compared for the offline-save and live-caption lines; the same `rm -rf`, `/var/tmp`, and `nice` lines were present at that specific commit. This says nothing about later unaudited commits.

## Router review additions

Review of the original router proposal added regressions for duplicate/missing/non-loopback Host values, forwarding-header replacement, request-body limits, duplicate/ambiguous framing, static traversal/symlinks, connection-nominated headers, and authentication behavior. Final review also rejected Windows device names, trailing dots, colons/alternate data streams, and closed router-generated responses carrying unread body framing to prevent connection desynchronization. Sixteen protocol tests pass on Linux; these tests are not a formal security proof or native Windows result.

## Test and dependency caveats

The final adapted 447-test upstream run has one order-dependent visitor-identity failure; the unmodified exact-tag control fails identically and the adapted test passes in isolation. Upstream test and `translate.py` file-handle warnings also remain. The adapted caption-cache warning is covered by reduced-core tests running with `ResourceWarning` as an error. See `test-results.md` for both favorable and unfavorable runs.

Five current-manifest payloads have recomputed hashes, including CPython. Deno, FFmpeg, yt-dlp.exe, and Caddy do not have payload-derived verified SHA-256 values; optional transitive dependencies are not a complete reproducible set. Publisher metadata is not payload verification.

## Required next step before supported status

Obtain independent source/router/artifact reviews; resolve or explicitly exclude every optional helper and its privileges; then run `docs/smoke-tests/windows-clean-machine.md` on clean Windows 10 and 11 x64 machines. Real configuration, search, metadata, playback/range requests, clean restart, newer-version update/rollback, SSL validation, uninstall, and data-preservation acceptance remain mandatory. Scoped Windows CI covered the actual installer, Job Object smoke, same-manifest update/restart, corrupt-update checksum refusal with byte preservation, uninstall, and a data sentinel; separate fault-injection tests cover swap rollback. Those scoped results do not replace exact-target steps. Do not claim `supported`/`passed` or remove the unverified acknowledgement until exact-target evidence is attached and the required reviewers approve the final bytes.
