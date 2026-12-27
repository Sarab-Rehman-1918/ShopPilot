-- 0005 (new prices, 27 Dec 2026): the Free plan is now a FREE TRIAL of 20 bills, one time only.
--
-- Before: 100 confirmed bills every month. Now: 20 confirmed bills in total.
-- Retail (50 bills) and Wholesale (130 bills) are NOT stopped at their included bills: extra bills are
-- charged at Rs 35 each, so monthly_bill_limit stays NULL for them.
-- The column keeps its old name, so the API and the dashboard do not change.
ALTER TABLE shops ALTER COLUMN monthly_bill_limit SET DEFAULT 20;

-- Real shops on the old Free plan. Demo shops are left alone, so a test in progress never stops.
UPDATE shops SET monthly_bill_limit = 20 WHERE plan = 'free' AND monthly_bill_limit = 100 AND NOT is_demo;

-- confirm_bill: the same as in 0001, only the limit check is different.
CREATE OR REPLACE FUNCTION confirm_bill(p_shop_id BIGINT, p_bill_id BIGINT, p_user_id BIGINT DEFAULT NULL)
RETURNS INTEGER LANGUAGE plpgsql AS $$
DECLARE
    b      bills%ROWTYPE;
    v_no   INTEGER;
    v_lim  INTEGER;
    v_used INTEGER;
    v_plan TEXT;
BEGIN
    -- Lock the bill: a second tap at the same moment waits here, then sees "confirmed".
    SELECT * INTO b FROM bills WHERE id = p_bill_id AND shop_id = p_shop_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'bill % not found in shop %', p_bill_id, p_shop_id;
    END IF;
    IF b.status = 'confirmed' THEN
        RETURN b.bill_no;                                   -- second tap: same number, nothing else
    END IF;
    IF b.status NOT IN ('draft', 'sent') THEN
        RAISE EXCEPTION 'bill % is %; it cannot be confirmed', p_bill_id, b.status;
    END IF;
    IF b.expires_at IS NOT NULL AND b.expires_at < now() THEN
        RAISE EXCEPTION 'bill % expired at %; send a new invoice', p_bill_id, b.expires_at;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM bill_items WHERE bill_id = b.id) THEN
        RAISE EXCEPTION 'bill % has no lines', p_bill_id;
    END IF;
    IF EXISTS (SELECT 1 FROM bill_items
               WHERE bill_id = b.id AND (needs_review OR product_id IS NULL OR unit_price = 0)) THEN
        RAISE EXCEPTION 'bill % has lines the shopkeeper must check first', p_bill_id;
    END IF;

    -- Free trial (plan 'free'): at most monthly_bill_limit confirmed bills IN TOTAL, one time only.
    -- Any other plan: no limit (NULL). If a number is set by hand, it counts this month (Pakistan time).
    -- Locking the shop row also makes bill numbers unique and in order.
    SELECT monthly_bill_limit, plan INTO v_lim, v_plan FROM shops WHERE id = p_shop_id FOR UPDATE;
    IF v_lim IS NOT NULL THEN
        SELECT count(*) INTO v_used FROM bills
        WHERE shop_id = p_shop_id AND bill_no IS NOT NULL
          AND (v_plan = 'free' OR confirmed_at >=
               (date_trunc('month', now() AT TIME ZONE 'Asia/Karachi') AT TIME ZONE 'Asia/Karachi'));
        IF v_used >= v_lim THEN
            RAISE EXCEPTION '% bill limit reached (% of %)',
                CASE WHEN v_plan = 'free' THEN 'free trial' ELSE 'monthly' END, v_used, v_lim;
        END IF;
    END IF;

    UPDATE shops SET next_bill_no = next_bill_no + 1 WHERE id = p_shop_id
    RETURNING next_bill_no - 1 INTO v_no;

    UPDATE bills SET status = 'confirmed', bill_no = v_no, confirmed_at = now(),
                     payment_details = COALESCE(payment_details,                       -- v1.3: counter bills never sent
                                                (SELECT payment_details FROM shops WHERE id = b.shop_id))
    WHERE id = b.id;

    INSERT INTO stock_movements (shop_id, product_id, movement_type, quantity_change, bill_item_id, reason, created_by_user_id)
    SELECT i.shop_id, i.product_id, 'sale', -i.quantity, i.id, 'Bill ' || v_no, p_user_id
    FROM bill_items i JOIN products p ON p.id = i.product_id
    WHERE i.bill_id = b.id AND p.item_type = 'goods';

    IF b.customer_id IS NOT NULL AND b.total > 0 THEN
        INSERT INTO khata_entries (shop_id, customer_id, entry_type, debit, bill_id, description, created_by_user_id)
        VALUES (p_shop_id, b.customer_id, 'sale', b.total, b.id, 'Bill ' || v_no, p_user_id);
    END IF;

    RETURN v_no;
END; $$;
