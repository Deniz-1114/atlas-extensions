# Verification report

- Date: **2026-12-19**
- Working branch: `arena/119fe4fd-atlas-extensions`, branched from `7205e518ba7d83dc354234da39c764f2745e38c2`.
- Current package: **TubeHaus `0.3.0`**, unreleased server `main` commit `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3`; upstream still reports `VERSION = "2.10.0"`, so artifact/dependency version is `2.10.0+main.41edb3d`.
- This is **not** released server 3.0.0 and not the separate `app-v3.0.0` desktop release. Upstream app packaging versions are independent of the selected server source.
- Scoped historical Windows evidence: `extensions/tubehaus/evidence/windows-ci-install-run.json`; `appliesToCurrentPackage` is explicitly false. Current-payload CI has a separate receipt, `windows-ci-main-41edb3d.json`.
- Manifest contract: `1.2.0`; helper package: `1.2.0`; separate catalog contract: `1.0.0`.
- Final manifest SHA-256: `e9519ba56347e5db41f0a6d68b059a6f00a1307df62d052957585e120e25070b`.
- Catalog: version **16**, synchronized to that manifest hash.

## Outcome and authorization boundary

The repository contains versioned catalog/schema validation, fail-closed helper tooling, tests, CI, documentation, and a TubeHaus reduced-core package upgraded to the owner-selected server main snapshot.

**TubeHaus `0.3.0` is `installable` through an explicit owner-authorized unverified opt-in; it is not `supported`.** Windows platform support remains `unverified`, clean-target verification remains `not-run`, and trust review remains `proposed` with zero reviewers. Reduced-core lifecycle actions and both core processes are enabled. At the owner's explicit request, install/update/configure/start/health operations require no typed acknowledgement; receipts record `unverified-owner-opt-in`. Uninstall remains receipt-bound and preserves data by default.

The repository owner freshly retained this narrow per-user no-prompt opt-in for the changed main payload and package `0.3.0` on 2026-12-19. This authorization does **not** waive payload hashes, transaction safeguards, reduced-core/helper limits, port `8086`, fresh Windows evidence, or independent review. It does not authorize other extensions, optional helpers, blocked/failed targets, or artifact-hash bypasses. The record is `extensions/tubehaus/evidence/unverified-owner-opt-in-main-41edb3d.json`; the earlier policy request remains separately preserved.

Package `0.3.0` retains temporary web router port **8086** after the user reported a `WinError 10013` bind denial on `8080` and explicitly requested `8086`; the upstream TubeHaus listener remains on `3010`. The denial reason is not established, no agent access to the user's machine is claimed, and no result shows that `8086` works there. The user report is preserved separately in `extensions/tubehaus/evidence/windows-port-8080-user-report.json`.

The transaction selects only:

- verified exact TubeHaus server main `41edb3d` source;
- unchanged pinned CPython `3.12.16+20261215` Windows x64;
- the AGPL license, **15-target/53-replacement** hash-gated adaptation, and native loopback router.

Deno/SABR, yt-dlp, FFmpeg, bgutil, Caddy, whisper, and WARP helpers are not selected. Configuration keeps them disabled and requires loopback binding/direct egress. New upstream `HT_READAHEAD` buffering is set to `0`, and the adaptation rejects nonzero values and reports `read_ahead` health state. No Docker, WSL2, WARP, compatibility-layer, or desktop-app substitute is included or accepted. Manually enabling SABR or supplying Deno is outside this opt-in; upstream `--allow-all` remains unapproved and untested.

## Current local checks

Commands ran from the repository root on **Linux**, Python **3.11.2**, using the external pinned venv `/tmp/atlas-main-upgrade-venv` and external temporary directories. Hashed requirements installed exactly: `fastjsonschema 2.22.3`, `setuptools 80.9.0`, and `wheel 0.45.1`.

