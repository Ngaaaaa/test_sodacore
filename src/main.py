from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

from adapters import get_adapter
from column_profiler import profile_columns
from config_loader import load_config
from error_reporter import ERROR_REPORT_COLUMNS
from logic_profiler import profile_business_logic
from metadata_collector import collect_metadata, metadata_index, resolve_datasets
from pattern_profiler import profile_patterns
from relationship_profiler import profile_relationships
from rule_candidate_builder import build_rule_candidates
from sodacl_generator import write_checks_yaml
from table_profiler import profile_tables
from value_distribution_profiler import profile_value_distribution


METADATA_COLUMNS = [
    "dataset_name",
    "column_name",
    "data_type",
    "nullable",
    "ordinal_position",
]
TABLE_PROFILE_COLUMNS = [
    "dataset_name",
    "row_count",
    "column_count",
    "empty_flag",
    "profiled_at",
]
COLUMN_PROFILE_COLUMNS = [
    "dataset_name",
    "column_name",
    "data_type",
    "row_count",
    "null_count",
    "null_percent",
    "non_null_count",
    "distinct_count",
    "distinct_percent",
    "duplicate_count",
    "min_value",
    "max_value",
    "avg_value",
    "min_length",
    "max_length",
    "avg_length",
    "is_numeric",
    "is_text",
    "is_datetime",
]
PATTERN_PROFILE_COLUMNS = [
    "dataset_name",
    "column_name",
    "pattern_name",
    "pattern",
    "checked_count",
    "invalid_pattern_count",
    "invalid_pattern_percent",
    "example_invalid_values",
]
VALUE_DISTRIBUTION_COLUMNS = [
    "dataset_name",
    "column_name",
    "value",
    "frequency",
    "frequency_percent",
    "rank",
]
RELATIONSHIP_PROFILE_COLUMNS = [
    "relationship_id",
    "child_dataset",
    "child_column",
    "parent_dataset",
    "parent_column",
    "orphan_count",
    "orphan_percent",
    "example_orphan_values",
]
BUSINESS_LOGIC_COLUMNS = [
    "rule_id",
    "dataset",
    "description",
    "severity",
    "failed_count",
    "status",
    "error_message",
]
RULE_CANDIDATE_COLUMNS = [
    "dataset_name",
    "column_name",
    "rule_type",
    "suggested_sodacl",
    "reason",
    "confidence",
    "source_profile_file",
    "review_status",
]


def _write_csv(rows: list[dict[str, Any]], columns: list[str], output_path: Path) -> None:
    frame = pd.DataFrame(rows)
    if frame.empty:
        frame = pd.DataFrame(columns=columns)
    frame = frame.reindex(columns=columns)
    frame.to_csv(output_path, index=False)


def _make_run_output_dir(base_dir: Path, run_token: str) -> Path:
    path = base_dir / f"run_{run_token}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _resolve_artifact_paths(config: dict[str, Any]) -> tuple[Path, Path, Path, Path]:
    paths_cfg = config.get("artifact_paths", {})
    profiling_dir = Path(paths_cfg.get("profiling_dir", "output/data_profiling"))
    rule_suggestion_dir = Path(paths_cfg.get("rule_suggestion_dir", "output/rule_suggestions"))
    soda_dir = Path(paths_cfg.get("soda_dir", "soda"))
    approved_checks_file = Path(
        paths_cfg.get("approved_checks_file", str(soda_dir / "checks_approved.yml"))
    )
    if not approved_checks_file.is_absolute():
        approved_checks_file = Path(approved_checks_file)
    return profiling_dir, rule_suggestion_dir, soda_dir, approved_checks_file


