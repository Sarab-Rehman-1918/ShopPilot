"""
bot/payment_check.py - the customer's payment screenshot, and the shopkeeper's Paid / Not paid.
Owner: Sarab (WBS task "Payment check", Week 4).

    customer sends a screenshot -> which bill is it for? (one unpaid bill: that one; more: he picks from a list)
                                -> the shopkeeper gets the picture with Paid and Not paid
    Paid     -> Ali's check: the bill is paid, the khata goes down, the customer gets a receipt
    Not paid -> nothing changes, the customer is told, and he can send another screenshot

The bot never decides whether money came: only the shopkeeper can, in his bank or JazzCash app.
A screenshot for an invoice that is not confirmed yet also confirms it (Ali's rule in record_screenshot).
"""
import logging

from sqlalchemy import text

from bot import limits, whatsapp
from bot.confirm_change import bill_lines, first_bill, load_bill, shop_side
from bot.messages import LIST_BUTTONS, SETTINGS, change_lines, fit_lines, msg, rs

log = logging.getLogger("uvicorn.error")
PICK = "waiting_pay_bill"
IMAGES = {"image/jpeg": "screenshot.jpg", "image/png": "screenshot.png"}


def unpaid_bills(conn, phone: str) -> list[dict]:
    """Every bill this phone can still pay, in any shop: confirmed with money due, or a waiting invoice."""
    return [dict(r) for r in conn.execute(text("""
        SELECT b.id, b.shop_id, b.bill_no, s.name AS shop, ps.due,
               EXISTS (SELECT 1 FROM payments p WHERE p.bill_id = b.id AND p.status = 'pending_check') AS checking
        FROM bills b JOIN customers c ON c.id = b.customer_id JOIN shops s ON s.id = b.shop_id AND s.is_active
        JOIN bill_payment_status ps ON ps.bill_id = b.id
        WHERE c.phone = :p AND ps.due > 0
          AND (b.status = 'confirmed' OR (b.status = 'sent' AND b.expires_at > now()))
        ORDER BY b.id DESC"""), {"p": phone}).mappings()]


def bill_of_message(conn, wamid: str | None) -> int | None:
    return conn.execute(text("SELECT bill_id FROM message_log WHERE wa_message_id = :w AND direction = 'out'"),
                        {"w": wamid}).scalar() if wamid else None


def wrote_today(conn, phone: str) -> bool:
    """WhatsApp allows a normal message only within 24 hours of the person's last one; after that a template."""
    return conn.execute(text("""SELECT 1 FROM message_log WHERE counterpart_phone = :p AND direction = 'in'
        AND created_at > now() - interval '23 hours 30 minutes' LIMIT 1"""), {"p": phone}).first() is not None


# ------------------------------------------------------------------------------- the customer
async def screenshot(chat, bills: list[dict]) -> None:
    """A picture from a customer. bills: his unpaid_bills()."""
    m = chat.m
    if m.mime not in IMAGES:                                # a PDF receipt: the shopkeeper's message needs a picture
        return await chat.say("SCREENSHOT_AS_PHOTO")
    answered = await chat.db(bill_of_message, m.reply_to)   # he replied to one invoice with the picture
    bills = [b for b in bills if b["id"] == answered] or bills
    free = [b for b in bills if not b["checking"]]
    if len(bills) != 1 and await chat.db(limits.day_left, chat.phone, chat.who.role) <= 0:
        return log.info("bot: day limit reached, picture not used")
    if bills and not free:
        chat.bill = bills[0]
        return await chat.extra("SCREENSHOT_ALREADY_SENT", shop=bills[0]["shop"])

    content, mime = await whatsapp.download_media(m.media_id)
    if mime not in IMAGES:
        return await chat.say("SCREENSHOT_AS_PHOTO")
    picture = await whatsapp.upload_media(content, IMAGES[mime], mime)      # a received file cannot be sent on as it is
    if not bills:
        return await no_bill(chat, picture)
    if len(bills) == 1:
        return await for_bill(chat, bills[0]["id"], m.media_id, picture)
    token = await chat.db(lambda c: c.execute(text("SELECT id FROM message_log WHERE wa_message_id = :w"),
                                              {"w": m.id}).scalar_one())
    was = chat.session["context"].get("was")
    await chat.wait_for(PICK, {**({"was": was} if was else {}), "proof": m.media_id, "picture": picture, "token": token}, 60 * 24)
    wamid = await whatsapp.send_list(chat.to, msg("BILL_PICK"), LIST_BUTTONS["BILL"], [
        (f"BILL:{b['id']}:{token}", f"Bill #{b['bill_no']}" if b["bill_no"] else "Naya invoice",
         f"Rs {rs(float(b['due']))}, {b['shop']}") for b in free[:10]])
    await chat.log_sent(wamid, chat.to, "interactive")


