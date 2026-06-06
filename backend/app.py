from __future__ import annotations

import hmac
import ipaddress
import json
import mimetypes
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import Flask, abort, jsonify, make_response, request, send_file, send_from_directory
from werkzeug.utils import secure_filename

from db import check_db, db_config, latest_ohlc_rows, list_tables, stock_screener_rows
from ohlc import interval_ohlc_rows, list_ohlc_table_groups
from watchlist import add_watchlist_symbol, get_watchlist_symbols, remove_watchlist_symbol, yfinance_watchlist_quotes

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", Path(__file__).resolve().parent / "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_INDEX = UPLOAD_DIR / ".upload_index.json"

DEFAULT_ALLOWED_EXTENSIONS = {".json", ".txt", ".csv", ".md", ".log"}
ALLOWED_EXTENSIONS = {
    ext.strip().lower()
    for ext in os.getenv("ALLOWED_UPLOAD_EXTENSIONS", ",".join(sorted(DEFAULT_ALLOWED_EXTENSIONS))).split(",")
    if ext.strip()
}

APP_ACCESS_MODE = os.getenv("APP_ACCESS_MODE", "tailscale").strip().lower()
APP_API_TOKEN = os.getenv("APP_API_TOKEN", "").strip()
APP_ALLOWED_HOSTS = {value.strip().lower() for value in os.getenv("APP_ALLOWED_HOSTS", "").split(",") if value.strip()}
APP_ALLOWED_ORIGINS = {value.strip().rstrip("/").lower() for value in os.getenv("APP_ALLOWED_ORIGINS", "").split(",") if value.strip()}
MAX_MB = int(os.getenv("MAX_CONTENT_LENGTH_MB", "50"))

TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")
LOCAL_NETS = [ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128")]
PRIVATE_NETS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
]

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def split_host(value: str | None) -> str:
    if not value:
        return ""
    host = value.strip().lower()
    if host.startswith("[") and "]" in host:
        return host[1:host.index("]")]
    return host.split(":", 1)[0]


def host_matches(host: str, allowed: str) -> bool:
    allowed = split_host(allowed)
    if not allowed:
        return False
    if allowed.startswith("*."):
        return host.endswith(allowed[1:])
    return host == allowed


def as_ip(value: str | None) -> ipaddress._BaseAddress | None:
    try:
        return ipaddress.ip_address(value or "")
    except ValueError:
        return None


def ip_in_networks(ip: ipaddress._BaseAddress | None, networks: list[ipaddress._BaseNetwork]) -> bool:
    return bool(ip) and any(ip in network for network in networks)


def client_ip() -> ipaddress._BaseAddress | None:
    if os.getenv("TRUST_PROXY_HEADERS", "0") == "1":
        forwarded = request.headers.get("X-Forwarded-For", "").split(",", 1)[0].strip()
        if forwarded:
            return as_ip(forwarded)
    return as_ip(request.remote_addr)


def network_allowed(ip: ipaddress._BaseAddress | None) -> bool:
    if ip_in_networks(ip, LOCAL_NETS):
        return True
    if APP_ACCESS_MODE == "open":
        return True
    if APP_ACCESS_MODE == "lan":
        return ip_in_networks(ip, PRIVATE_NETS) or bool(ip and ip in TAILSCALE_NET)
    return bool(ip and ip in TAILSCALE_NET)


def host_allowed(host: str | None) -> bool:
    host = split_host(host)
    if not host:
        return True
    if host in {"localhost", "127.0.0.1", "::1"}:
        return True
    if any(host_matches(host, allowed) for allowed in APP_ALLOWED_HOSTS):
        return True
    if APP_ACCESS_MODE in {"tailscale", "lan"} and host.endswith(".ts.net"):
        return True
    ip = as_ip(host)
    if APP_ACCESS_MODE == "open":
        return True
    if APP_ACCESS_MODE == "lan":
        return ip_in_networks(ip, PRIVATE_NETS) or bool(ip and ip in TAILSCALE_NET)
    return bool(ip and ip in TAILSCALE_NET)


def origin_allowed(origin: str | None) -> bool:
    if not origin:
        return True
    origin = origin.rstrip("/").lower()
    if origin in APP_ALLOWED_ORIGINS:
        return True
    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"}:
        return False
    return host_allowed(parsed.hostname)


