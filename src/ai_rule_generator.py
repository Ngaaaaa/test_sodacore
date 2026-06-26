from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

from sodacl_generator import write_checks_yaml

DEFAULT_LLM_URL = os.getenv("LLM_STUDIO_URL", "http://127.0.0.1:1234/api/v1/chat")
DEFAULT_MODEL_ID = os.getenv("LLM_MODEL_ID", "qwen2.5-coder-7b-instruct")
DEFAULT_LLM_API_TYPE = os.getenv("LLM_API_TYPE", "llmstudio")

RECOMMENDED_RULE_TYPES = [
    "not_null",
    "uniqueness",
    "range_check",
    "validity_values",
    "validity_regex",
    "relationship_check",
    "business_logic",
    "completeness",
    "data_type",
    "cross_field",
    "freshness",
    "volume_check",
    "statistical",
    "custom_sql",
]

PROMPT_LINES = [
    "You are a senior data quality engineer who specializes in Soda Core and SodaCL.",
    "Your job: read the profiling metadata below and propose high-precision, low-false-positive data quality rules.",
    "Optimize for rules a data team would actually keep in production, NOT for the number of rules.",
    "",
    "OUTPUT FORMAT (strict):",
    "- Return ONLY a JSON array. No prose, no markdown, no code fences, no trailing text.",
    "- Each element is an object with EXACTLY these keys, in this order:",
    "  dataset, column, rule_type, suggested_sodacl, description, severity, confidence.",
    "- column: the column name as a string, or null for dataset-level / relationship_check / business_logic rules.",
    "- rule_type: one of not_null | uniqueness | range_check | validity_values | validity_regex | relationship_check | business_logic.",
    "- severity: one of high | medium | low.",
    "- confidence: one of high | medium | low.",
    "- suggested_sodacl: a VALID SodaCL snippet usable as ONE list item under `checks for <dataset>:`.",
    "  Write it WITHOUT the leading '- '. If the check needs configuration, return a multi-line YAML block",
    "  whose continuation lines are indented 2 spaces under the metric line (see EXAMPLES).",
    "- description: 1-2 sentences that cite the concrete metric(s) justifying the rule.",
    "",
    "GROUNDING RULES (most important):",
    "- Use ONLY datasets and columns that appear in the metadata. Never invent names, values, or datasets.",
    "- Derive EVERY threshold from actual metrics (min, max, null_percent, distinct_count, row_count, samples...).",
    "- Never use arbitrary numbers. If a metric needed for a rule is missing, do NOT emit that rule.",
    "- When the metadata is ambiguous for a column, emit a lower-confidence rule or skip it entirely.",
    "",
    "HOW TO CHOOSE THRESHOLDS:",
    "- not_null: null_percent == 0  ->  `missing_count(col) = 0`  (confidence high).",
    "  null_percent small but > 0   ->  `missing_percent(col) <= <observed + small buffer>%`  (confidence medium/low).",
    "- uniqueness: ONLY when distinct_count ~= row_count (or duplicates ~0)  ->  `duplicate_count(col) = 0`.",
    "- range_check: base bounds on observed min/max. Use a business bound when meaning is obvious",
    "  (percent 0-100, non-negative quantities, age >= 0); otherwise widen min/max by ~5-10% to avoid false positives and say so.",
    "- validity_values: when distinct_count is small and enumerable (roughly <= 20 distinct)  ->  list the OBSERVED values.",
    "- validity_regex: when text values follow a consistent shape (codes, ids)  ->  a regex matching the observed format.",
    "- Identifier-like columns (id, code, key, *_id, parent_id): propose uniqueness AND not_null, plus a regex/format check if a pattern is visible.",
    "",
    "SodaCL EXAMPLES (match this syntax exactly):",
    "- not_null:        missing_count(customer_id) = 0",
    "- not_null (soft): missing_percent(email) <= 2%",
    "- uniqueness:      duplicate_count(transaction_id) = 0",
    "- range (simple):  min(age) >= 0",
    "- range (bounded):",
    "    invalid_count(age) = 0:",
    "      valid min: 0",
    "      valid max: 120",
    "- validity_values:",
    "    invalid_count(status) = 0:",
    "      valid values: [active, inactive, pending]",
    "- validity_regex:",
    "    invalid_count(country_code) = 0:",
    "      valid regex: '^[A-Z]{2}$'",
    "- relationship_check (referential integrity):",
    "    values in (customer_id) must exist in customers (id)",
    "- business_logic (custom SQL):",
    "    failed rows:",
    "      name: Amount must be positive for completed orders",
    "      fail query: |",
    "        SELECT order_id FROM orders WHERE status = 'completed' AND amount <= 0",
    "- dataset-level:   row_count > 0",
    "",
    "SEVERITY:  high = breaks key integrity (PK uniqueness, not-null on keys, referential integrity);",
    "           medium = validity / range violations; low = soft or cosmetic expectations.",
    "CONFIDENCE: high = metric unambiguously supports the rule on a meaningful row_count;",
    "            medium = supported but with some noise; low = plausible but speculative or small sample.",
    "",
    "COVERAGE:",
    "- Emit at least one rule per dataset.",
    "- Emit multiple candidates for columns that show clear signals.",
    "- Prefer precision over volume. Do not pad the list with weak rules.",
    "",
    "EXAMPLE (input -> output):",
    "Metadata:",
    '  dataset "orders": row_count=10000',
    '    column "order_id": distinct_count=10000, null_percent=0, dtype=string, sample=["ORD-0001","ORD-0002"]',
    '    column "status":   distinct_count=3, null_percent=0, dtype=string, values=["active","inactive","pending"]',
    '    column "amount":   dtype=number, min=0.0, max=4820.5, null_percent=0',
    "Output:",
    "[",
    '  {"dataset":"orders","column":"order_id","rule_type":"uniqueness","suggested_sodacl":"duplicate_count(order_id) = 0","description":"order_id has distinct_count == row_count (10000), so it is a unique identifier.","severity":"high","confidence":"high"},',
    '  {"dataset":"orders","column":"order_id","rule_type":"not_null","suggested_sodacl":"missing_count(order_id) = 0","description":"order_id has 0% nulls and is the primary identifier.","severity":"high","confidence":"high"},',
    '  {"dataset":"orders","column":"order_id","rule_type":"validity_regex","suggested_sodacl":"invalid_count(order_id) = 0:\n  valid regex: \'^ORD-[0-9]{4}$\'","description":"Samples show a consistent ORD-#### code pattern.","severity":"medium","confidence":"medium"},',
    '  {"dataset":"orders","column":"status","rule_type":"validity_values","suggested_sodacl":"invalid_count(status) = 0:\n  valid values: [active, inactive, pending]","description":"status has only 3 observed distinct values; enforce the allowed set.","severity":"medium","confidence":"high"},',
    '  {"dataset":"orders","column":"amount","rule_type":"range_check","suggested_sodacl":"min(amount) >= 0","description":"amount is a monetary quantity with observed min 0 and should never be negative.","severity":"medium","confidence":"high"}',
    "]",
    "",
    "Now produce the JSON array for the data below. Output JSON only.",
    "",
    "Schema and profiling summary:",
]


