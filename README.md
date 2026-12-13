# SHIBL Trading 0.3.6 — API-Quotex8 based web package

Updated web test package based on the original API-Quotex8 interface. The Waker presentation card is removed while the Waker engine remains in the backend.

Includes owner-authenticated subscription-key APIs, one-time activation keys, user-scoped storage, and a private manual Chromium browser service definition for Render.

**Important:** Quotex account balance synchronization, trusted market feed, asset switching and DEMO/REAL order execution are not implemented. The adapter fails closed; no order is sent. The subscriber registration flow is currently tested through `/docs`, not yet embedded as a full login screen in the UI.

Run `bash DEPLOY-TERMUX.sh` for local testing. See [README_AR.md](README_AR.md) for full instructions and known limitations.

Owner entry gate and browser-installation binding are included in version 0.3.6. See README_AR.md for setup and security notes.