def token_allowed() -> bool:
    if not APP_API_TOKEN:
        return True
    supplied = request.headers.get("X-API-Token", "")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        supplied = auth[7:].strip()
    return hmac.compare_digest(supplied, APP_API_TOKEN)


@app.before_request
def protect_api():
    if not request.path.startswith("/api/"):
        return None
    if not network_allowed(client_ip()):
        return jsonify({"ok": False, "error": "This API is limited to localhost/Tailscale by default."}), 403
    if not host_allowed(request.host):
        return jsonify({"ok": False, "error": "Host header is not allowed."}), 403
    if not origin_allowed(request.headers.get("Origin")):
        return jsonify({"ok": False, "error": "CORS origin is not allowed."}), 403
    if request.method == "OPTIONS":
        return make_response("", 204)
    if not token_allowed():
        return jsonify({"ok": False, "error": "Missing or invalid API token."}), 401
    return None


@app.after_request
def add_cors_headers(response):
    if request.path.startswith("/api/"):
        origin = request.headers.get("Origin")
        if origin and origin_allowed(origin):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-API-Token"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        response.headers["Access-Control-Max-Age"] = "600"
    return response


def load_upload_index() -> list[dict[str, Any]]:
    if not UPLOAD_INDEX.exists():
        return []
    try:
        data = json.loads(UPLOAD_INDEX.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
    except json.JSONDecodeError:
        return []
    return []


def save_upload_index(rows: list[dict[str, Any]]) -> None:
    UPLOAD_INDEX.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def find_upload(upload_id: str) -> dict[str, Any] | None:
    for row in load_upload_index():
        if row.get("id") == upload_id:
            path = UPLOAD_DIR / str(row.get("stored_name", ""))
            if path.exists() and path.is_file():
                return row
    return None


def safe_preview(path: Path, limit: int = 20_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except Exception as exc:
        return f"Could not preview file: {exc}"


def normalize_json_payload(payload: Any) -> dict[str, Any]:
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        if isinstance(payload.get("items"), list):
            items = payload["items"]
        else:
            items = [{"key": key, "value": value} for key, value in payload.items()]
    else:
        items = [{"value": payload}]

    normalized = []
    for index, item in enumerate(items, start=1):
        if isinstance(item, dict):
            row = {**item}
            row.setdefault("id", index)
            row.setdefault("label", row.get("name") or row.get("title") or row.get("key") or f"Item {index}")
        else:
            row = {"id": index, "label": str(item), "value": item}
        normalized.append(row)
    return {"count": len(normalized), "items": normalized}


def upload_summary(row: dict[str, Any], include_preview: bool = False) -> dict[str, Any]:
    stored_name = str(row.get("stored_name", ""))
    path = UPLOAD_DIR / stored_name
    summary = {
        **row,
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else row.get("size_bytes", 0),
        "url": f"/api/uploads/{row.get('id')}/raw",
        "download_url": f"/api/uploads/{row.get('id')}/download",
    }
    if include_preview and path.exists():
        preview = safe_preview(path)
        summary["preview"] = preview
        if str(row.get("extension", "")).lower() == ".json":
            try:
                summary["parsed_json"] = normalize_json_payload(json.loads(preview))
            except json.JSONDecodeError as exc:
                summary["parsed_json"] = {"error": f"JSON parse failed: {exc}"}
    return summary


@app.get("/api/health")
def health():
    return jsonify({
        "ok": True,
        "service": "flask-vue-vuetify-tailscale-starter",
        "time_utc": utc_now(),
        "frontend_dist_exists": FRONTEND_DIST.exists(),
        "access_mode": APP_ACCESS_MODE,
        "api_token_enabled": bool(APP_API_TOKEN),
        "client_ip": str(client_ip()) if client_ip() else None,
    })


@app.get("/api/stocks/sample")
def sample_stocks():
    rows = [
        {"ticker": "SPY", "name": "S&P 500 ETF", "sector": "Index", "price": 744.28, "changePct": 0.42, "relativeStrength": 82, "volumeRank": 91},
        {"ticker": "QQQ", "name": "Nasdaq 100 ETF", "sector": "Index", "price": 531.84, "changePct": 0.66, "relativeStrength": 87, "volumeRank": 94},
        {"ticker": "UNP", "name": "Union Pacific", "sector": "Rail", "price": 246.12, "changePct": -0.18, "relativeStrength": 58, "volumeRank": 55},
        {"ticker": "ODFL", "name": "Old Dominion Freight", "sector": "Trucking", "price": 182.77, "changePct": 0.09, "relativeStrength": 61, "volumeRank": 49},
        {"ticker": "DAL", "name": "Delta Air Lines", "sector": "Airline", "price": 53.31, "changePct": -0.74, "relativeStrength": 44, "volumeRank": 73},
        {"ticker": "XRT", "name": "Retail ETF", "sector": "Retail", "price": 84.49, "changePct": -0.21, "relativeStrength": 51, "volumeRank": 64},
        {"ticker": "XLY", "name": "Consumer Discretionary ETF", "sector": "Consumer", "price": 229.64, "changePct": 0.31, "relativeStrength": 67, "volumeRank": 76},
    ]
    return jsonify({"rows": rows, "count": len(rows), "time_utc": utc_now()})


@app.get("/api/db/health")
def db_health():
    return jsonify(check_db())


@app.get("/api/db/tables")
def db_tables():
    status = check_db()
    if not status.get("ok"):
        return jsonify(status), 503
    try:
        tables = list_tables()
        return jsonify({"ok": True, "schema": db_config()["schema"], "tables": tables, "count": len(tables)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "schema": db_config()["schema"]}), 500


@app.get("/api/ohlc/table-groups")
def ohlc_table_groups():
    status = check_db()
    if not status.get("ok"):
        return jsonify(status | {"tables": [], "timeframes": []}), 503
    try:
        return jsonify({"ok": True, **list_ohlc_table_groups(), "time_utc": utc_now()})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "tables": [], "timeframes": [], "schema": db_config()["schema"]}), 500


