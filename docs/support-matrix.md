# Support matrix

Last updated: 2026-12-19. “Tested” below refers only to explicitly identified helper/proposal/CI execution, never implicit platform support.

## Extension catalog

| Extension / component | Target | Support | Verification | Evidence / consequence |
|---|---|---|---|---|
| TubeHaus server `v2.10.0`, package `0.2.1` | Windows 10 x64 | **Unverified opt-in** | **Clean target not run** | Actual installer/runtime path has scoped Windows CI evidence; no clean Windows 10 acceptance and zero independent trust reviewers. Exact phrase required. |
| Same | Windows 11 x64 | **Unverified opt-in** | **Clean target not run** | Same package and missing exact-target evidence; no clean Windows 11 test. Windows CI is not substituted for it. |
| TubeHaus reduced core | Windows 10/11 x64 | **Unverified opt-in** | Static/hermetic tests + scoped real Windows CI | Fourteen targets/52 replacements compile; 14 reduced-core tests and scoped server startup/health pass. Real search/playback and clean-target acceptance remain unrun. |
| Native loopback router | Windows 10/11 x64 | **Unverified opt-in** | 16 protocol tests + scoped real Windows CI | Static/auth/proxy/framing tests and scoped startup/health pass; independent security review and clean Windows acceptance are missing. Loopback only. |
| TubeHaus offline save and saved-job GC | Native Windows | **Disabled / unverified** | Source adaptation + hermetic cleanup tests | Contained cleanup replacements and absolute FFmpeg gates exist. Real merge/GC/restart behavior is not run; FFmpeg is not selected. |
| TubeHaus live captions and pull-ahead | Native Windows | **Disabled / unverified** | Default-disabled hermetic tests | Absolute-path, per-user-state, Windows-priority, and yt-dlp gates exist. Real FFmpeg/whisper/model/media behavior is not run. |
| TubeHaus yt-dlp caption/live/age fallbacks | Native Windows | **Disabled / unverified** | Fail-closed hermetic tests | POSIX PATH edits have proposed removals and explicit absolute-path gates. Real routes and transitive dependencies are unverified. |
| TubeHaus SABR/BotGuard | Native Windows | **Excluded / blocked** | Not run | Upstream `--allow-all`/`-A`, `/proc` cleanup, child-process cleanup, and native dependencies remain unresolved. Deno/SABR is not selected. |
| TubeHaus EJS solver | Native Windows | **Disabled / review required** | Mocked argv test only | Explicit Deno and scoped solver/state permissions are proposed. No real Deno/EJS challenge has run. |
| bgutil PO-token provider `2.0.2` | Native Windows | **Excluded / unverified** | Source/wheel hashes only | Native canvas/@swc/core scripts, FFI, startup, loopback policy, and token generation are not tested; not selected. |
| Caddy routing | Native Windows | **Excluded / unverified** | Not run | Caddy is not selected. The native router does not verify or approve Caddy. |
| Atlas Server compatibility | All | **Not claimed** | No evidence | Manifest compatibility is `null`; no general extension-loading API was found. |
| Future Starter compatibility | All | **Not claimed** | Contract/tests + narrow runner CI only | Manifest compatibility is `null`; the helper Job Object runner is not a real Starter integration. |
| Linux/macOS/ARM TubeHaus package | All | **Not declared** | Not run | Outside the target; do not infer support from Linux audit tests. |
| Docker/WSL2/WARP substitution | All | **Not accepted** | Deliberately excluded | Must not disguise native Windows blockers. WARP is off and not a dependency. |
| Atlas Android `.aar` | Android | **Atlas-only** | Not included | No AAR is committed or repackaged in this extensions repository. |

## Current local helper and proposal evidence

| Check | Observed result | Limit |
|---|---|---|
| Repository schema/catalog/semantic validation | Passed locally; catalog version 12 matches manifest SHA-256 `7eaa0b8b9b1799d0cf22dc13d23333e5126bd57e535c7720c87872d0c3a2987c` | Validity and installability do not mean supported. |
| Offline helper unit/integration tests | **103 passed, 0 skipped** locally on Linux with Python 3.11.2 | Includes acknowledgement, receipt, router, and swap-fault rollback tests; not clean Windows evidence. |
| Swap fault injection | Simulated program-swap and configuration-swap failures both restored prior program/config/receipt bytes and preserved the data sentinel | Synthetic fault injection; real Windows corrupt-update evidence is recorded separately. |
| Promoted adaptation static verification | Fourteen before/after target hash pairs matched and all 14 adapted Python files compiled | Static application only. |
| Reduced-core behavioral tests | **14 passed**, with `ResourceWarning` treated as an error | Hermetic Linux tests, not real helpers or clean Windows. |
| Native router protocol tests | **16 passed** | Linux protocol tests, not independent security review. |
| Loopback integration | Seven checks passed in the promoted hermetic run | HTML routing and disabled-route checks only; no real search/playback. |
| Verified artifact evidence | Five current-manifest payloads have recomputed size/SHA-256 evidence, including CPython | Publisher-reported Deno/FFmpeg/yt-dlp.exe and unverified Caddy remain unselected and unpromoted. |
| Acknowledgement gates | Missing/wrong phrases fail before transport/writes; exact phrase passes only the gate; hash and blocked/failed-target negatives remain failures | A gate pass is not an installation or support claim. |
| Scoped real Windows CI | Actual PowerShell installer/Job Object path passed; exact executed steps, tested commit, and manifest hash are in `../extensions/tubehaus/evidence/windows-ci-install-run.json` | GitHub `windows-latest`, not a user physical machine or clean Windows 10/11. |
| TubeHaus exact-tag/adapted 447-test suites | Earlier baseline passed; final adapted runs have one visitor-identity failure also reproduced on the unmodified control; isolated adapted test passes | Not hermetic, not Windows, and not a final 447-test pass. See `../extensions/tubehaus/evidence/test-results.md`. |
| Clean Windows 10/11 TubeHaus acceptance | **NOT RUN** | Real search/playback, clean restart/update/rollback acceptance, SSL validation, independent reviews, and real Starter integration remain required. |

Previous helper CI results and exact run/job IDs are in [CI verification](ci-verification.md). The current local results and boundaries are in [the verification report](../final-report.md). The owner-authorized opt-in applies only to the identified TubeHaus reduced-core bytes; it does not transfer to later changes, other extensions, or optional helpers.
