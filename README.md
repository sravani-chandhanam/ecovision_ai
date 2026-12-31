# FruiSense AI / EcoVision AI

A fruit inspection and inventory decision-support application built around the existing YOLOv11 model. The current detector remains the primary image model and is not modified or retrained by the batch-management features.

## Existing stack

- Frontend: React, Vite, Tailwind CSS, and Recharts
- Backend: Flask, Ultralytics YOLO, and SQLite
- Existing detector: `backend/models/best.pt` (16 Fresh/Rotten fruit classes)
- Database: `backend/ecovision.db`

## Run locally

Install the backend dependencies in the project's Python environment, then start the backend from the `backend` directory:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

Install the frontend dependencies and start Vite from the `frontend` directory:

```powershell
npm install
npm run dev
```

The API defaults to `http://127.0.0.1:5000`; the Vite app defaults to `http://localhost:5173`. Set `VITE_API_URL` at frontend build time to use a different backend URL.

## Account access

- Guests can open Analyze Fruit and run image predictions without signing in. Guest history is isolated to the browser session.
- Farmers and wholesale retailers can self-register. Their accounts are activated immediately and their batch and prediction records are scoped to their account.
- Administrators cannot self-register. Create the first administrator from PowerShell; the command prompts for a name and a hidden password:

```powershell
$env:FRUITSENSE_AUTH_SECRET = ( .\backend\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))" ).Trim()
backend\venv\Scripts\python.exe backend\auth_portal.py create-admin admin@example.com
backend\venv\Scripts\python.exe backend\app.py
```

Keep `FRUITSENSE_AUTH_SECRET` stable across restarts. For an HTTPS deployment, also set `FRUITSENSE_COOKIE_SECURE=true`. The default account database is `backend/fruisense_accounts.db`.

Admin can view registered users and suspend or reactivate farmer and wholesale retailer accounts. This local project setup does not include email verification or password-reset delivery.

## Batch operations

The existing Analyze Fruit and History flows remain available. The Inventory, Quality Assessment, Shelf Life, Waste Management, Analytics, and Reports pages now use additive batch and decision-support APIs:

- Create batches with fruit type, quantity, and date received.
- Inspect up to eight JPG/PNG views per batch, label views, and record a staff visual grade and notes.
- YOLO results remain Fresh/Rotten detections. The staff grade is stored separately and is not represented as an AI classification.
- Record manual temperature/humidity readings. Storage records have a `manual`/`sensor` source field for a future sensor adapter; no hardware is connected.
- Review shelf-life and waste-risk estimates, priority order, and the factors behind them.
- Record actual discarded quantities separately from estimated risk. Recording waste decreases available batch stock.
- Export batch, analysis, and actual-waste records as PDF reports.
- Generate a QR code that links to the batch inventory view. Set `FRUITSENSE_APP_URL` if the frontend is hosted somewhere other than `http://localhost:5173`.

The backend creates the additional batch, inspection, storage-reading, and actual-waste tables when initialized. Existing prediction and inventory records are retained; prediction table additions are nullable batch/view references.

## Decision-support limitations

The repository does not include a labeled test split or five-grade quality dataset. Therefore, this project does not claim measured detector accuracy or AI-generated detailed quality grades. Current YOLO outputs only provide the model's trained Fresh/Rotten and fruit labels.

Shelf-life and waste-risk values for batches are **unvalidated planning estimates** based on documented in-code rule defaults and recorded batch information. They are not food-safety advice, validated shelf-life predictions, or observed waste. Temperature/humidity readings are manual unless a future sensor integration is implemented. Multiple photos may show the same fruit; detection observations are not unique-fruit counts.

## Tests and build

Run backend tests from the project root:

```powershell
.\backend\venv\Scripts\python.exe -m pytest backend\tests
```

Build the frontend:

```powershell
cd frontend
npm run build
```
