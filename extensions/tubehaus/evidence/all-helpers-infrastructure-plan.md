# TubeHaus all-helpers infrastructure plan

Date: 2026-12-19. Status: **PROPOSAL ONLY — the active package 0.3.0 reduced core is unchanged.**

## Authorization and non-authorization

The owner explicitly selected all optional helpers, retained no typed acknowledgement for the future complete changed payload, and authorized the full staged design project including a separately gated elevated WARP integration design. See `all-helpers-authorization.json`.

That decision does not mark any helper as verified, safe, supported, or currently installable. No elevation or system network change has been performed or is presently authorized; future elevated execution requires separate explicit authorization. Intermediate commits remain proposal-only. Every selected artifact still needs payload-derived size and recomputed SHA-256 evidence; blocked/failed targets, dependency gates, transaction safeguards, and independent review remain mandatory. The future no-prompt exception applies only to the complete payload after it is explicitly identified and ready.

## Stage 1 local gate

On 2026-12-19, against base commit `9b6d6cfeec6c5ae797a5d80c309cda1fae44855e` plus this working-tree proposal, the original reduced-core stage passed 125 offline tests, catalog synchronization, compilation, package build/install, and installed-CLI validation. Those results apply only to that earlier reduced-core checkpoint.

At the final all-helper proposal checkpoint, repository validation, catalog synchronization, and all 162 offline tests passed with resource warnings treated as errors in the pinned environment; the 52 focused helper tests included mocked GitHub review and ancestry cases. Compilation, local YAML parsing of all three workflows, and a clean external wheel build/install and installed-CLI validation also passed. The external wheel was `atlas_extension_tools-1.2.0-py3-none-any.whl`, 37,166 bytes, SHA-256 `7e097960f62d76b0de2dbf101a474c80c2ed8da81dcbdefa775d4a6a7951d373`; it was not committed. Defensive extraction/adaptation validation passed ten stages and compiled 47 Python files, while defensive npm layout validation processed 363 archives (494,359,248 bytes) with zero failures. Offline recompute covered 370 available inputs; selected coverage is incomplete for Python, Deno, FFmpeg, Caddy, Node ZIP, Canvas, Whisper model, LLVM, and WARP. No downloaded payload helper was imported, installed, or executed. Unit tests loaded proposal infrastructure modules on Linux, and only the repository CLI package was installed in an external temporary venv. See `helper-local-test-results.json` and the four plan-bound local evidence receipts.

The current staging plan SHA-256 is `fa7e7f8a9658d3a12172edb46c1e076abec63c52c6bc973d9d82322d861c1924`; its 13 implementation-file pins and active reduced-core pins match the checked working tree. Its static check reports `ok:true` but `executionReady:false` with 24 closed gates, including missing extracted-layout/executable pins and payload sizes, the expected pre-commit dirty-worktree gate, unresolved blockers, missing complete CI recompute, and missing independent reviews. Hosted CI invokes `--require-current-bindings` to reject stale hashes or a dirty checkout. Static mode deliberately performs no GitHub review API request; execution verifies local gates and reviewed-commit ancestry before any fixed-origin review-list request. The active manifest SHA-256 remains `e9519ba56347e5db41f0a6d68b059a6f00a1307df62d052957585e120e25070b`, and the adaptation and native router remain byte-identical to base. This is local working-tree evidence, not a commit-bound CI receipt. Complete selected-payload download/recompute, real Windows helper execution, elevation, Caddy/WARP integration, rollback, and clean-machine acceptance are **not run**.

Initial hosted runs at `3d55aa55b4856344b002079659c8aa08fd961de7` failed: the new static workflow omitted `PYTHONPATH: tools`, and Windows annotations identified a short-name cache-path assertion plus unresolved synthetic-repository fixtures. The existing Ubuntu Python 3.12 job passed all 162 tests. Raw log download failed with TLS EOF, so exact Windows failures were taken from Actions annotations. The first follow-up corrected those issues and pinned the auditor's `gh api` instance as `--hostname github.com`.

Hosted follow-up run `50549412099` then passed every static/strict step, and the Ubuntu job again passed all 162 tests. Windows annotations next identified an LF-versus-CRLF adaptation fixture; this follow-up changes it to explicit bytes and a byte assertion. Candidate run `50549412111`, bound to pull-request merge commit `fe2882fc596f72e39652596a7a0855d0788ab768`, confirmed publisher metadata and passed defensive recompute/extraction for Deno, yt-dlp.exe, and FFmpeg. Caddy failed closed with `ARCHIVE_TOO_LARGE` at the active manifest's 50,000,000-byte cap. The separate staging proposal declares a 209,715,200-byte cap, but its Caddy layout remains unverified and the active manifest is unchanged. At receipt generation the LF follow-up hosted rerun had not completed; current results belong to the PR check panel and are not inferred from local reproductions or exact earlier-run receipts.

## Audited starting point

