from __future__ import annotations

import argparse
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine

from monitor.auto_check_generator import generate_checks_from_profile
from monitor.check_runner import run_checks
from monitor.monitor_db import init_db, save_run, DB_PATH
from monitor.emailer import send_alert


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Data Quality Monitor")
    parser.add_argument(
        "--profile-csv",
        required=True,
        help="Đường dẫn tới column_profile.csv từ lần profiling gần nhất",
    )
    parser.add_argument(
        "--database-url",
        help="Connection string đến database. Nếu không cung cấp sẽ dùng DATABASE_URL từ môi trường hoặc .env",
    )
    parser.add_argument(
        "--send-email",
        action="store_true",
        help="Gửi email alert nếu có lỗi",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = _parse_args()

    profile_csv = Path(args.profile_csv)
    if not profile_csv.exists():
        print(f"[ERROR] Không tìm thấy file: {profile_csv}")
        return

    database_url = args.database_url or os.environ.get("DATABASE_URL")
    if not database_url:
        print("[ERROR] DATABASE_URL chưa được cấu hình. Set biến môi trường hoặc dùng --database-url.")
        return

    engine = create_engine(database_url)

    init_db(DB_PATH)

    run_id = uuid.uuid4().hex[:12]
    run_at = datetime.now(timezone.utc).isoformat()
    profile_run = profile_csv.parent.name

    print(f"[INFO] Run ID: {run_id}")
    print(f"[INFO] Đọc profile từ: {profile_csv}")

    # 1. Sinh checks từ CSV
    checks = generate_checks_from_profile(profile_csv)
    print(f"[INFO] Sinh được {len(checks)} checks")

    # 2. Chạy checks → lấy failed rows
    results = run_checks(engine, checks)

    total_fail = sum(1 for r in results if r["status"] == "FAIL")
    total_pass = sum(1 for r in results if r["status"] == "PASS")
    total_error = sum(1 for r in results if r["status"] == "ERROR")
    print(f"[INFO] Kết quả: PASS={total_pass}  FAIL={total_fail}  ERROR={total_error}")

    for r in results:
        if r["status"] != "PASS":
            print(f"  [{r['status']}] {r['dataset']}.{r['column']} — {r['rule_type']} — {r['failed_count']} dòng lỗi")

    # 3. Lưu vào SQLite
    save_run(run_id, run_at, profile_run, results)
    print(f"[INFO] Đã lưu vào {DB_PATH}")

    # 4. Gửi email nếu có lỗi
    if args.send_email and (total_fail > 0 or total_error > 0):
        send_alert(
            run_id=run_id,
            run_at=run_at,
            check_results=results,
            smtp_host=os.environ["SMTP_HOST"],
            smtp_port=int(os.environ.get("SMTP_PORT", 587)),
            smtp_user=os.environ["SMTP_USER"],
            smtp_password=os.environ["SMTP_PASSWORD"],
            from_email=os.environ["SMTP_FROM"],
            to_emails=os.environ["ALERT_EMAILS"].split(","),
            SMTP_HOST=smtp.gmail.com

        )


if __name__ == "__main__":
    main()
