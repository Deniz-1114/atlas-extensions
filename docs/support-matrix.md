# Support matrix

Last updated: 2026-12-19. “Tested” below refers only to explicitly identified helper/proposal/Linux execution or identified scoped CI (historical or current), never implicit platform support.

## Extension catalog

| Extension / component | Target | Support | Verification | Evidence / consequence |
|---|---|---|---|---|
| TubeHaus unreleased server main `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3` (upstream VERSION `2.10.0`), package `0.3.0` | Windows 10 x64 | **Unverified opt-in** | **Clean target not run; scoped CI receipt separate** | Owner freshly authorized no typed phrase for these exact bytes; receipt mode is `unverified-owner-opt-in`. No clean Windows 10 acceptance and zero independent trust reviewers. Current-payload CI is in `windows-ci-main-41edb3d.json`; historical package `0.2.2` CI is not transferred. |
| Same | Windows 11 x64 | **Unverified opt-in** | **Clean target not run; scoped CI receipt separate** | Same package and missing exact-target evidence; no clean Windows 11 test. Linux/hermetic tests, scoped CI, and historical Windows CI are not substitutes. |
| TubeHaus reduced core, main `41edb3d` | Windows 10/11 x64 declared, not accepted | **Unverified opt-in** | Exact-source static + Linux/hermetic/process fixtures; scoped CI separate | Fifteen targets/53 replacements compile; 21 reduced-core tests, 16 router tests, 7 loopback checks, and 10 local process checks pass on Linux. Nonzero `HT_READAHEAD` is rejected. Real search/playback, newer-version migration, and clean-target acceptance remain unrun. |
| Native loopback router, package `0.3.0` configuration | Windows 10/11 x64 declared, not accepted | **Unverified opt-in** | 16 Linux protocol tests + 7 Linux integration checks + 10 process checks; scoped CI separate | Temporary loopback port `8086`; current-payload scoped CI is in its own receipt, with no physical-machine proof. Independent security review and clean Windows acceptance are missing. |
| TubeHaus offline save and saved-job GC | Native Windows | **Disabled / unverified** | Source adaptation + historical/hermetic cleanup tests | Contained cleanup replacements and absolute FFmpeg gates exist. Real merge/GC/restart behavior is not run; FFmpeg is not selected. |
| TubeHaus live captions and pull-ahead | Native Windows | **Disabled / unverified** | Default-disabled hermetic tests | Absolute-path, per-user-state, Windows-priority, and yt-dlp gates exist. Real FFmpeg/whisper/model/media behavior is not run. |
| TubeHaus yt-dlp caption/live/age fallbacks | Native Windows | **Disabled / unverified** | Fail-closed hermetic tests | POSIX PATH edits have proposed removals and explicit absolute-path gates. Real routes and transitive dependencies are unverified. |
| TubeHaus SABR/BotGuard | Native Windows | **Excluded / blocked** | Not run | Upstream `--allow-all`/`-A`, `/proc` cleanup, child-process cleanup, and native dependencies remain unresolved. Deno/SABR is not selected. |
| TubeHaus EJS solver | Native Windows | **Disabled / review required** | Mocked argv test only | Explicit Deno and scoped solver/state permissions are proposed. No real Deno/EJS challenge has run. |
| bgutil PO-token provider `2.0.2` | Native Windows | **Excluded / unverified** | Historical source/wheel hashes only | Native canvas/@swc/core scripts, FFI, startup, loopback policy, and token generation are not tested; not selected. |
| Caddy routing | Native Windows | **Excluded / unverified** | Not run | Caddy is not selected. The native router does not verify or approve Caddy. |
| Atlas Server compatibility | All | **Not claimed** | No evidence | Manifest compatibility is `null`; no general extension-loading API was found. |
| Future Starter compatibility | All | **Not claimed** | Contract/tests + historical narrow runner CI only | Manifest compatibility is `null`; the helper Job Object runner is not a real Starter integration. |
| Linux/macOS/ARM TubeHaus package | All | **Not declared** | Linux audit tests only | Outside the target; do not infer support from Linux audit tests. |
| Docker/WSL2/WARP substitution | All | **Not accepted** | Deliberately excluded | Must not disguise native Windows blockers. WARP is off and not a dependency. |
| Separate TubeHaus `app-v3.0.0` desktop app | Windows desktop | **Not selected / not evidenced** | Release inspection only | Its tag has no `server/` tree and its release notes say the server remains v2.10.0. It is not the payload for package `0.3.0`. |
| Atlas Android `.aar` | Android | **Atlas-only** | Not included | No AAR is committed or repackaged in this extensions repository. |

