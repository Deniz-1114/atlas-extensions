# Verification report

- Date: **2026-12-19**
- Working branch: `arena/119fe4fd-atlas-extensions`, branched from `7205e518ba7d83dc354234da39c764f2745e38c2`.
- Manifest SHA-256: `9d293cbe014eecf80181faeb2cffe64d362207057274342980342af1604645d4`.
- Catalog: version 6, synchronized to that manifest hash.

## Outcome

The repository contains versioned catalog/schema validation, fail-closed helper tooling, tests, CI configuration, documentation, and an evidence-backed TubeHaus audit package.

**TubeHaus remains `blocked`, inert, and not installable.** Every lifecycle action and both proposed processes (`tubehaus-server` and `native-router`) are disabled. No Docker, WSL2, or WARP substitute is included or accepted. Local proposal tests are not installation permission.

The current reduced-core transaction selects only:

- verified TubeHaus `v2.10.0` source;
- the required but **unverified** CPython Windows x64 candidate;
- the AGPL license, 14-target/52-replacement adaptation proposal, and native loopback router proposal.

Deno/SABR, yt-dlp, FFmpeg, bgutil, Caddy, and whisper helpers are not selected. Proposed configuration disables optional helpers and requires loopback binding/direct egress.

## Current local checks

Commands ran from the repository root on Linux with Python **3.11.2**, using `/tmp/atlas-ext-final-venv` and an external artifact cache.

| Check | Observed result | Boundary |
|---|---|---|
| Repository test entry point | **92 run, 92 passed, 0 skipped**, final `OK` | Atlas helper/router/package tests, not TubeHaus Windows runtime. |
| Python compilation | `compileall` passed for tools, scripts, tests, reduced-core tests, and router | Does not execute Windows binaries. |
| Catalog freshness | `current: true`, extension count 1 | Catalog version 4 matches the manifest. |
| Repository validation | `valid: true`, `issues: []` | Includes schemas, semantic checks, evidence links, and local package hashes. |
| Diff whitespace | `git diff --check` passed | Does not substitute for behavioral tests. |
| Static adaptation verification | Fourteen exact before/after target hash pairs matched; all 14 adapted Python targets compiled | Temporary extraction; static only. |
| Reduced-core runtime | **14 passed**, with `ResourceWarning` as an error | Hermetic disabled-helper/path/process/worker tests. |
| Router protocol runtime | **16 passed** | Includes raw connection-desynchronization and Windows static-name regressions. |
| Loopback integration | Seven checks passed | Health, pinned index/auth, static asset, HTML routing only, disabled live/offline routes, staged configuration. |
| Verified artifact recomputation | Four cached payloads passed size/SHA-256 and defensive extraction; five explicitly skipped | Required CPython remains unverified. |
| Installed CLI negative install | Exit 1, `EXTENSION_NOT_INSTALLABLE`; no program/data/cache/log root created | Expected fail-closed behavior. |
| Installed CLI negative health | Exit 1, `EXTENSION_NOT_INSTALLABLE` before health network access | Expected fail-closed behavior. |

### Exact proposal identities

- Adaptation SHA-256: `c6b9372299d76994560dcead7c6b9d8e408c72328d3366f41366824b748ce5f6`.
- Router SHA-256: `08d712a87671cbb1cbd023d3edf5988f58c7873c1401b2edcf5baa19eb30aa99`.
- Source ZIP: 13,523,213 bytes; SHA-256 `2fe034b3a683a51f85e547f3fef66810d4524cae5a834105a24381659a39ada4`.

Machine-readable static/runtime results record these identities in `extensions/tubehaus/evidence/adaptation-static-verification.json` and `adaptation-runtime-verification.json`.

### Commands used

```sh
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/run_tests.py -v
/tmp/atlas-ext-final-venv/bin/python -m compileall -q \
  tools scripts tests extensions/tubehaus/tests \
  extensions/tubehaus/patches/native_router.py
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/sync_catalog.py --check
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/validate_repository.py
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/verify_verified_artifacts.py \
  --cache /tmp/atlas-ext-verify-cache --offline
PYTHONPATH=tools /tmp/atlas-ext-final-venv/bin/python scripts/verify_tubehaus_adaptation.py \
  --source /tmp/atlas-ext-verify-cache/tubehaus-source-v2-10-0.zip --runtime-tests
git diff --check
```

## Upstream 447-test context — not completely green

An earlier exact-tag baseline passed **447 run, `OK (skipped=3)`**. An earlier intermediate adapted proposal also passed with optional helpers enabled and `/bin/true` stand-ins; it predates the final proposal.

Two final-proposal adapted runs each finished **447 run, 1 failed, 3 skipped**. The only failure was `VisitorIdentity.test_failed_refresh_keeps_the_old_one`; it passed in isolation. A fresh unmodified exact-tag control under the same environment failed identically, demonstrating an upstream order-dependent full-suite issue rather than a regression introduced by this adaptation. The final adapted 447-test suite is therefore **not claimed as passing**.

Both control and adapted runs emitted upstream test/`translate.py` file-handle warnings. The adapted caption-cache handles were fixed, and the promoted reduced-core tests now treat `ResourceWarning` as an error. Full details are in `extensions/tubehaus/evidence/test-results.md`.

## GitHub Actions boundary

Previous run [50475379207](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50475379207) passed Ubuntu, `windows-latest`, and artifact jobs for merged commit `2b2e08abe9c115ee6ad4403825ead5f6a77d8ebc`. It predates the current proposal. The workflow now also requests `--runtime-tests` in the Ubuntu artifact job; exact branch/PR checks are required in addition to these local results.

GitHub `windows-latest` is a helper-test runner, not a clean Windows 10/11 machine. No previous or current helper job installs or starts TubeHaus or grants support status.

## Explicitly NOT RUN / unresolved

- No TubeHaus execution on native Windows, clean-machine installation, or Windows 10/11 smoke test.
- No real search, metadata/playback/range request, restart, update/rollback, uninstall, data-preservation test, or real Starter/Job Object integration.
- No independent source/router/artifact/security approval.
- No local payload verification for the selected CPython candidate or for Deno, FFmpeg, yt-dlp.exe, and Caddy candidates; publisher metadata is not payload verification.
- No real Deno/SABR/BotGuard, EJS, FFmpeg, whisper.cpp/model, bgutil token-generation, or Caddy integration.
- Upstream SABR/BotGuard broad privileges and browser/process cleanup remain unresolved and excluded.
- Direct-egress reliability, complete transitive dependencies, and native path/DLL/layout behavior remain unverified.

The clean Windows procedure remains at [docs/smoke-tests/windows-clean-machine.md](docs/smoke-tests/windows-clean-machine.md), and its result is explicitly [NOT RUN](extensions/tubehaus/evidence/windows-smoke-not-run.json). Do not enable actions or change support status until final-byte reviews, payload verification, and exact-target acceptance are complete.
