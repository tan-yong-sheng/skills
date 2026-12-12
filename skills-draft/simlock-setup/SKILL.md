---
name: simlock-setup
description: >-
  Set up, verify, and diagnose Simlock (Callstack's device fleet: a gateway
  daemon plus worker daemons that serve iOS simulators and Android emulators
  to agents). Use when a simlock worker shows disconnected or "not connected",
  when simlock CLI commands fail with auth or URL errors, when wiring a worker
  to a gateway over tailscale, or when minting tokens for the HTTP API.
metadata:
  version: 1.0.0
  created: "2026-12-12"
  updated: "2026-12-01"
  sources:
    - url: https://incubator.callstack.com/simlock/docs/introduction
      role: reference
      synced: "2026-12-01"
---

# Simlock Setup and Diagnosis

Learned diagnosing "simlock is not connected for huawei-laptop" on 2026-12-01:
the worker was fine; the laptop had been powered off for 10h24m and both simlock
services are user-level systemd units that stop with the session. The gateway's
own HTTP API is the authoritative health check.

## Architecture

- Two daemons per machine. Worker: socket `~/.simlock/daemon.sock`, log
  `~/.simlock/daemon.log`, instance id in `~/.simlock/instance.json`.
  Gateway: socket `~/.simlock/gateway/daemon.sock`, log
  `~/.simlock/gateway/daemon.log`, HTTP on `127.0.0.1:4700`, instance id in
  `~/.simlock/gateway/instance.json`.
- Single-host fleet is normal: gateway and worker run on the same machine and
  the worker uplinks over `wss://<host>.<tailnet>.ts.net:8443`, which
  `tailscale serve` proxies to `http://127.0.0.1:4700`.
- Expose the gateway with `tailscale serve` mapping `:8443 -> 127.0.0.1:4700`
  (tailnet only). The worker's `gateway.url` in `~/.simlock/config.json`
  points at that wss URL.
- Services are user units: `com.callstack.simlock.worker.service` and
  `com.callstack.simlock.gateway.service`. They stop on shutdown/logout and
  start on boot/login. A powered-off machine means a disconnected worker.

## Health check (do this first)

On the machine running the gateway:

```bash
simlock --gateway worker list    # gateway's authoritative view
```

Then the HTTP API for detail:

```bash
curl -s -H "Authorization: Bearer $OPERATOR_SECRET" \
  "https://<host>.<tailnet>.ts.net:8443/v1/workers"   # connection, health, lastSeenAt
curl -s -H "Authorization: Bearer $OPERATOR_SECRET" \
  "https://<host>.<tailnet>.ts.net:8443/v1/status"    # devices + capacity
curl -s -H "Authorization: Bearer $OPERATOR_SECRET" \
  "https://<host>.<tailnet>.ts.net:8443/v1/leases"    # active leases
```

Healthy = `"connection":"connected"`, `"health":"running"`, fresh `lastSeenAt`,
`"drained":false`. Prefer this over `simlock worker list`, which is only the
worker's own view.

## Token rules (the trap that cost the most time)

- Roles: `operator` (HTTP API), `agent` (lease requests), `worker` (uplink
  join), `admin` (local socket via `simlock --gateway whoami`).
- Mint operator tokens ON THE GATEWAY:
  `simlock --gateway token create --role operator --label <name>`; the secret
  (`slk_...`) is printed once.
- A token created with plain `simlock token create` lands in the WORKER's
  token DB and the gateway HTTP API answers `Unknown bearer token`.
- The worker join token (in `~/.simlock/config.json` `gateway.token`) cannot
  call the HTTP API: "A worker join token can only open an uplink, not call
  the HTTP API".
- `~/.simlock/gateway/admin.token` is not an HTTP bearer token either.

## CLI gotchas

- `--url` must be `https://`; `http://` only for 127.0.0.1/localhost.
  `wss://` is rejected ("--url must be https://..."): use
  `https://<host>:8443` for remote gateways.
- `--gateway` reaches this machine's gateway over its socket; `--local`
  reaches this machine's worker.
- Keep client and gateway on the same major version. The gateway logs
  `protocolVersion`/`protocolRange` at startup (105 for 0.9.0). A 0.8.0
  client against a 0.9.0 gateway can fail to connect.

## Diagnosis flow for "worker not connected"

1. `last -x shutdown reboot` - was the machine off? Most common cause.
2. `journalctl --user -u com.callstack.simlock.worker.service -u com.callstack.simlock.gateway.service --since today` - did the units start after boot?
3. Worker uplink: `grep "Uplink to gateway" ~/.simlock/daemon.log | tail` -
   `established` vs `closed; reconnecting` pairs; reconnect backoff caps
   around 30s per the docs.
4. Gateway: `grep -v '"message":"request"' ~/.simlock/gateway/daemon.log | tail`
   - look for `Daemon started`, `Connection opened/closed`, and
   `NO_CAPACITY` ("No worker in the fleet can currently serve this request").
5. Authoritative check via `/v1/workers` as above.

## Remote access pattern

- A sandbox (nono) may deny reads of `~/.simlock` (EACCES on daemon.log).
  Do not fight it; run commands on the target machine through herdr
  (`herdr pane run <pane> '<cmd>'`, then `herdr pane wait-output` /
  `herdr pane read`), or ask the user to run them.
- `ssh <hostname>` may not resolve; use the tailscale name or the herdr pane.

## Failure signatures seen

- Machine off for hours, then boot: worker shows disconnected for the whole
  window and reconnects seconds after the services start. Self-heals; nothing
  to fix.
- `NO_CAPACITY` on `lease.request` with `durationMs` ~1.1M (~19 min) = the
  request queued while no worker could serve it. Check worker connection first.
- `Unknown lease: <id>` on renew/release after a gateway restart = lease
  state was lost; the client should re-request.
- Emulator crash stack traces in the worker journal (libandroid-emu-metrics,
  `__libc_fork`) can precede a shutdown but are not themselves the cause.
- `adb` left running after the worker unit stops is a known cosmetic
  leftover; a reboot clears it.
