from __future__ import annotations

import re
from typing import Any

from psycopg import sql

from db import assert_known_table, db_config, fetch_all, infer_ohlc_columns, list_tables

TIMEFRAME_RE = re.compile(r"^(?P<ticker>.+)_(?P<timeframe>\d+(?:min|day|hour|hr))$", re.I)


def parse_ohlc_table_name(table_name: str) -> dict[str, str]:
    match = TIMEFRAME_RE.match(table_name)
    if not match:
        return {"table_name": table_name, "ticker": table_name.upper(), "timeframe": "unknown"}

    return {
        "table_name": table_name,
        "ticker": match.group("ticker").upper(),
        "timeframe": match.group("timeframe").lower(),
    }


def list_ohlc_table_groups() -> dict[str, Any]:
    cfg = db_config()
    tables: list[dict[str, Any]] = []

    for row in list_tables():
        table_name = row.get("table_name", "")
        parsed = parse_ohlc_table_name(table_name)
        if parsed["timeframe"] == "unknown":
            continue
        parsed["schema"] = cfg["schema"]
        parsed["columns"] = row.get("columns", [])
        tables.append(parsed)

    counts: dict[str, int] = {}
    for table in tables:
        counts[table["timeframe"]] = counts.get(table["timeframe"], 0) + 1

    timeframes = [
        {"timeframe": timeframe, "count": count}
        for timeframe, count in sorted(counts.items(), key=lambda item: item[0])
    ]

    return {
        "schema": cfg["schema"],
        "tables": tables,
        "timeframes": timeframes,
        "count": len(tables),
    }


def _required_column(inferred: dict[str, str | None], key: str) -> str:
    value = inferred.get(key)
    if not value:
        raise ValueError(f"Could not infer required OHLC column: {key}")
    return value


def _first_matching_column(columns: list[dict[str, Any]], names: set[str]) -> str | None:
    for row in columns:
        column_name = row["column_name"]
        if column_name.lower() in names:
            return column_name
    return None


def interval_ohlc_rows(
    table_name: str,
    interval_minutes: int = 30,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 500,
    display_tz: str = "America/New_York",
) -> dict[str, Any]:
    cfg = db_config()
    table_name = table_name.strip()
    if not table_name:
        raise ValueError("Missing table name.")

    interval_minutes = max(1, min(int(interval_minutes or 30), 1440))
    limit = max(1, min(int(limit or 500), 5000))

    columns = assert_known_table(table_name)
    inferred = infer_ohlc_columns(columns)

    ts_col = _required_column(inferred, "timestamp")
    open_col = _required_column(inferred, "open")
    high_col = _required_column(inferred, "high")
    low_col = _required_column(inferred, "low")
    close_col = _required_column(inferred, "close")
    volume_col = inferred.get("volume")
    trades_col = _first_matching_column(columns, {"trades", "transactions", "n"})
    vwap_col = _first_matching_column(columns, {"vwap", "vw"})

    filters: list[Any] = []
    params: list[Any] = []

    if start_date:
        filters.append(sql.SQL("{ts} >= %s").format(ts=sql.Identifier(ts_col)))
        params.append(start_date)
    if end_date:
        filters.append(sql.SQL("{ts} < (%s::date + INTERVAL '1 day')").format(ts=sql.Identifier(ts_col)))
        params.append(end_date)

    where_sql = sql.SQL("")
    if filters:
        where_sql = sql.SQL("WHERE ") + sql.SQL(" AND ").join(filters)

    volume_expr = sql.SQL("0") if not volume_col else sql.Identifier(volume_col)
    trades_expr = sql.SQL("0") if not trades_col else sql.Identifier(trades_col)
    vwap_expr = sql.SQL("NULL") if not vwap_col else sql.Identifier(vwap_col)

    query = sql.SQL(
        """
        WITH raw AS (
            SELECT
                to_timestamp(
                    floor(extract(epoch from {ts}) / ({interval_minutes} * 60)) * ({interval_minutes} * 60)
                ) AS bucket_ts,
                {ts} AS source_ts,
                {open_col} AS open,
                {high_col} AS high,
                {low_col} AS low,
                {close_col} AS close,
                {volume_col} AS volume,
                {trades_col} AS trades,
                {vwap_col} AS vwap
            FROM {schema}.{table}
            {where_sql}
        ),
        agg AS (
            SELECT
                bucket_ts,
                max(high) AS high,
                min(low) AS low,
                sum(volume) AS volume,
                sum(trades) AS trades,
                avg(vwap) AS vwap,
                count(*) AS source_rows
            FROM raw
            GROUP BY bucket_ts
        ),
        opens AS (
            SELECT DISTINCT ON (bucket_ts)
                bucket_ts,
                open
            FROM raw
            ORDER BY bucket_ts, source_ts ASC
        ),
        closes AS (
            SELECT DISTINCT ON (bucket_ts)
                bucket_ts,
                close
            FROM raw
            ORDER BY bucket_ts, source_ts DESC
        )
        SELECT
            agg.bucket_ts AS timestamp,
            agg.bucket_ts AS ts,
            to_char(agg.bucket_ts AT TIME ZONE {display_tz}, 'YYYY-MM-DD HH12:MI AM') AS human_time,
            to_char(agg.bucket_ts AT TIME ZONE {display_tz}, 'YYYY-MM-DD HH12:MI AM') AS "humanTime",
            opens.open AS open,
            agg.high AS high,
            agg.low AS low,
            closes.close AS close,
            agg.volume AS volume,
            agg.trades AS trades,
            agg.vwap AS vwap,
            agg.source_rows AS "sourceRows"
        FROM agg
        JOIN opens USING (bucket_ts)
        JOIN closes USING (bucket_ts)
        ORDER BY agg.bucket_ts DESC
        LIMIT {limit}
        """
    ).format(
        ts=sql.Identifier(ts_col),
        interval_minutes=sql.Literal(interval_minutes),
        open_col=sql.Identifier(open_col),
        high_col=sql.Identifier(high_col),
        low_col=sql.Identifier(low_col),
        close_col=sql.Identifier(close_col),
        volume_col=volume_expr,
        trades_col=trades_expr,
        vwap_col=vwap_expr,
        schema=sql.Identifier(cfg["schema"]),
        table=sql.Identifier(table_name),
        where_sql=where_sql,
        display_tz=sql.Literal(display_tz),
        limit=sql.Literal(limit),
    )

    rows = fetch_all(query, tuple(params))
    parsed = parse_ohlc_table_name(table_name)
    for row in rows:
        row["ticker"] = parsed["ticker"]
        row["table"] = table_name
        row["table_name"] = table_name

    return {
        "schema": cfg["schema"],
        "table": table_name,
        "table_name": table_name,
        "ticker": parsed["ticker"],
        "timeframe": parsed["timeframe"],
        "interval_minutes": interval_minutes,
        "display_tz": display_tz,
        "rows": rows,
        "count": len(rows),
        "columns": inferred,
    }