async def bill_picked(chat) -> None:
    _, bill_id, token = chat.m.choice
    context = chat.session["context"]
    if chat.session["state"] != PICK or chat.session["expired"] or context.get("token") != token:
        return                                              # an old list
    bills = await chat.db(unpaid_bills, chat.phone)
    await chat.wait_for("idle", {"was": context["was"]} if context.get("was") else {})
    bill = next((b for b in bills if b["id"] == bill_id), None)
    if bill is None:                                        # paid or cancelled in the meantime
        return await no_bill(chat, context["picture"])
    if bill["checking"]:
        chat.bill = bill
        return await chat.extra("SCREENSHOT_ALREADY_SENT", shop=bill["shop"])
    await for_bill(chat, bill_id, context["proof"], context["picture"])


async def for_bill(chat, bill_id: int, proof: str, picture: str) -> None:
    from backend.app.errors import AppError
    bill = chat.bill = await chat.db(load_bill, bill_id)
    shop = shop_side(chat, bill)
    # The first check always has its place. After "Not paid", another one only while the bill has messages left.
    again, sent = await chat.db(lambda c: (c.execute(text("SELECT count(*) FROM payments WHERE bill_id = :b AND status = "
                                                          "'rejected'"), {"b": bill_id}).scalar_one(), limits.used(c, bill_id)))
    if again and sent + 2 > SETTINGS["MAX_MESSAGES_PER_BILL"]:
        return await (chat.say("SCREENSHOT_LIMIT", shop=bill["shop"]) if sent < SETTINGS["MAX_MESSAGES_PER_BILL"]
                      else chat.blue_ticks())

    def record(conn):
        from backend.app.routers.payments import BillPaymentIn, bill_payment
        ways = {d.get("method") for d in conn.execute(text("SELECT payment_details FROM shops WHERE id = :s"),
                                                      {"s": bill["shop_id"]}).scalar() or []}
        from bot.order_flow import stock_warnings
        warnings = stock_warnings(conn, bill_id) if bill["change_count"] and bill["status"] == "sent" else []
        method = ways.pop() if len(ways) == 1 else "other"  # the picture does not say how he paid
        done = bill_payment(bill_id, BillPaymentIn(method=method, proof_media_id=proof), user=shop.who.user, conn=conn)
        return done, wrote_today(conn, shop.phone), warnings

    try:
        done, recent, warnings = await chat.db(record)
    except AppError as e:
        if e.code == "bill_limit_reached":
            if not await chat.db(limits.room, bill_id, 2):  # told before
                return await chat.blue_ticks()
            await chat.say("CONFIRM_LATER", shop=bill["shop"])
            limit = await chat.db(lambda c: c.execute(text("SELECT monthly_bill_limit FROM shops WHERE id = :s"),
                                                      {"s": bill["shop_id"]}).scalar())
            return await shop.say("PLAN_LIMIT_REACHED", limit=limit)
        if e.code in ("already_paid", "bill_expired", "bill_not_confirmed"):    # changed in the same moment
            return await no_bill(chat, picture)
        raise

    pay, name = done["payment"], "payment_check"
    values = [bill["customer"], f"bill #{done['bill']['bill_no']}", rs(pay["amount"])]
    try:
        if recent:
            changed = await what_changed(chat, bill)        # not told yet: in this message, so it costs nothing
            words = fit_lines(msg("PAYMENT_CARD", customer=values[0], bill=values[1].capitalize(), amount=values[2],
                                  changed="\n".join(["", *([changed, ""] if changed else []),
                                                     *([*warnings, ""] if warnings else [])]).rstrip("\n") + "\n"
                                  if changed or warnings else ""), 1024)
            wamid = await whatsapp.send_image_buttons(shop.to, picture, words, ["PAID", "NOT_PAID"], pay["id"])
        else:
            wamid = await whatsapp.send_template(shop.to, name, values, ref_id=pay["id"], media_id=picture)
    except whatsapp.WhatsAppError:
        # The shopkeeper never saw it, so forget it: the customer can send the screenshot again.
        await chat.db(lambda c: c.execute(text("DELETE FROM payments WHERE id = :p AND status = 'pending_check'"),
                                          {"p": pay["id"]}))
        await chat.say("ERROR_GENERIC")
        raise
    # With one phone as both shopkeeper and customer, this must not look like the newest invoice.
    await shop.log_sent(wamid, shop.to, "interactive" if recent else "template",
                        bill_id if shop.phone != chat.phone else None, None if recent else name)
    if done["confirmed_by_screenshot"]:
        await chat.extra("CONFIRMED_BY_PAYMENT", bill_no=done["bill"]["bill_no"], shop=bill["shop"])
    # Otherwise no "got it" message: the team keeps SCREENSHOT_RECEIVED off to save money.


async def what_changed(chat, bill: dict) -> str:
    """What the customer changed on this bill, if the shopkeeper was not told yet."""
    was = first_bill(chat, bill["id"])
    if not was:
        return ""
    await chat.wait_for("idle", {})
    changes = change_lines(was["lines"], await chat.db(bill_lines, bill))
    return f"✏️ *Order change hua hai:*\n{changes}" if changes else ""


