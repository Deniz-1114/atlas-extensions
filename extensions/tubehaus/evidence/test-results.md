# Exact-tag test evidence

Target: TubeHaus `v2.10.0`, commit `010a16779ef8a928e3b957e5b1d2cf02e5d258ba`.

## Latest Linux audit rerun (2026-12-19)

Commands, from the exact-tag checkout:

```sh
python3 -m compileall -q server tests
python3 -m unittest discover -s tests -p 'test_*.py'
```

Observed environment: Python 3.11.2, Node 22.22.3, npm 10.9.8. Caddy, Deno, and FFmpeg were absent.

Observed results:

- `compileall`: exit 0.
- Python unittest: **447 run; final output `OK (skipped=3)`** in 38.825 seconds; exit 0. Thus 444 tests completed successfully and 3 were skipped; this wording does not count skips as passes.
- The three skips are the Caddy adaptation tests in `tests/test_trusted_proxies.py`, because Caddy is absent.
- The log contains resource warnings and intentional mock/network error messages, but the unittest final result is passing. It is not a hermetic or Windows result.

## Earlier Linux run and discrepancy

An earlier run of the same exact tag produced **447 run / 1 failed / 3 skipped** (443 other tests passed). `test_server.VisitorIdentity.test_failed_refresh_keeps_the_old_one` expected a 60-character visitor identity and received `None`; its log included `SSLZeroReturnError(6, 'TLS/SSL connection has been closed (EOF)')`. The latest rerun passed. The failure was not isolated to a deterministic source regression and must not be attributed to Windows without evidence. Both outcomes are recorded rather than selecting only the favorable run.

## Not run

- No native Windows execution, clean-machine installation, or Windows smoke test.
- No JavaScript test suite.
- No real Deno/SABR/BotGuard, EJS, FFmpeg, whisper.cpp, bgutil token-generation, or Caddy integration run.
- No independent verification of the large GitHub binary payloads; see `artifact-verification.md`.
- No runtime test of the proposed Atlas adaptation. A separate static check applied it to a temporary copy of the verified source and compiled both adapted Python files successfully; see `adaptation-static-verification.json`. Behavior and Windows compatibility remain untested.

These tests provide upstream Linux context only. They do not satisfy the manifest's `passed` platform verification requirement.