@app.get("/api/ohlc/intervals")
def ohlc_intervals():
    table = request.args.get("table", "").strip()
    if not table:
        return jsonify({"ok": False, "error": "Missing table parameter.", "rows": []}), 400
    try:
        interval_minutes = int(request.args.get("interval_minutes", "30"))
    except ValueError:
        interval_minutes = 30
    try:
        limit = int(request.args.get("limit", "500"))
    except ValueError:
        limit = 500
    try:
        return jsonify({
            "ok": True,
            **interval_ohlc_rows(
                table_name=table,
                interval_minutes=interval_minutes,
                start_date=request.args.get("start_date") or None,
                end_date=request.args.get("end_date") or None,
                limit=limit,
            ),
            "time_utc": utc_now(),
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "table": table, "schema": db_config()["schema"], "rows": []}), 500


@app.get("/api/watchlist")
def watchlist_get():
    return jsonify({"ok": True, "symbols": get_watchlist_symbols(), "time_utc": utc_now()})


@app.post("/api/watchlist")
def watchlist_add():
    data = request.get_json(silent=True) or {}
    symbol = str(data.get("symbol", "")).strip()
    if not symbol:
        return jsonify({"ok": False, "error": "Missing symbol."}), 400
    try:
        symbols = add_watchlist_symbol(symbol)
        return jsonify({"ok": True, "symbols": symbols, "time_utc": utc_now()})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.delete("/api/watchlist/<symbol>")
def watchlist_delete(symbol: str):
    try:
        symbols = remove_watchlist_symbol(symbol)
        return jsonify({"ok": True, "symbols": symbols, "time_utc": utc_now()})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.get("/api/watchlist/quotes")
def watchlist_quotes():
    requested = request.args.get("symbols", "").strip()
    symbols = [item.strip() for item in requested.split(",") if item.strip()] if requested else None
    try:
        return jsonify({"ok": True, **yfinance_watchlist_quotes(symbols)})
    except ModuleNotFoundError:
        return jsonify({"ok": False, "error": "yfinance is not installed. Run: pip install -r backend/requirements.txt", "rows": []}), 500
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "rows": []}), 500


@app.get("/api/stocks/db/screener")
def db_stock_screener():
    table = request.args.get("table", db_config()["stock_table"]).strip()
    search = request.args.get("search", "").strip()
    try:
        limit = int(request.args.get("limit", "250"))
    except ValueError:
        limit = 250
    try:
        return jsonify({"ok": True, **stock_screener_rows(table, search=search, limit=limit), "time_utc": utc_now()})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "table": table, "schema": db_config()["schema"]}), 500


