-- 0004 (Week 5, Backend fixes): allow the delete-shop script to remove a shop's history rows.
--
-- stock_movements and khata_entries are history: they can never be changed or deleted (0001).
-- ONE exception: the delete-shop script (python -m app.delete_shop) sets
--     shoppilot.deleting_shop = '<shop id>'
-- for its own transaction only. Then, and only for rows of THAT shop, DELETE is allowed.
-- Changing (UPDATE) history is still never allowed, and every other delete is still refused.
CREATE OR REPLACE FUNCTION history_is_read_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE'
       AND current_setting('shoppilot.deleting_shop', true) IS NOT NULL
       AND current_setting('shoppilot.deleting_shop', true) = OLD.shop_id::text THEN
        RETURN OLD;                                     -- the whole shop is being deleted on purpose
    END IF;
    RAISE EXCEPTION '% rows are history and cannot be changed or deleted; add a correcting row instead', TG_TABLE_NAME;
END; $$;

-- The lines of a confirmed, cancelled or expired bill can never change (0001): same single exception.
CREATE OR REPLACE FUNCTION bill_items_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_status TEXT;
BEGIN
    IF TG_OP = 'DELETE'
       AND current_setting('shoppilot.deleting_shop', true) IS NOT NULL
       AND current_setting('shoppilot.deleting_shop', true) = OLD.shop_id::text THEN
        RETURN OLD;                                     -- the whole shop is being deleted on purpose
    END IF;
    SELECT status INTO v_status FROM bills WHERE id = COALESCE(NEW.bill_id, OLD.bill_id);
    IF v_status NOT IN ('draft', 'sent') THEN
        RAISE EXCEPTION 'bill lines cannot change: the bill is %', v_status;
    END IF;
    RETURN COALESCE(NEW, OLD);
END; $$;