- The active transaction selects only the exact TubeHaus source and CPython. Deno, yt-dlp.exe, FFmpeg, and Caddy are not selected and are not independently recomputed in this sandbox.
- GitHub release API metadata supplied reference digests/sizes for those four candidates in `helper-candidate-references.json`. Direct release-asset downloads here failed with TLS EOF; this is a transport limitation, not a payload pass or failure.
- SABR bundles its JavaScript vendor file, but upstream starts Deno with `--allow-all` and can auto-discover host Chrome. The proposal must inventory and scope permissions, prevent unpinned browser discovery, and address Windows child-process cleanup.
- yt-dlp's wheel extras are not a complete transitive lock. Standalone executable and bgutil plugin compatibility must be tested rather than assumed.
- bgutil `2.0.2` has an 8,106-byte release asset, not a complete server bundle. Its source lock contains 363 npm entries including native `canvas` and `@swc/core` install scripts. A reproducible Node/npm build, script allowlist, native Windows startup, and real token-generation test are required.
- whisper.cpp `v1.9.4` publishes zero release assets. A native Windows build, exact source pin, model pin/digest, build-tool declaration, and real caption test are required.
- Caddy is an alternative web router, not a small add-on. It needs an explicit loopback configuration, authentication/route parity tests, and a port/cutover decision relative to the existing native router on 8086.
- WARP requires system proxy, registration, disconnect/connect, and likely elevated service integration. It cannot be represented as a per-user executable. The owner authorized designing that separately declared elevated integration; rollback and uninstall must restore the prior network state.

## Stages

1. **Candidate recompute:** `scripts/audit_helper_candidates.py` invokes the existing non-promoting probe in Windows CI for Deno, yt-dlp.exe, FFmpeg, and Caddy. It first confirms that live publisher API metadata identifies the same repository, tag, asset name, digest, and size as the checked-in reference. It then recomputes payload SHA-256/size and defensively extracts. `.github/workflows/helper-candidate-audit.yml` publishes only a compact receipt to the PR and as a seven-day Actions artifact; candidate binaries are neither executed nor uploaded. The workflow never edits the manifest or grants installation permission. Offline tests are in `tests/test_audit_helper_candidates.py`.
2. **Reproducible inputs:** pin and audit Node.js, bgutil's complete npm lock/native build, whisper.cpp source and model, WARP installer/metadata, and every transitive runtime dependency. Large payloads stay in external artifact storage, not Git.
3. **Declarative build/install support:** add reviewed, fixed-argv build steps only where extraction alone is insufficient. Assert the exact lifecycle-script set before any build; no arbitrary catalog-supplied shell command. Keep staging, hash verification, rollback, and data preservation fail-closed.
4. **Helper adaptations:** replace broad Deno permissions with the smallest demonstrated set where feasible; pin or disable browser discovery; implement Windows process-tree cleanup; use absolute helper paths and per-user state/cache/logs. Test disabled paths still do no work.
5. **Routing and WARP:** produce a reviewed loopback Caddy configuration and route/auth parity tests. Design WARP as an explicit elevated system integration with before/after network-state receipts, rate-limited rotation, rollback, and uninstall restoration. No silent elevation or public/LAN exposure.
6. **Verification and promotion:** run static/hash checks, hermetic tests, real Windows helper startup and functional tests, transaction/update/refusal/uninstall tests, and clean Windows 10/11 acceptance. Obtain two genuine trust reviewers. Only then create the final all-helper manifest/catalog identity and apply the owner’s future no-prompt unverified opt-in; support still requires the exact-target evidence.

## Independent review protocol — currently unsatisfied

No genuine independent review or real GitHub review-verification API request has occurred. Mocked fetcher/ancestry tests are not reviews. After the execution blockers are cleared and a final content commit `C` is identified, two genuine independent humans other than the owner must review the exact plan, register, npm inventory, and pinned implementation. Each must submit an `APPROVED` GitHub review whose body contains these lines:

1. `ATLAS-TRUST-REVIEW-v1`
2. The plan review digest from `scripts.execute_helper_plan._review_digest` (canonical plan JSON excluding `independentReviews`).
3. The exact register file SHA-256.
4. The exact npm inventory SHA-256.
5. The full reviewed content commit `C`.

The operator then records the numeric pull-request/review IDs, reviewer, URLs, commit, and hashes in `independentReviews` in a descendant metadata commit. Because that changes the plan file hash, a fresh complete CI recompute for the descendant `HEAD` and exact plan is required. Execution requires `C` to be an ancestor of clean `HEAD`, the exact content bindings to match, and each reviewer’s latest decision to remain the identified approval. Later comment-only reviews do not rescind an approval; a later approval, changes-requested review, or dismissal requires new metadata and review. Distinct accounts alone do not prove human independence; that remains an explicit trust decision.

## Evidence rules

Candidate receipts are not support evidence. A matching publisher digest establishes that the downloaded bytes match that reference; it does not establish safety or Windows behavior. A failed download is `DOWNLOAD_FAILED`, not a pass. No current reduced-core receipt transfers to any helper-enabled payload. Real search/playback, token generation, transcription, merging, proxy rotation, routing, and clean-machine behavior must each be tested explicitly.
