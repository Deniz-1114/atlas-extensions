# Test evidence

Historical target below: TubeHaus `v2.10.0`, commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`; audit date 2026-12-19. Execution is on Linux/Python 3.11 unless explicitly identified as Windows CI. None is clean Windows 10/11 acceptance.

**Current package addendum:** package `0.3.0` selects unreleased server main `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3` (upstream VERSION `2.10.0`), not app-v3.0.0. Final local Linux results are **110/110 repository tests**, 15/15 static targets compiled, 21/21 reduced-core tests, 16/16 router tests, 7/7 loopback checks, and 10/10 real-process checks; the combined receipt matches manifest SHA-256 `e9519ba56347e5db41f0a6d68b059a6f00a1307df62d052957585e120e25070b`, catalog version 16. The two process attempts cover clean state and a non-secret preserved-config fixture on external Linux Python, not Windows or migration acceptance. No current main-snapshot 447-test run, real search/playback, or clean-machine acceptance ran. Current-payload scoped Windows CI passed in run `50540591312` for exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`; `windows-ci-main-41edb3d.json` records the identified API job/step metadata and failed raw-log retrieval. Any later HEAD requires separate identified evidence. Historical package `0.2.2` results are not transferred. The detailed runs below retain their original historical scope unless explicitly identified as the final addendum. See `../../../final-report.md`, `adaptation-final-verification.json`, `adaptation-final-verification.txt`, `repository-tests-final.txt`, `main-41edb3d-semantic-audit.md`, and `windows-smoke-not-run.json`.

## Historical Atlas repository checks before the unverified opt-in

- Historical result at that commit: `PYTHONPATH=tools python scripts/run_tests.py -v` completed **92 run, 92 passed, 0 skipped**, final `OK`. This included 16 native-router protocol tests and the then-blocked/inert package gates.
- `python -m compileall -q tools scripts tests extensions/tubehaus/tests extensions/tubehaus/patches/native_router.py`: exit 0.
- At that historical commit, `scripts/sync_catalog.py --check` and `scripts/validate_repository.py` passed; catalog version 6 named manifest SHA-256 `9d293cbe014eecf80181faeb2cffe64d362207057274342980342af1604645d4`.
- Installed-CLI install and health probes: each exited 1 with `EXTENSION_NOT_INSTALLABLE`; no program/data/cache/log root was created. These are negative gate tests, not support evidence.
- At that historical run, offline artifact recomputation/defensive extraction passed for four verified payloads and explicitly skipped five candidates; CPython had not yet been verified. Current status is in `artifact-verification.md`.

## Historical promoted adaptation and router verification (exact tag)

At the historical v2.10.0 proposal stage, `scripts/verify_tubehaus_adaptation.py --source <exact-pinned.zip> --runtime-tests` applied the then-current workspace proposal to a fresh temporary extraction and passed:

| Check | Result | Scope |
|---|---|---|
| Source receipt | 13,523,213 bytes; SHA-256 `2fe034b3a683a51f85e547f3fef66810d4524cae5a834105a24381659a39ada4` | Exact pinned codeload URL artifact. |
| Static hash application/compilation | 14 targets; every before/after hash matched; every adapted Python target compiled | No behavioral claim from the static run alone. |
| Reduced-core tests | **14 run, 14 passed**; subprocess used `-W error::ResourceWarning` | Hermetic disabled-helper/process/path/worker tests; no network or optional executable. |
| Router protocol tests | **16 run, 16 passed** | Includes Host, auth, framing, body limits, static containment, Windows names, and raw connection-desynchronization regressions. |
| Loopback integration | Seven checks passed | Health, pinned index/auth, static asset, HTML routing only, disabled live route, disabled offline route, staged router configuration. |