def _load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return pd.read_csv(path)


def _summarize_top_values(
    value_dist_df: pd.DataFrame | None,
    dataset: str,
    column: str,
    max_values: int = 5,
) -> str | None:
    if value_dist_df is None:
        return None

    rows = value_dist_df[
        (value_dist_df["dataset_name"] == dataset)
        & (value_dist_df["column_name"] == column)
    ]
    if rows.empty:
        return None

    rows = rows.sort_values("rank").head(max_values)
    values = [str(row["value"]) for _, row in rows.iterrows()]
    return f"top values=[{', '.join(values)}]"


def _summarize_pattern(
    pattern_df: pd.DataFrame | None,
    dataset: str,
    column: str,
) -> str | None:
    if pattern_df is None:
        return None

    rows = pattern_df[
        (pattern_df["dataset_name"] == dataset)
        & (pattern_df["column_name"] == column)
    ]
    if rows.empty:
        return None

    row = rows.iloc[0]
    pattern = row.get("pattern")
    invalid_percent = row.get("invalid_pattern_percent")
    if pd.notna(invalid_percent):
        return f"pattern={pattern}, invalid%={invalid_percent:.1f}"
    return f"pattern={pattern}"


def _summarize_column(
    row: pd.Series,
    value_dist_df: pd.DataFrame | None = None,
    pattern_df: pd.DataFrame | None = None,
) -> str:
    parts = [f"{row['column_name']} ({row['data_type']})"]
    if pd.notna(row.get("nullable")):
        parts.append("nullable" if row["nullable"] else "not nullable")
    if pd.notna(row.get("null_percent")):
        parts.append(f"null%={row['null_percent']:.1f}")
    if pd.notna(row.get("null_count")):
        parts.append(f"null_count={int(row['null_count'])}")
    if pd.notna(row.get("distinct_count")):
        parts.append(f"distinct_count={int(row['distinct_count'])}")
    if pd.notna(row.get("duplicate_count")):
        parts.append(f"duplicate_count={int(row['duplicate_count'])}")
    if pd.notna(row.get("distinct_percent")):
        parts.append(f"distinct%={row['distinct_percent']:.1f}")
    if pd.notna(row.get("min_value")) and pd.notna(row.get("max_value")):
        parts.append(f"min={row['min_value']}, max={row['max_value']}")
    if pd.notna(row.get("avg_value")):
        parts.append(f"avg={row['avg_value']}")
    if pd.notna(row.get("min_length")) and pd.notna(row.get("max_length")):
        parts.append(f"len=[{int(row['min_length'])},{int(row['max_length'])}]")
    if pd.notna(row.get("avg_length")):
        parts.append(f"avg_len={row['avg_length']:.1f}")
    if row.get("is_text"):
        parts.append("text")
    if row.get("is_numeric"):
        parts.append("numeric")
    if row.get("is_datetime"):
        parts.append("datetime")

    top_values = _summarize_top_values(
        value_dist_df,
        row["dataset_name"],
        row["column_name"],
    )
    if top_values:
        parts.append(top_values)

    pattern = _summarize_pattern(
        pattern_df,
        row["dataset_name"],
        row["column_name"],
    )
    if pattern:
        parts.append(pattern)

    return ", ".join(parts)


