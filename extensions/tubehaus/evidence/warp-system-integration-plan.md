# Separate elevated WARP integration — blocked proposal

Date: 2026-12-19. Status: **design only; no elevated runner, installation, registration, proxy change, rotation, or uninstall has occurred.** The active reduced core and its native router are unchanged.

The owner authorized designing this machine-wide integration. That authorization does not establish that Cloudflare WARP `26.9.4083.0` supports a particular `warp-cli` command or that port 40000 speaks HTTP CONNECT, HTTP proxy, or SOCKS5. The JSON companion records fixed command shapes as **unverified hypotheses**, not permission to execute them.

## Non-negotiable gates

1. Revision the input register with the MSI's payload-derived size and recompute its pinned SHA-256 in Windows CI. Publisher metadata alone is insufficient.
2. Capture exact-target `warp-cli --help`, subcommand help, service details, mode/listener state, and registration behavior. Review those receipts before turning any command shape into a runner step.
3. Prove the listener protocol with a bounded, TLS-verifying request through an explicit `http://127.0.0.1:40000` proxy handler to Cloudflare's trace endpoint, with inherited proxy variables removed. Record raw CONNECT and SOCKS detection. Do not point TubeHaus at the port before this passes.
4. Use a separately reviewed elevated runner that queries the process token's elevation state. It must not self-elevate, be called by the server, inherit a shell/proxy/Node/Python environment, or accept catalog-supplied shell commands.
5. Before installation, capture locale-independent WinHTTP state, every affected user's WinINET state, WARP registration/service state, routes, DNS, firewall state, and a bounded before trace. `%ProgramData%\AtlasTubeHaus\warp` must be readable only by Administrators/SYSTEM; per-user TubeHaus state must not hold registration credentials.
6. Rotation is only `disconnect`/`connect`, never repeated registration. Allow at most one rotation per six hours and two per rolling day. On failure, restore the captured mode, port, connection state, proxy, routes, and DNS; preserve registration; stop subsequent rotation.
7. Uninstall must prove network restoration before using the pinned product code, then verify service, proxy, route, DNS, firewall, and every affected user's settings afterward. A reboot/restart/sleep-resume test is required.

## Current blockers

The MSI size/payload receipt, exact-target command and protocol evidence, elevated runner, locale-independent backup/restore, all-user state handling, real Windows 10/11 acceptance, rollback/uninstall evidence, and two independent trust reviews are absent. The companion JSON therefore has `status: proposed-blocked-no-runner-no-elevation-performed` and a nonempty `executionBlocked` list. No TubeHaus overlay may set `WARP_ENABLED` or call `warp_rotate` to bypass these gates.
