# Runtime and dependency audit

Scope: exact TubeHaus tag `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`, bgutil tag `26475e9d3665b972c4aeb83b4dbaafcf64b88438` (`2.0.2`), and wheel metadata inspected on 2026-12-19.

## TubeHaus

- `Dockerfile:19-31` installs Debian packages, Cloudflare WARP, unpinned `yt-dlp[default]` and `bgutil-ytdlp-pot-provider` through pip, and Deno through an install script. This is not a reproducible native Windows dependency lock.
- `server/tubehaus_server.py` describes a Python-standard-library core with optional FFmpeg, yt-dlp, and whisper.cpp tools. Optional does not mean tested on Windows. The reduced-core proposal defaults these helpers off and requires explicit absolute paths; no optional helper is selected by the current transaction.
- `server/parts/engine_video.py` locates Deno and starts SABR; `engine_tv.py` can use Deno or Node for JavaScript challenges. No JavaScript runtime path was executed in the audit environment.
- `server/sabr/build/package.json` pins direct build dependencies `bgutils-js 4.0.3`, `googlevideo 5.0.1`, `jsdom 31.0.1`, and dev dependency `esbuild 0.25.12`; the exact-tag runtime includes generated `vendor.mjs` and license material. Rebuilding that bundle was not tested.
- FFmpeg is used for offline merging and captions. whisper.cpp `v1.9.4` is built by the Dockerfile and also downloads a model. The whisper release query returned zero assets; no native Windows binary or model checksum is claimed.
- Upstream Caddy supplies static web routing, authentication integration, and reverse proxying. A native package must reproduce or replace those routes; merely starting `tubehaus_server.py` is not a complete web package. The current proposal includes a separate standard-library loopback router with Linux protocol/loopback tests only. Caddy is not selected, and the router still requires independent security review and native Windows acceptance.

## yt-dlp wheel metadata (`2026.12.12`)

The verified wheel requires Python >=3.11. Its `default` extra includes `yt-dlp-ejs==0.9.0` but leaves multiple other dependencies as ranges (for example Brotli, certifi, mutagen, pycryptodomex, requests, urllib3, and websockets). Its `pin` extra lists exact versions, including `yt-dlp-ejs==0.9.0`, and separate optional extras exist for Deno and other features. Therefore `pip install yt-dlp[default]` is not an exact reproducible dependency set. No complete transitive wheel set has been downloaded or verified for this package.

## bgutil provider (`2.0.2`)

- The Python wheel and tag source ZIP were downloaded and independently hashed; see `artifact-verification.md`.
- `server/package-lock.json` has lockfile version 3 with **364 package entries including the root: 363 dependencies, 188 production entries** by the audit counting method.
- `node_modules/canvas` is `3.2.3`, uses NAPI v7, and has install script `prebuild-install -r napi || node-gyp rebuild`.
- `node_modules/@swc/core` is `1.16.0` and is the other package marked with an install script.
- Actual Windows prebuild download, native compilation, FFI access, server startup, and PO-token generation have not run. A source ZIP and Python wheel do not install these JavaScript dependencies.
- The README says Node >=22 or Deno >=2.0.0, while inspected workflow files label Deno `2.4.3` as the minimum supported version. Candidate Deno `2.9.9` is newer than both statements, but that does not resolve native canvas/FFI compatibility without a test.
- Native mode defaults to loopback port 4416. The source restricts browser-originated requests, but loopback exposure and local firewall policy still need documentation and testing.
- The release ZIP download failed through both direct asset transport and `gh release download`. The manifest uses the verified tag source ZIP instead and does not guess the release ZIP layout or digest.

## Trust consequence

There is no support-ready, fully pinned native Windows dependency set. Enabling installation would require reviewed declarative handling of any unavoidable package-manager lifecycle scripts, exact transitive locks, payload-derived SHA-256 values, and clean Windows token-generation tests. Arbitrary catalog-supplied shell commands are not an acceptable shortcut.