| Check | Observed result | Boundary |
|---|---|---|
| Repository test entry point | **110 run, 110 passed, 0 skipped**, final `OK`, exit 0 | Atlas helper/router/package tests, not clean Windows acceptance. The earlier stale-catalog failure was corrected before this clean final run. |
| Python compilation | `compileall` exited 0 for tools, scripts, tests, reduced-core tests, and the router | Does not execute Windows binaries. |
| Catalog freshness | `current: true`, extension count 1, catalog version 16, exit 0 | Matches final manifest hash above. |
| Repository validation | `valid: true`, `issues: []`, exit 0 | Includes schemas, semantic checks, evidence links, and local package hashes. |
| Exact source archive | Size/SHA-256/CRC and defensive extraction passed; **318/318 files byte-match** exact Git commit `41edb3d…`; 365 ZIP entries, 26,448,437 uncompressed bytes | Byte identity is not safety, Windows support, or a publisher signature. |
| Combined adaptation verification | Exact source hash matched; all **15** before/after target hash pairs matched and all 15 adapted Python targets compiled | Final receipt matches manifest `e9519ba…`; static application is not behavioral proof. |
| Reduced-core runtime | **21 passed**, with `ResourceWarning` as an error | Hermetic disabled-helper/path/process/worker and settings-characterization tests, including read-ahead off/nonzero rejection and no-Deno SABR dispatch. |
| Router protocol runtime | **16 passed** | Linux protocol tests, including raw connection-desynchronization and Windows static-name regressions. |
| Loopback integration | **Seven checks passed** | Health, pinned index/auth, static asset, HTML routing, disabled routes, and staged router configuration only. |
| Real OS-process smoke | **Ten checks passed** over two attempts on local Linux/external Python | Attempt 1 used clean state; attempt 2 used a non-secret preserved-config fixture and checked account/guest mode plus personal-route sign-in refusal. Harness SIGTERM stops returned `-15`; graceful stop was not accepted. |
| Policy gates | Package tests confirm no-prompt owner opt-in while hash, blocked/failed-target, and optional-helper selection negatives still fail | A gate pass is not support evidence. Generic phrase-required behavior remains covered by the full suite. |
| Verified artifact recompute | New TubeHaus source passed locally; the broader **local** script stopped when unchanged CPython download failed with release-asset TLS/SSL EOF. Later CI artifact-recompute job `155947611255` passed in run `50540591312`. | The local failure is not represented as a pass. The identified CI result is separately scoped in `windows-ci-main-41edb3d.json`; neither is clean-target acceptance. |

### Exact package identities

- Source artifact: `tubehaus-source-main-41edb3d`.
- Adaptation: `native-windows-runtime-main-41edb3d`; patch `native-windows-runtime.main-41edb3d.proposed.json`.
- Adaptation package SHA-256: `89cbd130c35e05b611ff8261c86dd9e590c5ba86049df167b6e431a1c289a815`.
- Router SHA-256: `08d712a87671cbb1cbd023d3edf5988f58c7873c1401b2edcf5baa19eb30aa99`.
- AGPL license SHA-256: `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`.
- Source ZIP: **13,575,992 bytes**; SHA-256 `8251b2ff8b080513de93f9b8f289f4ae6652f6f1b406331f5e495f70d85b0d98`; extraction limit 26,448,437 bytes.
- CPython archive pin remains: 22,404,750 bytes; SHA-256 `51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da`; the broader local upgrade attempt did not freshly recompute it because download failed. The later identified CI artifact-recompute job `155947611255` passed, with scope recorded in `windows-ci-main-41edb3d.json`.

The machine-readable combined result is `extensions/tubehaus/evidence/adaptation-final-verification.json`; its raw output is `adaptation-final-verification.txt`, and the repository suite output is `repository-tests-final.txt`. The receipt records manifest SHA-256 `e9519ba…`, `windowsTested: false`, `embeddedRuntimeTested: false`, and explicit search/playback/update/uninstall/graceful-stop boundaries. The older `adaptation-static-verification.json`, `adaptation-runtime-verification.json`, and `adaptation-process-smoke-verification.json` receipts retain their earlier manifest `443b5d17…` identity and are not represented as the final receipt. Current source recompute and the failed broader-download boundary are recorded in `artifact-verification-main-41edb3d.json`.

### Commands used

```sh
PYTHONPATH=tools /tmp/atlas-main-upgrade-venv/bin/python scripts/run_tests.py -v
/tmp/atlas-main-upgrade-venv/bin/python -m compileall -q \
  tools scripts tests extensions/tubehaus/tests extensions/tubehaus/patches/native_router.py
PYTHONPATH=tools /tmp/atlas-main-upgrade-venv/bin/python scripts/sync_catalog.py --check
PYTHONPATH=tools /tmp/atlas-main-upgrade-venv/bin/python scripts/validate_repository.py
PYTHONPATH=tools /tmp/atlas-main-upgrade-venv/bin/python \
  scripts/verify_tubehaus_adaptation.py \
  --source /tmp/tubehaus-41edb3dcc8723c8ebaa6ec9a082024735a9e9be3.zip \
  --runtime-tests --process-smoke --external-runtime
```

## Upstream delta and historical 447-test context

The selected v2.10.0...main delta was **24 commits ahead, zero behind**. GitHub and Git reported **62 changed files with rename detection**; a fresh archive comparison without rename detection enumerated **65 paths**, because the three Winget version-directory changes appear as deletion/addition pairs. Both counting methods are recorded in `extensions/tubehaus/evidence/main-41edb3d-semantic-audit.md`.

Changed server files include `engine_tv.py`, `googlevideo.py`, `handler.py`, `limits.py`, `music.py`, `server_settings.py`, and `sabr/sabr.mjs`; web/tests/docs/packaging also changed. Every old and new adaptation replacement was inspected, all 53 replacements were dispositioned, and a fresh application matched every adapted hash. Read-ahead buffer creation and fresh-address refresh are unreachable at `HT_READAHEAD=0`; slow-connection resume remains separate active streaming logic. This is not a playback fix, JavaScript/behavioral suite result, or independent security approval.

