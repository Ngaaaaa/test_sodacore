-- ============================================================
-- Chạy từng block một trong pgAdmin / DBeaver / bất kỳ SQL editor
-- ============================================================


-- ── CASE 1: NOT NULL — credit_score bị NULL ─────────────────
UPDATE customers
SET credit_score = NULL
WHERE customer_id IN (
    SELECT customer_id FROM customers LIMIT 3
);
-- Kết quả mong đợi: not_null check FAIL với 3 dòng


-- ── CASE 2: RANGE — interest_rate vượt max (baseline max=15) ─
UPDATE loans
SET interest_rate = 99.9
WHERE loan_id IN (
    SELECT loan_id FROM loans LIMIT 3
);
-- Kết quả mong đợi: range check FAIL với 3 dòng


-- ── CASE 3: RANGE — credit_score vượt max (baseline max=850) ─
UPDATE customers
SET credit_score = 1500
WHERE customer_id IN (
    SELECT customer_id FROM customers OFFSET 100 LIMIT 3
);
-- Kết quả mong đợi: range check FAIL với 3 dòng


-- ── CASE 4: RANGE — balance_usd âm (baseline min=13.2) ───────
UPDATE accounts
SET balance_usd = -999.99
WHERE account_id IN (
    SELECT account_id FROM accounts LIMIT 3
);
-- Kết quả mong đợi: range check FAIL với 3 dòng


-- ── CASE 5: FIXED LENGTH — loan_amount NULL ──────────────────
UPDATE loans
SET loan_amount = NULL
WHERE loan_id IN (
    SELECT loan_id FROM loans OFFSET 10 LIMIT 2
);
-- Kết quả mong đợi: not_null check FAIL với 2 dòng


-- ============================================================
-- Kiểm tra nhanh — chạy để xem data đã bị thay đổi chưa
-- ============================================================
SELECT 'null credit_score'  AS check_name, COUNT(*) AS count FROM customers WHERE credit_score IS NULL
UNION ALL
SELECT 'interest_rate > 15', COUNT(*) FROM loans WHERE interest_rate > 15
UNION ALL
SELECT 'credit_score > 850', COUNT(*) FROM customers WHERE credit_score > 850
UNION ALL
SELECT 'balance_usd < 0',    COUNT(*) FROM accounts WHERE balance_usd < 0
UNION ALL
SELECT 'null loan_amount',   COUNT(*) FROM loans WHERE loan_amount IS NULL;