Machine-readable results, including exact manifest/package digests at each run, are retained in `adaptation-static-verification.json` and `adaptation-runtime-verification.json`. Those files were later overwritten with **earlier partial main-snapshot receipts at manifest `443b5d17…`**, not the final `e9519ba…` receipt; the table above still preserves the older v2.10.0 result. `adaptation-process-smoke-verification.json` is likewise an earlier partial main-snapshot receipt. The final combined result is `adaptation-final-verification.json`, with raw output in `adaptation-final-verification.txt`. Temporary adapted sources were removed. Earlier runtime JSON explicitly recorded search, real playback, restart, update, uninstall, native Windows, and clean-machine acceptance as `not-run`/`false`; later scoped Windows CI is recorded separately and does not rewrite those earlier results.

## Exact-tag and adapted 447-test suites

An earlier exact-tag baseline completed **447 run, `OK (skipped=3)`** in 38.825 seconds: 444 ordinary passes and three Caddy-related skips. An earlier baseline and an earlier adapted run also recorded `SSLZeroReturnError(6, EOF)` in `test_server.VisitorIdentity.test_failed_refresh_keeps_the_old_one`; those outcomes were retained rather than selecting only favorable runs.

An earlier **intermediate** adapted proposal passed 447 tests with optional helpers enabled and `/bin/true` stand-ins. That run predates the final 52-replacement proposal and is not presented as final-package evidence.

Two final-proposal adapted runs both completed **447 run, 1 failed, 3 skipped** (39.662 and 40.206 seconds). The only failure was `VisitorIdentity.test_failed_refresh_keeps_the_old_one`, which received `None` instead of the fixture's old identity. The adapted test then passed in isolation (`1 run, OK`). A fresh **unmodified exact-tag control** under the same environment also completed **447 run, 1 failed, 3 skipped** with the identical assertion (39.465 seconds).

The test mocks `_eng_fetch_visitor`, while the server has shared visitor state and background executors; another full-suite thread can refresh that state. The matching unmodified control demonstrates that this full-suite failure is not introduced by the adaptation. It does not make the final 447-test suite passing, prove hermeticity, or eliminate the need to fix upstream test isolation.

Both adapted and control runs emitted pre-existing `ResourceWarning`s from upstream tests and `server/parts/translate.py:269`. The earlier adapted `captions_ytdlp.py` cache warning was fixed with explicit context managers; the promoted reduced-core run now treats `ResourceWarning` as an error and passes. No warning-free claim is made for the complete upstream suite.

## Current not-run boundaries

- No clean Windows 10/11 TubeHaus acceptance. Scoped real `windows-latest` CI did execute the actual installer, historical v2.10.0 server/router startup, health, Job Object smoke stop, uninstall, and data-preservation sentinel for historical package `0.2.2`; see `windows-ci-install-run.json`, which is marked not applicable to the current package. Current-payload scoped execution passed separately in run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567` and is recorded in `windows-ci-main-41edb3d.json`; any later HEAD requires separate identified evidence, and neither run changes the clean-machine result.
- No real search, video metadata/playback/range acceptance, newer-version migration, SSL certificate validation, or real Starter integration. Historical scoped CI covered same-manifest update/restart, corrupt-update checksum refusal with prior bytes preserved, uninstall, and data preservation; separate fault-injection tests cover synthetic swap rollback. Those historical results do not transfer to package `0.3.0`; the local preserved-config process fixture is not newer-version migration acceptance.
- No real Deno/SABR/BotGuard, EJS, FFmpeg, whisper.cpp/model, bgutil token-generation, or Caddy integration. `/bin/true` stand-ins in the upstream regression command are not helper evidence.
- No JavaScript test suite and no independent security review.
- No payload-derived verification for Deno, FFmpeg, yt-dlp.exe, or Caddy. CPython was verified later; see `artifact-verification.md`.

The original blocked/inert result above is historical. TubeHaus package `0.3.0` now has an owner-authorized no-typed-acknowledgement unverified opt-in, freshly retained for main `41edb3d`; these historical results do not satisfy clean-target platform verification, independent review, or `supported` status. The separately identified current scoped CI run likewise does not satisfy those gates.
