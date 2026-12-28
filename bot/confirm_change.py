"""
bot/confirm_change.py - what happens after the invoice reached the customer.
Owner: Sarab (WBS task "Confirm and change", Week 4).

    Confirm -> Ali's confirm: ONE numbered bill, stock down, khata up. The customer is told. The shopkeeper only if
               the customer had changed the order: one message with what changed and the new bill.
    Change  -> settled with the customer:
               clear                 -> the bill is corrected and the new invoice sent to him at once
               "1 AC", several fit   -> he picks one from a list
               not clear             -> he is asked once more
               a discount            -> the shopkeeper gets it with a Change button and writes the change himself
               still not clear       -> he is told to talk to the shop; the bill stays as it is
    Two changes at most, and only while the bill has messages left (limits.py). A button counts only for the customer of that bill, and only on the newest invoice.
"""
import logging

from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy import text

from bot import change_reader, limits, whatsapp
from bot.messages import (CANCEL_WORDS, CHANGE_WORDS, CONFIRM_WORDS, LIMITS, NO_WORDS, SETTINGS, SILENT, YES_WORDS,
                          change_lines, fit, fit_lines, is_word, item_lines, msg, rs)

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
    shop.phone, shop.to, shop.bill = phone, phone.lstrip("+"), bill
    shop.who = Sender("shopkeeper", bill["shop_id"],
                      CurrentUser(bill["uid"], bill["shop_id"], bill["role"], bill["uname"], bill["uphone"]))
    return shop


async def button_tapped(chat) -> None:
    key, bill_id = chat.m.button
    bill = await chat.db(load_bill, bill_id, chat.m.reply_to)
    if bill is None:
        return
    chat.bill = bill
    own_shop = chat.who.role == "shopkeeper" and chat.who.shop_id == bill["shop_id"]
    if bill["customer_phone"] == chat.phone and not (own_shop and chat.m.reply_to and not bill["on_invoice"]):
        await (confirm(chat, bill) if key == "CONFIRM" else change(chat, bill))
    elif own_shop and key == "CHANGE":
        await fix(chat, bill)
    else:
        log.warning("bot: %s tapped by somebody who is not this bill's customer", key)


async def typed_answer(chat) -> bool:
    """The customer typed "confirm" / "haan" or "change" / "nahi" instead of tapping. Only if one invoice waits."""
    yes = is_word(chat.m.text, CONFIRM_WORDS | YES_WORDS)
    if not yes and not is_word(chat.m.text, CHANGE_WORDS | NO_WORDS):
        return False
    waiting = await chat.db(lambda c: c.execute(text("""
        SELECT b.id FROM bills b JOIN customers cu ON cu.id = b.customer_id JOIN shops s ON s.id = b.shop_id AND s.is_active
        WHERE cu.phone = :p AND b.status = 'sent' AND b.expires_at > now()"""), {"p": chat.phone}).scalars().all())
    if len(waiting) != 1:
        return False
    chat.bill = await chat.db(load_bill, waiting[0])
    await (confirm(chat, chat.bill) if yes else change(chat, chat.bill))
    return True


async def closed(chat, bill: dict, tapped: bool = True) -> bool:
    """Tell the customer why this invoice can no longer be used. False if it still can.
    tapped: a button under an invoice, which must be the newest one."""
    old = tapped and bill["newest"] and chat.m.reply_to and chat.m.reply_to != bill["newest"]
    if bill["status"] == "confirmed":
        await chat.extra("ALREADY_CONFIRMED")
    elif bill["status"] == "cancelled":
        await chat.extra("INVOICE_CANCELLED_CUSTOMER", shop=bill["shop"])
    elif bill["status"] == "expired":
        await chat.extra("INVOICE_EXPIRED_CUSTOMER", shop=bill["shop"])
    elif old or bill["changing"] or bill["status"] != "sent":
        await chat.extra("OLD_INVOICE_TAPPED", shop=bill["shop"])
    else:
        return False
    return True


