# SHIBL Android + API

## Build APK on GitHub
1. Create a new GitHub repository named `SHIBL`.
2. Upload the contents of this folder to the repository root (not the ZIP file itself).
3. Open Actions and run **Build SHIBL APK**, or push to `main`.
4. Open the completed workflow run and download artifact `SHIBL-APK`.

## Deploy API
Deploy the `server` directory as a Python web service. The included `render.yaml` describes a Render deployment. After deployment, open the app and enter the API base URL in its server URL field.

## Important limitation
The supplied API is a demo stub. `/api/connect` reports DEMO_ONLY and `/api/command` only acknowledges commands; it does not connect to a Quotex account or execute trades. Do not use it for real-money trading.
