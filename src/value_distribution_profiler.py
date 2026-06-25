from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import text

from error_reporter import build_error_row


def profile_value_distribution(
    engine,
    adapter,
    schema: str | None,
    metadata_rows: list[dict[str, Any]],
    top_n: int,
    sample_enabled: bool,
    sample_row_limit: int,
    error_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    top_n = int(top_n) if top_n else 10
    if top_n <= 0:
        top_n = 10

    for meta in metadata_rows:
        dataset_name = meta["dataset_name"]
        column_name = meta["column_name"]
        qcol = adapter.quote_identifier(engine, column_name)
        from_clause = adapter.sampled_from_clause(
            engine,
            dataset_name,
            schema,
            sample_enabled,
            sample_row_limit,
        )

        try:
            query = text(f"SELECT {qcol} AS value FROM {from_clause} WHERE {qcol} IS NOT NULL")
            with engine.connect() as conn:
                frame = pd.read_sql_query(query, conn)
        except Exception as exc:  # pragma: no cover
            print(
                f"[WARN] value distribution failed for '{dataset_name}.{column_name}': {exc}"
            )
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "value_distribution_profile",
                        dataset_name=dataset_name,
                        column_name=column_name,
                        error_message=str(exc),
                        exception=exc,
                        sql_excerpt=(
                            f"SELECT {qcol} AS value FROM {from_clause} "
                            f"WHERE {qcol} IS NOT NULL"
                        ),
                    )
                )
            continue

        if "value" not in frame.columns or frame.empty:
            continue

        frequencies = frame["value"].value_counts(dropna=True).head(top_n)
        checked_count = int(frequencies.sum()) if not frequencies.empty else 0
        total_non_null = int(frame["value"].notna().sum())

        for rank, (value, frequency) in enumerate(frequencies.items(), start=1):
            frequency_percent = (frequency / total_non_null * 100) if total_non_null else 0.0
            rows.append(
                {
                    "dataset_name": dataset_name,
                    "column_name": column_name,
                    "value": value,
                    "frequency": int(frequency),
                    "frequency_percent": round(frequency_percent, 6),
                    "rank": rank,
                }
            )

    return rows
