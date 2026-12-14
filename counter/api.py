"""
counter/api.py - GET /api/v1/messages/usage for the dashboard (as in Ali's API list, "System").
Owner: Abdul Hannan (WBS task "Message counter", Week 3).

server/main.py adds this to Ali's backend, so it uses the same login: the shop always comes
from the login token, never from the request.
"""
from fastapi import APIRouter, Depends, Query

from backend.app.db import get_conn
from backend.app.deps import CurrentUser, current_user
from backend.app.errors import field_error

from .usage import month_usage, parse_month

router = APIRouter(tags=["System"])


@router.get("/messages/usage", summary="WhatsApp messages and cost this month (message counter)")
def get_messages_usage(month: str | None = Query(default=None, description="YYYY-MM; empty = this month"),
                       user: CurrentUser = Depends(current_user), conn=Depends(get_conn)):
    """A message costs money only when Meta says pricing type 'regular' AND it was delivered.
    Cost = Meta's USD price x our USD-to-PKR rate, both from the whatsapp_rates table for that day.
    billable_without_rate > 0 means a rate row is missing for a category.
    budget_state: no_budget / ok / near (80% or more) / reached."""
    try:
        m = parse_month(month)
    except ValueError as e:
        raise field_error("month", str(e), "invalid_format")
    return month_usage(conn, user.shop_id, m)