## Current working-tree and identified CI evidence — not final Windows acceptance

| Check | Observed result | Limit |
|---|---|---|
| Exact source identity | Downloaded ZIP size/SHA-256/CRC and defensive extraction passed; 318/318 files byte-match commit `41edb3d…` | Byte identity is not safety, Windows support, or a publisher signature. |
| Repository manifest semantic/schema validation | Manifest issues `[]` after current edits | Final catalog hash must be regenerated after all manifest edits; validity is not support. |
| TubeHaus package tests | **12 passed** in the pinned temporary Linux venv; 110/110 repository tests overall | Includes exact pin, 15/53 adaptation, final-receipt hash, no-prompt policy, helper exclusion, port `8086`, and evidence non-transfer assertions. |
| Final adaptation static verification | Exact source hash matched; all 15 before/after target hash pairs matched and all 15 adapted Python files compiled | Static application only; temporary adapted tree removed; receipt matches manifest `e9519ba…`. |
| Reduced-core behavioral tests | **21 passed** for the exact adapted main snapshot | Hermetic Linux tests, including read-ahead off/nonzero rejection, disabled helper dispatch, no-Deno SABR, and settings characterization; not real helpers, playback, or Windows. |
| Native router protocol tests | **16 passed** | Linux protocol tests, not independent security review or Windows execution. |
| Loopback integration | Seven checks passed for the exact adapted snapshot | Health, pinned index/auth, static asset, HTML routing, and disabled routes only; no real search/playback. |
| Real OS-process smoke | **10 checks passed** over clean-state and preserved-config fixture attempts | Local Linux/external Python only; auth-mode fixture and personal-route refusal are not migration, embedded-runtime, graceful-stop, or clean Windows acceptance. |
| Verified artifact recompute | New TubeHaus source passed locally; the broader local script stopped on unchanged CPython release-asset TLS/SSL EOF. The later identified CI artifact-recompute job `155947611255` passed. | The local failure is not rewritten as a pass. CI scope is separate in `windows-ci-main-41edb3d.json`; neither result is clean-target acceptance. |
| Current-payload scoped Windows CI | **Passed** run `50540591312` at exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567`; all five jobs passed | See `../extensions/tubehaus/evidence/windows-ci-main-41edb3d.json`. Any later HEAD requires separate identified evidence; this is never clean Windows 10/11 or independent review. Raw logs were unavailable, so no extra log-only claims are made. |
| Historical scoped real Windows CI | Package `0.2.2` / v2.10.0 passed identified installer/Job Object checks on `8086` | **Not applicable to package `0.3.0`**, not a user physical machine, and not clean Windows 10/11. |
| Historical TubeHaus exact-tag/adapted 447-test suites | Earlier baseline passed; final old-adaptation runs had one visitor-identity failure also reproduced on the unmodified control | Historical context only; no current main-snapshot full-suite pass is claimed. See `../extensions/tubehaus/evidence/test-results.md`. |
| Clean Windows 10/11 TubeHaus acceptance for package `0.3.0` | **NOT RUN** | Clean-target installer/process acceptance, real search/playback, restart/update/rollback, SSL validation, independent reviews, and real Starter integration remain required. |

Previous helper CI results and exact run/job IDs are in [CI verification](ci-verification.md). Current results and boundaries are in [the verification report](../final-report.md). The owner-authorized opt-in applies only to the explicitly identified TubeHaus reduced-core bytes and was freshly retained for package `0.3.0`; it does not waive hashes, transaction safeguards, Windows verification, independent review, or support gates. The user's separate port-`8086` request scopes configuration only. Optional helpers remain disabled, and neither Linux tests nor the separate desktop app promote support.
