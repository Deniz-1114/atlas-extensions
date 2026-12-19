# CI verification

Last updated: 2026-12-19.

## Current package 0.3.0 evidence boundary

The working package `0.3.0` selects unreleased TubeHaus server main commit `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3` (upstream VERSION `2.10.0`, artifact version `2.10.0+main.41edb3d`), not the separate `app-v3.0.0` desktop release. Its CI workflow references `tubehaus-source-main-41edb3d`. Current-payload scoped CI passed in [PR run 50540591312](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50540591312) for exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567` and manifest `e9519ba56347e5db41f0a6d68b059a6f00a1307df62d052957585e120e25070b`; see `../extensions/tubehaus/evidence/windows-ci-main-41edb3d.json`. All five jobs passed, including artifact recomputation (`155947611255`), embedded Windows Python processes (`155947611258`), and the real installer/lifecycle path (`155947611370`). Raw log downloads failed with TLS/redirect EOF, so the receipt records identified API job/step conclusions without inferring extra log output. Any later HEAD, including the receipt/documentation follow-up, requires its own identified run. The exact earlier package `0.2.2` / v2.10.0 Windows results below are historical; `windows-ci-install-run.json` records `appliesToCurrentPackage: false` and points to that separate current-payload receipt.

Historical package `0.2.2` candidate commit `6e0b2cde5aeacf76ba6991ffd7ac1944dd55c717` passed [push run 50501153472](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50501153472) (installer job `155824839783`) and [PR run 50501165477](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50501165477) (installer job `155824870272`), including all five jobs in each. Earlier package `0.2.1` runs used the old acknowledgement flow and remain historical. The current workflow retains the no-confirmation invocation, asserts an `unverified-owner-opt-in` receipt, and checks generated `ATLAS_ROUTER_PORT=8086` and `HT_PUBLIC_URL=http://127.0.0.1:8086`. Those checks count for package `0.3.0` only when an identified current-payload run records them; each revision requires its own identified run.

| Job | Purpose | Acceptance boundary |
|---|---|---|
| Ubuntu/Windows helper validation | Hashed dependencies, compilation, schema/catalog validation, offline tests, wheel/installed CLI | Helper evidence only. |
| Ubuntu artifact recomputation | Downloaded-byte size/SHA-256 and defensive extraction for verified payloads; adaptation static/hermetic verification | Does not promote publisher-only/unverified candidates or grant support; a download EOF is a failure, not a pass. |
| Windows embedded-runtime process smoke | Real pinned `python.exe`, adapted TubeHaus server, native router, health/assets/disabled routes/restart, and clean/preserved-config fixture attempts | Required for current-payload scoped evidence and recorded only in the current CI receipt; historical success is not current evidence. Not the per-user installer or clean Windows 10/11. |
| Windows per-user installer | Actual `install-windows.ps1` with no confirmation argument, `unverified-owner-opt-in` receipt checks, Job Object smoke, same-manifest update/restart, corrupt-update checksum refusal with byte preservation, prior-installation restart, uninstall, and data sentinel | Required for current-payload scoped evidence and recorded only when the identified run passes. Same-version update is not newer-version migration, and checksum refusal before swap is not swap-fault rollback. Separate unit fault injection covers synthetic swap rollback. |

Raw log archives have repeatedly been unavailable through TLS/redirect EOF in this environment. Missing logs are not treated as test results; recorded conclusions must come from identified Actions jobs or actual local output. None of these jobs is a user physical machine, clean Windows 10/11 acceptance, independent trust review, real search/playback, SSL certificate validation, or real Starter integration. Support remains `unverified` / `not-run` and trust review `proposed`.

## Historical passing run before the TubeHaus opt-in

[Run 50474842938](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50474842938) completed successfully at `2026-12-19T10:13:12Z` for source commit `ebcb87637fe48c68580ff8b219fec9c2e6d05650` on `arena/119fe4fd-atlas-extensions`.

| Job | Job ID | Result | Scope |
|---|---:|---|---|
| `ubuntu-latest / Python 3.12` | `155743819027` | Success | Hashed dependency install, compilation, repository/catalog validation, offline helper tests, wheel install, and installed CLI. |
| `windows-latest / Python 3.12` | `155743819269` | Success | The same helper checks on GitHub's Windows runner. |
| `Recompute verified artifact payloads (Ubuntu)` | `155744019124` | Success | Downloaded-byte size/SHA-256 recomputation and defensive extraction for the four verified payloads; static application/compilation of the proposed adaptation. Unverified candidates remain skipped. |

The local Linux suite at the same source commit ran **74 tests, 74 passed, 0 skipped**. Platform-conditional tests can skip on Windows; the Actions result is therefore recorded as a passing test step, not as a claim that all 74 tests executed there.

**Boundary at that commit:** `windows-latest` is a GitHub-hosted helper-test runner, not a clean Windows 10 or Windows 11 machine. This historical run did not install or start TubeHaus, Deno, FFmpeg, yt-dlp.exe, bgutil, Caddy, or whisper.cpp; did not test search, real playback, update/rollback, process-tree cleanup, or uninstall; and did not satisfy clean-machine or independent-review gates. TubeHaus remained `blocked` and inert **at that commit**. Later scoped installer/runtime runs are recorded separately below and in `../extensions/tubehaus/evidence/windows-ci-install-run.json`.

## Failures diagnosed and fixed

| Run / source | Observed failure | Correction and evidence |
|---|---|---|
| `50473132892` / `e49ebc2` | Workflow parser rejected job-level `${{ runner.temp }}` before jobs started. | Moved the expression into step-level `env` for its two consuming steps. Run `50474272110` subsequently started both jobs. |
| `50474272110` / `da6e4cb` | Ubuntu passed; Windows failed schema/catalog/manifest/local-hash validation. Raw log retrieval failed, so the original assertion text was not captured. | Added an LF text-checkout policy in `.gitattributes`. The next run passed the same Windows validation step, confirming that checkout byte conversion was addressed; no unverified payload was promoted. |
| `50474400873` / `268f44b` | Windows hash validation passed, but the offline test step failed; raw logs were unavailable. | Added `scripts/run_tests.py` to preserve unittest output and emit failure tracebacks as Actions annotations. |
| `50474556794` / `c448a8d` | Annotations identified a short-vs-long Windows temp-path assertion and a ZIP fixture whose backslash was normalized by `zipfile` on Windows. | Canonicalized the path comparison and made the fixture preserve exact archived names. Updated pinned Actions to Node 24-based `checkout v7.0.1` and `setup-python v7.1.0`, removing the Node 20 deprecation warnings. |
| `50474713126` / `774f237` | The path assertion passed. The backslash archive case still failed because Windows also normalizes names while reading the ZIP central directory. | Validated `ZipInfo.orig_filename`, which retains the original archived name, instead of trusting normalized `filename`. Added a regression test simulating Windows normalization on every host. Run `50474842938` passed. |

| `50483167736` / `00981f1` | Workflow parser rejected job-level `${{ runner.temp }}` before any jobs started. That commit also made an unapproved policy change and was reverted at `1e0c87e`. | Moved the install-root selection into a step using `GITHUB_ENV`; subsequent run `50497047441` created and passed its jobs. The opt-in was reapplied only after explicit owner authorization. |

Earlier failed runs remain in Actions history; they are not represented as passes. Each passing run supersedes earlier failures only for its identified source commit and scope.