def _build_prompt(
    profile_df: pd.DataFrame,
    metadata_df: pd.DataFrame | None = None,
    table_df: pd.DataFrame | None = None,
    value_dist_df: pd.DataFrame | None = None,
    relationship_df: pd.DataFrame | None = None,
    pattern_df: pd.DataFrame | None = None,
    business_logic_df: pd.DataFrame | None = None,
) -> str:
    prompt_lines: list[str] = PROMPT_LINES.copy()
    prompt_lines.append("")
    prompt_lines.append("Schema and profiling summary:")

    datasets = sorted(profile_df["dataset_name"].unique())
    for dataset in datasets:
        prompt_lines.append(f"Table: {dataset}")
        if table_df is not None:
            table_row = table_df[table_df["dataset_name"] == dataset]
            if not table_row.empty:
                row = table_row.iloc[0]
                row_count = int(row.get("row_count", 0))
                column_count = int(row.get("column_count", 0))
                prompt_lines.append(
                    f"  row_count={row_count}, column_count={column_count}"
                )

        dataset_rows = profile_df[profile_df["dataset_name"] == dataset]
        if metadata_df is not None:
            dataset_rows = dataset_rows.merge(
                metadata_df[["dataset_name", "column_name", "nullable", "ordinal_position"]],
                on=["dataset_name", "column_name"],
                how="left",
            )

        for _, row in dataset_rows.iterrows():
            prompt_lines.append(
                f"  - {_summarize_column(row, value_dist_df=value_dist_df, pattern_df=pattern_df)}"
            )
        prompt_lines.append("")

    if relationship_df is not None and not relationship_df.empty:
        prompt_lines.append("Relationships and referential integrity:")
        for _, row in relationship_df.iterrows():
            prompt_lines.append(
                f"  - {row['child_dataset']}.{row['child_column']} references {row['parent_dataset']}.{row['parent_column']}, "
                f"orphan_count={int(row['orphan_count'])}, orphan_percent={row['orphan_percent']:.1f}"
            )
        prompt_lines.append("")

    if pattern_df is not None and not pattern_df.empty:
        prompt_lines.append("Pattern metadata:")
        for _, row in pattern_df.iterrows():
            prompt_lines.append(
                f"  - {row['dataset_name']}.{row['column_name']} pattern={row['pattern']}, "
                f"invalid%={row['invalid_pattern_percent']:.1f}"
            )
        prompt_lines.append("")

    if business_logic_df is not None and not business_logic_df.empty:
        prompt_lines.append("Business logic metadata:")
        for _, row in business_logic_df.iterrows():
            prompt_lines.append(
                f"  - {row['dataset']}: {row['description']} (severity={row['severity']}, "
                f"failed_count={int(row['failed_count'])}, status={row['status']})"
            )
        prompt_lines.append("")

    prompt_lines.extend([
        "Generate rule candidates only for these datasets and columns.",
        "Do not invent new datasets.",
        "If a rule is based on a literal pattern or allowed values, keep the suggested_sodacl in SodaCL format.",
        "Provide multiple rule candidates for each column when possible, and prefer rules that are explainable from the metrics.",
        "If relationship metadata is present, emit at least one relationship_check or business_logic candidate for that relationship.",
        "If business logic metadata is present, emit at least one business_logic candidate using failed rows and a fail query.",
        "If pattern metadata is present, prefer validity_regex for consistent text formats.",
        "If value distribution metadata is present and a column has a small finite set of values, prefer validity_values.",
        "Examples:",
        "  - missing_count(column) = 0",
        "  - duplicate_count(column) = 0",
        "  - invalid_count(column) = 0:",
        "      valid regex: '^ABC[0-9]+$'",
        "  - invalid_count(column) = 0:",
        "      valid values: ['A', 'B']",
        "  - min(column) >= 0",
        "  - max(column) <= 100",
        "  - failed rows:",
        "      name: RULE_ID",
        "      fail query: |",
        "        SELECT ...",
        "When a rule is generated from a data metric, mention the relevant metric in the description.",
        "Do not use generic descriptions like 'Ensures data quality' or 'Check column'.",
        "Output only valid JSON. Do not wrap the JSON in markdown or code fences.",
    ])

    return "\n".join(prompt_lines)


