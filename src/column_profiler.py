from __future__ import annotations

from typing import Any

from sqlalchemy import text

from error_reporter import build_error_row


NUMERIC_MARKERS = {
    "int",
    "integer",
    "bigint",
    "smallint",
    "decimal",
    "numeric",
    "number",
    "float",
    "double",
    "real",
}
TEXT_MARKERS = {"char", "text", "clob", "string", "varchar", "nchar", "nvarchar"}
DATETIME_MARKERS = {"date", "time", "timestamp", "datetime"}


def _is_type(data_type: str, markers: set[str]) -> bool:
    value = (data_type or "").lower()
    return any(marker in value for marker in markers)


def profile_columns(
    engine,
    adapter,
    schema: str | None,
    metadata_rows: list[dict[str, Any]],
    sample_enabled: bool,
    sample_row_limit: int,
    error_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    profiled: list[dict[str, Any]] = []

    for column_meta in metadata_rows:
        dataset_name = column_meta["dataset_name"]
        column_name = column_meta["column_name"]
        data_type = str(column_meta.get("data_type", ""))

        qcol = adapter.quote_identifier(engine, column_name)
        from_clause = adapter.sampled_from_clause(
            engine,
            dataset_name,
            schema,
            sample_enabled,
            sample_row_limit,
        )

        row_count = 0
        null_count = 0
        distinct_count = 0
        min_value = None
        max_value = None
        avg_value = None
        min_length = None
        max_length = None
        avg_length = None

        is_numeric = _is_type(data_type, NUMERIC_MARKERS)
        is_text = _is_type(data_type, TEXT_MARKERS)
        is_datetime = _is_type(data_type, DATETIME_MARKERS)

        try:
            with engine.connect() as conn:
                base_sql = text(
                    f"""
                    SELECT
                        COUNT(*) AS row_count,
                        SUM(CASE WHEN {qcol} IS NULL THEN 1 ELSE 0 END) AS null_count,
                        COUNT(DISTINCT {qcol}) AS distinct_count
                    FROM {from_clause}
                    """
                )
                base_row = conn.execute(base_sql).mappings().one()
                row_count = int(base_row["row_count"] or 0)
                null_count = int(base_row["null_count"] or 0)
                distinct_count = int(base_row["distinct_count"] or 0)

                if is_numeric:
                    numeric_sql = text(
                        f"""
                        SELECT MIN({qcol}) AS min_value, MAX({qcol}) AS max_value, AVG({qcol}) AS avg_value
                        FROM {from_clause}
                        WHERE {qcol} IS NOT NULL
                        """
                    )
                    num_row = conn.execute(numeric_sql).mappings().one()
                    min_value = num_row["min_value"]
                    max_value = num_row["max_value"]
                    avg_value = num_row["avg_value"]
                elif is_text:
                    length_expr = adapter.length_expression(qcol)
                    length_sql = text(
                        f"""
                        SELECT
                            MIN({length_expr}) AS min_length,
                            MAX({length_expr}) AS max_length,
                            AVG({length_expr}) AS avg_length
                        FROM {from_clause}
                        WHERE {qcol} IS NOT NULL
                        """
                    )
                    len_row = conn.execute(length_sql).mappings().one()
                    min_length = len_row["min_length"]
                    max_length = len_row["max_length"]
                    avg_length = len_row["avg_length"]
                elif is_datetime:
                    date_sql = text(
                        f"""
                        SELECT MIN({qcol}) AS min_value, MAX({qcol}) AS max_value
                        FROM {from_clause}
                        WHERE {qcol} IS NOT NULL
                        """
                    )
                    date_row = conn.execute(date_sql).mappings().one()
                    min_value = date_row["min_value"]
                    max_value = date_row["max_value"]
        except Exception as exc:  # pragma: no cover - depends on source table state
            print(
                f"[WARN] column profiler failed for '{dataset_name}.{column_name}': {exc}"
            )
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "column_profile",
                        dataset_name=dataset_name,
                        column_name=column_name,
                        error_message=str(exc),
                        exception=exc,
                        sql_excerpt=(
                            f"SELECT COUNT(*), NULL/DISTINCT stats FROM {from_clause} "
                            f"for column {qcol}"
                        ),
                    )
                )

        non_null_count = max(row_count - null_count, 0)
        distinct_percent = (distinct_count / non_null_count * 100) if non_null_count else 0.0
        null_percent = (null_count / row_count * 100) if row_count else 0.0
        duplicate_count = max(non_null_count - distinct_count, 0)

        profiled.append(
            {
                "dataset_name": dataset_name,
                "column_name": column_name,
                "data_type": data_type,
                "row_count": row_count,
                "null_count": null_count,
                "null_percent": round(null_percent, 6),
                "non_null_count": non_null_count,
                "distinct_count": distinct_count,
                "distinct_percent": round(distinct_percent, 6),
                "duplicate_count": duplicate_count,
                "min_value": min_value,
                "max_value": max_value,
                "avg_value": avg_value,
                "min_length": min_length,
                "max_length": max_length,
                "avg_length": avg_length,
                "is_numeric": is_numeric,
                "is_text": is_text,
                "is_datetime": is_datetime,
            }
        )

    return profiled
