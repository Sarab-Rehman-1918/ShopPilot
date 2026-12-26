"""
bot/confirm_change.py - what happens after the invoice reached the customer.
Owner: Sarab (WBS task "Confirm and change", Week 4).

    Confirm -> Ali's confirm: ONE numbered bill, stock down, khata up. Customer and shopkeeper are told.
    Change  -> "what should change?" -> clear:     the bill is corrected and the new invoice sent at once
                                        not clear: the shopkeeper gets the message with a Change button, writes the
                                                   change himself, and the new invoice goes to the customer
    Two changes at most. A button counts only for the customer of that bill, and only on the newest invoice.
"""
import logging

from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy import text

from bot import change_reader, whatsapp
from bot.messages import CANCEL_WORDS, SETTINGS, SILENT, fit, is_word, msg, rs

log = logging.getLogger("uvicorn.error")
CHANGE, FIX = "waiting_change_text", "waiting_change_fix"
MAX_CHANGES = SETTINGS["MAX_CHANGES"]


def load_bill(conn, bill_id: int, reply_to: str | None = None) -> dict | None:
    row = conn.execute(text("""
        SELECT b.id, b.shop_id, b.total, b.change_count, s.name AS shop, cu.name AS customer, cu.phone AS customer_phone,
               CASE WHEN b.status = 'sent' AND b.expires_at <= now() THEN 'expired' ELSE b.status END AS status,
               u.id AS uid, u.role, u.name AS uname, u.phone AS uphone, asked.counterpart_phone AS asked_by,
               newest.wa_message_id AS newest, COALESCE(newest.created_at < b.sent_at, false) AS changing,
               EXISTS (SELECT 1 FROM message_log t WHERE t.wa_message_id = :r AND t.bill_id = b.id) AS on_invoice
        FROM bills b JOIN shops s ON s.id = b.shop_id JOIN customers cu ON cu.id = b.customer_id
        JOIN users u ON u.id = b.created_by_user_id
        LEFT JOIN orders o ON o.id = b.order_id LEFT JOIN message_log asked ON asked.id = o.message_id
        LEFT JOIN LATERAL (SELECT wa_message_id, created_at FROM message_log
                           WHERE bill_id = b.id AND direction = 'out' AND counterpart_phone = cu.phone
                             AND message_type IN ('interactive', 'template') AND status <> 'failed'
                           ORDER BY id DESC LIMIT 1) newest ON true
        WHERE b.id = :b AND s.is_active"""), {"b": bill_id, "r": reply_to}).mappings().first()
    return dict(row) if row else None


def shop_side(chat, bill: dict):
    """The same tools as chat, but talking to the shopkeeper who sent this order."""
    from backend.app.deps import CurrentUser
    from bot.order_flow import PHONE, Chat, Sender
    shop = Chat(chat.m, chat.engine, chat._reply, chat.lock)
    phone = bill["asked_by"] if bill["asked_by"] and PHONE.match(bill["asked_by"]) else bill["uphone"]
    shop.phone, shop.to = phone, phone.lstrip("+")
    shop.who = Sender("shopkeeper", bill["shop_id"],
                      CurrentUser(bill["uid"], bill["shop_id"], bill["role"], bill["uname"], bill["uphone"]))
    return shop


async def button_tapped(chat) -> None:
    key, bill_id = chat.m.button
    bill = await chat.db(load_bill, bill_id, chat.m.reply_to)
    if bill is None:
        return
    own_shop = chat.who.role == "shopkeeper" and chat.who.shop_id == bill["shop_id"]
    if bill["customer_phone"] == chat.phone and not (own_shop and chat.m.reply_to and not bill["on_invoice"]):
        await (confirm(chat, bill) if key == "CONFIRM" else change(chat, bill))
    elif own_shop and key == "CHANGE":
        await fix(chat, bill)
    else:
        log.warning("bot: %s tapped by somebody who is not this bill's customer", key)


async def closed(chat, bill: dict) -> bool:
    """Tell the customer why this invoice can no longer be used. False if it still can."""
    old = bill["newest"] and chat.m.reply_to and chat.m.reply_to != bill["newest"]
    if bill["status"] == "confirmed":
        await chat.say("ALREADY_CONFIRMED")
    elif bill["status"] == "cancelled":
        await chat.say("INVOICE_CANCELLED_CUSTOMER", shop=bill["shop"])
    elif bill["status"] == "expired":
        await chat.say("INVOICE_EXPIRED_CUSTOMER", shop=bill["shop"])
    elif old or bill["changing"] or bill["status"] != "sent":
        await chat.say("OLD_INVOICE_TAPPED", shop=bill["shop"])
    else:
        return False
    return True