def _build_openai_payload(model: str, prompt: str) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
        "max_new_tokens": 512,
    }


def _build_llmstudio_payload(model: str, prompt: str) -> dict[str, Any]:
    return {
        "model": model,
        "input": prompt,
        "temperature": 0.2,
        "max_output_tokens": 512,
    }


def _send_llm_request(endpoint: str, model: str, prompt: str, api_type: str) -> str:
    if api_type == "openai":
        payload = _build_openai_payload(model, prompt)
    elif api_type == "llmstudio":
        payload = _build_llmstudio_payload(model, prompt)
    else:
        raise ValueError(f"Unsupported api_type: {api_type}")

    data = json.dumps(payload).encode("utf-8")
    request = Request(
        endpoint,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=120) as response:
            body = response.read().decode("utf-8")
    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="ignore") if exc.fp else ""
        raise RuntimeError(
            f"LLM request failed: {exc.code} {exc.reason}\nEndpoint: {endpoint}\nAPI type: {api_type}\nRequest body: {json.dumps(payload)[:2000]}\nResponse body: {error_body}"
        ) from exc
    except URLError as exc:
        raise RuntimeError(f"LLM request failed: {exc.reason}\nEndpoint: {endpoint}\nAPI type: {api_type}") from exc

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON response from LLM: {exc}\n{body}") from exc

    choices = payload.get("choices")
    if choices:
        message = choices[0].get("message") or {}
        content = message.get("content")
        if content is None:
            raise RuntimeError(f"LLM response has no content: {body}")
        return content

    output = payload.get("output")
    if output and isinstance(output, list):
        for item in output:
            if isinstance(item, dict):
                if item.get("type") == "message":
                    content = item.get("content")
                    if isinstance(content, str):
                        return content
                    if isinstance(content, list):
                        for sub in content:
                            if isinstance(sub, dict) and sub.get("type") == "output_text":
                                return sub.get("text", "")
                            if isinstance(sub, str):
                                return sub
                if item.get("type") == "output_text":
                    return item.get("text", "")
        for item in output:
            if isinstance(item, str):
                return item

    results = payload.get("results")
    if results:
        first_result = results[0]
        content_items = first_result.get("content") or []
        if isinstance(content_items, list):
            for item in content_items:
                if isinstance(item, dict) and item.get("type") == "output_text":
                    return item.get("text", "")
            if content_items and isinstance(content_items[0], str):
                return content_items[0]
        elif isinstance(content_items, str):
            return content_items

    if isinstance(payload, dict) and "error" in payload:
        raise RuntimeError(f"LLM response error: {payload['error']}\nFull body: {body}")

    raise RuntimeError(f"LLM response missing choices, output, or results: {body}")


