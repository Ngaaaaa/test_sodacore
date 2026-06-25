from __future__ import annotations

import ast
from collections import defaultdict
from typing import Any

import yaml


def _parse_validity_block(suggestion: str) -> tuple[str, str, Any]:
    lines = [line for line in suggestion.splitlines() if line.strip()]
    first = lines[0].strip()
    key = first[:-1] if first.endswith(":") else first
    if len(lines) < 2:
        return key, "", None
    second = lines[1].strip()
    if ":" not in second:
        return key, "", None
    option_key, option_val = second.split(":", 1)
    option_key = option_key.strip()
    option_val = option_val.strip()

    if option_key == "valid values":
        try:
            parsed_val = ast.literal_eval(option_val)
        except Exception:
            parsed_val = option_val
        return key, option_key, parsed_val

    if option_key == "valid regex":
        stripped = option_val.strip()
        if stripped.startswith("'") and stripped.endswith("'"):
            stripped = stripped[1:-1]
        return key, option_key, stripped

    return key, option_key, option_val


def _parse_failed_rows_block(suggestion: str) -> dict[str, Any]:
    lines = suggestion.splitlines()
    name = ""
    query_lines: list[str] = []
    capture_query = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("name:"):
            name = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("fail query:"):
            capture_query = True
        elif capture_query:
            if line.startswith("    "):
                query_lines.append(line[4:])
            elif line.startswith("  "):
                query_lines.append(line[2:])
            elif stripped:
                query_lines.append(stripped)

    return {
        "failed rows": {
            "name": name,
            "fail query": "\n".join(query_lines).rstrip(),
        }
    }


def build_checks_document(rule_candidates: list[dict[str, Any]]) -> dict[str, list[Any]]:
    checks_by_dataset: dict[str, list[Any]] = defaultdict(list)

    for candidate in rule_candidates:
        dataset = candidate.get("dataset_name") or "unknown_dataset"
        rule_type = candidate.get("rule_type")
        suggestion = (candidate.get("suggested_sodacl") or "").strip()

        if not suggestion:
            continue

        if rule_type in {"table_not_empty", "completeness", "uniqueness"}:
            checks_by_dataset[dataset].append(suggestion)
            continue

        if rule_type == "range_check":
            for line in suggestion.splitlines():
                stripped = line.strip()
                if stripped:
                    checks_by_dataset[dataset].append(stripped)
            continue

        if rule_type in {"validity_values", "validity_regex"}:
            check_expr, option_key, option_value = _parse_validity_block(suggestion)
            if option_key:
                checks_by_dataset[dataset].append({check_expr: {option_key: option_value}})
            else:
                checks_by_dataset[dataset].append(check_expr)
            continue

        if rule_type in {"relationship_check", "business_logic"}:
            checks_by_dataset[dataset].append(_parse_failed_rows_block(suggestion))
            continue

        checks_by_dataset[dataset].append(suggestion)

    document: dict[str, list[Any]] = {}
    for dataset, checks in sorted(checks_by_dataset.items()):
        document[f"checks for {dataset}"] = checks
    return document


def write_checks_yaml(rule_candidates: list[dict[str, Any]], output_path: str) -> None:
    document = build_checks_document(rule_candidates)
    with open(output_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(document, f, sort_keys=False, allow_unicode=True)