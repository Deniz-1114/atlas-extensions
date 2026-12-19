# Support matrix

Last updated: 2026-12-19. “Tested” below refers only to explicitly identified helper/upstream tests, not implicit platform support.

## Extension catalog

| Extension / component | Target | Support | Verification | Evidence / consequence |
|---|---|---|---|---|
| TubeHaus server `v2.10.0`, package `0.1.0` | Windows 10 x64 | **Blocked** | **Blocked / not run** | Exact-tag offline-save and live-caption defects, broad Deno privileges, unverified dependencies; no clean Windows test. |
| Same | Windows 11 x64 | **Blocked** | **Blocked / not run** | Same package and missing exact-target evidence. |
| TubeHaus reduced core with WARP/SABR/yt-dlp/FFmpeg/live captions off | Windows 10/11 x64 | **Unverified** | **Not run** | Feasibility question only; direct egress and core routes have not been tested natively. |
| TubeHaus offline save | Native Windows | **Blocked** | Source defect identified | `offline_save.py:190` uses `rm -rf` on failure cleanup; proposed adaptation is not runtime-tested. |
| TubeHaus live captions | Native Windows | **Blocked** | Source defect identified | `/var/tmp` and `nice` at `live_captions.py:111-121`; whisper binary/model also unverified. |
| TubeHaus SABR/BotGuard | Native Windows | **Blocked pending review/test** | Not run | Broad Deno privileges and `/proc` stale-browser cleanup risk; normal `HT_SABR_DIR` override is documented, so `/tmp` fallback alone is not called the blocker. |
| bgutil PO-token provider `2.0.2` | Native Windows | **Unverified** | Source/wheel hashes only | Native canvas/@swc/core scripts, FFI, startup, and token generation not tested. |
| Caddy routing | Native Windows | **Unverified** | Not run | Caddy is not itself identified as a blocker; payload SHA-256 and native routing configuration are missing. |
| Atlas Server compatibility | All | **Not claimed** | No evidence | Manifest compatibility is `null`; no general extension-loading API was found. |
| Future Starter compatibility | All | **Not claimed** | Contract/tests only | Manifest compatibility is `null`; no real Starter integration has run. |
| Linux/macOS/ARM TubeHaus package | All | **Not declared** | Not run | Outside the initial target; do not infer support from Linux audit tests. |
| Docker/WSL2/WARP substitution | All | **Not accepted** | Deliberately excluded | Must not be used to disguise native Windows blockers. WARP is off and not a dependency. |
| Atlas Android `.aar` | Android | **Atlas-only** | Not included | No AAR is committed or repackaged in this extensions repository. |

## Helper tooling evidence

| Check | Observed result | Limit |
|---|---|---|
| Repository schema/catalog/semantic validation | Passed on Linux audit environment | Does not make TubeHaus installable. |
| Offline helper unit/integration tests | 73 passed on Linux with Python 3.11.2; see the [final report](../final-report.md) | Windows CI is configured; local Windows execution has not run. |
| Clean Python hashed dependency install, wheel build, installed CLI | Passed with Python 3.11.2 in a fresh `/tmp` virtual environment | Not a clean Windows machine. |
| Verified artifact recompute/defensive extraction | Four verified payloads passed; five candidates skipped | Skipped payloads remain unverified. |
| Proposed adaptation static application and Python compilation | Passed on temporary verified source | No behavior or Windows runtime test. |
| TubeHaus exact-tag Python tests on Linux | Latest: 447 run, `OK (skipped=3)` (444 passed, 3 skipped); earlier: 447 run, 443 passed, 1 network-affected failure, 3 skipped | Not Windows, not hermetic, no JS/SABR/EJS/FFmpeg/Caddy integration. |
| Clean Windows 10/11 smoke | **NOT RUN** | Must not be marked passed. |

The authoritative current test count and packaging results are in the [final report](../final-report.md); CI results, once actually run, must be linked separately rather than guessed here.
