# Proposed TubeHaus adaptations

`native-windows-runtime.v2.10.0.proposed.json` is an **unapproved proposed derivative** of TubeHaus v2.10.0 at commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`. It contains 14 hash-gated targets and 52 exact string replacements. `native_router.py` is a separate original Atlas standard-library router proposal. Neither file has independent review, native Windows acceptance, or installation approval.

The adaptation format is `atlas-source-adaptation-v1`. It permits only exact UTF-8 replacements against pinned before/after SHA-256 hashes; it is not a general patch, script, or shell interpreter. Target paths are relative to the staged program root and begin with `tubehaus/`; `upstreamPath` records the corresponding upstream path.

## Proposed source changes

- Use per-user state/download defaults, require `HT_BIND=127.0.0.1`, select direct egress by default, and require explicit absolute executable paths for optional tools.
- Default WARP, SABR, yt-dlp, EJS, FFmpeg offline save, autosave, and live captions off. Reject invalid SABR values and non-loopback binds. Health reports actual feature state and does not advertise offline keep when disabled.
- Replace both upstream `rm -rf` cleanup calls with contained Python deletion. Cleanup rejects the download root, escaping paths, case-insensitive root aliases, and symbolic-link components.
- Move live-caption temporary files under `HT_STATE`; require absolute FFmpeg/caption tools and model paths; use Windows below-normal priority instead of `nice`. Live pull-ahead and captions specifically require yt-dlp, even if SABR is available.
- Fail closed in yt-dlp caption/live/age fallbacks, remove POSIX `PATH` construction, and explicitly close the adapted caption cache files.
- Require an explicit absolute Deno for EJS and scope read grants to the solver/state directories and write grants to the EJS state directory. This is a proposed permission boundary, not a real-Deno compatibility result.
- Start SABR/offline workers only when their feature is enabled, make autosave dependent on offline save, and close the server socket on every exit path.

The optional SABR implementation still contains upstream `Deno --allow-all` and BotGuard child-process privileges if somebody manually opts in. Those helpers are **not selected or approved** by the reduced-core transaction. The proposal does not make them safe.

## Proposed native router

The router serves pinned web assets and proxies to a loopback TubeHaus upstream without a shell or external executable. Proposed controls include loopback-only bind/upstream/Host validation, authentication subrequests, static containment, Windows reserved-name/alternate-data-stream rejection, request-body limits, forwarding-header replacement, hop-by-hop header removal, security headers, and upstream response-framing checks. Router-generated responses to requests with body framing close the connection so unread bytes cannot become another request.

These are code-review and protocol-test controls, not proof against every deployment risk. LAN/public exposure, basic authentication, non-loopback upstreams, and unreviewed configuration are refused.

## Verification performed on 2026-12-19

Against a temporary extraction of the exact pinned source ZIP:

- Static application matched every before/after hash and compiled all 14 adapted Python targets. See `../evidence/adaptation-static-verification.json`.
- The promoted runtime verifier passed 14 reduced-core tests with `ResourceWarning` treated as an error, 16 router protocol tests, and seven loopback integration checks. See `../evidence/adaptation-runtime-verification.json`.
- Loopback checks covered health through the router, pinned index/auth routing, a static asset, HTML-page routing only, disabled live/offline routes, and staged router configuration. They did **not** perform real search or playback.
- The exact source, manifest, and package-file SHA-256 values are recorded in both JSON results. Temporary adapted sources were removed.

The separate 447-test upstream suite is not completely green on the final adapted tree; its order-dependent visitor-identity failure also occurs on the unmodified control and passes in isolation. See `../evidence/test-results.md`. No result above is independent review, real helper integration, native Windows evidence, or clean-machine acceptance.

## License and source notice

TubeHaus is distributed under GNU AGPL version 3. These proposed modifications and the original router are offered under **AGPL-3.0**, not the repository's MIT license. The complete upstream license is preserved in `LICENSE-AGPL-3.0.txt`; upstream copyright and license notices must remain in every copied or adapted source file. No ownership of upstream copyright is claimed.

Upstream source and the exact corresponding source offer:

- https://github.com/biolend83/tubehaus/tree/010a16779ef8a928e3b957e5b1d2cf02e5d258ba
- https://github.com/biolend83/tubehaus/archive/refs/tags/v2.10.0.zip

The exact original files are identified by SHA-256 in the JSON. Applying the proposal to those files produces the adapted files identified by the after-hashes. Do not remove this notice or the upstream AGPL license when distributing adapted source.

## Upstream-update strategy

1. Track `biolend83/tubehaus` commits and submit the cross-platform changes upstream.
2. For every new pinned upstream commit, re-audit and manually rebase the adaptation. Never copy old expected/after hashes to a new version.
3. The installer refuses a missing target, a before-hash mismatch, a replacement that does not match exactly once, or an after-hash mismatch.
4. Retire the local adaptation as soon as the pinned upstream release contains a reviewed equivalent; record that upstream commit in the manifest and evidence.
5. Any new adaptation or router change requires new package-file hashes, security review, refreshed verification, and exact-target clean Windows smoke evidence before normal supported enablement. The current owner-authorized unverified opt-in is scoped to the identified bytes; do not carry that authorization or old evidence forward automatically to a change. A changed opt-in requires fresh explicit owner authorization, its declared acknowledgement choice, and updated scoped execution evidence. TubeHaus separately records the owner's request to omit typed acknowledgement; that choice does not transfer to other changes or packages.
