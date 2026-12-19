# Proposed TubeHaus adaptations

`native-windows-runtime.main-41edb3d.proposed.json` is an **unapproved proposed derivative** of the explicitly selected, unreleased TubeHaus server `main` commit `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3`. Upstream still self-reports `VERSION = "2.10.0"`; the artifact/dependency version is `2.10.0+main.41edb3d`. This is not the separate `app-v3.0.0` desktop release. The adaptation contains **15 hash-gated targets and 53 exact string replacements**. `native_router.py` is a separate original Atlas standard-library router proposal. Neither file has independent review, current-payload native Windows acceptance, or support approval.

The adaptation format is `atlas-source-adaptation-v1`. It permits only exact UTF-8 replacements against pinned before/after SHA-256 hashes; it is not a general patch, script, or shell interpreter. Target paths are relative to the staged program root and begin with `tubehaus/`; `upstreamPath` records the corresponding upstream path. Adaptation SHA-256 is `89cbd130c35e05b611ff8261c86dd9e590c5ba86049df167b6e431a1c289a815`.

## Proposed source changes

- Use per-user state/download defaults, require `HT_BIND=127.0.0.1`, select direct egress by default, and require explicit absolute executable paths for optional tools.
- Default WARP, SABR, yt-dlp, EJS, FFmpeg offline save, autosave, live captions, and the new upstream read-ahead buffer off. Reject invalid SABR values, non-loopback binds, and **any nonzero `HT_READAHEAD`**. Health reports actual feature state, including `read_ahead`, and does not advertise offline keep when disabled.
- Replace both upstream `rm -rf` cleanup calls with contained Python deletion. Cleanup rejects the download root, escaping paths, case-insensitive root aliases, and symbolic-link components.
- Move live-caption temporary files under `HT_STATE`; require absolute FFmpeg/caption tools and model paths; use Windows below-normal priority instead of `nice`. Live pull-ahead and captions specifically require yt-dlp, even if SABR is available.
- Fail closed in yt-dlp caption/live/age fallbacks, remove POSIX `PATH` construction, and explicitly close the adapted caption cache files.
- Require an explicit absolute Deno for EJS and scope read grants to the solver/state directories and write grants to the EJS state directory. This is a proposed permission boundary, not a real-Deno compatibility result.
- Start SABR/offline workers only when their feature is enabled, make autosave dependent on offline save, and close the server socket on every exit path.

The optional SABR implementation still contains upstream `Deno --allow-all` and BotGuard child-process privileges if somebody manually opts in. Those helpers are **not selected or approved** by the reduced-core transaction. The proposal does not make them safe. The selected main delta also changes stream resume/read-ahead, fresh-address handling, slow-connection behavior, handlers, limits, music, settings, SABR, web, and tests; disabling read-ahead is not a playback fix or a complete audit of every delta.

## Proposed native router

The router serves pinned web assets and proxies to a loopback TubeHaus upstream without a shell or external executable. Proposed controls include loopback-only bind/upstream/Host validation, authentication subrequests, static containment, Windows reserved-name/alternate-data-stream rejection, request-body limits, forwarding-header replacement, hop-by-hop header removal, security headers, and upstream response-framing checks. Router-generated responses to requests with body framing close the connection so unread bytes cannot become another request.

These are code-review and protocol-test controls, not proof against every deployment risk. LAN/public exposure, basic authentication, non-loopback upstreams, and unreviewed configuration are refused. The temporary public router port is **8086**; this configuration does not establish that the port binds successfully on any particular Windows machine.

## Verification performed on 2026-12-19

Against a fresh temporary extraction of the exact pinned source ZIP (`13,575,992` bytes, SHA-256 `8251b2ff8b080513de93f9b8f289f4ae6652f6f1b406331f5e495f70d85b0d98`):

- The archive passed CRC/defensive extraction checks and all **318 files byte-matched** the exact Git commit.
- Static application matched every before/after hash and compiled all **15** adapted Python targets.
- The combined runtime verifier passed **21** reduced-core tests with `ResourceWarning` treated as an error, **16** router protocol tests, and **seven** loopback integration checks. Read-ahead off/nonzero rejection, disabled caption/SABR dispatch, no-Deno SABR dispatch, and settings characterization are covered.
- Loopback checks covered health through the router, pinned index/auth routing, a static asset, HTML-page routing only, disabled live/offline routes, and staged router configuration. They did **not** perform real search or playback.
- Real local Linux process smoke passed **ten** checks over two attempts with external Python 3.11.2. Attempt 1 used clean state; attempt 2 used a non-secret preserved-config fixture and checked account/guest mode plus personal-route sign-in refusal. This is not embedded-runtime, Windows, migration, graceful-stop, or clean-machine evidence.
- Exact source, manifest-at-execution, and package-file SHA-256 values are recorded in `../evidence/adaptation-final-verification.json`; raw output is preserved in `adaptation-final-verification.txt`. Temporary adapted sources were removed. The final receipt matches manifest SHA-256 `e9519ba56347e5db41f0a6d68b059a6f00a1307df62d052957585e120e25070b`, catalog version 16. Older partial receipts retain their earlier manifest identities and are not the final result.
- The broader all-verified-artifact recompute stopped when the unchanged CPython release asset failed with TLS/SSL EOF. That is a failed download, not a full-suite or CPython pass.

The separate historical 447-test upstream suite is not completely green on the old final adapted tree; its order-dependent visitor-identity failure also occurs on the unmodified v2.10.0 control and passes in isolation. **No current main-snapshot 447-test pass is claimed.** See `../evidence/test-results.md`. No result above is independent review, real helper integration, native Windows evidence for package `0.3.0`, or clean-machine acceptance. Earlier package `0.2.2` Windows CI results are historical and do not transfer.

## License and source notice

TubeHaus is distributed under GNU AGPL version 3. These proposed modifications and the original router are offered under **AGPL-3.0**, not the repository's MIT license. The complete upstream license is preserved in `LICENSE-AGPL-3.0.txt`; upstream copyright and license notices must remain in every copied or adapted source file. No ownership of upstream copyright is claimed.

Upstream source and the exact corresponding source offer:

- https://github.com/biolend83/tubehaus/tree/41edb3dcc8723c8ebaa6ec9a082024735a9e9be3
- https://codeload.github.com/biolend83/tubehaus/zip/41edb3dcc8723c8ebaa6ec9a082024735a9e9be3

The exact original files are identified by SHA-256 in the JSON. Applying the proposal to those files produces the adapted files identified by the after-hashes. Do not remove this notice or the upstream AGPL license when distributing adapted source.

## Upstream-update strategy

1. Track `biolend83/tubehaus` commits and submit the cross-platform changes upstream.
2. For every new pinned upstream commit, re-audit and manually rebase every adaptation target/replacement and the upstream delta. Never copy old expected/after hashes or test results to a new version.
3. The installer refuses a missing target, a before-hash mismatch, a replacement that does not match exactly once, or an after-hash mismatch.
4. Retire the local adaptation as soon as the pinned upstream release contains a reviewed equivalent; record that upstream commit in the manifest and evidence.
5. Any new adaptation or router change requires new package-file hashes, security review, refreshed verification, and exact-target clean Windows smoke evidence before normal supported enablement. The current owner-authorized unverified opt-in is scoped to the identified bytes; the owner freshly retained the no-prompt choice for main `41edb3d` / package `0.3.0`, but that does not waive hashes, transaction safeguards, fresh Windows evidence, independent review, or support gates and does not transfer to other changes or packages.