async def no_bill(chat, picture: str) -> None:
    """Nothing to pay was found. The shopkeeper still gets the picture, if we know which shop it is."""
    rows = await chat.db(lambda c: [dict(r) for r in c.execute(text("""
        SELECT s.id AS shop_id, s.name AS shop, c.name AS customer, u.phone AS keeper FROM customers c
        JOIN shops s ON s.id = c.shop_id AND s.is_active
        JOIN LATERAL (SELECT phone FROM users WHERE shop_id = s.id AND role = 'owner' AND is_active
                      ORDER BY id LIMIT 1) u ON true
        WHERE c.phone = :p AND c.is_active"""), {"p": chat.phone}).mappings()])
    if len(rows) != 1 or not await chat.db(wrote_today, rows[0]["keeper"]):
        return await chat.say("SCREENSHOT_NO_SHOP")
    row = rows[0]
    wamid = await whatsapp.send_image(row["keeper"], picture, msg("SCREENSHOT_NO_BILL", customer=row["customer"]))
    from counter.usage import log_outgoing
    await chat.db(lambda c: log_outgoing(c, shop_id=row["shop_id"], wa_message_id=wamid, to_phone=row["keeper"],
                                         message_type="image"))
    await chat.say("NO_UNPAID_BILL", shop=row["shop"])


# ------------------------------------------------------------------------------- the shopkeeper
async def paid_tapped(chat) -> None:
    from backend.app.errors import AppError
    key, payment_id = chat.m.button
    if chat.who.role != "shopkeeper":
        return log.warning("bot: %s tapped by somebody who is not a shopkeeper", key)

    def check(conn):
        from backend.app.routers.payments import CheckIn, check_payment
        row = conn.execute(text("""
            SELECT p.status, b.id AS bill_id, b.bill_no, c.name AS customer, c.phone, s.name AS shop,
                   COALESCE((SELECT n.status FROM customer_consent_now n WHERE n.customer_id = c.id), '') AS consent
            FROM payments p JOIN bills b ON b.id = p.bill_id JOIN customers c ON c.id = b.customer_id
            JOIN shops s ON s.id = p.shop_id WHERE p.id = :p AND p.shop_id = :s FOR UPDATE OF p"""),
            {"p": payment_id, "s": chat.who.shop_id}).mappings().first()
        if row is None or row["status"] != "pending_check":
            return row, None, False                         # another shop's payment, or already checked
        try:
            done = check_payment(payment_id, CheckIn(result="paid" if key == "PAID" else "not_paid"),
                                 user=chat.who.user, conn=conn)
        except AppError as e:
            return row, e.code, False
        return row, done, wrote_today(conn, row["phone"])

    row, done, recent = await chat.db(check)
    if row is None:
        return log.warning("bot: %s tapped for a payment of another shop", key)
    chat.bill = {"id": row["bill_id"], "shop_id": chat.who.shop_id}
    if done is None or done == "already_checked":
        return await chat.extra("PAYMENT_ALREADY_CHECKED")
    if done in ("bill_cancelled", "bill_not_confirmed"):
        return await chat.extra("BILL_ALREADY_CANCELLED", bill_no=row["bill_no"])
    if done == "more_than_due":
        return await chat.extra("PAYMENT_MORE_THAN_DUE", bill_no=row["bill_no"])
    if isinstance(done, str):
        raise RuntimeError(done)

    told = False
    if row["consent"] != "opted_out":                       # after STOP he gets nothing from us
        try:
            told = await tell_customer(chat, key == "PAID", row, done, recent)
        except whatsapp.WhatsAppError as e:
            log.error("bot: payment answer not sent to the customer, %s", e)
    if key == "PAID":
        await chat.say("PAYMENT_MARKED_PAID", customer=row["customer"], amount=rs(done["payment"]["amount"]))
    else:
        await (chat.say("PAYMENT_MARKED_NOT_PAID", customer=row["customer"]) if told
               else chat.extra("PAYMENT_NOT_PAID_TELL_HIM", customer=row["customer"]))


async def tell_customer(chat, paid: bool, row, done: dict, recent: bool) -> bool:
    """The receipt, or "not received yet". False if WhatsApp's 24-hour rule does not allow it."""
    to, bill = row["phone"].lstrip("+"), done["bill"]
    amount, balance = rs(done["payment"]["amount"]), rs(max(0, done["customer_balance"] or 0))
    template = None
    if recent:
        if not paid:
            words = msg("PAYMENT_NOT_RECEIVED", shop=row["shop"])
        elif bill["due"] > 0:
            words = msg("PAYMENT_PARTIAL", amount=amount, bill_no=bill["bill_no"], due=rs(bill["due"]))
        else:
            words = msg("PAYMENT_CONFIRMED", amount=amount, bill_no=bill["bill_no"], shop=row["shop"], balance=balance)
        wamid = await whatsapp.send_text(to, words)
    elif paid:
        template = "payment_received"
        wamid = await whatsapp.send_template(to, template, [row["shop"], amount, f"bill #{bill['bill_no']}", balance])
    else:
        return False
    await chat.log_sent(wamid, to, "template" if template else "text", bill["id"], template)
    return True
