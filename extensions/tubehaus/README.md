# TubeHaus extension package

**Status: INSTALLABLE ONLY WITH EXPLICIT UNVERIFIED ACKNOWLEDGEMENT — NOT SUPPORTED.** Target declared: native Windows 10/11 x64, TubeHaus server `v2.10.0` at commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`, package `0.2.0`, manifest contract `1.1.0`.

The repository owner explicitly authorized a narrow per-user opt-in on 2026-12-19. Platform support remains `unverified`, platform verification for clean Windows 10/11 remains `not-run`, and trust review remains `proposed` with zero reviewers. Real `windows-latest` CI has executed the actual PowerShell install/start/health/stop/uninstall path; [the evidence](evidence/windows-ci-install-run.json) records the exact tested commit and boundaries. That CI is not a user physical machine or clean Windows 10/11 acceptance.

This directory contains metadata, scripts, and small text/source proposals only; it does not contain the TubeHaus source tree, Atlas core, Android AAR files, runtime binaries, credentials, Docker/WSL2 configuration, or a WARP installer.

## Install and start on native 64-bit Windows

Review the exact repository commit, manifest, adaptation, router, and installer first. Install a 64-bit Python 3.11+ helper interpreter on `PATH`, then run from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\extensions\tubehaus\install-windows.ps1
```

Type exactly:

```text
INSTALL UNVERIFIED TUBEHAUS ON WINDOWS
```

The installer creates a separate helper venv, verifies and installs the pinned payloads transactionally, checks the receipt, and starts TubeHaus plus the native router in a foreground Windows Job Object. Open **http://127.0.0.1:8080** and keep the window open. Press **Ctrl+C** to stop the group.

For one start/health/stop cycle, append `-SmokeOnce`. Rerunning with an existing receipt uses `install --update`; persistent data is preserved. Default roots are under `%LOCALAPPDATA%\Atlas\TubeHaus`, with the helper venv separately under `%LOCALAPPDATA%\Atlas\TubeHausHelper`.

### Uninstall while preserving user data

From the same exact repository checkout:

```powershell
& "$env:LOCALAPPDATA\Atlas\TubeHausHelper\Scripts\atlas-extension.exe" --repo-root (Get-Location).Path uninstall --manifest .\extensions\tubehaus\tubehaus.manifest.json --program "$env:LOCALAPPDATA\Atlas\TubeHaus\program" --data "$env:LOCALAPPDATA\Atlas\TubeHaus\data" --cache "$env:LOCALAPPDATA\Atlas\TubeHaus\cache" --logs "$env:LOCALAPPDATA\Atlas\TubeHaus\logs"
```

Ordinary uninstall removes only the receipt-bound program root and preserves data/cache/logs. Data deletion is a separate operation requiring the exact manifest phrase; do not use it unless deletion is intended.

## Package contents and evidence

- `tubehaus.manifest.json` — schema/semantically valid manifest with enabled reduced-core lifecycle actions and both core processes; installation still requires exact acknowledgement.
- `install-windows.ps1` — actual per-user install/update/start path with native-Windows, acknowledgement, receipt, and pinned-runtime checks.
- `evidence/windows-source-audit.md` — exact-tag findings, proposal disposition, and remaining blockers.
- `evidence/dependency-audit.md` — runtime/transitive dependency findings.
- `evidence/artifact-verification.md` and `artifact-verification-result.json` — payload-derived versus publisher-reported hashes and defensive extraction results.
- `evidence/test-results.md` — Atlas checks, adapted/router results, and favorable and unfavorable upstream-suite outcomes.
- `evidence/windows-ci-install-run.json` — scoped real Windows CI installer/Job Object result with exact tested commit and manifest hash.
- `evidence/windows-smoke-not-run.json` — explicit **NOT RUN** clean Windows 10/11 result.
- `patches/` — AGPL license/notices, a 14-target/52-replacement hash-gated source proposal, and the original loopback router proposal.
- `evidence/adaptation-static-verification.json` — exact static application/compilation result for all 14 targets.
- `evidence/adaptation-runtime-verification.json` — 14 reduced-core tests, 16 router tests, and loopback checks with explicit not-run boundaries.

The reduced-core transaction selects only verified TubeHaus source, verified pinned CPython, the license, adaptation, and router. WARP, Deno/SABR, yt-dlp, FFmpeg, bgutil, Caddy, and whisper helpers are not selected; configuration disables them. Scoped Windows CI passed a same-manifest update/restart and corrupt-update checksum refusal with prior bytes preserved; separate fault-injection tests cover swap rollback. Linux/hermetic tests and Windows CI do not prove real search/playback, independent security review, newer-version migration, SSL certificate validation, real Starter integration, or clean Windows 10/11 support.

Do not substitute Docker/WSL2/WARP or treat catalog readability as supported status. Before removing the unverified warning or claiming `supported`/`passed`, complete independent source/router/artifact reviews and the full procedure in `../../docs/smoke-tests/windows-clean-machine.md` on clean Windows 10 and 11 x64 systems.
