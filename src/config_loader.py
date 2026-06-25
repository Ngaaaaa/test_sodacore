from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG = {
    "project": {"name": "data-profiling", "description": "Data profiling for Soda Core"},
    "data_source": {"name": "default", "type": "sqlite", "schema": None},
    "profiling_scope": {
        "include_datasets": [],
        "exclude_datasets": [],
        "sample": {"enabled": False, "row_limit": 100000},
    },
    "profiling_options": {
        "table_profile": True,
        "column_profile": True,
        "pattern_profile": True,
        "value_distribution_profile": True,
        "relationship_profile": True,
        "business_logic_profile": True,
        "value_distribution_top_n": 10,
    },
    "column_rules_hint": {
        "required_columns": [],
        "unique_candidates": [],
        "regex_candidates": [],
        "valid_value_candidates": [],
        "numeric_range_candidates": [],
    },
    "relationships": [],
    "business_logic_rules": [],
    "artifact_paths": {
        "profiling_dir": "output/data_profiling",
        "rule_suggestion_dir": "output/rule_suggestions",
        "soda_dir": "output/soda_check",
        "approved_checks_file": "output/soda_check/checks_approved.yml",
    },
}


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        content = yaml.safe_load(f) or {}
    if not isinstance(content, dict):
        raise ValueError(f"YAML file must be a mapping: {path}")
    return content


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if (
            key in merged
            and isinstance(merged[key], dict)
            and isinstance(value, dict)
        ):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _expand_env(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _expand_env(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_env(item) for item in obj]
    if isinstance(obj, str):
        return os.path.expandvars(obj)
    return obj


def _validate_config(config: dict[str, Any]) -> None:
    required_sections = [
        "data_source",
        "profiling_scope",
        "profiling_options",
        "column_rules_hint",
        "relationships",
        "business_logic_rules",
    ]
    missing = [section for section in required_sections if section not in config]
    if missing:
        raise ValueError(f"Missing required config sections: {missing}")

    data_source = config["data_source"]
    if not isinstance(data_source, dict):
        raise ValueError("data_source must be a mapping")
    if not data_source.get("type"):
        raise ValueError("data_source.type is required")

    scope = config["profiling_scope"]
    if not isinstance(scope.get("include_datasets", []), list):
        raise ValueError("profiling_scope.include_datasets must be a list")
    if not isinstance(scope.get("exclude_datasets", []), list):
        raise ValueError("profiling_scope.exclude_datasets must be a list")

    sample = scope.get("sample", {})
    if not isinstance(sample, dict):
        raise ValueError("profiling_scope.sample must be a mapping")
    row_limit = sample.get("row_limit", 100000)
    if int(row_limit) <= 0:
        raise ValueError("profiling_scope.sample.row_limit must be > 0")


def load_config(config_path: str) -> dict[str, Any]:
    profiling_path = Path(config_path)
    if not profiling_path.exists():
        raise FileNotFoundError(f"Profiling config not found: {config_path}")

    datasource_path = profiling_path.parent / "datasource_config.yml"

    config = _deep_merge(DEFAULT_CONFIG, _load_yaml(profiling_path))
    if datasource_path.exists():
        datasource_cfg = _load_yaml(datasource_path)
        config = _deep_merge(config, datasource_cfg)

    config = _expand_env(config)

    database_url = (
        config.get("data_source", {}).get("database_url")
        or os.getenv("DATABASE_URL")
    )
    if not database_url:
        raise ValueError(
            "DATABASE_URL is missing. Set data_source.database_url or environment DATABASE_URL"
        )
    config["data_source"]["database_url"] = database_url

    _validate_config(config)
    return config
