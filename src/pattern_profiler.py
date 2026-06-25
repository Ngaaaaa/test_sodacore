from __future__ import annotations

import re
from typing import Any

import pandas as pd
from sqlalchemy import text

from error_reporter import build_error_row


def profile_patterns(
    engine,
    adapter,
    schema: str | None,
    regex_candidates: list[dict[str, Any]],
    metadata_set: set[tuple[str, str]],
    sample_enabled: bool,
    sample_row_limit: int,
    error_rows: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for candidate in regex_candidates:
        dataset_name = candidate.get("dataset")
        column_name = candidate.get("column")
        pattern_name = candidate.get("pattern_name", "custom")
        pattern = candidate.get("pattern")

        if not dataset_name or not column_name or not pattern:
            print(f"[WARN] invalid regex candidate config: {candidate}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "pattern_profile_config",
                        dataset_name=dataset_name,
                        column_name=column_name,
                        error_type="InvalidConfig",
                        error_message=f"Invalid regex candidate config: {candidate}",
                    )
                )
            continue

        if (dataset_name, column_name) not in metadata_set:
            print(
                f"[WARN] regex candidate refers to missing dataset/column: "
                f"{dataset_name}.{column_name}"
            )
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "pattern_profile_config",
                        dataset_name=dataset_name,
                        column_name=column_name,
                        error_type="MissingDatasetOrColumn",
                        error_message=(
                            "Regex candidate refers to missing dataset/column"
                        ),
                    )
                )
            rows.append(
                {
                    "dataset_name": dataset_name,
                    "column_name": column_name,
                    "pattern_name": pattern_name,
                    "pattern": pattern,
                    "checked_count": 0,
                    "invalid_pattern_count": 0,
                    "invalid_pattern_percent": 0.0,
                    "example_invalid_values": "",
                }
            )
            continue

        qcol = adapter.quote_identifier(engine, column_name)
        from_clause = adapter.sampled_from_clause(
            engine,
            dataset_name,
            schema,
            sample_enabled,
            sample_row_limit,
        )

        values: list[Any] = []
        try:
            query = text(f"SELECT {qcol} AS value FROM {from_clause} WHERE {qcol} IS NOT NULL")
            with engine.connect() as conn:
                frame = pd.read_sql_query(query, conn)
            values = frame["value"].tolist() if "value" in frame.columns else []
        except Exception as exc:  # pragma: no cover - db dependent
            print(f"[WARN] pattern profiling failed for {dataset_name}.{column_name}: {exc}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "pattern_profile",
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

        checked_count = len(values)
        invalid_values: list[str] = []

        try:
            regex = re.compile(pattern)
            for value in values:
                if not regex.fullmatch(str(value)):
                    invalid_values.append(str(value))
        except re.error as exc:
            print(f"[WARN] invalid regex '{pattern}' in config: {exc}")
            if error_rows is not None:
                error_rows.append(
                    build_error_row(
                        "pattern_profile_config",
                        dataset_name=dataset_name,
                        column_name=column_name,
                        error_message=str(exc),
                        error_type="InvalidRegex",
                        exception=exc,
                        sql_excerpt=pattern,
                    )
                )
            invalid_values = [str(v) for v in values]

        invalid_count = len(invalid_values)
        invalid_percent = (invalid_count / checked_count * 100) if checked_count else 0.0
        examples = " | ".join(list(dict.fromkeys(invalid_values))[:5])

        rows.append(
            {
                "dataset_name": dataset_name,
                "column_name": column_name,
                "pattern_name": pattern_name,
                "pattern": pattern,
                "checked_count": checked_count,
                "invalid_pattern_count": invalid_count,
                "invalid_pattern_percent": round(invalid_percent, 6),
                "example_invalid_values": examples,
            }
        )

    return rows
