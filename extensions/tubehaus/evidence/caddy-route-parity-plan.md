# Caddy loopback route/auth parity plan

Status: **proposal only**. `patches/all-helpers/Caddyfile` describes an optional frontend at `127.0.0.1:8087` forwarding to the unchanged native router at `127.0.0.1:8086`. It is not active, has no admin listener, does not bind a public/LAN address, and does not replace the reduced-core router. `caddy validate` and real Windows parity tests are **not run**.

## Required comparison matrix

Run the same raw HTTP requests independently against the native router and through Caddy, then compare status, body bytes, security headers, cache behavior, connection framing, and upstream authentication-check count:

- `GET`/`HEAD` `/`, `/watch`, `/results?search_query=fixture`, `/signup`, `/login`, `/robots.txt`.
- Static `/y/main.js`, `/y/auth.html`, missing assets, encoded traversal, backslashes, duplicate slashes, Windows reserved names, alternate data streams, overlong segments, and query variants.
- Public `/api/p/health` and `/api/p/auth/*`; unauthenticated HTML and JSON requests to private pages/APIs; valid/invalid/expired credentials; sign-in return URLs.
- `GET`, `HEAD`, `POST`, and `OPTIONS` API/media routes; disabled live/offline routes; range requests; upstream 4xx/5xx; upstream unavailable and timeout behavior.
- No body, zero body, exact 67,108,864-byte body, one byte over, negative/invalid/multiple `Content-Length`, `Transfer-Encoding`, truncated body, and pipelined requests after an error.
- One valid loopback `Host`; missing, duplicate, credentialed, public, malformed, wrong-port, and DNS-rebinding hosts. The Caddy proposal intentionally accepts only `127.0.0.1:8087`; any difference from the native router's accepted loopback names must be reviewed rather than ignored.
- `Referrer-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Permissions-Policy`, `Cache-Control`, `Content-Length`, `Transfer-Encoding`, `Connection`, `Date`, and `Server` headers. Hop-by-hop and duplicate framing headers require particular attention.
- Concurrent streaming/media requests, slow headers/body, idle keep-alive, restart, and shutdown. Caddy read/write/header/idle timeouts and maximum request counts still need exact-version configuration and tests.

The Caddyfile's fixed upstream `Host 127.0.0.1:8086` is intentional so the native router sees its own valid origin. Forwarded-for/proto/host headers are cleared to avoid asserting a different client origin. This does not prove Caddy's header ordering or framing is equivalent; raw-socket tests must establish it.

## Promotion gate

A future reviewed plan may select Caddy only after the exact Caddy payload is recomputed, `caddy validate` passes, the full matrix passes on clean Windows 10 and 11, authentication/route behavior has two independent trust reviews, and a rollback to the native router is rehearsed. Until then port 8087 is test staging only and the active package remains on the native router.
