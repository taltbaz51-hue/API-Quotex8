# Shibl Trading API — Render

## Files
- `app.py`: Flask API backend.
- `render.yaml`: Render deployment blueprint.

## Deploy
1. Upload `app.py` and `render.yaml` to the root of `API-Quotex8` on the `main` branch.
2. Keep the existing `requirements.txt` (it already includes Flask and gunicorn).
3. In Render, create/redeploy the Web Service from this repository. The start command is `gunicorn app:app`; health check is `/health`.
4. Render generates `ADMIN_KEY` from `render.yaml`. Copy its value from the service Environment page and configure the frontend to send it as `X-Admin-Key`.

## API routes
- `GET /health`
- `GET /api/status`
- `POST /api/connect` (DEMO only; requires `X-Admin-Key`)
- `POST /api/disconnect` (requires `X-Admin-Key`)
- `POST /api/command` (start/stop/restart/status; requires `X-Admin-Key`)
- `GET/POST /api/strategies` (POST requires `X-Admin-Key`)
- `GET /api/signals` (returns no signals until a real candle feed is integrated)
- `GET /api/trades`
- `PUT /api/settings` (requires `X-Admin-Key`)

## Important
This is a safe backend foundation, not a live Quotex trading connector. It deliberately does not invent candle data, generate random signals, or place real-money orders. The current frontend must still be wired to these API routes, and a verified market-data source plus a tested broker integration must be added before any trading automation.
