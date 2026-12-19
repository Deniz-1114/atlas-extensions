# Support matrix

Last updated: 2026-12-19. “Tested” below refers only to explicitly identified helper/proposal tests, not implicit platform support.

## Extension catalog

| Extension / component | Target | Support | Verification | Evidence / consequence |
|---|---|---|---|---|
| TubeHaus server `v2.10.0`, package `0.1.0` | Windows 10 x64 | **Blocked** | **Blocked / not run** | Unverified required CPython payload, missing independent reviews, and no clean Windows 10 installation/runtime/lifecycle test. All actions are disabled. |
| Same | Windows 11 x64 | **Blocked** | **Blocked / not run** | Same package and missing exact-target evidence; no clean Windows 11 test. |
| TubeHaus reduced-core proposal | Windows 10/11 x64 | **Blocked proposal** | Linux static/hermetic tests only | Fourteen targets/52 replacements compile and 14 reduced-core tests pass. Direct egress, real core routes, and native behavior remain unverified. |
| Native loopback router proposal | Windows 10/11 x64 | **Blocked proposal** | 16 Linux protocol tests + seven loopback checks | Static/auth/proxy/framing tests pass; independent security review and native Windows acceptance are missing. |
| TubeHaus offline save and saved-job GC | Native Windows | **Disabled / blocked** | Source adaptation + hermetic cleanup tests | Both `rm -rf` calls have proposed contained replacements and absolute FFmpeg gates. Real merge/GC/restart behavior is not run; FFmpeg is not selected. |
| TubeHaus live captions and pull-ahead | Native Windows | **Disabled / blocked** | Default-disabled hermetic tests | Proposed absolute-path, per-user-state, Windows-priority, and yt-dlp gates exist. Real FFmpeg/whisper/model/media behavior is not run. |
| TubeHaus yt-dlp caption/live/age fallbacks | Native Windows | **Disabled / blocked pending review/test** | Fail-closed hermetic tests | POSIX PATH edits have proposed removals and explicit absolute-path gates. Real routes and transitive dependencies are unverified. |
| TubeHaus SABR/BotGuard | Native Windows | **Excluded / blocked** | Not run | Upstream `--allow-all`/`-A`, `/proc` cleanup, child-process cleanup, and native dependencies remain unresolved. Deno/SABR is not selected. |
| TubeHaus EJS solver | Native Windows | **Disabled / review required** | Mocked argv test only | Proposal requires explicit Deno and scoped solver/state permissions. No real Deno/EJS challenge has run. |
| bgutil PO-token provider `2.0.2` | Native Windows | **Excluded / unverified** | Source/wheel hashes only | Native canvas/@swc/core scripts, FFI, startup, loopback policy, and token generation are not tested; not selected. |
| Caddy routing | Native Windows | **Excluded / unverified** | Not run | Caddy is not selected. The separate native router proposal does not verify or approve Caddy. |
| Atlas Server compatibility | All | **Not claimed** | No evidence | Manifest compatibility is `null`; no general extension-loading API was found. |
| Future Starter compatibility | All | **Not claimed** | Contract/tests only | Manifest compatibility is `null`; no real Starter/Job Object integration has run. |
| Linux/macOS/ARM TubeHaus package | All | **Not declared** | Not run | Outside the target; do not infer support from Linux audit tests. |
| Docker/WSL2/WARP substitution | All | **Not accepted** | Deliberately excluded | Must not disguise native Windows blockers. WARP is off and not a dependency. |
| Atlas Android `.aar` | Android | **Atlas-only** | Not included | No AAR is committed or repackaged in this extensions repository. |

## Current local helper and proposal evidence

| Check | Observed result | Limit |
|---|---|---|
| Repository schema/catalog/semantic validation | Passed locally; catalog version 6 matches manifest SHA-256 `9d293cbe014eecf80181faeb2cffe64d362207057274342980342af1604645d4` | Validity does not make TubeHaus installable. |
| Offline helper unit/integration tests | **92 passed, 0 skipped** locally on Linux with Python 3.11.2 | Includes router/package tests; not TubeHaus runtime evidence. |
| Promoted adaptation static verification | Fourteen before/after target hash pairs matched and all 14 adapted Python files compiled | Static application only. |
| Reduced-core behavioral tests | **14 passed**, with `ResourceWarning` treated as an error | Hermetic Linux tests, not real helpers or Windows. |
| Native router protocol tests | **16 passed** | Linux protocol tests, not independent security review. |
| Loopback integration | Seven checks passed | HTML routing and disabled-route checks only; no real search/playback/lifecycle. |
| Verified artifact recompute/defensive extraction | Four verified payloads passed; five candidates explicitly skipped | Required CPython remains unverified; skipped payloads are not verified. |
| Negative installed-CLI gates | Install and health each exited 1 with `EXTENSION_NOT_INSTALLABLE`; no install roots created | Expected fail-closed behavior only. |
| TubeHaus exact-tag/adapted 447-test suites | Earlier baseline passed; final adapted runs have one visitor-identity failure also reproduced on the unmodified control; isolated adapted test passes | Not hermetic, not Windows, and not a final 447-test pass. See `extensions/tubehaus/evidence/test-results.md`. |
| Clean Windows 10/11 TubeHaus smoke | **NOT RUN** | Installation, real search/playback, restart, update/rollback, uninstall, and optional-feature tests remain required. |

Previous helper CI results and exact run/job IDs are in [CI verification](ci-verification.md). That CI predates the current proposal and is not clean-machine evidence. The current local results and boundaries are in [the verification report](../final-report.md).
