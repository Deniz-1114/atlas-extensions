# Main `41edb3d` semantic adaptation audit

Audit date: 2026-12-19. This is a source review by the coding agent, not independent security review, real playback evidence, native Windows acceptance, or a support promotion.

## Identity and method

- Baseline: exact tag `v2.10.0`, commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`.
- Selected payload: unreleased server `main` commit `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3`; `server/parts/base.py` still declares `VERSION = "2.10.0"`. Package `0.3.0` uses artifact version `2.10.0+main.41edb3d`, not the separate `app-v3.0.0` desktop release.
- GitHub's compare endpoint reported 24 commits ahead, zero behind, and 62 changed files. Git name-status reported 62 paths with rename detection and 65 without it; the difference is the three Winget version-directory rename pairs.
- The selected ZIP is 13,575,992 bytes, SHA-256 `8251b2ff8b080513de93f9b8f289f4ae6652f6f1b406331f5e495f70d85b0d98`; its 318 files byte-match the selected Git commit.
- The proposal remains `native-windows-runtime.main-41edb3d.proposed.json`, SHA-256 `89cbd130c35e05b611ff8261c86dd9e590c5ba86049df167b6e431a1c289a815`, with 15 targets and 53 replacements.
- Every old and new replacement string was inspected in sequence. A fresh temporary application was also checked: every adapted file's SHA-256 equals its declared `adaptedSha256`. All nine remaining `subprocess.run`/`subprocess.Popen` call sites in the adapted Python server were inventoried, along with SABR/WARP references.
- The current manifest is SHA-256 `e9519ba56347e5db41f0a6d68b059a6f00a1307df62d052957585e120e25070b`, catalog version 16. Its notes distinguish current-payload CI from historical package `0.2.2` CI without changing the clean-target `not-run` gate.
- The final combined Linux verifier receipt is `adaptation-final-verification.json`, bound to that manifest hash: 15/15 compilations, 21/21 reduced-core tests, 16/16 router tests, 7/7 loopback checks, and 10/10 process checks passed. The second process attempt used a preserved-config fixture; full migration acceptance remains not-run.

## All 53 replacements

| Target | Count | Semantic result and remaining boundary |
|---|---:|---|
| `server/parts/base.py` | 7 | Loopback bind is enforced; state/download defaults are per-user; direct egress and explicit absolute executable gates replace implicit host discovery; WARP/SABR default off. Download deletion checks lexical and canonical containment and every path component for links/reparse points before `shutil.rmtree`. Real Windows path and optional-helper behavior remains untested. |
| `server/parts/offline_save.py` | 5 | New download/worker entry points require offline save; FFmpeg is explicit; cleanup uses the contained helper and leaves unsafe paths untouched. An already finished job can still be kept, intentionally allowing existing data to be retained without starting new work. Real FFmpeg/merge/GC behavior is not run. |
| `server/parts/saved.py` | 1 | Saved-job GC uses the same contained deletion helper. Unsafe cleanup fails rather than following a link outside the download root; native restart/GC acceptance is not run. |
| `server/parts/live_captions.py` | 8 | Engine discovery and captioner creation fail closed while disabled; tools/model paths are absolute; temporary files move under `HT_STATE`; FFmpeg is explicit and POSIX `nice` is replaced with Windows priority flags. No real caption/media/helper execution occurred. |
| `server/parts/captions_ytdlp.py` | 7 | Stale caption work and live resolution require yt-dlp; POSIX `PATH` edits are removed; caption files are closed with context managers. Fresh cached captions remain readable while disabled, but stale cache cannot spawn yt-dlp. No real yt-dlp/plugin behavior is claimed. |
| `server/parts/engine_tv.py` | 10 | TV/EJS and age-restricted yt-dlp fallbacks return before work while disabled. EJS requires explicit Deno, rejects ambiguous comma-containing grant paths, limits reads to solver/state and writes to state, and no longer appends a POSIX `PATH`. This is mocked argv evidence only, not real Deno/EJS acceptance. |
| `server/parts/engine_video.py` | 3 | Deno discovery requires an explicit absolute executable; disabled SABR returns before runtime discovery; every `sabr_get` connection is guarded. Upstream `--allow-all` remains present for a separately reviewed opt-in and is not approved by this audit. |
| `server/parts/googlevideo.py` | 1 | Numeric nonzero `HT_READAHEAD` is rejected during module loading; zero is required. Upstream `env_int` maps a malformed value to the default zero, so malformed input fails closed to off rather than producing a distinct configuration error. |
| `server/parts/warp.py` | 2 | Rotation requires WARP itself, rotation, and a proxy; the CLI is the configured absolute executable. No WARP execution or direct-egress reliability result is claimed. |
| `server/tubehaus_server.py` | 1 | A testable `main` closes the socket in `finally`; SABR and offline-save/autosave workers are not started in the reduced configuration. Core feed/memory/statistics workers remain intentional core behavior. |
| `server/parts/handler.py` | 1 | The `/live/` handler rejects before playlist, segment, caption, or SABR work when both live providers are disabled. The no-engine live-caption route can still return its static `off` response. Other SABR calls retain the `sabr_get` guard. |
| `server/parts/live_pull.py` | 2 | Both pull-object construction and create-mode entry require yt-dlp, preventing a direct call from bypassing the HTTP route guard. Existing read-only lookup does not create a worker. |
| `server/parts/autosave.py` | 1 | Autosave requires offline save as well as its own opt-in; its loop also returns when disabled or public. New offline work remains blocked by the offline-save gates. |
| `server/parts/limits.py` | 2 | Health reports actual reduced-core feature state and no longer advertises offline keep while disabled. This is health metadata, not proof that every owner-adjustable upstream setting is fixed. |
| `server/parts/doctor.py` | 2 | Optional-tool reporting uses the configured gates and actual caption engines rather than discovering host executables for disabled features. `--doctor` still performs real network checks when explicitly invoked; it was not used as offline evidence. |

No additional replacement was found necessary in this review. That is not a proof that the proposal is complete or safe; independent review remains required.

## Remaining upstream delta

### Server runtime

- **`engine_tv.py`:** three added lines attach parsed song metadata to the watch answer. `video_music` is defined by the later-loaded `music.py` and is resolved when the function runs, after all parts have loaded. The parser validates video IDs and restricts cover hosts; displayed song/artist/album text is escaped in the web client.
- **`googlevideo.py`:** the added read-ahead implementation includes buffer workers, memory accounting, slow-connection replacement, and fresh-address refresh. `ra_serve` returns immediately when `RA_AHEAD_S <= 0`; `_ReadAhead` is instantiated only below that gate. `gv_refresh` is called by the read-ahead worker, and the handler calls `gv_current` only when `RA_AHEAD_S > 0`. Thus buffer creation and fresh-address refresh are unreachable in the adapted zero configuration.
- **`handler.py` / slow resume:** dynamic slow-stream thresholds, bounded resumes, response-length truncation, connection cleanup, and `206`/`Content-Range` validation are independent of read-ahead and remain active core streaming behavior. The resume URL derives from the already validated Google Video URL. Real search, metadata, playback, range, slow-connection, and fresh-address behavior has not run; no playback fix is claimed.
- **`limits.py`:** public/guest path handling now strips the query, rejects composite routed paths, and explicitly opens only exact stateless music GET routes. Music lookup can contact YouTube Music, LRCLIB, and approved image hosts; cover URLs are scheme/host restricted and response size is bounded. These routes are not a new optional-helper approval. Public/guest exposure is not approved for this loopback package.
- **`music.py`:** song-card recognition and metadata extraction were reviewed with the web changes. Cover hosts and video IDs are validated. Sequential lookup/retry behavior and real music/lyrics responses remain untested.
- **`server_settings.py`:** admin-token comparison now uses equal-type bytes and a 200-character limit; saving public mode without accounts requires a settings password or usable token. This fails closed to a settings lockout for an already persisted public configuration lacking both, rather than opening settings.
- **`server/sabr/sabr.mjs`:** failure-cache, prepare lookup, and audio-only track-selection changes remain optional SABR behavior. SABR/Deno is not selected, the worker is not started at `HT_SABR=0`, and `sabr_get` refuses connections. A focused test also confirms that changing only the SABR flag cannot launch an unconfigured Deno. Supplying Deno and enabling SABR remains outside owner approval; upstream `--allow-all` is unchanged, unapproved, and untested. No SABR/BotGuard/browser result is claimed.

### Settings and exposure boundary

Upstream persists `SETTING_KEYS` in `STATE/config.json`, and environment values do not pin every one of those keys in this manifest. A fresh state defaults to no public mode, accounts, or guests, but a preserved configuration can contain owner-selected values during an update. This audit did **not** establish persisted-settings migration, authentication, public-mode, guest, OIDC, or admin-token acceptance.

No new remote exposure was established by that observation: the adaptation requires `127.0.0.1`, the native router refuses non-loopback binds and non-loopback/duplicate Host values, and upstream retains cross-site checks for personal routes. Focused tests now characterize clean defaults, preserved account/guest fallback, public-settings lockout without a usable credential, and rejection of an overlong admin token. A second real-process attempt uses a non-secret preserved-config fixture and verifies account/guest mode plus a personal-route sign-in refusal. These are separate controls and fixture checks, not a substitute for full authentication/update acceptance tests. No authentication behavior was changed during this audit.

### Web, tests, documentation, and packaging

- `main.js`, `player.js`, `watch.js`, `music.js`, `server.html`, `app.css`, and all 17 locale files were classified and their changed content inspected. Music text is escaped, cover URLs are encoded and server-side host checked, and settings text follows the new password/token rule. Media-key/autoplay/queue retries and live-chat rendering changed. No JavaScript suite, browser acceptance, translation review, or real media-session test ran.
- `tests/test_server.py` and `tests/test_trusted_proxies.py` add slow-resume, read-ahead, settings-password/token, music-parser, Flisk, and proxy-documentation cases. They are upstream source tests, not evidence that a current main-snapshot full suite ran. In particular, upstream tests that enable read-ahead are intentionally incompatible with the reduced core's nonzero rejection. The historical 447-test results remain explicitly old-tag evidence.
- Added/updated Markdown describes upstream Docker, Caddy, Flisk, WARP, public instances, accounts, proxy trust, and app installation. It also contains example shell commands and app-v3 download links. Those instructions were treated as untrusted source text, not followed. Associated app binaries, Docker/WSL2, Caddy, Flisk, and WARP execution paths are not selected or verified; documentation presence in the extracted source is not execution evidence.
- Cask, Scoop, AUR, Chocolatey, Winget, bucket, service JSON, and README version/link changes refer to separately released app packaging. They do not rename the selected server payload: the server still reports `2.10.0`, and app/server versions are explicitly independent upstream. No app package hash or installer was recomputed or executed.

## Evidence consequence

The review supports keeping the existing 15-target/53-replacement proposal unchanged while final verification is rerun. It does not promote `platformSupport`, `platformVerification`, or `trustReviewStatus`; it does not transfer historical package `0.2.2` Windows results; and it does not close real playback, persisted-settings/authentication, optional-helper, independent-review, or clean Windows 10/11 acceptance gates. Current-payload CI passed in run `50540591312` for exact candidate commit `e89a8a3fcf44c10d2c524717b8556d4f27233567` and the manifest hash above; `windows-ci-main-41edb3d.json` records the identified job/step metadata and unavailable raw logs. Any later HEAD requires separate identified evidence, and this scoped pass does not close the gates above.
