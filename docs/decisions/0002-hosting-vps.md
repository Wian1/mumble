# 0002: Host on a small VPS, single PocketBase binary

- Status: accepted (2026-10-31); provider not yet chosen
- Resolves: PLAN.md Section 3 [OPEN] "which host"; Section 17 item 2

## Decision

Deploy to a **small Linux VPS** (1 vCPU / 1 GB is enough for 2 to 10 users). One PocketBase
process does everything:

- serves the static PWA build from `pb_public` (with `--indexFallback`, the default, for SPA deep links)
- serves the API and admin UI
- terminates HTTPS with its built-in Let's Encrypt autocert (`pocketbase serve <domain>`)

No reverse proxy, no container runtime. Runs under systemd (`deploy/mumble.service`) and is deployed
with `deploy/deploy.sh` (build locally, rsync, restart).

## Why

- Matches the PLAN.md risk mitigation "self-hosted single binary backend, minimal infrastructure".
- A VPS avoids home-network issues (dynamic IP, port forwarding, ISP CGNAT) for a group of friends.
- Serving the PWA from the same origin as the API removes CORS and keeps cookies/auth simple in Phase 5.

## Consequences

- Ports 80 and 443 must be open (80 for the ACME challenge).
- `pb_data/` is the only stateful directory; back it up (PocketBase backups to S3-compatible
  storage, or rsync).
- The web app is a fully static SPA (`ssr = false`, adapter-static, absolute asset paths). Server
  features must go through PocketBase hooks, not SvelteKit server routes.
- If a reverse proxy is ever needed (other sites on the same VPS), put Caddy in front and run
  PocketBase on `--http=127.0.0.1:8090`.
