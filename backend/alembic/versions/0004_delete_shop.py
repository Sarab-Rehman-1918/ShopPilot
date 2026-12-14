"""0004: the delete-shop script may delete ONE shop's history rows (stock movements, khata, confirmed bill lines)
while it runs."""
from alembic import op

from app.db import ROOT, run_sql_file

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file(op.get_bind(), ROOT / "db" / "sql" / "0004_delete_shop.sql")


def downgrade() -> None:
    op.execute("""
CREATE OR REPLACE FUNCTION history_is_read_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% rows are history and cannot be changed or deleted; add a correcting row instead', TG_TABLE_NAME;
END; $$;""")
    op.execute("""
CREATE OR REPLACE FUNCTION bill_items_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_status TEXT;
BEGIN
    SELECT status INTO v_status FROM bills WHERE id = COALESCE(NEW.bill_id, OLD.bill_id);
    IF v_status NOT IN ('draft', 'sent') THEN
        RAISE EXCEPTION 'bill lines cannot change: the bill is %', v_status;
    END IF;
    RETURN COALESCE(NEW, OLD);
END; $$;""")
