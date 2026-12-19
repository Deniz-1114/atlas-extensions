# Support matrix

Last updated: 2026-12-19. “Tested” below refers only to explicitly identified helper/upstream tests, not implicit platform support.

## Extension catalog

| Extension / component | Target | Support | Verification | Evidence / consequence |
|---|---|---|---|---|
| TubeHaus server `v2.10.0`, package `0.1.0` | Windows 10 x64 | **Blocked** | **Blocked / not run** | Exact-tag cleanup/path defects, incomplete optional-feature gates, broad Deno privileges, and unverified dependencies; no clean Windows 10 test. |
| Same | Windows 11 x64 | **Blocked** | **Blocked / not run** | Same package and missing exact-target evidence; no clean Windows 11 test. |
| TubeHaus reduced core with WARP/SABR/yt-dlp/FFmpeg/live captions off | Windows 10/11 x64 | **Unverified** | **Not run** | Feasibility question only. Direct egress, EJS handling, core routes, and complete disabled-route behavior have not been tested natively. |
| TubeHaus offline save and saved-job GC | Native Windows | **Blocked** | Source defects identified | `offline_save.py:190` and `saved.py:98` use `rm -rf`; FFmpeg is invoked by name. The current proposal patches only the former cleanup and is not runtime-tested. |
| TubeHaus live captions | Native Windows | **Blocked** | Source defect identified | `/var/tmp`, `nice`, and by-name FFmpeg at `live_captions.py:111-121`; whisper binary/model also unverified. |
| TubeHaus yt-dlp caption/live/age fallbacks | Native Windows | **Blocked pending adaptation/test** | Not run | POSIX `:/usr/local/bin` PATH edits and incomplete feature gates remain; transitive dependencies and real routes are unverified. |
| TubeHaus SABR/BotGuard | Native Windows | **Blocked pending review/test** | Not run | `--allow-all`/`-A`, `/proc` stale-browser cleanup, child-process cleanup, and native dependencies are unresolved. Normal `HT_SABR_DIR` override is documented, so `/tmp` fallback alone is not called the blocker. |
| TubeHaus EJS solver | Native Windows | **Unverified / review required** | Not run | Separate Deno/Node path with broad read/write grants; SABR=off does not disable it. Exact solver/state permissions and real challenges are untested. |
| bgutil PO-token provider `2.0.2` | Native Windows | **Unverified** | Source/wheel hashes only | Native canvas/@swc/core scripts, FFI, startup, loopback policy, and token generation not tested. |
| Caddy routing | Native Windows | **Unverified** | Not run | Caddy is not itself identified as a blocker; payload SHA-256 and native routing/authentication configuration are missing. |
| Atlas Server compatibility | All | **Not claimed** | No evidence | Manifest compatibility is `null`; no general extension-loading API was found. |
| Future Starter compatibility | All | **Not claimed** | Contract/tests only | Manifest compatibility is `null`; no real Starter/Job Object integration has run. |
| Linux/macOS/ARM TubeHaus package | All | **Not declared** | Not run | Outside the initial target; do not infer support from Linux audit tests. |
| Docker/WSL2/WARP substitution | All | **Not accepted** | Deliberately excluded | Must not be used to disguise native Windows blockers. WARP is off and not a dependency. |
| Atlas Android `.aar` | Android | **Atlas-only** | Not included | No AAR is committed or repackaged in this extensions repository. |

## Helper tooling evidence

| Check | Observed result | Limit |
|---|---|---|
| Repository schema/catalog/semantic validation | Passed locally and in the Ubuntu/Windows helper jobs in [Actions run 50474842938](https://github.com/Deniz-1114/atlas-extensions/actions/runs/50474842938) | Does not make TubeHaus installable. |
| Offline helper unit/integration tests | **74 passed, 0 skipped** locally on Linux with Python 3.11.2; Ubuntu and `windows-latest` test steps passed in run `50474842938` | Platform-conditional tests may skip on Windows. This is helper CI, not TubeHaus runtime evidence. |
| Clean Python hashed dependency install, wheel build, installed CLI | Passed locally with Python 3.11.2 and in both helper matrix jobs | Not a clean Windows 10/11 machine. |
| Verified artifact recompute/defensive extraction | Four verified payloads passed locally and in the Actions artifact job; five candidates skipped | Skipped payloads remain unverified. |
| Proposed adaptation static application and Python compilation | Passed locally and in Actions on temporary verified source | Incomplete and static only; no behavior or Windows runtime test. |
| TubeHaus exact-tag Python tests on Linux | Latest: 447 run, `OK (skipped=3)` (444 passed, 3 skipped); earlier: 447 run, 443 passed, 1 network-affected failure, 3 skipped | Not Windows, not hermetic, no JS/SABR/EJS/FFmpeg/Caddy integration. |
| Clean Windows 10/11 TubeHaus smoke | **NOT RUN** | Must not be marked passed. Installation, search, real playback, restart, update/rollback, uninstall, and separate optional-feature tests remain required. |

The authoritative current test count and packaging results are in the [final report](../final-report.md). CI diagnoses and exact run/job IDs are in [CI verification](ci-verification.md).