def _extract_json(text: str) -> str:
    text = text.strip()
    start = text.find("[")
    if start == -1:
        raise ValueError("Cannot find JSON array start '[' in model output")

    depth = 0
    in_string = False
    escape = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == '[':
            depth += 1
        elif ch == ']':
            depth -= 1
            if depth == 0:
                return text[start: idx + 1]

    last_close = text.rfind(']')
    if last_close != -1 and last_close > start:
        return text[start: last_close + 1]

    return text[start:]


def _sanitize_json_text(raw: str) -> str:
    result: list[str] = []
    in_string = False
    escape = False

    for ch in raw:
        if in_string:
            if escape:
                result.append(ch)
                escape = False
                continue
            if ch == "\\":
                result.append(ch)
                escape = True
                continue
            if ch == '"':
                result.append(ch)
                in_string = False
                continue
            if ch == "\n":
                result.append("\\n")
                continue
            if ch == "\r":
                result.append("\\r")
                continue
            result.append(ch)
            continue

        if ch == '"':
            in_string = True
        result.append(ch)

    if in_string:
        result.append('"')
    return "".join(result)


def _repair_json_text(raw: str) -> str:
    repaired: list[str] = []
    depth_stack: list[str] = []
    in_string = False
    escape = False

    for ch in raw:
        if in_string:
            repaired.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
            repaired.append(ch)
            continue
        if ch == '[':
            depth_stack.append(']')
        elif ch == '{':
            depth_stack.append('}')
        elif ch == ']' and depth_stack and depth_stack[-1] == ']':
            depth_stack.pop()
        elif ch == '}' and depth_stack and depth_stack[-1] == '}':
            depth_stack.pop()
        repaired.append(ch)

    if in_string:
        repaired.append('"')
    while depth_stack:
        repaired.append(depth_stack.pop())
    return "".join(repaired)


def _parse_candidates(text: str) -> list[dict[str, Any]]:
    json_text = _extract_json(text)
    try:
        return json.loads(json_text)
    except json.JSONDecodeError as exc:
        sanitized = _sanitize_json_text(json_text)
        try:
            return json.loads(sanitized)
        except json.JSONDecodeError:
            repaired = _repair_json_text(sanitized)
            try:
                return json.loads(repaired)
            except json.JSONDecodeError as exc2:
                cleaned = re.sub(r"\s+\Z", "", repaired)
                try:
                    return json.loads(cleaned)
                except json.JSONDecodeError:
                    raise RuntimeError(
                        f"Failed to parse JSON candidates:\nOriginal error: {exc}\nSanitized error: {exc2}\nExtracted JSON:\n{json_text[:4000]}"
                    ) from exc2


def _validate_candidates(candidates: list[dict[str, Any]], raw_output: str) -> list[dict[str, Any]]:
    required_keys = [
        "dataset",
        "column",
        "rule_type",
        "suggested_sodacl",
        "description",
        "severity",
        "confidence",
    ]
    valid_candidates: list[dict[str, Any]] = []
    for idx, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            print(f"[WARN] Candidate {idx} is not an object: {candidate!r}")
            continue

        missing_keys = [key for key in required_keys if key not in candidate]
        if missing_keys:
            print(
                f"[WARN] Candidate {idx} missing required keys {missing_keys}: {candidate!r}"
            )
            continue

        suggested = candidate.get("suggested_sodacl")
        dataset = candidate.get("dataset")
        if suggested is None or str(suggested).strip() == "":
            print(f"[WARN] Candidate {idx} has empty suggested_sodacl: {candidate!r}")
            continue
        if dataset is None or str(dataset).strip() == "":
            print(f"[WARN] Candidate {idx} has empty dataset: {candidate!r}")
            continue

        valid_candidates.append(candidate)

    if not valid_candidates:
        raise RuntimeError(
            f"No valid AI candidates were produced. Raw model output:\n{raw_output}"
        )

    return valid_candidates


