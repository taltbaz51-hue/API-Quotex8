# Render deployment checklist — SHIBL web/API

## What this Blueprint deploys
- One Python FastAPI web service (`main:app`).
- Persistent disk mounted at `/var/data` for the current local user-data store.
- Health endpoint: `/health`.
- Private Chromium service `shibl-browser` with a 2 GB persistent browser profile, proxied at `/browser/`.

## Before deploy
1. Push this project to the intended private GitHub repository.
2. In Render, create a Blueprint from that repository and review `render.yaml`.
3. Use a paid web-service instance if retaining the attached persistent disk. Free web services do not support persistent disks and spin down after 15 minutes idle.
4. Confirm `SHIBL_DATA_DIR=/var/data` and generated secret environment variables.
5. Keep the repository private if it contains project source. Never commit `.env`, user databases, browser profiles, passwords, cookies, or tokens.
6. Deploy one service instance while using the local disk-backed data store; Render disks are single-instance and cannot be shared across instances.

## After deploy
1. Open `https://YOUR-SERVICE.onrender.com/health` and require `ok: true`.
2. Open `/api/capabilities` and verify it reports the actual state.
3. Register a test user and confirm login/session behavior.
4. Confirm data persists after a redeploy before inviting users.

## Explicit non-goals in this build
This Blueprint provisions a private Chromium remote desktop and embeds that desktop through the SHIBL same-origin proxy. It does not provide a Quotex account bridge, account balance sync, verified Quotex candles, asset switching, or order execution. Do not advertise those broker capabilities as available.


## Remote Chromium browser service

- [ ] Blueprint creates private service `shibl-browser` from `lscr.io/linuxserver/chromium:latest`.
- [ ] Keep the browser and SHIBL web service in the same Render region (the Blueprint leaves both on the default region).
- [ ] Browser service has a 1c-2g plan and persistent 2 GB `/config` disk. This is a separate paid resource.
- [ ] Confirm Render generated `SHIBL_ADMIN_KEY`, `SHIBL_BRIDGE_KEY`, and browser `PASSWORD`; app-to-browser password is linked with `fromService`.
- [ ] Enter `SHIBL_ADMIN_KEY` in the existing owner key field and use the Platform panel's remote browser button.
- [ ] Verify the browser is served through the SHIBL origin at `/browser/`; do not publish the private Chromium service directly.
- [ ] Sign into Quotex manually. This only proves the remote browser works; it does not prove account data sync or trading execution.
