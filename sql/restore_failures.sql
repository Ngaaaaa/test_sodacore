-- ============================================================
-- RESTORE — chạy sau khi test xong để dọn sạch data lỗi
-- ============================================================

BEGIN;

-- Xoá các dòng có customer_id sai độ dài (không thể restore về giá trị cũ)
DELETE FROM loans    WHERE LENGTH(customer_id) != 15;
DELETE FROM accounts WHERE LENGTH(customer_id) != 15;

-- Restore credit_score NULL → giá trị trung bình
UPDATE customers SET credit_score = 574 WHERE credit_score IS NULL;

-- Restore loan_amount NULL → giá trị trung bình
UPDATE loans SET loan_amount = 150089.0 WHERE loan_amount IS NULL;

-- Restore amount_usd NULL → giá trị trung bình
UPDATE transactions SET amount_usd = 5000.0 WHERE amount_usd IS NULL;

-- Restore interest_rate về max hợp lệ
UPDATE loans SET interest_rate = 15.0 WHERE interest_rate > 15.0;

-- Restore credit_score về max hợp lệ
UPDATE customers SET credit_score = 850 WHERE credit_score > 850;

-- Restore balance_usd về min hợp lệ
UPDATE accounts SET balance_usd = 13.2 WHERE balance_usd < 13.2;

-- Restore amount_usd về max hợp lệ
UPDATE transactions SET amount_usd = 9999.98 WHERE amount_usd > 9999.98;

-- Restore loan_amount về min hợp lệ
UPDATE loans SET loan_amount = 1010.16 WHERE loan_amount < 1010.16;

COMMIT;
