# Flask + Vue 3 + Vuetify + Pinia Tailscale Starter

A small full-stack starter app with:

- Flask API backend
- Vue 3 + Vite + Vuetify frontend
- pnpm-first frontend workflow
- Pinia store for app state, API token state, and uploaded-file library state
- Sliding Vuetify sidebar
- Four sample pages:
  - Home
  - Stock Screener
  - List / JSON Reorganizer
  - Upload Lab
- Reusable drag-and-drop upload component
- Native drag-and-drop list reordering with Vue animations
- Persistent upload API with list, preview, download, and delete endpoints
- PostgreSQL connection support using psycopg 3 and a small connection pool
- Database health, schema/table discovery, and stock screener endpoints
- Localhost/Tailscale-first API access checks

## Security shape

This is meant for a private Tailscale network, not public internet exposure.

The backend defaults to:

```env
APP_ACCESS_MODE=tailscale
```

That means API requests are allowed from:

- localhost
- Tailscale IPv4 addresses in `100.64.0.0/10`

If you want normal LAN access too, change it to:

```env
APP_ACCESS_MODE=lan
```

Do **not** port-forward this app to the public internet without adding real authentication, TLS, logging, rate limiting, and a production WSGI server.

For API token protection:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Put the result in `backend/.env`:

```env
APP_API_TOKEN=your-generated-token
```

Then paste the same token into the Home page's **Private API token** box. The frontend stores it in `localStorage` and sends it as `X-API-Token`.

## Why dependency ranges look like this

The frontend dependencies use compatible major ranges like `^3`, `^4`, `^7`, etc. That avoids pinning the app to one exact patch version while still preventing surprise major-version jumps.

This project does not include a lock file by default. When you want reproducibility on a specific machine, keep the generated `pnpm-lock.yaml`.

## Folder layout

```text
flask-vue-vuetify-tailscale-starter/
  backend/
    app.py
    db.py
    requirements.txt
    .env.example
    .env.postgres-template
    uploads/.gitkeep
  frontend/
    .env.example
    .npmrc
    index.html
    package.json
    vite.config.js
    src/
      App.vue
      main.js
      router/index.js
      lib/api.js
      stores/appStore.js
      components/FileDropZone.vue
      pages/Home.vue
      pages/StockScreener.vue
      pages/JsonOrganizer.vue
      pages/UploadLab.vue
  scripts/
    run_backend.ps1
    run_frontend.ps1
    build_and_run_backend.ps1
    allow_tailscale_firewall.ps1
```

## Development setup

### 1. Backend

From the project root:

```powershell
cd backend
copy .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

The backend listens on:

```text
http://0.0.0.0:5050
```

The API still rejects clients outside the configured access mode.

### PostgreSQL setup

The included `backend/.env.example` is already shaped for this database target:

```env
DB_HOST=khz.boga-dace.ts.net
DB_PORT=33432
DB_NAME=stocks_api
DB_USER=kernel_hermit
DB_SCHEMA=ohlc_main
DB_STOCK_TABLE=intraday_ohlc
```

Create your private env file and put the real password only there:

```powershell
cd backend
copy .env.postgres-template .env
notepad .env
```

Fill in:

```env
DB_PASSWORD=your-real-password
```

Do not commit or share `backend/.env`. The `.gitignore` excludes `.env` files.

Useful database endpoints:

```text
GET /api/db/health
GET /api/db/tables
GET /api/stocks/db/screener?table=intraday_ohlc
GET /api/stocks/db/latest?table=intraday_ohlc&ticker=SPY&limit=500
```

The stock screener tries to infer common OHLC column names like `ticker`, `symbol`, `timestamp`, `date`, `open`, `high`, `low`, `close`, and `volume`. If your table uses different names, edit `backend/db.py` inside `infer_ohlc_columns()`.

### 2. Frontend with pnpm

Open a second terminal from the project root:

```powershell
cd frontend
copy .env.example .env
corepack enable
pnpm install
pnpm dev
```

The frontend listens on:

```text
http://0.0.0.0:5173
```

Use one of these from another Tailscale device:

```text
http://YOUR_TAILSCALE_IP:5173
http://YOUR_MAGICDNS_NAME:5173
```

You can find your Tailscale IPv4 address with:

```powershell
tailscale ip -4
```

## Single-server mode after build

This builds the Vue app and lets Flask serve the built frontend plus the API from one port:

```powershell
cd frontend
pnpm install
pnpm build
cd ..\backend
python app.py
```

Then open:

```text
http://YOUR_TAILSCALE_IP:5050
```

## Windows firewall note

If another Tailscale device cannot reach the app, run PowerShell as Administrator:

```powershell
.\scripts\allow_tailscale_firewall.ps1
```

That script allows inbound TCP ports `5050`, `5173`, and `4173` only on the Tailscale interface alias.

## API endpoints

```text
GET    /api/health
GET    /api/db/health
GET    /api/db/tables
GET    /api/stocks/sample
GET    /api/stocks/db/screener
GET    /api/stocks/db/latest
POST   /api/json/normalize
POST   /api/upload
GET    /api/uploads
GET    /api/uploads/<id>
GET    /api/uploads/<id>/raw
GET    /api/uploads/<id>/download
DELETE /api/uploads/<id>
```

## Upload behavior

Uploads are stored under `backend/uploads/` and indexed in:

```text
backend/uploads/.upload_index.json
```

The frontend uses Pinia to keep the current upload library in app state. On refresh or page navigation, it calls `GET /api/uploads` and repopulates the list from Flask, so uploaded files do not disappear just because you clicked away.

## Customizing

- Add pages in `frontend/src/pages`
- Add sidebar items/routes in `frontend/src/router/index.js` and `frontend/src/App.vue`
- Add API endpoints in `backend/app.py`
- Reuse `FileDropZone.vue` anywhere you need drag-and-drop upload
- Use `useAppStore()` from `frontend/src/stores/appStore.js` for shared state
