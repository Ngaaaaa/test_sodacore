from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from error_reporter import build_error_row


def profile_tables(
    engine,
    adapter,
    schema: str | None,
    datasets: list[str],
    metadata_by_dataset: dict[str, list[dict[str, Any]]],
    error_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for dataset_name in datasets:
        table_ref = adapter.qualified_table_name(engine, dataset_name, schema)
        row_count = None

        try:
            with engine.connect() as conn:
                row_count = conn.execute(text(f"SELECT COUNT(*) FROM {table_ref}")).scalar_one()
        except Exception as exc:  # pragma: no cover - database specific
            print(f"[WARN] table profiler failed for '{dataset_name}': {exc}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "table_profile",
                        dataset_name=dataset_name,
                        error_message=str(exc),
                        exception=exc,
                        sql_excerpt=f"SELECT COUNT(*) FROM {table_ref}",
                    )
                )

        column_count = len(metadata_by_dataset.get(dataset_name, []))
        empty_flag = None if row_count is None else row_count == 0
        rows.append(
            {
                "dataset_name": dataset_name,
                "row_count": row_count,
                "column_count": column_count,
                "empty_flag": empty_flag,
                "profiled_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    return rows
