# Verification report

- Date: **2026-12-19**
- Working branch: `arena/119fe4fd-atlas-extensions`, branched from `7205e518ba7d83dc354234da39c764f2745e38c2`.
- Scoped execution evidence: `extensions/tubehaus/evidence/windows-ci-install-run.json`; current-package applicability is recorded explicitly.
- Manifest contract: `1.2.0`; helper package: `1.2.0`; separate catalog contract: `1.0.0`.
- Manifest SHA-256: `5d18a42c13fe7ebfdf6c4d48298270de37aefb100fc0e0ae6ca4317d170ff5e9`.
- Catalog: version 13, synchronized to that manifest hash.

## Outcome and authorization boundary

The repository contains versioned catalog/schema validation, fail-closed helper tooling, tests, CI, documentation, and an evidence-backed TubeHaus reduced-core package.

**TubeHaus `0.2.2` is `installable` through an explicit owner-authorized unverified opt-in; it is not `supported`.** Windows platform support remains `unverified`, clean-target verification remains `not-run`, and trust review remains `proposed` with zero reviewers. Reduced-core lifecycle actions and both core processes are enabled. At the owner's explicit request, install/update/configure/start/health operations no longer require typed acknowledgement; receipts record `unverified-owner-opt-in`. Uninstall remains receipt-bound and preserves data by default.

The repository owner explicitly authorized this narrow per-user opt-in on 2026-12-19. An earlier unapproved status flip was reverted at commit `1e0c87efc036de28e6be042ba7fa4a37d48d1d22`; the current path was implemented only after explicit authorization. The exception applies only to the identified TubeHaus reduced-core bytes. It does not authorize other extensions, optional helpers, blocked/failed targets, or artifact-hash bypasses, and it did not automatically transfer to later changes.

Package `0.2.2` retains web router port **8086** after the user reported a `WinError 10013` bind denial on `8080` and explicitly requested `8086`; the upstream TubeHaus listener remains on `3010`. The manifest overrides the router source's standalone `8080` fallback, and the pinned router/adaptation payload hashes are unchanged. The user report is preserved separately in `extensions/tubehaus/evidence/windows-port-8080-user-report.json` and is not represented as agent access or a successful result.

The owner's latest request explicitly reversed the earlier TubeHaus typed-acknowledgement requirement. The manifest now records `acknowledgementRequired: false` and omits `confirmationPhrase`; the installer has no confirmation parameter, prompt, or `--accept-unverified` argument. The generic policy still requires a phrase by default for other manifests. This change is recorded in `extensions/tubehaus/evidence/unverified-acknowledgement-removal.json`; it is not support promotion, independent review, clean-target acceptance, or evidence from the user's physical machine.

The transaction selects only:

- verified TubeHaus `v2.10.0` source;
- verified pinned CPython `3.12.16+20261215` Windows x64;
- the AGPL license, 14-target/52-replacement hash-gated adaptation, and native loopback router.

Deno/SABR, yt-dlp, FFmpeg, bgutil, Caddy, whisper, and WARP helpers are not selected. Configuration keeps them disabled and requires loopback binding/direct egress. No Docker, WSL2, WARP, compatibility-layer, or desktop-app substitute is included or accepted.

## Current local checks

Commands ran from the repository root on Linux with Python **3.11.2**, using `/tmp/atlas-ext-final-venv` and external temporary directories.

| Check | Observed result | Boundary |
|---|---|---|
| Repository test entry point | **108 run, 108 passed, 0 skipped**, final `OK` | Atlas helper/router/package tests, not clean Windows acceptance. |
| Swap fault injection | Program-swap and configuration-swap failures both restored prior program/config/receipt bytes and preserved user data | Synthetic fault injection, distinct from real Windows checksum refusal. |
| Python compilation | `compileall` passed for tools, scripts, tests, and reduced-core tests | Does not execute Windows binaries. |
| Catalog freshness | `current: true`, extension count 1, catalog version 13 | Matches the manifest hash above. |
| Repository validation | `valid: true`, `issues: []` | Includes schemas, semantic checks, evidence links, and local package hashes. |
| Diff whitespace | `git diff --check` passed | Does not substitute for behavioral tests. |
| Static adaptation verification | Fourteen exact before/after target hash pairs matched; all 14 adapted Python targets compiled | Static application only. |
| Reduced-core runtime | **14 passed**, with `ResourceWarning` as an error | Hermetic disabled-helper/path/process/worker tests. |
| Router protocol runtime | **16 passed** | Includes raw connection-desynchronization and Windows static-name regressions. |
| Loopback integration | Seven checks passed in the promoted hermetic run | Health, pinned index/auth, static asset, HTML routing, and disabled routes only. |
| Verified artifact evidence | Five current-manifest payloads have recomputed size/SHA-256 evidence, including CPython | Publisher-only/unverified optional candidates remain unselected and unpromoted. |
| Policy gates | Phrase-required synthetic manifests still reject missing/wrong phrases; TubeHaus passes without one; hash, blocked/failed-target, and optional-helper selection negatives still fail | A gate pass is not support evidence. |
| Installed CLI policy probes | Installed helper `1.2.0` reported no acknowledgement requirement and completed `plan-stop` without a phrase, with `shell: false` and no roots created; mocked health and phrase-required negative tests also passed | Installed Linux CLI evidence only, not Windows installation evidence. |

