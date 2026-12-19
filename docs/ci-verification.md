# CI verification

Last updated: 2026-12-19.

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

Earlier failed runs remain in Actions history; they are not represented as passes. The final passing run supersedes them for the identified source commit only.
