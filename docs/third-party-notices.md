# Third-party license and notice guide

No third-party runtime binaries or full upstream source trees are committed in this repository. Exact source ZIPs and wheels were downloaded only to external temporary caches for verification. A future distributor must inspect the actual pinned artifacts and include their licenses, copyright notices, source offers, and any required build-script/native-library notices.

Known audit facts:

- **TubeHaus server main `41edb3dcc8723c8ebaa6ec9a082024735a9e9be3` (upstream VERSION `2.10.0`, not app-v3.0.0):** upstream `LICENSE` is GNU AGPL version 3; SHA-256 `0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0`. A verbatim copy is in `extensions/tubehaus/patches/LICENSE-AGPL-3.0.txt`. Proposed adaptations are AGPL-3.0 with exact corresponding-source links and before/after hashes.
- **bgutil-ytdlp-pot-provider 2.0.2:** inspected `server/package.json` declares `GPL-3.0-only`; the inspected wheel metadata includes the GPLv3 classifier. Review both Python and JavaScript/native dependency licenses before distribution.
- **yt-dlp 2026.12.12:** inspected wheel metadata declares `License-Expression: Unlicense`. Its transitive dependencies have separate licenses and are not yet fully pinned/verified here.
- **CPython, Deno, FFmpeg, Caddy, whisper.cpp, models, Chrome, and their transitive dependencies:** candidates or runtime references only. No payload license review is claimed by this repository's metadata. In particular, the selected FFmpeg build is LGPL/shared and whisper requires a separately sourced model; exact license/source obligations must be reviewed before packaging.

Do not apply the repository's MIT license or TubeHaus's AGPL license to unrelated third-party components. Do not remove upstream notices when adapting or redistributing. License metadata in a manifest is not legal review; consult qualified counsel for distribution obligations if needed.