# ------------------------------------------------------------------------------- Confirm
async def confirm(chat, bill: dict) -> None:
    from backend.app.errors import AppError
    if await closed(chat, bill):
        return
    shop = shop_side(chat, bill)

    def work(conn):
        from backend.app.routers.bills import confirm_bill
        done = confirm_bill(bill["id"], user=shop.who.user, conn=conn)
        limit, used = conn.execute(text("""
            SELECT s.monthly_bill_limit, (SELECT count(*) FROM bills b WHERE b.shop_id = s.id AND b.bill_no IS NOT NULL
                AND b.confirmed_at >= date_trunc('month', now() AT TIME ZONE 'Asia/Karachi') AT TIME ZONE 'Asia/Karachi')
            FROM shops s WHERE s.id = :s"""), {"s": bill["shop_id"]}).one()
        total = conn.execute(text("SELECT total FROM bills WHERE id = :b"), {"b": bill["id"]}).scalar_one()
        recent = conn.execute(text("""SELECT 1 FROM message_log WHERE counterpart_phone = :p AND direction = 'in'
            AND created_at > now() - interval '23 hours 30 minutes' LIMIT 1"""), {"p": shop.phone}).first()
        return done, limit, used, total, recent is not None

    try:
        done, limit, used, total, recent = await chat.db(work)
    except AppError as e:
        if e.code == "bill_limit_reached":                  # the Free plan's bills are used up
            await chat.say("CONFIRM_LATER", shop=bill["shop"])
            limit = await chat.db(lambda c: c.execute(text("SELECT monthly_bill_limit FROM shops WHERE id = :s"),
                                                      {"s": bill["shop_id"]}).scalar())
            return await shop.say("PLAN_LIMIT_REACHED", limit=limit)
        # Closed in the same moment (cancelled or expired): say what it is now.
        now = await chat.db(load_bill, bill["id"], chat.m.reply_to)
        if not await closed(chat, now):
            raise
        return
    if chat.session["state"] == CHANGE:
        await chat.wait_for("idle", {})
    if done["already_confirmed"]:
        return await chat.say("ALREADY_CONFIRMED")
    await chat.say("CONFIRMED_THANKS", shop=bill["shop"], bill_no=done["bill_no"])
    if "CUSTOMER_CONFIRMED" in SILENT:
        pass                                                # no template either
    elif recent:
        await shop.say("CUSTOMER_CONFIRMED", customer=bill["customer"], bill_no=done["bill_no"], total=rs(float(total)))
    else:                                                   # he last wrote over a day ago: only a template arrives
        name = "order_confirmed_shop"
        wamid = await whatsapp.send_template(shop.to, name, [bill["customer"], str(done["bill_no"]), rs(float(total))])
        await shop.log_sent(wamid, shop.to, "template", bill["id"], name)
    warn_at = limit and -(-limit * SETTINGS["PLAN_WARN_PERCENT"] // 100)
    if limit and used == warn_at and recent:                # once, at 90% of the plan's bills
        await shop.say("PLAN_LIMIT_NEAR", limit=limit, used=used)


# ------------------------------------------------------------------------------- Change: the customer
async def change(chat, bill: dict) -> None:
    if await closed(chat, bill):
        return
    if bill["change_count"] >= MAX_CHANGES:
        await chat.say("CHANGE_LIMIT_REACHED", shop=bill["shop"])
        return await shop_side(chat, bill).say("CHANGE_LIMIT_SHOPKEEPER", customer=bill["customer"])
    await chat.wait_for(CHANGE, {"bill_id": bill["id"]}, 60 * SETTINGS["INVOICE_VALID_HOURS"])
    await chat.say("CHANGE_ASK")


async def change_written(chat) -> None:
    """The customer's answer to "what should change?"."""
    m = chat.m
    if m.kind == "audio" and not await chat.hear():         # a spoken change is read like a written one
        return
    if m.kind != "text":
        return await chat.say("CHANGE_ASK")
    bill = await chat.db(load_bill, chat.session["context"]["bill_id"])
    await chat.wait_for("idle", {})
    if is_word(m.text, CANCEL_WORDS):
        return await chat.say("CHANGE_CANCELLED")
    if bill is None or bill["customer_phone"] != chat.phone or await closed(chat, bill):
        return
    shop = shop_side(chat, bill)
    words = fit(m.text, 500)
    try:
        await correct(shop, bill, m.text, by_customer=True)
    except change_reader.Unclear:
        count = await chat.db(ask_shopkeeper, shop, bill["id"])
        if count is None:
            return await chat.say("CHANGE_LIMIT_REACHED", shop=bill["shop"])
        wamid = await whatsapp.send_buttons(
            shop.to, msg("CHANGE_FORWARD", customer=bill["customer"], text=words, n=count), ["CHANGE"], bill["id"])
        # With one phone as both shopkeeper and customer, this must not look like the newest invoice.
        await shop.log_sent(wamid, shop.to, "interactive", bill["id"] if shop.phone != chat.phone else None)
        return await chat.say("CHANGE_RECEIVED", shop=bill["shop"])
    sent = await shop.send_bill(bill["id"], bill["customer"], "CHANGE_DONE", text=words, n=bill["change_count"] + 1)
    if not sent:
        await chat.say("CHANGE_RECEIVED", shop=bill["shop"])


def ask_shopkeeper(conn, shop, bill_id: int) -> int | None:
    """Count the change now. None if two were already used."""
    from backend.app.errors import AppError
    from backend.app.routers.bills import BillPatch, patch_bill
    try:
        return patch_bill(bill_id, BillPatch(customer_change_request=True), user=shop.who.user, conn=conn)["change_count"]
    except AppError as e:
        if e.code != "change_limit_reached":
            raise
        return None


async def correct(shop, bill: dict, words: str, by_customer: bool) -> None:
    """Change the bill's lines. Raises Unclear (and changes nothing) if anything is not certain."""
    from backend.app.routers.bills import BillPatch, patch_bill
    from backend.app.services.billing import bill_detail
    from bot.order_flow import shop_products, stock_warnings

    lines, products = await shop.db(lambda c: (bill_detail(c, bill["shop_id"], bill["id"])["lines"],
                                               shop_products(c, bill["shop_id"])))
    request = await run_in_threadpool(change_reader.read_change, words, lines)
    after = await run_in_threadpool(change_reader.new_lines, request, lines, products, shop.match, shop.pieces)

    def save(conn):
        try:
            patch = BillPatch(lines=after, customer_change_request=by_customer)
        except ValidationError:                             # for example a quantity over 100,000
            raise change_reader.Unclear() from None
        now = bill_detail(conn, bill["shop_id"], bill["id"])["lines"]
        same = [(x["product_id"], x["quantity"]) for x in now] == [(x["product_id"], x["quantity"]) for x in lines]
        result = patch_bill(bill["id"], patch, user=shop.who.user, conn=conn)
        if not same or any(x["needs_review"] for x in result["lines"]):     # edited meanwhile, or a hidden product
            raise change_reader.Unclear()
        return stock_warnings(conn, bill["id"])

    warnings = await shop.db(save)
    if warnings:
        await shop.write("\n".join(warnings))


# ------------------------------------------------------------------------------- Change: the shopkeeper
async def fix(chat, bill: dict) -> None:
    """The shopkeeper tapped Change under a customer's message."""
    from bot.order_flow import ITEM, NAME
    if chat.session["state"] in (NAME, ITEM) and not chat.session["expired"]:
        return await chat.say("ORDER_STILL_WAITING") if chat.session["state"] == NAME else await chat.next_step()
    if not await editable(chat, bill):
        return
    await chat.wait_for(FIX, {"bill_id": bill["id"]})
    await chat.say("CHANGE_ASK")


async def editable(chat, bill: dict) -> bool:
    if bill["status"] == "sent":
        return True
    if bill["status"] == "expired":
        await chat.say("INVOICE_EXPIRED_SHOPKEEPER", customer=bill["customer"])
    else:
        await chat.say("BILL_NOT_EDITABLE")
    return False


async def fix_written(chat) -> None:
    bill = await chat.db(load_bill, chat.session["context"]["bill_id"])
    if is_word(chat.m.text, CANCEL_WORDS):
        await chat.wait_for("idle", {})
        return await chat.say("CHANGE_CANCELLED")
    if bill is None or bill["shop_id"] != chat.who.shop_id or not await editable(chat, bill):
        return await chat.wait_for("idle", {})
    try:
        await correct(chat, bill, chat.m.text, by_customer=False)
    except change_reader.Unclear as e:                      # stays waiting: he can write it again
        if not e.words:
            return await chat.say("CHANGE_NOT_CLEAR")
        names = "\n" + "\n".join(e.choices) if e.choices else ""
        return await chat.write(msg("ITEM_NOT_UNDERSTOOD", text=fit(e.words, 100)) + names)
    await chat.wait_for("idle", {})
    await chat.send_bill(bill["id"], bill["customer"])
