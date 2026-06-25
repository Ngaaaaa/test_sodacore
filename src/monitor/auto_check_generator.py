from __future__ import annotations

import pandas as pd
from pathlib import Path
from typing import Any


def _check_id(dataset: str, column: str, rule_type: str) -> str:
    return f"{dataset}__{column}__{rule_type}".lower()


def generate_checks_from_profile(column_profile_path: str | Path) -> list[dict[str, Any]]:
    """
    Đọc column_profile.csv và tự sinh danh sách SQL checks.
    Không cần viết tay gì thêm cho database mới.
    """
    df = pd.read_csv(column_profile_path)
    checks: list[dict[str, Any]] = []

    for _, row in df.iterrows():
        dataset = str(row["dataset_name"])
        column = str(row["column_name"])
        null_percent = float(row["null_percent"] or 0)
        distinct_percent = float(row["distinct_percent"] or 0)
        is_numeric = str(row["is_numeric"]).lower() == "true"
        is_text = str(row["is_text"]).lower() == "true"
        min_value = row["min_value"]
        max_value = row["max_value"]
        min_length = row["min_length"]
        max_length = row["max_length"]
        row_count = int(row["row_count"] or 0)

        if row_count == 0:
            continue

        # NOT NULL — null_percent == 0 lúc baseline → từ đây không được có null
        if null_percent == 0.0:
            checks.append({
                "check_id": _check_id(dataset, column, "not_null"),
                "dataset": dataset,
                "column": column,
                "rule_type": "not_null",
                "sql": f"SELECT * FROM {dataset} WHERE {column} IS NULL",
                "description": f"{column} không được null",
                "severity": "error",
            })

        # UNIQUE — distinct_percent == 100 lúc baseline → từ đây không được duplicate
        if distinct_percent == 100.0:
            checks.append({
                "check_id": _check_id(dataset, column, "unique"),
                "dataset": dataset,
                "column": column,
                "rule_type": "unique",
                "sql": (
                    f"SELECT {column}, COUNT(*) AS duplicate_count "
                    f"FROM {dataset} "
                    f"GROUP BY {column} "
                    f"HAVING COUNT(*) > 1"
                ),
                "description": f"{column} phải unique",
                "severity": "error",
            })

        # RANGE — numeric: dùng min/max lúc baseline làm ngưỡng
        if is_numeric and pd.notna(min_value) and pd.notna(max_value):
            checks.append({
                "check_id": _check_id(dataset, column, "range"),
                "dataset": dataset,
                "column": column,
                "rule_type": "range",
                "sql": (
                    f"SELECT * FROM {dataset} "
                    f"WHERE {column} IS NOT NULL "
                    f"AND ({column} < {min_value} OR {column} > {max_value})"
                ),
                "description": f"{column} phải trong khoảng [{min_value}, {max_value}]",
                "severity": "warn",
            })

        # FIXED LENGTH — text: min_length == max_length → độ dài cố định
        if is_text and pd.notna(min_length) and pd.notna(max_length):
            if float(min_length) == float(max_length):
                length = int(float(min_length))
                checks.append({
                    "check_id": _check_id(dataset, column, "fixed_length"),
                    "dataset": dataset,
                    "column": column,
                    "rule_type": "fixed_length",
                    "sql": (
                        f"SELECT * FROM {dataset} "
                        f"WHERE {column} IS NOT NULL "
                        f"AND LENGTH({column}) != {length}"
                    ),
                    "description": f"{column} phải có độ dài cố định = {length}",
                    "severity": "warn",
                })

    return checks
