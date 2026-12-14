"""POST /bills/{bill_id}/cancel  (WBS Week 5: Bill cancel, Ali)

"Cancelling a bill puts stock and khata back exactly as they were." [Reverse entries in one transaction]

Everything below happens in ONE database transaction: all of it, or nothing.
  confirmed bill -> stock back:  one 'sale_cancel' movement per 'sale' movement of this bill (same quantity)
                 -> khata back:  one 'sale_cancel' CREDIT equal to the bill's 'sale' DEBIT
                    (done by the database function cancel_bill, so it cannot be done halfway)
  screenshots still waiting for Paid / Not paid -> 'rejected' (a cancelled bill cannot be paid any more)
  money already received:
     refund_payments = false (default) -> the payments stay; the khata then shows the money as the
                       customer's credit (the shop owes it, or it pays for the next bill)
     refund_payments = true            -> the shop gives the money back: each confirmed payment becomes
                       'reversed' and the database adds a 'payment_reversal' DEBIT. The khata is then
                       EXACTLY as it was before the bill.
  draft / sent / expired bill -> only marked cancelled (it never touched stock or khata)
Cancelling twice is safe: the second time nothing changes and the same bill comes back.
History is never deleted or edited: every reversal is a NEW row, so the khata shows what happened.
"""
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from ..db import get_conn
from ..deps import CurrentUser, current_user
from ..errors import AppError
from ..services import billing

router = APIRouter(tags=["Orders and bills"])


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
    refund_payments: bool = False

    @field_validator("reason")
    @classmethod
    def _reason(cls, v):
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("Write why the bill is cancelled (at least 3 letters)")
        return v


@router.post("/bills/{bill_id}/cancel", summary="Cancel a bill: stock and khata put back exactly")
def cancel_bill(bill_id: int, body: CancelIn, user: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    billing.expire_due(conn, user.shop_id)
    b = conn.execute(text("SELECT id, status, bill_no FROM bills WHERE id = :id AND shop_id = :sid FOR UPDATE"),
                     {"id": bill_id, "sid": user.shop_id}).mappings().first()
    if b is None:
        raise AppError(404, "not_found", "Bill not found")
    if b["status"] == "cancelled":
        return billing.bill_detail(conn, user.shop_id, bill_id)          # second tap: nothing changes

    rejected = conn.execute(text("""
        UPDATE payments SET status = 'rejected', checked_by_user_id = :uid, checked_at = now()
        WHERE bill_id = :id AND shop_id = :sid AND status = 'pending_check'"""),
        {"id": bill_id, "sid": user.shop_id, "uid": user.user_id}).rowcount
    refunded = 0
    if body.refund_payments:
        refunded = conn.execute(text("""
            UPDATE payments SET status = 'reversed', checked_by_user_id = :uid, checked_at = now()
            WHERE bill_id = :id AND shop_id = :sid AND status = 'confirmed'"""),
            {"id": bill_id, "sid": user.shop_id, "uid": user.user_id}).rowcount

    conn.execute(text("SELECT cancel_bill(:sid, :bid, :reason, :uid)"),
                 {"sid": user.shop_id, "bid": bill_id, "reason": body.reason, "uid": user.user_id})

    conn.execute(text("""
        INSERT INTO audit_logs (shop_id, user_id, action, table_name, row_id, old_values, new_values)
        VALUES (:sid, :uid, 'bill.cancelled', 'bills', :bid, CAST(:old AS jsonb), CAST(:new AS jsonb))"""),
        {"sid": user.shop_id, "uid": user.user_id, "bid": bill_id,
         "old": json.dumps({"status": b["status"], "bill_no": b["bill_no"]}),
         "new": json.dumps({"status": "cancelled", "reason": body.reason, "refund_payments": body.refund_payments,
                            "screenshots_rejected": rejected, "payments_refunded": refunded})})
    return billing.bill_detail(conn, user.shop_id, bill_id)
