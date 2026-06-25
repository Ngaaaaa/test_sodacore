-- ============================================================
-- INJECT TEST FAILURES — chạy để test dashboard
-- Dùng CTE lưu ID trước khi sửa để restore dễ dàng
-- ============================================================

BEGIN;

-- ── 1. NOT NULL violations ───────────────────────────────────
-- credit_score bị NULL (customers)
UPDATE customers
SET credit_score = NULL
WHERE ctid IN (SELECT ctid FROM customers ORDER BY ctid LIMIT 3);

-- loan_amount bị NULL (loans)
UPDATE loans
SET loan_amount = NULL
WHERE ctid IN (SELECT ctid FROM loans ORDER BY ctid LIMIT 2);

-- amount_usd bị NULL (transactions)
UPDATE transactions
SET amount_usd = NULL
WHERE ctid IN (SELECT ctid FROM transactions ORDER BY ctid LIMIT 2);

-- ── 2. RANGE violations ──────────────────────────────────────
-- interest_rate vượt max=15.0
UPDATE loans
SET interest_rate = 99.9
WHERE ctid IN (SELECT ctid FROM loans ORDER BY ctid OFFSET 5 LIMIT 3);

-- credit_score vượt max=850
UPDATE customers
SET credit_score = 1500
WHERE ctid IN (SELECT ctid FROM customers ORDER BY ctid OFFSET 10 LIMIT 3);

-- balance_usd dưới min=13.2 (âm)
UPDATE accounts
SET balance_usd = -999.99
WHERE ctid IN (SELECT ctid FROM accounts ORDER BY ctid LIMIT 3);

-- amount_usd vượt max=9999.98
UPDATE transactions
SET amount_usd = 99999.00
WHERE ctid IN (SELECT ctid FROM transactions ORDER BY ctid OFFSET 10 LIMIT 3);

-- loan_amount dưới min=1010.16
UPDATE loans
SET loan_amount = 0.01
WHERE ctid IN (SELECT ctid FROM loans ORDER BY ctid OFFSET 10 LIMIT 2);

-- ── 3. FIXED LENGTH violations ───────────────────────────────
-- loans.customer_id thành độ dài 8 (baseline=15)
UPDATE loans
SET customer_id = 'TOOSHORT'
WHERE ctid IN (SELECT ctid FROM loans ORDER BY ctid OFFSET 20 LIMIT 2);

-- accounts.customer_id thành độ dài 20
UPDATE accounts
SET customer_id = 'TOOLONG_CUSTOMER_ID_XX'
WHERE ctid IN (SELECT ctid FROM accounts ORDER BY ctid OFFSET 20 LIMIT 2);

COMMIT;

-- ============================================================
-- Sau khi test xong: chạy restore_failures.sql để dọn sạch
-- ============================================================
