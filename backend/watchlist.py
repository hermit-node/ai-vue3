from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WATCHLIST_PATH = Path(os.getenv("WATCHLIST_PATH", Path(__file__).resolve().parent / "data" / "watchlist.json"))
SYMBOL_RE = re.compile(r"^[A-Z0-9.=-]{1,20}$")


def _clean_symbol(symbol: str) -> str:
    cleaned = symbol.strip().upper().replace("/", "-")
    if not SYMBOL_RE.match(cleaned):
        raise ValueError(f"Invalid ticker symbol: {symbol!r}")
    return cleaned


def get_watchlist_symbols() -> list[str]:
    if not WATCHLIST_PATH.exists():
        return ["SPY", "QQQ", "IWM", "DIA"]
    try:
        data = json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    symbols = []
    for item in data:
        try:
            symbol = _clean_symbol(str(item))
        except ValueError:
            continue
        if symbol not in symbols:
            symbols.append(symbol)
    return symbols


def save_watchlist_symbols(symbols: list[str]) -> list[str]:
    cleaned: list[str] = []
    for symbol in symbols:
        clean = _clean_symbol(symbol)
        if clean not in cleaned:
            cleaned.append(clean)
    WATCHLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    WATCHLIST_PATH.write_text(json.dumps(cleaned, indent=2), encoding="utf-8")
    return cleaned


def add_watchlist_symbol(symbol: str) -> list[str]:
    symbols = get_watchlist_symbols()
    clean = _clean_symbol(symbol)
    if clean not in symbols:
        symbols.append(clean)
    return save_watchlist_symbols(symbols)


def remove_watchlist_symbol(symbol: str) -> list[str]:
    clean = _clean_symbol(symbol)
    return save_watchlist_symbols([item for item in get_watchlist_symbols() if item != clean])


def _safe_float(value: Any) -> float | None:
    try:
        number = float(value)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _quote_from_history(symbol: str) -> dict[str, Any]:
    # yfinance is imported lazily so the rest of the backend still starts even if
    # the dependency has not been installed yet.
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    history = ticker.history(period="10d", interval="1d", prepost=False, auto_adjust=False)
    if history.empty:
        raise ValueError(f"No daily RTH history returned for {symbol}.")

    history = history.dropna(how="all")
    last = history.iloc[-1]
    prev = history.iloc[-2] if len(history) > 1 else None
    last_index = history.index[-1]

    close = _safe_float(last.get("Close"))
    open_value = _safe_float(last.get("Open"))
    high = _safe_float(last.get("High"))
    low = _safe_float(last.get("Low"))
    volume = _safe_float(last.get("Volume"))
    previous_close = _safe_float(prev.get("Close")) if prev is not None else None
    change = close - previous_close if close is not None and previous_close not in (None, 0) else None
    change_pct = (change / previous_close) * 100 if change is not None and previous_close not in (None, 0) else None

    return {
        "symbol": symbol,
        "date": str(getattr(last_index, "date", lambda: last_index)()),
        "time": str(last_index),
        "open": open_value,
        "high": high,
        "low": low,
        "close": close,
        "lastRthClose": close,
        "previousClose": previous_close,
        "change": change,
        "changePct": change_pct,
        "volume": int(volume) if volume is not None else None,
        "source": "yfinance daily history, prepost=False",
    }


def yfinance_watchlist_quotes(symbols: list[str] | None = None) -> dict[str, Any]:
    symbols = symbols or get_watchlist_symbols()
    rows = []
    errors = []

    for symbol in symbols:
        clean = _clean_symbol(symbol)
        try:
            rows.append(_quote_from_history(clean))
        except Exception as exc:
            errors.append({"symbol": clean, "error": str(exc)})

    return {
        "symbols": symbols,
        "rows": rows,
        "errors": errors,
        "count": len(rows),
        "time_utc": datetime.now(timezone.utc).isoformat(),
    }
