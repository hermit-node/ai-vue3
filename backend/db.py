from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator

from psycopg import OperationalError, sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_POOL: ConnectionPool | None = None


def db_config() -> dict[str, Any]:
    return {
        "enabled": os.getenv("DB_ENABLED", "1") == "1",
        "host": os.getenv("DB_HOST", "").strip(),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "").strip(),
        "user": os.getenv("DB_USER", "").strip(),
        "password_set": bool(os.getenv("DB_PASSWORD", "")),
        "schema": os.getenv("DB_SCHEMA", "public").strip() or "public",
        "stock_table": os.getenv("DB_STOCK_TABLE", "intraday_ohlc").strip() or "intraday_ohlc",
        "sslmode": os.getenv("DB_SSLMODE", "prefer").strip() or "prefer",
        "pool_max_size": int(os.getenv("DB_POOL_MAX_SIZE", "4")),
    }


def db_public_config() -> dict[str, Any]:
    cfg = db_config()
    return {key: value for key, value in cfg.items() if key != "password"}


def db_is_configured() -> bool:
    cfg = db_config()
    return bool(cfg["enabled"] and cfg["host"] and cfg["dbname"] and cfg["user"])


def _conninfo() -> str:
    cfg = db_config()
    kwargs: dict[str, Any] = {
        "host": cfg["host"],
        "port": cfg["port"],
        "dbname": cfg["dbname"],
        "user": cfg["user"],
        "sslmode": cfg["sslmode"],
    }
    password = os.getenv("DB_PASSWORD", "")
    if password:
        kwargs["password"] = password
    return make_conninfo("", **kwargs)


def get_pool() -> ConnectionPool:
    global _POOL
    if not db_is_configured():
        raise RuntimeError("PostgreSQL is not configured. Set DB_HOST, DB_NAME, DB_USER, and DB_PASSWORD in backend/.env.")
    if _POOL is None:
        cfg = db_config()
        _POOL = ConnectionPool(
            conninfo=_conninfo(),
            min_size=0,
            max_size=cfg["pool_max_size"],
            kwargs={"row_factory": dict_row},
            open=False,
        )
        _POOL.open()
    return _POOL


@contextmanager
def db_connection() -> Iterator[Any]:
    pool = get_pool()
    with pool.connection() as conn:
        schema = db_config()["schema"]
        with conn.cursor() as cur:
            # Safe identifier formatting keeps the configured schema from being SQL-injected.
            cur.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
        yield conn