def bill_lines(conn, bill: dict) -> list[dict]:
    from backend.app.services.billing import bill_detail
    return bill_detail(conn, bill["shop_id"], bill["id"])["lines"]


def first_bill(chat, bill_id: int) -> dict | None:
    """The bill as it was before the customer's first change. Kept in his session until he confirms."""
    was = chat.session["context"].get("was")
    return was if was and was["bill"] == bill_id else None


async def ask_what(chat, bill: dict, key: str = "CHANGE_ASK") -> None:
    """The bill's own items, and examples made from them."""
    lines = await chat.db(bill_lines, bill)
    one = lines[0] if lines else {"model": None, "description": "fan", "quantity": 1}
    await chat.say(key, items=item_lines(lines), name=fit(one["model"] or one["description"], 30), n=one["quantity"] + 1)


async def tell_shop_of_change(chat, shop, bill: dict, bill_no: int, recent: bool, warnings: list[str]) -> None:
    """The one message about a changed order, when the customer has confirmed it. If the bill has no message left for
    it, the change is written in the payment check instead (payment_check.py)."""
    was = first_bill(chat, bill["id"])
    if not bill["change_count"] and not was:
        return
    if not await chat.db(limits.room, bill["id"]):
        return
    lines, total = await chat.db(lambda c: (bill_lines(c, bill), c.execute(
        text("SELECT total FROM bills WHERE id = :b"), {"b": bill["id"]}).scalar_one()))
    changes = change_lines(was["lines"], lines) if was else "Customer ne change maanga tha."
    if was:
        await chat.wait_for("idle", {})
    if not changes:                                         # changed and changed back
        return
    if recent:
        words = msg("CHANGED_BILL_CONFIRMED", bill_no=bill_no, customer=bill["customer"], changes=changes,
                    items=item_lines(lines, 10), total=rs(float(total)))
        return await shop.write(fit_lines("\n\n".join([words, *warnings]), LIMITS["text"]))
    name = "order_confirmed_shop"                           # he last wrote over a day ago: only a template arrives
    try:
        wamid = await whatsapp.send_template(shop.to, name, [bill["customer"], str(bill_no), rs(float(total))])
    except whatsapp.WhatsAppError as e:                     # not approved yet: the dashboard still shows it
        return log.warning("bot: shopkeeper not told of a change, %s", e)
    await shop.log_sent(wamid, shop.to, "template", bill["id"], name)


