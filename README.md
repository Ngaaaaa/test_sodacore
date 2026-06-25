# Data Profiling + Soda Core (Generic Pipeline)

Project chia làm 2 bước rõ ràng:

1. `Data Profiling`: phân tích dữ liệu, sinh rule gợi ý.
2. `Soda Scan`: dùng rule đã duyệt để chạy kiểm tra chính thức.

Mục tiêu: dùng chung cho nhiều nguồn dữ liệu (Postgres, MySQL, SQL Server, SQLite), không hard-code theo dataset cụ thể.

## 1. Cài đặt môi trường

Tạo virtual environment:

```bash
python -m venv venv
```

Kích hoạt:

Windows:

```bash
venv\Scripts\activate
```

Linux/Mac:

```bash
source venv/bin/activate
```

Cài dependency:

```bash
pip install -r requirements.txt
```

## 2. Cấu hình kết nối dữ liệu

Copy `.env.example` thành `.env`, sau đó điền:

```env
DATABASE_URL=<sqlalchemy_connection_string>
```

Bạn có thể cấu hình `database_url` trực tiếp trong YAML hoặc lấy từ biến môi trường.

## 3. Cấu hình profiling

File chính: `config/profiling_config.yml`

Các nhóm config quan trọng:

- `data_source`: loại data source, schema, connection.
- `profiling_scope`: include/exclude dataset, sampling.
- `profiling_options`: bật/tắt từng profiler.
- `column_rules_hint`: hint để sinh rule.
- `relationships`: khai báo relationship để profile orphan/referential logic.
- `business_logic_rules`: SQL kiểm tra nghiệp vụ.
- `artifact_paths`: nơi ghi output.

File override tùy chọn: `config/datasource_config.yml`

## 4. Chạy Data Profiling

```bash
python src/main.py --config config/profiling_config.yml
```

## 5. Output sau mỗi lần chạy

Mỗi lần chạy sẽ tạo thư mục mới theo run id, không ghi đè dữ liệu cũ:

- `output/data_profiling/run_<timestamp>/`
- `output/rule_suggestions/run_<timestamp>/`
- `output/soda_check/run_<timestamp>/`

### 5.1 Data Profiling

Trong `output/data_profiling/run_<timestamp>/`:

- `metadata_profile.csv`
- `table_profile.csv`
- `column_profile.csv`
- `pattern_profile.csv`
- `value_distribution_profile.csv`
- `relationship_profile.csv`
- `business_logic_profile.csv`
- `profiling_errors.csv` (chi tiết lỗi theo stage/dataset/column/rule, kèm loại lỗi và dòng phát sinh)

### 5.2 Rule Suggestion

Trong `output/rule_suggestions/run_<timestamp>/`:

- `rule_candidates.csv`
- `checks_suggested.yml`

### 5.3 Soda Check (review)

Trong `output/soda_check/run_<timestamp>/`:

- `checks_suggested.yml` (tham khảo nhanh cho run đó)

File duyệt chính thức dùng cho scan:

- `output/soda_check/checks_approved.yml`

## 6. Quy trình review rule

1. Mở run mới nhất trong `output/rule_suggestions/run_<timestamp>/`.
2. Review `rule_candidates.csv` và `checks_suggested.yml`.
3. Chỉ copy rule đạt yêu cầu sang `output/soda_check/checks_approved.yml`.

## 7. Chạy Soda Core scan chính thức

Tạo `soda/configuration.yml` từ template `soda/configuration_template.yml`, rồi chạy:

```bash
soda scan -d <data_source_name> -c soda/configuration.yml output/soda_check/checks_approved.yml
```

## 8. Chạy nhanh với SQLite sample

Tạo DB mẫu:

```bash
python examples/create_sample_sqlite_db.py
```

Chạy profiling sample:

```bash
python src/main.py --config examples/profiling_config_sqlite_sample.yml
```

## 9. Ghi chú kỹ thuật

- Pipeline theo chiến lược continue-and-log: lỗi cục bộ không làm dừng toàn bộ job.
- Không hard-code dataset/column: metadata được resolve runtime.
- Có thể đổi đường dẫn output bằng `artifact_paths` mà không cần sửa code.
