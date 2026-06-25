from __future__ import annotations

from typing import Any

from sqlalchemy import inspect


def _normalize_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return True
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def resolve_datasets(engine, schema: str | None, include: list[str], exclude: list[str]) -> list[str]:
    inspector = inspect(engine)
    all_tables = inspector.get_table_names(schema=schema)
    selected = include if include else all_tables
    excluded = set(exclude or [])
    resolved = [name for name in selected if name not in excluded]
    available = set(all_tables)
    return [name for name in resolved if name in available]


def collect_metadata(engine, schema: str | None, datasets: list[str]) -> list[dict[str, Any]]:
    inspector = inspect(engine)
    metadata_rows: list[dict[str, Any]] = []

    for dataset_name in datasets:
        try:
            columns = inspector.get_columns(dataset_name, schema=schema)
        except Exception as exc:  # pragma: no cover - depends on database
            print(f"[WARN] Cannot read columns for dataset '{dataset_name}': {exc}")
            continue

        for ordinal, column in enumerate(columns, start=1):
            metadata_rows.append(
                {
                    "dataset_name": dataset_name,
                    "column_name": column.get("name"),
                    "data_type": str(column.get("type")),
                    "nullable": _normalize_bool(column.get("nullable", True)),
                    "ordinal_position": ordinal,
                }
            )

    return metadata_rows


def metadata_index(metadata_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    indexed: dict[str, list[dict[str, Any]]] = {}
    for row in metadata_rows:
        indexed.setdefault(row["dataset_name"], []).append(row)
    return indexed