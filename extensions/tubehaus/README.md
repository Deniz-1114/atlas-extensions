# TubeHaus extension package

**Status: INSTALLABLE THROUGH OWNER-AUTHORIZED UNVERIFIED OPT-IN — NOT SUPPORTED.** Target declared: native Windows 10/11 x64, unreleased TubeHaus server `main` commit `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3`, package `0.3.0`, manifest contract `1.2.0`. Upstream still reports `VERSION = "2.10.0"`; the package version is `2.10.0+main.41edb3d`. This is **not** the separate `app-v3.0.0` desktop release, whose release notes say the server is unchanged at v2.10.0.

The repository owner explicitly authorized a narrow per-user opt-in for this changed payload on 2026-12-19 and retained its no-typed-acknowledgement policy. Platform support remains `unverified`, clean Windows 10/11 verification remains `not-run`, and trust review remains `proposed` with zero reviewers. The exact earlier package `0.2.2` / v2.10.0 Windows CI evidence is historical and **does not apply to this package**. Current-payload scoped CI passed for exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567` in run `50540591312`, recorded separately in `evidence/windows-ci-main-41edb3d.json`; any later HEAD requires separate identified evidence. Neither that receipt nor Linux/hermetic results are physical-machine or clean-target evidence.

This directory contains metadata, scripts, and small text/source proposals only; it does not contain the TubeHaus source tree, Atlas core, Android AAR files, runtime binaries, credentials, Docker/WSL2 configuration, or a WARP installer.

## Install and start on native 64-bit Windows

Review the exact repository commit, manifest, adaptation, router, and installer first. Install a 64-bit Python 3.11+ helper interpreter on `PATH`, then run from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\extensions\tubehaus\install-windows.ps1
```

The installer displays an unverified-software warning but does not ask for a typed acknowledgement because the owner explicitly retained that opt-in for these exact bytes. It creates a separate helper venv, verifies and installs the pinned payloads transactionally, checks the receipt, and starts TubeHaus plus the native router in a foreground Windows Job Object. Open **http://127.0.0.1:8086** and keep the window open. Press **Ctrl+C** to stop the group. Port `8086` is a temporary owner-selected configuration, not proof that binding succeeds on your machine; the earlier user-reported `8080` failure remains a separate unresolved report.

For one start/health/stop cycle, append `-SmokeOnce`. Rerunning with an existing receipt uses `install --update`; persistent data is preserved. Default roots are under `%LOCALAPPDATA%\Atlas\TubeHaus`, with the helper venv separately under `%LOCALAPPDATA%\Atlas\TubeHausHelper`.

### Uninstall while preserving user data

From the same exact repository checkout:

```powershell
& "$env:LOCALAPPDATA\Atlas\TubeHausHelper\Scripts\atlas-extension.exe" --repo-root (Get-Location).Path uninstall --manifest .\extensions\tubehaus\tubehaus.manifest.json --program "$env:LOCALAPPDATA\Atlas\TubeHaus\program" --data "$env:LOCALAPPDATA\Atlas\TubeHaus\data" --cache "$env:LOCALAPPDATA\Atlas\TubeHaus\cache" --logs "$env:LOCALAPPDATA\Atlas\TubeHaus\logs"
```

Ordinary uninstall removes only the receipt-bound program root and preserves data/cache/logs. Data deletion is a separate operation requiring the exact manifest phrase; do not use it unless deletion is intended.

## Package contents and evidence

- `tubehaus.manifest.json` — schema/semantically valid manifest with enabled reduced-core lifecycle actions, both core processes, and explicit owner opt-in without typed acknowledgement.
- `install-windows.ps1` — actual per-user install/update/start path with native-Windows, receipt, and pinned-runtime checks; no confirmation parameter or prompt.
- `evidence/windows-source-audit.md` — current main-snapshot findings plus preserved historical tag findings, proposal disposition, and remaining blockers.
- `evidence/main-41edb3d-semantic-audit.md` — all 53 replacements and the remaining server/web/test/docs/packaging delta, with explicit settings/helper boundaries.
- `evidence/dependency-audit.md` — runtime/transitive dependency findings.
- `evidence/artifact-verification.md`, `artifact-verification-result.json`, and `artifact-verification-main-41edb3d.json` — historical payload ledger, prior scoped result, and the current source recompute/exact-commit comparison. The latter does not claim that a failed CPython download passed.
- `evidence/test-results.md` — historical Atlas checks and favorable/unfavorable upstream-suite outcomes; current Linux adapted results are identified separately and are not Windows evidence.
- `evidence/windows-ci-install-run.json` — **historical package 0.2.2** real Windows CI installer/Job Object results with exact tested commits and manifest hashes; `appliesToCurrentPackage` is false.
- `evidence/windows-ci-main-41edb3d.json` — current-payload scoped CI receipt for run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`; any later HEAD requires separate identified evidence, and the receipt never promotes clean-target support.
- `evidence/windows-port-8080-user-report.json` — sanitized user-reported `8080` bind failure; not agent machine access.
- `evidence/unverified-acknowledgement-removal.json` and `unverified-owner-opt-in-main-41edb3d.json` — the earlier policy request and the owner's fresh no-prompt authorization for this payload and its limits.
- `evidence/windows-smoke-not-run.json` — explicit **NOT RUN** clean Windows 10/11 result; its scoped current-payload execution field mirrors the separate CI receipt and never changes the clean-machine status by itself.
- `patches/` — AGPL license/notices, a 15-target/53-replacement hash-gated source proposal, and the original loopback router proposal.
- `evidence/adaptation-final-verification.json` and `adaptation-final-verification.txt` — final hash-bound combined static/hermetic/process receipt and raw output for manifest `e9519ba…`.
- `evidence/adaptation-static-verification.json`, `adaptation-runtime-verification.json`, and `adaptation-process-smoke-verification.json` — earlier partial receipts with manifest `443b5d17…`; preserved for audit history, not represented as the final receipt.

The reduced-core transaction selects only the verified main `41edb3d` source, the unchanged pinned CPython, the license, adaptation, and router. WARP, Deno/SABR, yt-dlp, FFmpeg, bgutil, Caddy, and whisper helpers are not selected; configuration disables them. New upstream `HT_READAHEAD` buffering defaults off and the adaptation rejects nonzero values; the configured value is `0`. Linux static/hash application, compilation, 21 reduced-core tests, 16 router tests, 7 loopback checks, and 10 real-process checks passed for this snapshot. The process checks include clean-state and preserved-config fixture attempts on external Linux Python, not Windows or migration acceptance. Real search/playback, newer-version migration, SSL certificate validation, real Starter integration, independent security review, and clean Windows 10/11 support remain unverified; current-payload installer/lifecycle CI is recorded only in its separate receipt. The historical package `0.2.2` Windows CI same-manifest update/restart and corrupt-update refusal do not transfer to this package; separate fault-injection tests cover only their stated synthetic rollback scope.

Do not substitute Docker/WSL2/WARP or treat catalog readability as supported status. Before removing the unverified warning or claiming `supported`/`passed`, complete independent source/router/artifact reviews and the full procedure in `../../docs/smoke-tests/windows-clean-machine.md` on clean Windows 10 and 11 x64 systems using these exact final bytes.
