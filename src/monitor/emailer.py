from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any


def _build_html(run_id: str, run_at: str, check_results: list[dict[str, Any]]) -> str:
    failed = [r for r in check_results if r["status"] == "FAIL"]
    errors = [r for r in check_results if r["status"] == "ERROR"]

    rows_html = ""
    for r in failed:
        sample = r.get("failed_rows", [])[:3]
        sample_text = ""
        for s in sample:
            vals = ", ".join(f"{k}={v}" for k, v in list(s.items())[:4])
            sample_text += f"<div style='color:#555;font-size:12px;margin-left:16px'>→ {vals}</div>"

        rows_html += f"""
        <tr>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['dataset']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['column']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['rule_type']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee;color:#e53e3e;font-weight:bold'>{r['failed_count']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['description']}{sample_text}</td>
        </tr>"""

    for r in errors:
        rows_html += f"""
        <tr>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['dataset']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['column']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['rule_type']}</td>
            <td style='padding:8px;border-bottom:1px solid #eee;color:#dd6b20'>ERROR</td>
            <td style='padding:8px;border-bottom:1px solid #eee'>{r['error_message']}</td>
        </tr>"""

    total_fail = len(failed)
    total_error = len(errors)

    return f"""
    <html><body style='font-family:Arial,sans-serif;color:#333'>
    <h2 style='color:#e53e3e'>⚠️ Data Quality Alert</h2>
    <p><b>Run:</b> {run_id}<br><b>Thời gian:</b> {run_at}</p>
    <p>
        <span style='background:#fed7d7;color:#e53e3e;padding:4px 10px;border-radius:4px;margin-right:8px'>
            {total_fail} FAIL
        </span>
        <span style='background:#feebc8;color:#dd6b20;padding:4px 10px;border-radius:4px'>
            {total_error} ERROR
        </span>
    </p>
    <table style='border-collapse:collapse;width:100%'>
        <thead>
            <tr style='background:#f7fafc'>
                <th style='padding:8px;text-align:left'>Table</th>
                <th style='padding:8px;text-align:left'>Column</th>
                <th style='padding:8px;text-align:left'>Rule</th>
                <th style='padding:8px;text-align:left'>Số dòng lỗi</th>
                <th style='padding:8px;text-align:left'>Chi tiết</th>
            </tr>
        </thead>
        <tbody>{rows_html}</tbody>
    </table>
    <p style='color:#888;font-size:12px;margin-top:24px'>Xem chi tiết tại dashboard.</p>
    </body></html>
    """


def send_alert(
    run_id: str,
    run_at: str,
    check_results: list[dict[str, Any]],
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    from_email: str,
    to_emails: list[str],
) -> None:
    failed = [r for r in check_results if r["status"] in ("FAIL", "ERROR")]
    if not failed:
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[Data Quality Alert] {len(failed)} lỗi phát hiện — {run_at[:10]}"
    msg["From"] = f"Soda Monitor <{from_email}>"
    msg["To"] = ", ".join(to_emails)

    html = _build_html(run_id, run_at, check_results)
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.sendmail(from_email, to_emails, msg.as_string())

    print(f"[EMAIL] Đã gửi alert tới {to_emails}")
