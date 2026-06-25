from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from monitor.monitor_db import load_runs, load_check_results, load_failed_rows, DB_PATH

st.set_page_config(page_title="Data Quality Monitor", layout="wide")
st.title("Data Quality Monitor")

if not DB_PATH.exists():
    st.warning("Chưa có dữ liệu. Chạy main_monitor.py trước.")
    st.stop()

# ── Danh sách runs ──────────────────────────────────────────────────────────
runs = load_runs()
if not runs:
    st.info("Chưa có run nào.")
    st.stop()

st.subheader("Lịch sử runs")
run_options = {
    f"{r['run_at'][:19]}  |  FAIL: {r['total_fail']}  ERROR: {r['total_error']}": r["run_id"]
    for r in runs
}
selected_label = st.selectbox("Chọn run", list(run_options.keys()))
selected_run_id = run_options[selected_label]
selected_run = next(r for r in runs if r["run_id"] == selected_run_id)

# ── Tổng quan run ───────────────────────────────────────────────────────────
col1, col2, col3 = st.columns(3)
col1.metric("Tổng checks", selected_run["total_checks"])
col2.metric("FAIL", selected_run["total_fail"], delta=None)
col3.metric("ERROR", selected_run["total_error"], delta=None)

st.divider()

# ── Bảng check results ───────────────────────────────────────────────────────
results = load_check_results(selected_run_id)

STATUS_COLOR = {"FAIL": "🔴", "ERROR": "🟠", "PASS": "🟢"}

# Filter
filter_status = st.multiselect(
    "Lọc theo status",
    ["FAIL", "ERROR", "PASS"],
    default=["FAIL", "ERROR"],
)
filtered = [r for r in results if r["status"] in filter_status]

st.subheader(f"Chi tiết checks ({len(filtered)} kết quả)")

for r in filtered:
    icon = STATUS_COLOR.get(r["status"], "⚪")
    label = f"{icon} **{r['dataset']}** · `{r['column_name']}` · {r['rule_type']} · {r['failed_count']} dòng lỗi"

    with st.expander(label):
        st.markdown(f"**Mô tả:** {r['description']}")
        st.markdown(f"**Severity:** `{r['severity']}`")

        if r["status"] == "ERROR":
            st.error(r["error_message"])
        elif r["status"] == "FAIL":
            failed_rows = load_failed_rows(selected_run_id, r["check_id"])
            if failed_rows:
                import pandas as pd
                st.markdown(f"**{len(failed_rows)} dòng lỗi mẫu** (tối đa 50):")
                st.dataframe(pd.DataFrame(failed_rows), use_container_width=True)
        else:
            st.success("Không có lỗi.")