@app.get("/api/stocks/db/latest")
def db_latest_ohlc():
    table = request.args.get("table", db_config()["stock_table"]).strip()
    ticker = request.args.get("ticker", "").strip().upper()
    try:
        limit = int(request.args.get("limit", "500"))
    except ValueError:
        limit = 500
    try:
        return jsonify({"ok": True, **latest_ohlc_rows(table, ticker=ticker, limit=limit), "time_utc": utc_now()})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc), "table": table, "schema": db_config()["schema"]}), 500


@app.post("/api/json/normalize")
def normalize_json():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"ok": False, "error": "Expected JSON body."}), 400
    return jsonify({"ok": True, **normalize_json_payload(data)})


@app.get("/api/uploads")
def list_uploads():
    rows = [row for row in load_upload_index() if (UPLOAD_DIR / str(row.get("stored_name", ""))).exists()]
    rows.sort(key=lambda row: row.get("uploaded_at_utc", ""), reverse=True)
    return jsonify({"ok": True, "uploads": [upload_summary(row) for row in rows], "count": len(rows)})


@app.get("/api/uploads/<upload_id>")
def get_upload(upload_id: str):
    row = find_upload(upload_id)
    if not row:
        return jsonify({"ok": False, "error": "Upload not found."}), 404
    return jsonify({"ok": True, "upload": upload_summary(row, include_preview=True)})


@app.get("/api/uploads/<upload_id>/raw")
def get_uploaded_raw(upload_id: str):
    row = find_upload(upload_id)
    if not row:
        abort(404)
    path = UPLOAD_DIR / str(row["stored_name"])
    return send_file(path, mimetype=row.get("mime_type") or "text/plain", as_attachment=False, download_name=row.get("original_name"))


@app.get("/api/uploads/<upload_id>/download")
def download_upload(upload_id: str):
    row = find_upload(upload_id)
    if not row:
        abort(404)
    path = UPLOAD_DIR / str(row["stored_name"])
    return send_file(path, as_attachment=True, download_name=row.get("original_name"))


@app.delete("/api/uploads/<upload_id>")
def delete_upload(upload_id: str):
    rows = load_upload_index()
    kept = []
    deleted = None
    for row in rows:
        if row.get("id") == upload_id:
            deleted = row
        else:
            kept.append(row)
    if not deleted:
        return jsonify({"ok": False, "error": "Upload not found."}), 404
    path = UPLOAD_DIR / str(deleted.get("stored_name", ""))
    if path.exists() and path.is_file():
        path.unlink()
    save_upload_index(kept)
    return jsonify({"ok": True, "deleted_id": upload_id})


@app.post("/api/upload")
def upload_file():
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "No file field was provided."}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"ok": False, "error": "File had no filename."}), 400
    original_name = secure_filename(file.filename)
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return jsonify({"ok": False, "error": f"Unsupported file type '{suffix}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}"}), 400
    upload_id = uuid.uuid4().hex
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stored_name = f"{timestamp}_{upload_id[:8]}_{original_name}"
    target = UPLOAD_DIR / stored_name
    file.save(target)
    mime_type = mimetypes.guess_type(original_name)[0] or file.mimetype or "application/octet-stream"
    row = {
        "id": upload_id,
        "stored_name": stored_name,
        "original_name": original_name,
        "extension": suffix,
        "mime_type": mime_type,
        "size_bytes": target.stat().st_size,
        "uploaded_at_utc": utc_now(),
    }
    rows = load_upload_index()
    rows.append(row)
    save_upload_index(rows)
    return jsonify({"ok": True, "upload": upload_summary(row, include_preview=True)})


@app.get("/", defaults={"path": ""})
@app.get("/<path:path>")
def serve_vue(path: str):
    if path.startswith("api/"):
        abort(404)
    if FRONTEND_DIST.exists():
        requested = FRONTEND_DIST / path
        if path and requested.exists() and requested.is_file():
            return send_from_directory(FRONTEND_DIST, path)
        return send_from_directory(FRONTEND_DIST, "index.html")
    return jsonify({
        "message": "Flask API is running. Start Vite dev server on port 5173, or run pnpm build in frontend.",
        "api_health": "/api/health",
    })


if __name__ == "__main__":
    app.run(
        host=os.getenv("FLASK_HOST", "0.0.0.0"),
        port=int(os.getenv("FLASK_PORT", "5050")),
        debug=os.getenv("FLASK_DEBUG", "1") == "1",
    )