Persisted upstream `config.json` authentication/public/guest settings can take effect when corresponding environment values are absent. Focused tests characterize that fallback and the public-settings password/token lockout; the process fixture checks one preserved account/guest configuration. Full persisted-settings migration, authentication, public-mode, OIDC, and admin-token acceptance remains not-run. Loopback bind/Host controls are separate and do not prove those acceptance steps.

Historical exact-tag context remains in `extensions/tubehaus/evidence/test-results.md`: an earlier v2.10.0 baseline passed **447 run, `OK (skipped=3)`**, while two old final-proposal adapted runs each finished **447 run, 1 failed, 3 skipped**. The only failure was `VisitorIdentity.test_failed_refresh_keeps_the_old_one`; it passed in isolation and an unmodified exact-tag control failed identically. **No current main-snapshot 447-test run or pass is claimed.**

## GitHub Actions and real Windows scope

The authoritative historical installer result is [`extensions/tubehaus/evidence/windows-ci-install-run.json`](extensions/tubehaus/evidence/windows-ci-install-run.json). It records exact tested commits, manifest SHA-256, run/job IDs, timestamps, and steps for **package `0.2.2` / v2.10.0**, and explicitly says it does not apply to package `0.3.0`.

Real `windows-latest` jobs previously executed the pinned embedded runtime, old TubeHaus source/router startup and health, the actual per-user PowerShell installer, native Job Object smoke, same-manifest update/restart, corrupt-update checksum refusal with prior receipt/program/configuration/data byte-identical, prior-installation restart, uninstall, and data-sentinel preservation. For historical package `0.2.2`, candidate commit `6e0b2cde5aeacf76ba6991ffd7ac1944dd55c717` passed push run `50501153472` and PR run `50501165477`. Those results are **not transferred** to main `41edb3d` or package `0.3.0`.

Current-payload CI passed in [PR run `50540591312`](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50540591312) for exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567` and manifest `e9519ba…`; [`extensions/tubehaus/evidence/windows-ci-main-41edb3d.json`](extensions/tubehaus/evidence/windows-ci-main-41edb3d.json) records all five successful jobs, including artifact recomputation, embedded Windows Python server/router processes, and the real installer/Job Object/same-manifest update/corrupt-update refusal/prior-restart/uninstall path. Raw log downloads repeatedly failed with TLS/redirect EOF, so the receipt is based on identified Actions API job/step metadata and does not infer additional log output. Any later HEAD, including this receipt/documentation follow-up, requires its own identified run. Any scoped `windows-latest` result remains distinct from the user's physical machine and clean Windows 10/11 acceptance. The successful update used the same manifest/version, not a newer-version migration. Real Windows corrupt-update coverage failed checksum verification before swap; it is not represented as a Windows swap-fault rollback. Separate local fault-injection tests cover synthetic swap rollback only.

## Explicitly NOT RUN / unresolved

- **No clean Windows 10 or Windows 11 acceptance**, and no access to or results from the user's physical Windows machine. Current-payload scoped CI status is only the separate receipt identified above.
- No real search, metadata/playback/range acceptance, clean socket/firewall inspection, or persistent-library acceptance.
- No newer-version migration or clean Windows update/rollback acceptance; the local preserved-config fixture and the historical/current scoped same-manifest CI runs have only their stated scope.
- No SSL certificate validation or real Starter integration.
- No independent source/router/artifact/security approval; zero trust reviewers are recorded.
- No real Deno/SABR/BotGuard, EJS, FFmpeg, whisper.cpp/model, bgutil token-generation, yt-dlp.exe, or Caddy integration. Enabled SABR with a supplied Deno would retain upstream broad privileges and is outside owner approval.
- Upstream SABR/BotGuard broad privileges and browser/process cleanup remain unresolved and excluded.
- Direct-egress reliability, complete optional transitive dependencies, clean-target native path/DLL/layout behavior, JavaScript behavior, and all changed main-delta behavior remain unverified. Read-ahead rejection is not a playback fix.
- The broader **local** all-verified-artifact recompute did not complete because CPython download failed with TLS/SSL EOF; the separate identified CI artifact-recompute job later passed as recorded above. No current main-snapshot full 447-test suite pass is claimed.

The clean Windows procedure remains at [docs/smoke-tests/windows-clean-machine.md](docs/smoke-tests/windows-clean-machine.md), and its current-package result is explicitly [NOT RUN](extensions/tubehaus/evidence/windows-smoke-not-run.json). Do not claim `supported`/`passed` or treat the owner opt-in or a scoped CI run as a substitute until final-byte independent reviews and exact-target acceptance are complete.