def fetch_one(query: Any, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchone()


def fetch_all(query: Any, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return list(cur.fetchall())


def check_db() -> dict[str, Any]:
    cfg = db_config()
    result: dict[str, Any] = {"ok": False, "configured": db_is_configured(), "config": db_public_config()}
    if not cfg["enabled"]:
        result["error"] = "DB_ENABLED is not 1."
        return result
    if not db_is_configured():
        result["error"] = "Missing DB_HOST, DB_NAME, or DB_USER in backend/.env."
        return result
    try:
        row = fetch_one(
            """
            SELECT
              current_database() AS database,
              current_user AS user,
              current_schema() AS current_schema,
              inet_server_addr()::text AS server_addr,
              inet_server_port() AS server_port,
              version() AS version,
              to_regnamespace(%s) IS NOT NULL AS schema_exists
            """,
            (cfg["schema"],),
        )
        result.update({"ok": True, "db": row})
        return result
    except OperationalError as exc:
        result["error"] = str(exc)
        return result
    except Exception as exc:  # Keep the UI useful even when the schema/table is wrong.
        result["error"] = str(exc)
        return result


def list_tables() -> list[dict[str, Any]]:
    cfg = db_config()
    tables = fetch_all(
        """
        SELECT
          table_name,
          table_type
        FROM information_schema.tables
        WHERE table_schema = %s
        ORDER BY table_name
        """,
        (cfg["schema"],),
    )

    for table in tables:
        table["columns"] = fetch_all(
            """
            SELECT column_name, data_type, ordinal_position
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (cfg["schema"], table["table_name"]),
        )
    return tables


def get_table_columns(table_name: str) -> list[dict[str, Any]]:
    cfg = db_config()
    return fetch_all(
        """
        SELECT column_name, data_type, ordinal_position
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position
        """,
        (cfg["schema"], table_name),
    )


def assert_known_table(table_name: str) -> list[dict[str, Any]]:
    columns = get_table_columns(table_name)
    if not columns:
        raise ValueError(f"Table '{db_config()['schema']}.{table_name}' was not found or has no visible columns.")
    return columns


def pick_column(columns: list[dict[str, Any]], candidates: list[str]) -> str | None:
    original_by_lower = {row["column_name"].lower(): row["column_name"] for row in columns}
    for candidate in candidates:
        if candidate.lower() in original_by_lower:
            return original_by_lower[candidate.lower()]
    return None


def infer_ohlc_columns(columns: list[dict[str, Any]]) -> dict[str, str | None]:
    return {
        "ticker": pick_column(columns, ["ticker", "symbol", "asset", "underlying"]),
        "timestamp": pick_column(columns, ["timestamp", "datetime", "date_time", "time", "ts", "date", "sip_timestamp", "window_start"]),
        "open": pick_column(columns, ["open", "o"]),
        "high": pick_column(columns, ["high", "h"]),
        "low": pick_column(columns, ["low", "l"]),
        "close": pick_column(columns, ["close", "c", "adj_close", "price"]),
        "volume": pick_column(columns, ["volume", "v", "vol"]),
        "change_pct": pick_column(columns, ["change_pct", "change_percent", "pct_change", "percent_change"]),
        "name": pick_column(columns, ["name", "company_name", "description"]),
        "sector": pick_column(columns, ["sector", "industry", "category"]),
    }


def stock_screener_rows(table_name: str, search: str = "", limit: int = 250) -> dict[str, Any]:
    cfg = db_config()
    table_name = table_name or cfg["stock_table"]
    columns = assert_known_table(table_name)
    inferred = infer_ohlc_columns(columns)

    ticker_col = inferred["ticker"]
    timestamp_col = inferred["timestamp"]
    close_col = inferred["close"]
    open_col = inferred["open"]
    volume_col = inferred["volume"]
    name_col = inferred["name"]
    sector_col = inferred["sector"]
    change_col = inferred["change_pct"]

    selectable = [col for col in [ticker_col, timestamp_col, open_col, close_col, volume_col, name_col, sector_col, change_col] if col]
    if not selectable:
        selectable = [row["column_name"] for row in columns[:8]]

    select_sql = sql.SQL(", ").join(sql.Identifier(col) for col in dict.fromkeys(selectable))
    schema_ident = sql.Identifier(cfg["schema"])
    table_ident = sql.Identifier(table_name)
    params: list[Any] = []

    if ticker_col and timestamp_col:
        where_sql = sql.SQL("")
        if search:
            where_sql = sql.SQL("WHERE {} ILIKE %s").format(sql.Identifier(ticker_col))
            params.append(f"%{search}%")
        query = sql.SQL(
            """
            SELECT DISTINCT ON ({ticker}) {select_sql}
            FROM {schema}.{table}
            {where_sql}
            ORDER BY {ticker}, {timestamp} DESC
            LIMIT %s
            """
        ).format(
            ticker=sql.Identifier(ticker_col),
            select_sql=select_sql,
            schema=schema_ident,
            table=table_ident,
            where_sql=where_sql,
            timestamp=sql.Identifier(timestamp_col),
        )
    elif timestamp_col:
        query = sql.SQL(
            """
            SELECT {select_sql}
            FROM {schema}.{table}
            ORDER BY {timestamp} DESC
            LIMIT %s
            """
        ).format(select_sql=select_sql, schema=schema_ident, table=table_ident, timestamp=sql.Identifier(timestamp_col))
    else:
        query = sql.SQL("SELECT {select_sql} FROM {schema}.{table} LIMIT %s").format(
            select_sql=select_sql,
            schema=schema_ident,
            table=table_ident,
        )

    params.append(max(1, min(limit, 1000)))
    raw_rows = fetch_all(query, tuple(params))

    rows = []
    for index, raw in enumerate(raw_rows, start=1):
        ticker = raw.get(ticker_col) if ticker_col else f"ROW-{index}"
        open_value = raw.get(open_col) if open_col else None
        close_value = raw.get(close_col) if close_col else None
        change_pct = raw.get(change_col) if change_col else None
        if change_pct is None and open_value not in (None, 0) and close_value is not None:
            try:
                change_pct = ((float(close_value) - float(open_value)) / float(open_value)) * 100
            except Exception:
                change_pct = 0
        rows.append(
            {
                "ticker": str(ticker),
                "name": str(raw.get(name_col) or ticker),
                "sector": str(raw.get(sector_col) or "DB"),
                "price": float(close_value or 0),
                "changePct": float(change_pct or 0),
                "relativeStrength": 50,
                "volumeRank": 0,
                "volume": int(raw.get(volume_col) or 0) if volume_col else None,
                "timestamp": str(raw.get(timestamp_col) or "") if timestamp_col else "",
                "raw": raw,
            }
        )

    # Light UI ranking only. Real RS can replace this later with your own formula.
    sorted_changes = sorted(row["changePct"] for row in rows)
    if sorted_changes:
        for row in rows:
            rank = sorted_changes.index(row["changePct"])
            row["relativeStrength"] = round(100 * rank / max(1, len(sorted_changes) - 1))

    return {"rows": rows, "count": len(rows), "table": table_name, "schema": cfg["schema"], "columns": inferred}


def latest_ohlc_rows(table_name: str, ticker: str = "", limit: int = 500) -> dict[str, Any]:
    cfg = db_config()
    table_name = table_name or cfg["stock_table"]
    columns = assert_known_table(table_name)
    inferred = infer_ohlc_columns(columns)
    ticker_col = inferred["ticker"]
    timestamp_col = inferred["timestamp"]
    selected_cols = [row["column_name"] for row in columns[:16]]
    select_sql = sql.SQL(", ").join(sql.Identifier(col) for col in selected_cols)

    params: list[Any] = []
    where_sql = sql.SQL("")
    if ticker and ticker_col:
        where_sql = sql.SQL("WHERE {} = %s").format(sql.Identifier(ticker_col))
        params.append(ticker)

    if timestamp_col:
        query = sql.SQL("SELECT {cols} FROM {schema}.{table} {where_sql} ORDER BY {ts} DESC LIMIT %s").format(
            cols=select_sql,
            schema=sql.Identifier(cfg["schema"]),
            table=sql.Identifier(table_name),
            where_sql=where_sql,
            ts=sql.Identifier(timestamp_col),
        )
    else:
        query = sql.SQL("SELECT {cols} FROM {schema}.{table} {where_sql} LIMIT %s").format(
            cols=select_sql,
            schema=sql.Identifier(cfg["schema"]),
            table=sql.Identifier(table_name),
            where_sql=where_sql,
        )
    params.append(max(1, min(limit, 5000)))
    rows = fetch_all(query, tuple(params))
    return {"rows": rows, "count": len(rows), "table": table_name, "schema": cfg["schema"], "columns": inferred}