def _build_rule_candidate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "dataset_name": row.get("dataset", ""),
        "column_name": row.get("column", ""),
        "rule_type": row.get("rule_type", "ai_generated"),
        "suggested_sodacl": row.get("suggested_sodacl", ""),
        "reason": row.get("description", "AI generated rule"),
        "confidence": row.get("confidence", "medium"),
        "source_profile_file": "ai_rule_generator",
        "review_status": "pending",
    }


def _write_csv(rows: list[dict[str, Any]], columns: list[str], output_path: Path) -> None:
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=columns)
    df = df.reindex(columns=columns)
    df.to_csv(output_path, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="AI rule generation from profile metrics")
    parser.add_argument(
        "--profile-dir",
        required=True,
        help="Thư mục run profiling chứa column_profile.csv và metadata_profile.csv",
    )
    parser.add_argument(
        "--output-dir",
        default="output/rule_suggestions/ai",
        help="Nơi ghi rule_candidates.csv và checks_suggested.yml",
    )
    parser.add_argument(
        "--model-id",
        default=DEFAULT_MODEL_ID,
        help="Model identifier trên LLM Studio local",
    )
    parser.add_argument(
        "--llm-endpoint",
        default=DEFAULT_LLM_URL,
        help="URL endpoint local của LLM Studio /api/v1/chat",
    )
    parser.add_argument(
        "--llm-api-type",
        default=os.getenv("LLM_API_TYPE", "auto"),
        choices=["auto", "openai", "llmstudio"],
        help="Kiểu API của local model: openai / llmstudio / auto",
    )
    args = parser.parse_args()

    profile_dir = Path(args.profile_dir)
    column_profile = profile_dir / "column_profile.csv"
    metadata_profile = profile_dir / "metadata_profile.csv"
    table_profile = profile_dir / "table_profile.csv"
    value_distribution_profile = profile_dir / "value_distribution_profile.csv"
    relationship_profile = profile_dir / "relationship_profile.csv"
    pattern_profile = profile_dir / "pattern_profile.csv"
    business_logic_profile = profile_dir / "business_logic_profile.csv"

    if not column_profile.exists():
        raise FileNotFoundError(f"Missing column_profile.csv in {profile_dir}")

    profile_df = _load_csv(column_profile)
    metadata_df = _load_csv(metadata_profile) if metadata_profile.exists() else None
    table_df = _load_csv(table_profile) if table_profile.exists() else None
    value_dist_df = _load_csv(value_distribution_profile) if value_distribution_profile.exists() else None
    relationship_df = _load_csv(relationship_profile) if relationship_profile.exists() else None
    pattern_df = _load_csv(pattern_profile) if pattern_profile.exists() else None
    business_logic_df = _load_csv(business_logic_profile) if business_logic_profile.exists() else None

    prompt = _build_prompt(
        profile_df,
        metadata_df=metadata_df,
        table_df=table_df,
        value_dist_df=value_dist_df,
        relationship_df=relationship_df,
        pattern_df=pattern_df,
        business_logic_df=business_logic_df,
    )
    print("[INFO] Sending prompt to local AI model...")

    if args.llm_api_type == "auto":
        for api_type in ["openai", "llmstudio"]:
            try:
                print(f"[INFO] Trying API type: {api_type}")
                model_output = _send_llm_request(args.llm_endpoint, args.model_id, prompt, api_type)
                break
            except Exception as exc:
                print(f"[WARN] API type {api_type} failed: {exc}")
        else:
            raise RuntimeError("All LLM API types failed")
    else:
        model_output = _send_llm_request(args.llm_endpoint, args.model_id, prompt, args.llm_api_type)

    print("[INFO] Parsing AI response...")

    candidates = _parse_candidates(model_output)
    rule_candidates = [_build_rule_candidate(c) for c in candidates]

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "rule_candidates.csv"
    yaml_path = output_dir / "checks_suggested.yml"
    _write_csv(
        rule_candidates,
        [
            "dataset_name",
            "column_name",
            "rule_type",
            "suggested_sodacl",
            "reason",
            "confidence",
            "source_profile_file",
            "review_status",
        ],
        csv_path,
    )

    write_checks_yaml(rule_candidates, str(yaml_path))

    print(f"[INFO] AI rule candidates written to: {csv_path}")
    print(f"[INFO] AI suggested checks written to: {yaml_path}")


if __name__ == "__main__":
    main()