def _ensure_approved_checks_file(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    template = (
        "# Reviewed checks for official Soda Core scan\n"
        "# Copy from checks_suggested.yml and keep only approved rules\n"
        "{}\n"
    )
    path.write_text(template, encoding="utf-8")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generic data profiling for Soda Core")
    parser.add_argument(
        "--config",
        required=True,
        help="Path to profiling config YAML file",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    load_dotenv()

    print("[INFO] Loading profiling configuration...")
    config = load_config(args.config)
    data_source = config["data_source"]
    schema = data_source.get("schema") or None

    print("[INFO] Creating database engine...")
    try:
        engine = create_engine(data_source["database_url"])
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        raise RuntimeError(f"Database connection failed: {exc}") from exc

    adapter = get_adapter(data_source.get("type"))

    scope = config.get("profiling_scope", {})
    include_datasets = scope.get("include_datasets", [])
    exclude_datasets = scope.get("exclude_datasets", [])
    sample_cfg = scope.get("sample", {})
    sample_enabled = bool(sample_cfg.get("enabled", False))
    sample_row_limit = int(sample_cfg.get("row_limit", 100000))

    print("[INFO] Resolving profiling datasets...")
    datasets = resolve_datasets(engine, schema, include_datasets, exclude_datasets)
    print(f"[INFO] Datasets selected: {len(datasets)}")

    profiling_dir, rule_suggestion_dir, soda_dir, approved_checks_file = _resolve_artifact_paths(config)
    profiling_dir.mkdir(parents=True, exist_ok=True)
    rule_suggestion_dir.mkdir(parents=True, exist_ok=True)
    soda_dir.mkdir(parents=True, exist_ok=True)
    _ensure_approved_checks_file(approved_checks_file)
    run_token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    run_profiling_dir = _make_run_output_dir(profiling_dir, run_token)
    run_rule_suggestion_dir = _make_run_output_dir(rule_suggestion_dir, run_token)
    run_soda_dir = _make_run_output_dir(soda_dir, run_token)
    print(f"[INFO] Run id: run_{run_token}")

    print("[INFO] Collecting metadata...")
    metadata_rows = collect_metadata(engine, schema, datasets)
    metadata_by_dataset = metadata_index(metadata_rows)
    metadata_set = {
        (item["dataset_name"], item["column_name"])
        for item in metadata_rows
    }
    _write_csv(metadata_rows, METADATA_COLUMNS, run_profiling_dir / "metadata_profile.csv")

    options = config.get("profiling_options", {})
    error_rows: list[dict[str, Any]] = []

    table_profile_rows: list[dict[str, Any]] = []
    column_profile_rows: list[dict[str, Any]] = []
    pattern_profile_rows: list[dict[str, Any]] = []
    value_distribution_rows: list[dict[str, Any]] = []
    relationship_profile_rows: list[dict[str, Any]] = []
    business_logic_rows: list[dict[str, Any]] = []

    if options.get("table_profile", True):
        print("[INFO] Running table profiler...")
        table_profile_rows = profile_tables(
            engine,
            adapter,
            schema,
            datasets,
            metadata_by_dataset,
            error_rows=error_rows,
        )
    _write_csv(table_profile_rows, TABLE_PROFILE_COLUMNS, run_profiling_dir / "table_profile.csv")

    if options.get("column_profile", True):
        print("[INFO] Running column profiler...")
        column_profile_rows = profile_columns(
            engine,
            adapter,
            schema,
            metadata_rows,
            sample_enabled,
            sample_row_limit,
            error_rows=error_rows,
        )
    _write_csv(column_profile_rows, COLUMN_PROFILE_COLUMNS, run_profiling_dir / "column_profile.csv")

    if options.get("pattern_profile", True):
        print("[INFO] Running pattern profiler...")
        pattern_profile_rows = profile_patterns(
            engine,
            adapter,
            schema,
            config.get("column_rules_hint", {}).get("regex_candidates", []),
            metadata_set,
            sample_enabled,
            sample_row_limit,
            error_rows=error_rows,
        )
    _write_csv(pattern_profile_rows, PATTERN_PROFILE_COLUMNS, run_profiling_dir / "pattern_profile.csv")

    if options.get("value_distribution_profile", True):
        print("[INFO] Running value distribution profiler...")
        top_n = options.get("value_distribution_top_n", 10)
        value_distribution_rows = profile_value_distribution(
            engine,
            adapter,
            schema,
            metadata_rows,
            int(top_n),
            sample_enabled,
            sample_row_limit,
            error_rows=error_rows,
        )
    _write_csv(
        value_distribution_rows,
        VALUE_DISTRIBUTION_COLUMNS,
        run_profiling_dir / "value_distribution_profile.csv",
    )

    if options.get("relationship_profile", True):
        print("[INFO] Running relationship profiler...")
        relationship_profile_rows = profile_relationships(
            engine,
            adapter,
            schema,
            config.get("relationships", []),
            sample_enabled,
            sample_row_limit,
            error_rows=error_rows,
        )
    _write_csv(
        relationship_profile_rows,
        RELATIONSHIP_PROFILE_COLUMNS,
        run_profiling_dir / "relationship_profile.csv",
    )

    if options.get("business_logic_profile", True):
        print("[INFO] Running business logic profiler...")
        business_logic_rows = profile_business_logic(
            engine,
            config.get("business_logic_rules", []),
            error_rows=error_rows,
        )
    _write_csv(
        business_logic_rows,
        BUSINESS_LOGIC_COLUMNS,
        run_profiling_dir / "business_logic_profile.csv",
    )
    _write_csv(error_rows, ERROR_REPORT_COLUMNS, run_profiling_dir / "profiling_errors.csv")

    print("[INFO] Building rule candidates...")
    rule_candidates = build_rule_candidates(config, table_profile_rows)
    _write_csv(
        rule_candidates,
        RULE_CANDIDATE_COLUMNS,
        run_rule_suggestion_dir / "rule_candidates.csv",
    )

    print("[INFO] Generating suggested SodaCL checks...")
    write_checks_yaml(rule_candidates, str(run_rule_suggestion_dir / "checks_suggested.yml"))
    write_checks_yaml(rule_candidates, str(run_soda_dir / "checks_suggested.yml"))

    print("[INFO] Profiling completed successfully.")
    print(f"[INFO] Profiling output directory: {run_profiling_dir.resolve()}")
    print(f"[INFO] Suggested rules directory: {run_rule_suggestion_dir.resolve()}")
    print(f"[INFO] Soda review directory: {run_soda_dir.resolve()}")
    print(f"[INFO] Approved checks file: {approved_checks_file.resolve()}")


if __name__ == "__main__":
    main()
