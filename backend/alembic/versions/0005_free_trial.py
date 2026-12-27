"""0005: the Free plan becomes a free trial: 20 bills, one time only (it was 100 bills a month)."""
from alembic import op

from app.db import ROOT, run_sql_file

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_sql_file(op.get_bind(), ROOT / "db" / "sql" / "0005_free_trial.sql")


def downgrade() -> None:
    op.execute("ALTER TABLE shops ALTER COLUMN monthly_bill_limit SET DEFAULT 100")
    op.execute("UPDATE shops SET monthly_bill_limit = 100 WHERE plan = 'free' AND monthly_bill_limit = 20")
    # confirm_bill exactly as in 0001 (100 bills a month)
    sql = (ROOT / "db" / "sql" / "0001_schema.sql").read_text(encoding="utf-8")
    start = sql.index("CREATE FUNCTION confirm_bill(")
    end = sql.index("END; $$;", start) + len("END; $$;")
    old = sql[start:end].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    with op.get_bind().connection.cursor() as cur:      # straight to the driver: the function has % signs
        cur.execute(old)