### Exact package identities

- Adaptation package SHA-256: `7d3d3694523c8458aa2be53b67c9bcb3aea14f2eebb46a6204de7d52f5fb5290`.
- Router SHA-256: `08d712a87671cbb1cbd023d3edf5988f58c7873c1401b2edcf5baa19eb30aa99`.
- AGPL license SHA-256: `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`.
- Source ZIP: 13,523,213 bytes; SHA-256 `2fe034b3a683a51f85e547f3fef66810d4524cae5a834105a24381659a39ada4`.
- CPython archive: 22,404,750 bytes; SHA-256 `51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da`.

Machine-readable static/runtime results record their own historical manifest/package digests in `extensions/tubehaus/evidence/adaptation-static-verification.json` and `adaptation-runtime-verification.json`; later evidence does not rewrite those records.

### Commands used

```sh
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/run_tests.py -v
/tmp/atlas-ext-final-venv/bin/python -m compileall -q \
  tools scripts tests extensions/tubehaus/tests
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/sync_catalog.py --check
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/validate_repository.py
git diff --check
```

## Upstream 447-test context — not completely green

An earlier exact-tag baseline passed **447 run, `OK (skipped=3)`**. Two final-proposal adapted runs each finished **447 run, 1 failed, 3 skipped**. The only failure was `VisitorIdentity.test_failed_refresh_keeps_the_old_one`; it passed in isolation. A fresh unmodified exact-tag control under the same environment failed identically, demonstrating an upstream order-dependent full-suite issue rather than a regression introduced by this adaptation. The final adapted 447-test suite is therefore **not claimed as passing**.

Both control and adapted runs emitted upstream test/`translate.py` file-handle warnings. The adapted caption-cache handles were fixed, and the promoted reduced-core tests treat `ResourceWarning` as an error. Full details are in `extensions/tubehaus/evidence/test-results.md`.

## GitHub Actions and real Windows scope

The authoritative latest scoped installer result is [`extensions/tubehaus/evidence/windows-ci-install-run.json`](extensions/tubehaus/evidence/windows-ci-install-run.json). It records the exact tested commit, manifest SHA-256, run/job IDs, timestamps, and steps. [CI verification](docs/ci-verification.md) retains earlier runs and failures.

Real `windows-latest` jobs have executed the pinned embedded runtime, TubeHaus server/router startup and health, the actual per-user PowerShell installer, native Job Object smoke, same-manifest update/restart, corrupt-update checksum refusal with prior receipt/program/configuration/data byte-identical, prior-installation restart, uninstall, and data-sentinel preservation. For package `0.2.2` / router `8086` without typed acknowledgement, candidate commit `6e0b2cde5aeacf76ba6991ffd7ac1944dd55c717` passed push run `50501153472` and PR run `50501165477`, including installer jobs `155824839783` and `155824870272`. Both invoked the real installer without a confirmation argument and asserted the `unverified-owner-opt-in` receipt plus generated port/public URL `8086`. The earlier `0.2.1` acknowledged run remains historical. Final-HEAD results for the following documentation/evidence commit are recorded on PR #6. Separate local fault-injection tests cover program/configuration swap rollback.

These are real Windows CI results, **not** a user physical machine or clean Windows 10/11 acceptance. The successful update used the same manifest/version, not a newer-version migration. The real Windows corrupt-update case failed checksum verification before swap; it is not represented as a Windows swap-fault rollback. Raw log archives were not attached where GitHub retrieval failed; step conclusions were verified through the Actions API and `gh run watch`.

## Explicitly NOT RUN / unresolved

- No access to or results from the user's physical Windows machine; no clean Windows 10 or Windows 11 acceptance.
- No real search, metadata/playback/range acceptance, clean socket/firewall inspection, or persistent-library acceptance.
- No newer-version migration or clean Windows update/rollback acceptance; same-manifest CI and synthetic swap faults have only their stated scope.
- No SSL certificate validation or real Starter integration.
- No independent source/router/artifact/security approval; zero trust reviewers are recorded.
- No real Deno/SABR/BotGuard, EJS, FFmpeg, whisper.cpp/model, bgutil token-generation, yt-dlp.exe, or Caddy integration.
- Upstream SABR/BotGuard broad privileges and browser/process cleanup remain unresolved and excluded.
- Direct-egress reliability, complete optional transitive dependencies, and clean-target native path/DLL/layout behavior remain unverified.
- The complete adapted upstream 447-test suite is not green, as detailed above.

The clean Windows procedure remains at [docs/smoke-tests/windows-clean-machine.md](docs/smoke-tests/windows-clean-machine.md), and its result is explicitly [NOT RUN](extensions/tubehaus/evidence/windows-smoke-not-run.json). Do not claim `supported`/`passed` or remove the unverified warning until final-byte independent reviews and exact-target acceptance are complete.