# ------------------------------------------------------------------------------- Confirm
async def confirm(chat, bill: dict) -> None:
    from backend.app.errors import AppError
    if await closed(chat, bill):
        return
    shop = shop_side(chat, bill)

    def work(conn):
        from backend.app.routers.bills import confirm_bill
        from bot.order_flow import stock_warnings
        warnings = stock_warnings(conn, bill["id"]) if bill["change_count"] else []     # before the stock goes down
        done = confirm_bill(bill["id"], user=shop.who.user, conn=conn)
        limit, used = conn.execute(text("""
            SELECT s.monthly_bill_limit, (SELECT count(*) FROM bills b WHERE b.shop_id = s.id AND b.bill_no IS NOT NULL
                AND (s.plan = 'free' OR        -- the free trial counts all its bills, not only this month's
                     b.confirmed_at >= date_trunc('month', now() AT TIME ZONE 'Asia/Karachi') AT TIME ZONE 'Asia/Karachi'))
            FROM shops s WHERE s.id = :s"""), {"s": bill["shop_id"]}).one()
        total = conn.execute(text("SELECT total FROM bills WHERE id = :b"), {"b": bill["id"]}).scalar_one()
        recent = conn.execute(text("""SELECT 1 FROM message_log WHERE counterpart_phone = :p AND direction = 'in'
            AND created_at > now() - interval '23 hours 30 minutes' LIMIT 1"""), {"p": shop.phone}).first()
        return done, limit, used, total, recent is not None, warnings

    try:
        done, limit, used, total, recent, warnings = await chat.db(work)
    except AppError as e:
        if e.code == "bill_limit_reached":                  # the free trial's bills are used up
            if not await chat.db(limits.room, bill["id"], 2):       # told before
                return await chat.blue_ticks()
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
        await chat.wait_for("idle", {"was": first_bill(chat, bill["id"])} if first_bill(chat, bill["id"]) else {})
    if done["already_confirmed"]:
        return await chat.extra("ALREADY_CONFIRMED")
    await chat.extra("CONFIRMED_THANKS", shop=bill["shop"], bill_no=done["bill_no"])
    if bill["change_count"] or first_bill(chat, bill["id"]):
        await tell_shop_of_change(chat, shop, bill, done["bill_no"], recent, warnings)
    elif "CUSTOMER_CONFIRMED" in SILENT:
        pass                                                # no template either
    elif recent:
        await shop.say("CUSTOMER_CONFIRMED", customer=bill["customer"], bill_no=done["bill_no"], total=rs(float(total)))
    else:                                                   # he last wrote over a day ago: only a template arrives
        name = "order_confirmed_shop"
        wamid = await whatsapp.send_template(shop.to, name, [bill["customer"], str(done["bill_no"]), rs(float(total))])
        await shop.log_sent(wamid, shop.to, "template", bill["id"], name)
    warn_at = limit and -(-limit * SETTINGS["PLAN_WARN_PERCENT"] // 100)
    if limit and used == warn_at and recent:                # once, at 90% of the plan's bills
        shop.bill = None                                    # about the plan, not about this bill
        await shop.say("PLAN_LIMIT_NEAR", limit=limit, used=used)


# ------------------------------------------------------------------------------- Change: the customer
async def change(chat, bill: dict) -> None:
    if await closed(chat, bill):
        return
    if bill["change_count"] >= MAX_CHANGES:
        return await chat.extra("CHANGE_LIMIT_REACHED", shop=bill["shop"])
    waiting = chat.session["state"] == CHANGE and chat.session["context"].get("bill_id") == bill["id"]
    if waiting and not chat.session["expired"]:             # tapped again: the question is still there
        return await chat.blue_ticks()
    if not await chat.db(limits.room, bill["id"], 2):       # the question and the new invoice
        return await chat.extra("CHANGE_TALK_TO_SHOP", shop=bill["shop"])
    await wait_change(chat, bill["id"])
    await ask_what(chat, bill)


async def wait_change(chat, bill_id: int, **more) -> None:
    was = first_bill(chat, bill_id)
    await chat.wait_for(CHANGE, {"bill_id": bill_id, **({"was": was} if was else {}), **more},
                        60 * SETTINGS["INVOICE_VALID_HOURS"])


async def change_written(chat) -> None:
    """The customer's answer to "what should change?": words, a voice note, or a product picked from the list."""
    m, context = chat.m, chat.session["context"]
    bill = await chat.db(load_bill, context["bill_id"])
    if bill is None or bill["customer_phone"] != chat.phone:
        return await chat.wait_for("idle", {})
    chat.bill = bill
    request, picks, words = None, context.get("picks", {}), context.get("words", "")
    if m.kind == "choice":
        kind, *ids = m.choice or (None,)
        if kind != "ADD" or len(ids) != 3 or not context.get("request") or ids[:2] != [bill["id"], context["n"]]:
            return                                          # an old list
        request, picks = change_reader.ChangeRequest.model_validate(context["request"]), {**picks, str(ids[1]): ids[2]}
    else:
        if m.kind == "audio" and not await chat.hear():     # a spoken change is read like a written one
            return
        if m.kind != "text":                                # a contact, a location, ...: the question is still there
            return await chat.blue_ticks()
        if is_word(m.text, CHANGE_WORDS):
            return await chat.blue_ticks()
        if is_word(m.text, CONFIRM_WORDS | YES_WORDS):      # he changed his mind: the bill is fine as it is
            return await confirm(chat, bill)
        if is_word(m.text, CANCEL_WORDS | NO_WORDS):
            was = first_bill(chat, bill["id"])
            await chat.wait_for("idle", {"was": was} if was else {})
            return await chat.extra("CHANGE_CANCELLED")
        words = fit(f"{words}, {m.text}" if words else m.text, 500)
    if await closed(chat, bill, tapped=False):
        return await chat.wait_for("idle", {})

    shop = shop_side(chat, bill)
    lines = await chat.db(bill_lines, bill)
    if request is None:
        request = await run_in_threadpool(change_reader.read_change, m.text, lines)
        asked_for = context.get("request")                  # "kaun sa AC?" -> "Gree 1.5 ton": goes on with that change
        if asked_for and request.clear and len(request.changes) == 1 and request.changes[0].action == "add":
            before = change_reader.ChangeRequest.model_validate(asked_for)
            item, said = request.changes[0].item, before.changes[context["n"]].item
            if item and item.quantity == 1:
                item = item.model_copy(update={"quantity": said.quantity, "unit": item.unit or said.unit})
            before.changes[context["n"]].item, request = item, before
        else:
            picks = {}
    if request.for_shop:                                    # to the shop, the answer to him, and the new invoice
        if await chat.db(limits.room, bill["id"], 3):
            return await to_shopkeeper(chat, shop, bill, words, lines)
        return await talk_to_shop(chat, bill)
    try:
        await correct(shop, bill, request, lines, by_customer=True, picks=picks)
    except change_reader.Unclear as e:
        tries = context.get("tries", 0)
        if (tries and not e.ids) or not await chat.db(limits.room, bill["id"], 2):      # one question, one new invoice
            return await talk_to_shop(chat, bill)
        if e.ids:                                           # several products fit: he picks, that is not a mistake
            products = await chat.db(lambda c: _products(c, bill["shop_id"]))
            await wait_change(chat, bill["id"], request=request.model_dump(mode="json"), picks=picks, n=e.n,
                              words=words, tries=tries)
            return await chat.send_list(msg("CHANGE_WHICH_ITEM", text=fit(e.words, 60)), "CHANGE", [
                (f"ADD:{bill['id']}:{e.n}:{i}", products[i]["display_name"],
                 f"{fit(products[i]['display_name'], 50)}, Rs {rs(float(products[i]['retail_price']))}") for i in e.ids])
        if e.words:                                         # the shop has nothing like it
            await wait_change(chat, bill["id"], request=request.model_dump(mode="json"), picks=picks, n=e.n,
                              words=words, tries=tries + 1)
            return await chat.say("CHANGE_ITEM_NOT_FOUND", text=fit(e.words, 60))
        await wait_change(chat, bill["id"], words=words, tries=tries + 1)
        return await ask_what(chat, bill, "CHANGE_ASK_AGAIN")
    was = first_bill(chat, bill["id"]) or {
        "bill": bill["id"], "lines": [[x["product_id"], x["quantity"], x["description"]] for x in lines]}
    await chat.wait_for("idle", {"was": was})
    sent = await shop.send_bill(bill["id"], bill["customer"], "CHANGE_DONE", text=words, n=bill["change_count"] + 1)
    if not sent:
        await chat.extra("CHANGE_RECEIVED", shop=bill["shop"])


async def talk_to_shop(chat, bill: dict) -> None:
    """It cannot be settled here: nothing changes, and he can still confirm the bill he has."""
    was = first_bill(chat, bill["id"])
    await chat.wait_for("idle", {"was": was} if was else {})
    await chat.extra("CHANGE_TALK_TO_SHOP", shop=bill["shop"])


def _products(conn, shop_id: int) -> dict[int, dict]:
    from bot.order_flow import shop_products
    return shop_products(conn, shop_id)


async def to_shopkeeper(chat, shop, bill: dict, words: str, lines: list[dict]) -> None:
    """Only the shop can answer (a discount)."""
    was = first_bill(chat, bill["id"]) or {
        "bill": bill["id"], "lines": [[x["product_id"], x["quantity"], x["description"]] for x in lines]}
    await chat.wait_for("idle", {"was": was})
    count = await chat.db(ask_shopkeeper, shop, bill["id"])
    if count is None:
        return await chat.say("CHANGE_LIMIT_REACHED", shop=bill["shop"])
    question = msg("CHANGE_FORWARD", customer=bill["customer"], text=fit(words, 200), n=count, items=item_lines(lines, 4),
                   name=fit(lines[0]["model"] or lines[0]["description"], 30), q=lines[0]["quantity"] + 1)
    wamid = await whatsapp.send_buttons(shop.to, fit_lines(question, 1024), ["CHANGE"], bill["id"])
    # With one phone as both shopkeeper and customer, this must not look like the newest invoice.
    await shop.log_sent(wamid, shop.to, "interactive", bill["id"] if shop.phone != chat.phone else None)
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


async def correct(shop, bill: dict, request, lines: list[dict], by_customer: bool, picks: dict | None = None) -> None:
    """Change the bill's lines. Raises Unclear (and changes nothing) if anything is not certain."""
    from backend.app.routers.bills import BillPatch, patch_bill
    from backend.app.services.billing import bill_detail
    from bot.order_flow import shop_products, stock_warnings

    products = await shop.db(shop_products, bill["shop_id"])
    after = await run_in_threadpool(change_reader.new_lines, request, lines, products, shop.match, shop.pieces, picks)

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
    if warnings and not by_customer and await shop.db(limits.room, bill["id"], 2):      # after a customer's change: told when he confirms
        await shop.write("\n".join(warnings))


# ------------------------------------------------------------------------------- Change: the shopkeeper
async def fix(chat, bill: dict) -> None:
    """The shopkeeper tapped Change under a customer's message."""
    from bot.order_flow import ITEM, NAME
    chat.bill = bill
    if chat.session["state"] in (NAME, ITEM) and not chat.session["expired"]:
        chat.bill = None                                    # about the waiting order, not about this bill
        return await chat.still_waiting() if chat.session["state"] == NAME else await chat.next_step()
    if not await editable(chat, bill):
        return
    again = chat.session["state"] == FIX and chat.session["context"].get("bill_id") == bill["id"]
    await chat.wait_for(FIX, {"bill_id": bill["id"]})
    # The message above the button already says how to write it. Asked again only if the bill has messages left.
    if not again and await chat.db(limits.room, bill["id"], 2):
        await ask_what(chat, bill)
    else:
        await chat.blue_ticks()


async def editable(chat, bill: dict) -> bool:
    if bill["status"] == "sent":
        return True
    if bill["status"] == "expired":
        await chat.extra("INVOICE_EXPIRED_SHOPKEEPER", customer=bill["customer"])
    else:
        await chat.extra("BILL_NOT_EDITABLE")
    return False


async def fix_written(chat) -> None:
    bill = chat.bill = await chat.db(load_bill, chat.session["context"]["bill_id"])
    if bill and is_word(chat.m.text, CANCEL_WORDS | NO_WORDS):
        await chat.wait_for("idle", {})
        return await chat.extra("CHANGE_CANCELLED")
    if bill is None or bill["shop_id"] != chat.who.shop_id or not await editable(chat, bill):
        return await chat.wait_for("idle", {})
    try:
        lines = await chat.db(bill_lines, bill)
        request = await run_in_threadpool(change_reader.read_change, chat.m.text, lines)
        await correct(chat, bill, request, lines, by_customer=False)
    except change_reader.Unclear as e:                      # stays waiting: he can write it again
        if not await chat.db(limits.room, bill["id"], 2):   # the question and the new invoice
            await chat.wait_for("idle", {})
            return await chat.extra("CHANGE_GIVE_UP", customer=bill["customer"])
        if not e.words:
            return await chat.say("CHANGE_NOT_CLEAR")
        names = "\n" + "\n".join(e.choices) if e.choices else ""
        return await chat.write(msg("ITEM_NOT_UNDERSTOOD", text=fit(e.words, 100)) + names)
    await chat.wait_for("idle", {})
    await chat.send_bill(bill["id"], bill["customer"])
