"""
bot/messages.py - every message the ShopPilot WhatsApp bot sends, in one place.
Owner: Sarab (WBS task "Bot messages", Week 1). Language: short Roman Urdu.

HOW TO USE IN CODE
    from messages import msg, rs, BUTTONS, TEMPLATES
    text = msg("PAYMENT_CONFIRMED", amount=rs(22560), bill_no=2, shop="ABC Traders", balance=rs(0))

THE TWO KINDS OF MESSAGES
1. REPLIES   - normal text. Allowed only within 24 hours after that person last wrote to the bot.
               Free for the first 1,000 a month on our number, then billed.
2. TEMPLATES - pre-approved messages. Needed when the person has NOT written in the last 24 hours.
               Always billed (about Rs 4.2 each). Meta must approve them first (task "Invoice templates").
               {{1}}, {{2}} ... are Meta's blanks, filled in order from the "params" list.

RULES FOR ANYONE EDITING THIS FILE (run  py test_messages.py  after every edit)
- Change only the words inside the quotes. Never change {names} or {{numbers}}.
- Customers see the shared ShopPilot number, not the shop's, so name the shop in messages to customers.
- Short and clear. One idea per message. No emojis.
- Reply buttons: max 3, each label max 20 characters.
- List menus: button label max 20 characters, each row title max 24, max 10 rows.
- Template body: max 1024 characters, no line breaks, must not start or end with {{n}},
  two {{n}} must never sit next to each other. Template footer: max 60 characters, no {{n}}.
- Never put real customer names or phone numbers here. Examples use demo data only.
- Do not send a reply to every message: stickers, reactions and unknown numbers cost money and
  annoy people. Each entry below says WHEN it is sent.
"""

import re
import unicodedata

# ---------------------------------------------------------------------------
# WhatsApp limits (checked by test_messages.py)
# ---------------------------------------------------------------------------
LIMITS = {
    "text": 4096,             # normal reply
    "button": 20,             # reply-button label
    "list_button": 20,        # the button that opens a list menu
    "list_row_title": 24,     # each choice in a list menu
    "list_row_description": 72,
    "list_rows": 10,          # choices in one list menu, all sections together
    "template_body": 1024,
    "template_footer": 60,
}

# ---------------------------------------------------------------------------
# Timings and counts used with these messages (the team can change the numbers)
# ---------------------------------------------------------------------------
SETTINGS = {
    "NAME_WAIT_SECONDS": 15,        # after a forwarded order, wait this long for the name before asking
    "ORDER_TIMEOUT_MINUTES": 30,    # an order with no customer name is dropped after this
    "INVOICE_VALID_HOURS": 24,      # an invoice must be confirmed within this time
    "MAX_CHANGES": 2,               # a customer can ask for changes this many times per invoice
    "PIN_TRIES": 3,                 # wrong PINs allowed before a lock
    "PIN_LOCK_MINUTES": 30,
    "VOICE_MAX_SECONDS": 120,       # longer voice notes are not transcribed (costs money)
    "UNKNOWN_SENDER_REPLY_HOURS": 24,  # reply to an unknown number at most once in this time
    # Every message costs about Rs 4.20 and a bill earns about Rs 30 (Rs 1,500 for 50 bills), so:
    "MAX_MESSAGES_PER_BILL": 7,     # invoice, questions, changes, payment check and receipt together (bot/limits.py)
                                    # stricter: 6 here and 3 in the next line, always together
    "MAX_QUESTIONS_PER_ORDER": 4,   # to the shopkeeper before the invoice; then the order is dropped
    "DAY_SHOPKEEPER": 60,           # messages about no bill (help, errors, khata, stock) to one phone in 24 hours
    "DAY_CUSTOMER": 30,
    "DAY_UNKNOWN": 10,
    "LOW_STOCK_HOUR": 20,           # daily low-stock alert at 8 pm (Asia/Karachi)
    "PLAN_WARN_PERCENT": 90,
    "BUDGET_WARN_PERCENT": 80,
    "REMINDER_GAP_DAYS": 7,         # bot reminder (if switched on): once per bill per 7 days
}

# False: a shared contact is saved at once, with no Haan / Nahi question (one message less, about Rs 4).
# The shopkeeper is told in the steps to share only customers who agreed: Meta requires that they agreed.
ASK_CONTACT_CONSENT = False

# ---------------------------------------------------------------------------
# Messages the bot does NOT send, because each one costs money (about Rs 4) and only repeats what the
# shopkeeper already knows or can see on the dashboard. The work itself is still done. Instead his own
# message gets blue ticks (free): blue ticks and no answer = done. A problem is always told.
# To send one again, delete its line here.
# ---------------------------------------------------------------------------
SILENT = {
    "INVOICE_SENT",             # if the invoice could NOT go to the customer, he gets the PDF
    "CUSTOMER_CONFIRMED",       # the payment message and the dashboard show it
    "PAYMENT_MARKED_NOT_PAID",  # he tapped Not paid himself; if the customer could NOT be told, he hears it
    "PAYMENT_MARKED_PAID",      # he tapped Paid himself; the customer gets the receipt
    "DELIVERED",                # he wrote it himself
    "CHANGE_DONE",              # he is told once, when the customer confirms the new bill (CHANGED_BILL_CONFIRMED)
}

# ---------------------------------------------------------------------------
# Words people type (lower case, compared after cleaning; Urdu script included)
# ---------------------------------------------------------------------------
STOP_WORDS = {"stop", "band", "band karo", "band karein", "unsubscribe", "بند"}
START_WORDS = {"start", "shuru", "chalu", "dobara shuru", "شروع"}
HELP_WORDS = {"help", "madad", "menu", "مدد"}
YES_WORDS = {"haan", "han", "ha", "ji", "jee", "ji haan", "yes", "ok", "theek", "ہاں", "جی"}
NO_WORDS = {"nahi", "nahin", "na", "no", "نہیں"}
CONFIRM_WORDS = {"confirm", "confirm hai", "confirm kar dein", "confirm karein", "kanfirm", "کنفرم"}
CHANGE_WORDS = {"change", "change karna hai", "change karein", "badalna hai", "چینج"}
CANCEL_WORDS = {"cancel", "rehne do", "chhoro", "chhor do", "chor do", "khatam", "ختم"}

# ---------------------------------------------------------------------------
# Reply-button labels (max 20 characters, unique)
# ---------------------------------------------------------------------------
BUTTONS = {
    "CONFIRM": "Confirm",
    "CHANGE": "Change",
    "PAID": "Paid",
    "NOT_PAID": "Not paid",
    "YES": "Haan",
    "NO": "Nahi",
    "CANCEL": "Cancel",
}

# Label of the button that opens a list menu (max 20 characters)
LIST_BUTTONS = {
    "CUSTOMER": "Customer chunein",
    "ITEM": "Item chunein",
    "SHOP": "Dukaan chunein",
    "BILL": "Bill chunein",
    "CHANGE": "List kholein",
}

# ---------------------------------------------------------------------------
# REPLIES (normal text, inside the 24-hour window)
# Easy to read at a glance: a *bold* headline first (WhatsApp makes *this* bold), then one fact per line.
# ---------------------------------------------------------------------------
REPLIES = {
    # =====================================================================
    # SHOPKEEPER - help and identity
    # =====================================================================
    # When: shopkeeper writes "help", "madad" or "menu".
    "HELP_SHOPKEEPER":
        "📋 *ShopPilot madad*\n\n"
        "🧾 *Bill:* Bilal ke liye 2 fan\n"
        "📒 *Khata:* Bilal ka khata\n"
        "📦 *Stock:* Alpha fan ka stock\n"
        "🚚 *Deliver:* Bilal ka order deliver\n"
        "👤 *Naya customer:* contact card share karein (sirf us ki ijazat se)\n"
        "❌ *Order chhorna:* cancel",
    # When: a number that is not a shopkeeper or a customer writes. Send at most once a day per number.
    "UNKNOWN_SENDER":
        "👋 *Assalam o Alaikum!*\n"
        "Ye ShopPilot hai, jo dukaanon ke bill bhejta hai.\n\n"
        "Aap dukaan wale hain? Apni dukaan ka *PIN likhein*.",
    # When: the PIN is right; this number is now linked to the shop.
    "PIN_OK":
        "✅ *{shop}*\n"
        "Aap ka number jur gaya.\n\n"
        "Ab order bhejein, jaise:\n"
        "_Bilal ke liye 2 fan_",
    # When: the PIN is wrong.
    "PIN_WRONG":
        "❌ *PIN ghalat hai*\n"
        "{tries_left} koshish baqi",
    # When: too many wrong PINs.
    "PIN_LOCKED":
        "🔒 *PIN band hai*\n"
        "{minutes} minute baad dobara koshish karein.",

    # =====================================================================
    # SHOPKEEPER - taking an order
    # =====================================================================
    # When: an order arrived and no customer name came with it or within 15 seconds after it.
    "ORDER_RECEIVED_ASK_NAME":
        "✅ *Order mil gaya*\n"
        "Ye kis customer ka hai?\n\n"
        "*Sirf naam likhein, jaise:*\n"
        "Bilal",
    # When: the bot already asked 4 things about one order. The order is dropped, so one order cannot cost too much.
    "ORDER_TOO_MANY":
        "❌ *Ye order chhor diya*\n"
        "Bohat dafa poochna para.\n\n"
        "*Naam, brand aur model ek saath likhein, jaise:*\n"
        "Bilal ke liye 2 Alpha FN-100 fan",
    # When: one phone got too many messages about no bill in 24 hours. Sent once; then the bot is quiet.
    "DAY_LIMIT":
        "⚠️ *Aaj ke madad wale message poore ho gaye*\n"
        "Bill ab bhi ban jayega. *Poora order ek saath likhein, jaise:*\n"
        "Bilal ke liye 2 Alpha FN-100 fan",
    # When: the message has no items the parser could find.
    "ORDER_NO_ITEMS":
        "⚠️ *Koi item nahi mila*\n"
        "*Aise likhein:*\n"
        "Bilal ke liye 2 Alpha FN-100 fan",
    # When: a new order arrives while the previous one still waits for a customer name.
    "ORDER_STILL_WAITING":
        "⚠️ *Pichle order ka naam baqi hai*\n"
        "Pehle us customer ka naam likhein, ya *cancel* likhein.\n"
        "Phir ye order dobara bhejein.",
    # When: he typed a new order while the last one had no customer name. The last one is dropped, and he is told.
    "ORDER_REPLACED":
        "⚠️ *Pichla order chhor diya*\n"
        "Us mein customer ka naam nahi tha:\n"
        "_{text}_\n\n"
        "Zaroorat ho to naam ke saath dobara bhejein.",
    # When: the shopkeeper writes "cancel" while an order waits.
    "ORDER_CANCELLED":
        "❌ *Order cancel*\n"
        "Theek hai, ye order chhor diya.",
    # When: an order waited too long for a customer name or an item, and was dropped.
    "ORDER_TIMED_OUT":
        "⏰ *Pichla order band*\n"
        "{minutes} minute tak mukammal nahi hua.\n"
        "Zaroorat ho to dobara bhejein.",
    # When: two or more saved customers match the typed name (sent with a list menu).
    "CUSTOMER_PICK":
        "👥 *'{name}' naam ke {count} customer hain*\n"
        "List se chunein, ya *poora naam* likhein, jaise:\n"
        "Bilal Ahmed",
    # When: no saved customer matches, but some names are close: a voice note heard "Saurabh" for "Sarab"
    #       (sent with a list menu).
    "CUSTOMER_CLOSE":
        "❓ *'{name}' save nahi*\n"
        "Kya in mein se koi hai? *List se chunein.*\n\n"
        "Nahi? To sahi naam likhein, ya 📎 se us ka *contact* bhejein.\n"
        "Order chhorna ho to *cancel* likhein.",
    # When: he sent one contact card while an order waits for its customer (sent with a list menu of that one).
    "CONTACT_FOR_ORDER":
        "✅ *{name} save hai*\n"
        "Kya ruka hua order in ka hai? List se chunein, ya sahi naam likhein.",
    # When: no saved customer matches the typed name.
    "CUSTOMER_NOT_FOUND":
        "⚠️ *{name} save nahi hai*\n"
        "Is ko save karne ke liye:\n\n"
        "1️⃣ Neeche 📎 (ya +) dabayein\n"
        "2️⃣ *Contact* chunein\n"
        "3️⃣ *{name}* ko chun kar yahin bhej dein\n\n"
        "Sirf us ka contact bhejein jis ne WhatsApp pe bill lene ki *ijazat* di ho.\n"
        "Order chhorna ho to *cancel* likhein.",
    # When: the customer has no WhatsApp number saved, or never agreed to get bills (PDF goes to shopkeeper).
    "NO_PHONE_OR_CONSENT":
        "⚠️ *{customer} ko bill nahi gaya*\n"
        "Un ka number ya ijazat save nahi.\n"
        "👉 Ye PDF khud forward kar dein.",
    # When: the customer replied STOP earlier (PDF goes to shopkeeper instead).
    "CUSTOMER_OPTED_OUT":
        "⚠️ *{customer} ko bill nahi gaya*\n"
        "Unhon ne messages band kiye hue hain.\n"
        "👉 Ye PDF khud forward kar dein.",
    # When: an item could not be matched (sent with a list menu of likely products).
    "ITEM_NOT_UNDERSTOOD":
        "❓ *Item samajh nahi aaya:* {text}\n"
        "*Brand aur model likhein, jaise:*\n"
        "Alpha FN-100 fan",
    # When: the same, but there are likely products to choose from (sent with a list menu of them).
    "ITEM_PICK":
        "❓ *Kaun sa item?* {text}\n"
        "*List se chunein*, ya brand aur model likhein, jaise:\n"
        "Alpha FN-100 fan",
    # When: a matched product has no price saved.
    "ITEM_NO_PRICE":
        "⚠️ *Qeemat save nahi:* {item}\n"
        "Dashboard pe qeemat daal kar order dobara bhejein.",
    # When: the order asks for more than the counted stock. The bill is still made.
    "STOCK_SHORT_WARNING":
        "⚠️ *Stock kam hai:* {item}\n"
        "Order {ordered}, stock mein {qty}. Bill phir bhi ban raha hai.",
    # When: the voice note could not be turned into text.
    "VOICE_NOT_CLEAR":
        "🎤 *Voice note samajh nahi aaya*\n"
        "Dobara bolein ya likh dein.",
    # When: the voice note is longer than the allowed time.
    "VOICE_TOO_LONG":
        "🎤 *Voice note lamba hai*\n"
        "{seconds} second se chhota bhejein.",
    # When: the shopkeeper sends a photo that is not a payment screenshot (photo orders are Phase 2).
    "PHOTO_NOT_SUPPORTED":
        "⚠️ *Abhi tasveer se order nahi hota*\n"
        "Likh kar ya voice note mein bhejein.",
    # When: the shopkeeper sends a sticker, location, video or file the bot cannot use.
    "UNSUPPORTED_MESSAGE":
        "⚠️ *Ye message nahi parh sakta*\n"
        "Order likh kar ya voice note mein bhejein.",
    # When: the shopkeeper's text is not an order, a name, a command or a known word.
    "UNKNOWN_MESSAGE":
        "❓ *Samajh nahi aaya*\n"
        "*Aise likhein:*\n"
        "Bilal ke liye 2 Alpha FN-100 fan\n\n"
        "Madad ke liye *help* likhein.",
    # When: the invoice went to the customer.
    "INVOICE_SENT":
        "🧾 *Bill bhej diya*\n"
        "👤 {customer}\n"
        "💰 *Rs {total}*",
    # When: WhatsApp could not deliver the invoice (for example the number is not on WhatsApp).
    "INVOICE_NOT_DELIVERED":
        "⚠️ *{customer} ko bill nahi pohncha*\n"
        "Shayad ye number WhatsApp pe nahi.\n"
        "👉 Ye PDF khud bhej dein.",
    # When: the shop has used 90% of its free trial bills (20, one time).
    "PLAN_LIMIT_NEAR":
        "⚠️ *Bill khatam hone wale hain*\n"
        "Ab tak: *{used} / {limit}*",
    # When: the shop has used all of its free trial bills.
    "PLAN_LIMIT_REACHED":
        "⛔ *Aap ke {limit} bill poore*\n"
        "Mazeed bill ke liye plan upgrade karein.",
    # When: the shop's WhatsApp spending reaches 80% of its monthly budget.
    "BUDGET_NEAR":
        "Is mahine WhatsApp ka kharch Rs {spent} ho gaya.\n"
        "⚠️ *Aap ka budget Rs {budget} hai.*",
    # When: the budget is used up. New invoices come to the shopkeeper as PDF instead.
    "BUDGET_REACHED":
        "⛔ *WhatsApp budget poora:* Rs {budget}\n"
        "Naye bill ab aap ko aayenge.\n"
        "👉 Customer ko khud bhej dein.",

    # =====================================================================
    # SHOPKEEPER - saving customers from shared contact cards
    # =====================================================================
    # When: contact cards arrive (sent with Haan / Nahi buttons). Only if ASK_CONTACT_CONSENT is True above.
    "CONTACTS_CONSENT_ASK":
        "👤 *{count} contact mil gaye*\n"
        "Kya in customers ne WhatsApp pe bill lene ki *ijazat* di hai?",
    # When: contact cards were saved and no order was waiting.
    "CONTACTS_SAVED":
        "✅ *{saved} naye customer save*\n"
        "{skipped} pehle se the.\n"
        "Ab customer ka naam ya order likhein.",
    # When: the shopkeeper taps Nahi.
    "CONTACTS_NOT_SAVED":
        "❌ *Contact save nahi kiye*\n"
        "Customer se ijazat le kar dobara share karein.",
    # When: a contact card has no phone number.
    "CONTACT_NO_NUMBER":
        "⚠️ *{name}* save nahi hua\n"
        "Contact card mein number nahi.",

    # =====================================================================
    # SHOPKEEPER - after the customer acts
    # =====================================================================
    # When: the customer tapped Confirm.
    "CUSTOMER_CONFIRMED":
        "✅ *Bill #{bill_no} confirm*\n"
        "👤 {customer}\n"
        "💰 *Rs {total}*",
    # When: the customer confirmed a bill that he had changed. The ONLY message about his change: everything before
    #       it is settled with the customer.
    "CHANGED_BILL_CONFIRMED":
        "✅ *Bill #{bill_no} confirm, order change hua hai*\n"
        "👤 {customer}\n\n"
        "✏️ *Kya badla:*\n"
        "{changes}\n\n"
        "🧾 *Naya bill:*\n"
        "{items}\n"
        "💰 *Total: Rs {total}*",
    # When: the customer wrote what to change.
    "CHANGE_FORWARD":
        "✏️ *Change maanga hai* ({n} of 2)\n"
        "👤 {customer}\n"
        "💬 {text}\n\n"
        "🧾 *Abhi bill mein:*\n"
        "{items}\n\n"
        "*Bill theek karne ke liye:*\n"
        "1️⃣ Neeche *Change* dabayein\n"
        "2️⃣ Phir ek message mein likhein, jaise:\n"
        "• {name} hata dein\n"
        "• {name} {q} kar dein\n"
        "• 1 Gree AC add karein",
    # When: the customer's change was clear, so the bot corrected the bill and sent the new invoice by itself.
    "CHANGE_DONE":
        "✏️ *Bill change ho gaya* (change {n} of 2)\n"
        "👤 {customer}\n"
        "💬 {text}\n"
        "💰 Naya total: *Rs {total}*",
    # When: the shopkeeper wrote a change that the bot could not understand.
    "CHANGE_NOT_CLEAR":
        "❓ *Change samajh nahi aaya*\n\n"
        "*Dobara aise likhein:*\n"
        "• fan hata dein\n"
        "• fan 3 kar dein\n"
        "• 1 Gree AC add karein",
    # When: the shopkeeper's change is still not clear, and this bill has no messages left.
    "CHANGE_GIVE_UP":
        "❌ *Change nahi ho saka*\n"
        "{customer} ka pehle wala bill hi chalega.\n\n"
        "*Naya bill chahiye to poora order likhein, jaise:*\n"
        "Bilal ke liye 2 Alpha FN-100 fan",
    # When: the shopkeeper wants to change a bill that is already confirmed or cancelled.
    "BILL_NOT_EDITABLE":
        "⚠️ *Ab change nahi ho sakta*\n"
        "Ye bill confirm ya cancel ho chuka hai.",
    # When: somebody writes "cancel" after tapping Change (customer or shopkeeper).
    "CHANGE_CANCELLED":
        "👍 *Theek hai, kuch change nahi kiya*\n"
        "Pehle wala bill hi chalega.",
    # When: an invoice was not confirmed within 24 hours.
    "INVOICE_EXPIRED_SHOPKEEPER":
        "⏰ *Bill expire ho gaya*\n"
        "👤 {customer}\n"
        "Naya bhejna ho to order dobara bhejein.",
    # When: the shopkeeper tapped Paid.
    "PAYMENT_MARKED_PAID":
        "✅ *Payment record*\n"
        "👤 {customer}\n"
        "💰 *Rs {amount}*\n"
        "🚚 Ab deliver kar dein.",
    # When: the shopkeeper tapped Paid but less than the bill came; correct the amount on the dashboard.
    "PAYMENT_PARTIAL_HINT":
        "💡 Kam raqam aayi hai? Dashboard pe sahi amount likh dein.",
    # When: the shopkeeper tapped Not paid.
    "PAYMENT_MARKED_NOT_PAID":
        "❌ *Payment record nahi hui*\n"
        "{customer} ko bata diya hai.",
    # When: the shopkeeper tapped Not paid, but WhatsApp does not let us write to the customer now.
    "PAYMENT_NOT_PAID_TELL_HIM":
        "❌ *Payment record nahi hui*\n"
        "{customer} ko message nahi ja saka.\n"
        "👉 Aap khud bata dein.",
    # When: Paid was tapped, but cash was recorded for the same bill after the screenshot came.
    "PAYMENT_MORE_THAN_DUE":
        "⚠️ *Bill #{bill_no}: Paid nahi hua*\n"
        "Screenshot ke baad aur paise likhe gaye hain.\n"
        "👉 *Not paid* dabayein aur sahi raqam dashboard pe likhein.",
    # When: a customer sent a picture but has no unpaid bill (sent with the picture).
    "SCREENSHOT_NO_BILL":
        "⚠️ *Koi unpaid bill nahi mila*\n"
        "👤 {customer} ne ye tasveer bheji hai.\n"
        "👉 Paise aaye hain to dashboard pe likh dein.",
    # When: the shopkeeper taps Paid or Not paid again on the same screenshot.
    "PAYMENT_ALREADY_CHECKED":
        "👍 Ye payment *pehle hi check* ho chuki hai.",
    # When: the shopkeeper marks an order delivered (dashboard or chat command).
    "DELIVERED":
        "🚚 *Bill #{bill_no} delivered mark ho gaya*\n"
        "👤 {customer}",
    # When: the bill is not confirmed yet, so it cannot be delivered.
    "DELIVER_NOT_CONFIRMED":
        "⚠️ *Bill #{bill_no} abhi confirm nahi hua*\n"
        "Is liye deliver mark nahi ho sakta.",
    # When: the bill was already marked delivered.
    "DELIVER_ALREADY":
        "👍 Bill #{bill_no} *pehle hi delivered* hai.",
    # When: a chat command names a bill or customer that cannot be found.
    "BILL_NOT_FOUND":
        "⚠️ *{text}*: koi bill nahi mila\n"
        "Customer ka naam ya bill number likhein.",
    # When: an action is tried on a cancelled bill.
    "BILL_ALREADY_CANCELLED":
        "⚠️ *Bill #{bill_no} cancel ho chuka hai*\n"
        "Is liye ye kaam nahi ho sakta.",
    # When: the shopkeeper cancels a bill.
    "BILL_CANCELLED":
        "❌ *Bill #{bill_no} cancel ho gaya*\n"
        "Stock aur khata pehle jaisa kar diya.",

    # =====================================================================
    # SHOPKEEPER - chat commands (Abbas's "Chat commands" task)
    # =====================================================================
    # When: "Ali ka khata" and the customer owes money.
    "KHATA_REPLY":
        "📒 *{customer}*\n"
        "💰 Baqi: *Rs {balance}*\n"
        "🧾 Aakhri bill: #{bill_no} ({date})",
    # When: "Ali ka khata" and nothing is owed.
    "KHATA_CLEAR":
        "📒 *{customer}*: koi baqi nahi ✅",
    # When: "Type-C cable ka stock" and the stock is counted.
    "STOCK_REPLY":
        "{item}: stock {qty} {unit}.",
    # When: the stock of that item was never counted.
    "STOCK_NOT_COUNTED":
        "{item}: stock abhi *count nahi hua*. Dashboard pe ginti daal dein.",
    # When: no product matches the name in the command.
    "ITEM_NOT_FOUND":
        "⚠️ *{text}*: koi item nahi mila\n"
        "Model ya naam dobara likhein.",

    # =====================================================================
    # CUSTOMER
    # =====================================================================
    # When: the customer tapped Confirm.
    "CONFIRMED_THANKS":
        "✅ *Bill #{bill_no} confirm*\n"
        "🏪 {shop}\n\n"
        "📸 Payment ke baad *screenshot* yahan bhej dein. Shukriya!",
    # When: the customer sent a payment screenshot before tapping Confirm; the bill is confirmed for them.
    "CONFIRMED_BY_PAYMENT":
        "✅ *Bill #{bill_no} confirm*\n"
        "🏪 {shop} payment check kar ke batayega. Shukriya!",
    # When: the customer tapped Confirm but the shop's plan has no bills left this month.
    "CONFIRM_LATER":
        "⏳ *Confirm mil gaya*, lekin bill abhi pakka nahi hua.\n"
        "🏪 {shop} aap se khud rabta karenge.",
    # When: the customer taps Confirm again on a bill that is already confirmed.
    "ALREADY_CONFIRMED":
        "👍 Ye bill *pehle hi confirm* hai.\n"
        "📸 Payment ke baad screenshot yahan bhej dein.",
    # When: the customer tapped Change.
    "CHANGE_ASK":
        "✏️ *Kya change karna hai?*\n\n"
        "🛒 *Abhi bill mein:*\n"
        "{items}\n\n"
        "*Sab kuch ek hi message mein likhein, jaise:*\n"
        "❌ Hatana: {name} hata dein\n"
        "🔄 Tadaad: {name} {n} kar dein\n"
        "➕ Naya: 1 Gree AC add karein\n\n"
        "Kuch nahi badalna? *cancel* likhein.",
    # When: the bot did not understand the change. The customer is asked once more before the shopkeeper is.
    "CHANGE_ASK_AGAIN":
        "❓ *Samajh nahi aaya, dobara likhein*\n\n"
        "🛒 *Abhi bill mein:*\n"
        "{items}\n\n"
        "*Bilkul aise likhein:*\n"
        "❌ {name} hata dein\n"
        "🔄 {name} {n} kar dein\n"
        "➕ 1 Gree AC add karein",
    # When: the change could not be settled here (not clear, or no messages left for this bill). Nothing changed.
    "CHANGE_TALK_TO_SHOP":
        "⚠️ *Ye change yahan nahi ho sakta*\n"
        "🏪 {shop} se seedha baat karein.\n\n"
        "Pehle wala bill theek hai to us pe *Confirm* dabayein.",
    # When: the item to add fits several products (sent with a list menu of them).
    "CHANGE_WHICH_ITEM":
        "❓ *Kaun sa add karna hai:* {text}\n"
        "*List se chunein*, ya brand aur model likhein, jaise:\n"
        "1 Gree 1.5 ton AC",
    # When: the shop has no product like the one to add.
    "CHANGE_ITEM_NOT_FOUND":
        "⚠️ *{text}*: ye item nahi mila\n"
        "*Brand ya model ke saath likhein, jaise:*\n"
        "1 Gree 1.5 ton AC\n\n"
        "Kuch nahi badalna? *cancel* likhein.",
    # When: the customer wrote what to change.
    "CHANGE_RECEIVED":
        "✅ *{shop} ko bata diya*\n"
        "Woh naya bill bhejenge.",
    # When: the customer asked for a third change.
    "CHANGE_LIMIT_REACHED":
        "⚠️ *2 dafa change ho chuka hai*\n"
        "Mazeed change ke liye {shop} se baat karein.",
    # When: the customer tapped a button on an older invoice after a new one was sent.
    "OLD_INVOICE_TAPPED":
        "⚠️ *Ye purana bill hai*\n"
        "{shop} ne naya invoice bheja hai. Usi pe Confirm dabayein.",
    # When: the customer tapped Confirm after 24 hours.
    "INVOICE_EXPIRED_CUSTOMER":
        "⏰ *Ye bill expire ho gaya*\n"
        "{shop} aap ko naya bhej dega.",
    # When: the customer tapped a button on an invoice the shop cancelled.
    "INVOICE_CANCELLED_CUSTOMER":
        "❌ *Ye bill cancel hai*\n"
        "{shop} ne cancel kar diya hai. Sawal ho to unse rabta karein.",
    # When: the shop cancelled a bill the customer had already confirmed.
    "BILL_CANCELLED_CUSTOMER":
        "❌ *Bill #{bill_no} cancel*\n"
        "{shop} ne cancel kar diya hai. Sawal ho to unse rabta karein.",
    # When: a screenshot arrived. OFF by default to save messages (team decision).
    "SCREENSHOT_RECEIVED":
        "📸 *Screenshot mil gaya*\n"
        "{shop} check kar ke batayega.",
    # When: the customer sends another screenshot for a bill that is already being checked.
    "SCREENSHOT_ALREADY_SENT":
        "👍 Screenshot *pehle hi* {shop} ko bhej diya hai.\n"
        "Woh check kar rahe hain.",
    # When: the shop said "Not paid" before, and this bill has no messages left for one more check.
    "SCREENSHOT_LIMIT":
        "⚠️ *Ye screenshot aage nahi bheja*\n"
        "🏪 {shop} se seedha baat karein, woh payment khud likh denge.",
    # When: the customer has two or more unpaid bills (sent with a list menu of the bills).
    "BILL_PICK":
        "💰 *Ye payment kis bill ki hai?*\n"
        "Chunein:",
    # When: the customer sent the receipt as a PDF or another file.
    "SCREENSHOT_AS_PHOTO":
        "⚠️ *Ye file nahi khul saki*\n"
        "Screenshot photo ki tarah bhejein.",
    # When: a picture arrived, there is no unpaid bill, and it cannot be passed on to one shop.
    "SCREENSHOT_NO_SHOP":
        "⚠️ *Koi unpaid bill nahi mila*\n"
        "Dukaan se seedha rabta karein.",
    # When: a screenshot arrived but the customer has no unpaid bill; it still goes to the shopkeeper.
    "NO_UNPAID_BILL":
        "📸 *Screenshot {shop} ko bhej diya*\n"
        "Woh check kar ke batayenge. Shukriya!",
    # When: the customer's number is saved by two or more shops and the bot cannot tell which one
    #       (sent with a list menu of shop names).
    "SHOP_PICK":
        "🏪 *Ye kis dukaan ke liye hai?*\n"
        "Chunein:",
    # When: the shopkeeper tapped Paid and the full bill is paid.
    "PAYMENT_CONFIRMED":
        "✅ *Payment mil gayi*\n"
        "🧾 Bill #{bill_no}\n"
        "💰 *Rs {amount}*\n"
        "📒 Aap ka baqi: Rs {balance}\n"
        "🏪 {shop}",
    # When: less than the bill was paid.
    "PAYMENT_PARTIAL":
        "✅ *Rs {amount} mil gaye*\n"
        "🧾 Bill #{bill_no}\n"
        "📒 Is bill pe baqi: *Rs {due}*",
    # When: the shopkeeper tapped Not paid.
    "PAYMENT_NOT_RECEIVED":
        "❌ *Payment abhi nahi mili*\n"
        "🏪 {shop}\n\n"
        "Sahi *screenshot* yahan dobara bhejein, ya dukaan se rabta karein.",
    # When: the order is marked delivered. OFF by default to save messages.
    "DELIVERED_CUSTOMER":
        "🚚 *Order deliver ho gaya*\n"
        "🧾 Bill #{bill_no}\n"
        "🏪 {shop}",
    # When: the customer writes or sends a voice note the bot does not handle (for example a question).
    #       The text goes to the shopkeeper with CUSTOMER_MESSAGE_FORWARD.
    "CUSTOMER_MESSAGE_RECEIVED":
        "✅ *Message {shop} ko bhej diya*\n"
        "Woh jald jawab denge.",
    # When: (to the SHOPKEEPER) passing on the customer's message.
    "CUSTOMER_MESSAGE_FORWARD":
        "💬 *{customer}*\n"
        "{text}\n\n"
        "👉 Jawab apne number se dein.",
    # When: the customer writes STOP (stops messages from every shop on ShopPilot).
    "STOP_CONFIRMED":
        "🔕 *Messages band*\n"
        "Ab koi message nahi aayega.\n"
        "Dobara chalu karne ke liye *START* likhein.",
    # When: the customer writes START after STOP.
    "START_CONFIRMED":
        "🔔 *Khush aamdeed!*\n"
        "Ab bill dobara milenge.",

    # =====================================================================
    # ANYONE
    # =====================================================================
    # When: something broke on our side (server, database, WhatsApp error).
    "ERROR_GENERIC":
        "⚠️ *Kuch masla ho gaya*\n"
        "Thori dair baad dobara koshish karein.",

    # =====================================================================
    # CARDS - the texts of the templates "invoice_pdf" and "payment_check", but easier to read. Used when the
    # person wrote in the last 24 hours (then no template is needed, and Meta does not check the text).
    # =====================================================================
    # When: the invoice PDF goes to the customer (with Confirm / Change buttons).
    "INVOICE_CARD":
        "🏪 *{shop}*\n"
        "👤 {customer}\n"
        "━━━━━━━━━━━━\n"
        "🛒 *AAP KA ORDER*\n"
        "{items}\n"
        "━━━━━━━━━━━━\n"
        "💰 *TOTAL: Rs {total}*\n"
        "━━━━━━━━━━━━\n"
        "💳 *PAYMENT YAHAN KAREIN*\n\n"
        "{payment}\n"
        "━━━━━━━━━━━━\n"
        "⏰ Bill *{until}* tak hai\n\n"
        "✅ Theek hai to *Confirm* dabayein{ticks}\n"
        "{change}\n"
        "📸 Payment ke baad *screenshot* yahan bhejein",
    # When: the customer's payment screenshot goes to the shopkeeper (with Paid / Not paid buttons).
    "PAYMENT_CARD":
        "💰 *Payment check: Rs {amount}*\n"
        "👤 {customer}\n"
        "🧾 {bill}\n"
        "{changed}\n"
        "Apne bank ya JazzCash app mein dekh kar batayein.",
}

# Stickers, reactions, emoji-only texts and "ok / shukriya" from customers get NO reply (saves money).
NO_REPLY_TYPES = {"sticker", "reaction", "unsupported", "system", "ephemeral"}
NO_REPLY_TEXTS = {"ok", "okay", "theek", "theek hai", "shukriya", "thanks", "thank you", "jazakallah", "👍"}

# ---------------------------------------------------------------------------
# One-tap reminder link text (FREE: the shopkeeper sends it from his own WhatsApp
# through a wa.me link; Ali's GET /customers/{id}/reminder-link uses this text).
# ---------------------------------------------------------------------------
REMINDER_LINK_TEXT = (
    "Assalam o Alaikum {name}, {shop} ki taraf se yaad dehani: aap ke khate mein Rs {balance} baqi hain "
    "(pehla baqi bill #{bill_no}, {date}). Payment ho jaye to bata dein. Shukriya!"
)

# ---------------------------------------------------------------------------
# TEMPLATES - submitted to Meta (category UTILITY, language Urdu "ur").
# "week" says when the WBS needs it approved. "optional" ones are only for messages that would
# fall outside the 24-hour window; submit them after the required ones.
# ---------------------------------------------------------------------------
TEMPLATES = {
    "invoice_pdf": {
        "week": "W2 (Invoice templates)",
        "to": "customer",
        "when": "The invoice goes to the customer (new invoice, or again after a change).",
        "header": "DOCUMENT (the invoice PDF)",
        "body": (
            "Assalam o Alaikum {{1}}, {{2}} ne aap ka invoice bheja hai. Total: Rs {{3}}. "
            "Payment: {{4}}. Ye invoice {{5}} tak valid hai. "
            "Theek hai to Confirm dabayein, kuch badalna ho to Change."
        ),
        "footer": "ShopPilot | Band karne ke liye STOP likhein",
        "buttons": ["CONFIRM", "CHANGE"],
        "params": ["customer name", "shop name", "total", "payment details", "expiry date and time"],
        "example": ["Sana Iqbal", "ABC Traders", "110,400", "DEMO Bank 0000-0000 / JazzCash 0300-0000000",
                    "8 Dec, 6:12 pm"],
    },
    "payment_check": {
        "week": "W2 (Invoice templates)",
        "to": "shopkeeper",
        "when": "A customer sent a payment screenshot.",
        "header": "IMAGE (the payment screenshot)",
        "body": (
            "Payment check: {{1}} ne {{2}} ke liye Rs {{3}} ka screenshot bheja hai. "
            "Apne bank ya JazzCash app mein check kar ke batayein."
        ),
        "footer": "ShopPilot",
        "buttons": ["PAID", "NOT_PAID"],
        "params": ["customer name", "'bill #3', or 'khata' when no bill matched", "amount"],
        "example": ["Usman Raza", "bill #2", "22,560"],
    },
    "low_stock_daily": {
        "week": "W3 (Live number)",
        "to": "shopkeeper",
        "when": "Once a day at 8 pm, only if an item newly became low or out. Never-counted items are skipped.",
        "header": None,
        "body": (
            "Stock alert: {{1}} ({{2}}) mein {{3}} item kam aur {{4}} khatam hain. "
            "Kam: {{5}}. Khatam: {{6}}. Maal aaye to dashboard pe purchase entry kar dein."
        ),
        "footer": "ShopPilot",
        "buttons": [],
        "params": ["shop name", "date", "low count", "out count", "low items (max 5, then '+N aur')",
                   "out items (max 5, or 'koi nahi')"],
        "example": ["ABC Traders", "7 Dec", "2", "2", "AC-18INV (2 set), WM-140A Black (1)",
                    "WM-100 10 kg, WM-100 Lite 8 kg"],
    },
    "weekly_summary": {
        "week": "W3 (Live number)",
        "to": "shopkeeper",
        "when": "Once a week, only for shops with the weekly summary switched on.",
        "header": None,
        "body": (
            "Haftawar hisaab: {{1}} ({{2}}). Bill: {{3}}, sale Rs {{4}}, wusooli Rs {{5}}, "
            "sab customers ka baqi Rs {{6}}. Tafseel dashboard pe dekhein."
        ),
        "footer": "ShopPilot",
        "buttons": [],
        "params": ["shop name", "week dates", "bills confirmed", "sales total", "money received", "unpaid total"],
        "example": ["ABC Traders", "1-7 Dec", "2", "310,560", "288,000", "22,560"],
    },
    "payment_reminder": {
        "week": "optional",
        "to": "customer",
        "when": "OFF by default. Opted-in customers with a balance, at most once per bill every 7 days.",
        "header": None,
        "body": (
            "Assalam o Alaikum {{1}}, {{2}} ka bill #{{3}} ({{4}}) ka Rs {{5}} abhi baqi hai. "
            "Payment kar ke screenshot isi chat mein bhej dein. Shukriya."
        ),
        "footer": "Messages band karne ke liye STOP likhein",
        "buttons": [],
        "params": ["customer name", "shop name", "bill number", "bill date", "amount due"],
        "example": ["Usman Raza", "ABC Traders", "2", "7 Dec", "22,560"],
    },
    "payment_received": {
        "week": "optional",
        "to": "customer",
        "when": "The shopkeeper tapped Paid more than 24 hours after the customer's last message.",
        "header": None,
        "body": (
            "Payment receipt: {{1}} ne aap ki Rs {{2}} ki payment ({{3}}) wusool kar li hai. "
            "Aap ka baqi: Rs {{4}}. Shukriya."
        ),
        "footer": "ShopPilot",
        "buttons": [],
        "params": ["shop name", "amount", "'bill #3' or 'khata'", "balance"],
        "example": ["ABC Traders", "22,560", "bill #2", "0"],
    },
    "invoice_expired_shop": {
        "week": "optional",
        "to": "shopkeeper",
        "when": "An invoice expired more than 24 hours after the shopkeeper's last message.",
        "header": None,
        "body": (
            "Invoice expire: {{1}} ka Rs {{2}} wala invoice 24 ghante mein confirm nahi hua. "
            "Naya bhejna ho to order dobara forward karein."
        ),
        "footer": "ShopPilot",
        "buttons": [],
        "params": ["customer name", "total"],
        "example": ["Sana Iqbal", "96,000"],
    },
    "order_confirmed_shop": {
        "week": "optional",
        "to": "shopkeeper",
        "when": "A customer confirmed more than 24 hours after the shopkeeper's last message.",
        "header": None,
        "body": (
            "Order confirm: {{1}} ne bill #{{2}} confirm kar diya. Total Rs {{3}}, "
            "ab payment ka intezar hai."
        ),
        "footer": "ShopPilot",
        "buttons": [],
        "params": ["customer name", "bill number", "total"],
        "example": ["Sana Iqbal", "3", "96,000"],
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def msg(key: str, **values) -> str:
    """Return a reply with its {placeholders} filled in. A missing value raises KeyError on purpose."""
    return REPLIES[key].format(**values)


def rs(amount: float) -> str:
    """Rupees for messages: 22560 -> '22,560', 14644.07 -> '14,644.07'."""
    return f"{amount:,.0f}" if float(amount).is_integer() else f"{amount:,.2f}"


def fit(text: str, limit: int) -> str:
    """Shorten text to fit a WhatsApp limit, e.g. a list row title (24): 'Beta WM-140A Automatic 14 kg' -> 'Beta WM-140A Automatic…'."""
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def fit_lines(text: str, limit: int) -> str:
    """Like fit(), but keeps the lines: a whole reply, not a title."""
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def item_lines(lines: list[dict], most: int = 6) -> str:
    """The items of a bill, one per line: '• 2 × Alpha FN-100 Electric Fan: Rs 28,800'. A long bill ends in '+3 aur'."""
    shown = [f"• {x['quantity']} × {fit(x['description'], 60)}: Rs {rs(float(x['line_total']))}" for x in lines[:most]]
    return "\n".join(shown + ([f"• +{len(lines) - most} aur (PDF dekhein)"] if len(lines) > most else []))


def payment_block(details: list | None) -> str:
    """Where to pay, for the invoice message: every account apart, its number alone on a line in `this` style, which
    is easy to read and to copy."""
    names = {"bank_transfer": "Bank", "jazzcash": "JazzCash", "easypaisa": "Easypaisa"}
    out = []
    for d in (details or [])[:4]:
        name = d.get("bank_name") or names.get(d.get("method"), "Account")
        number = str(d.get("account_number") or "").replace("`", "").strip()
        title = d.get("account_title")
        out.append("\n".join(x for x in (
            f"{'🏦' if d.get('method') == 'bank_transfer' else '📱'} *{fit(name, 30)}*",
            f"`{fit(number, 40)}`" if number else "", f"Naam: {fit(title, 40)}" if title else "") if x))
    return "\n\n".join(out) or "Dukaan se maloom karein"


def change_lines(before: list, lines: list[dict]) -> str:
    """What the customer changed. before: [[product id, quantity, description], ...] of the first bill."""
    old, new = {}, {}
    for product, quantity, name in before:
        old[product] = (old.get(product, (0,))[0] + quantity, name)
    for x in lines:
        new[x["product_id"]] = (new.get(x["product_id"], (0,))[0] + x["quantity"], x["description"])
    out = [f"➕ {q} × {fit(name, 60)}" for i, (q, name) in new.items() if i not in old]
    out += [f"❌ {fit(name, 60)} (hata diya)" for i, (q, name) in old.items() if i not in new]
    out += [f"🔄 {fit(name, 60)}: {old[i][0]} → {q}" for i, (q, name) in new.items() if i in old and old[i][0] != q]
    return "\n".join(out)


def clean(text: str) -> str:
    """Lower case, no extra spaces or punctuation at the ends, so 'STOP!!' and ' Stop ' both become 'stop'."""
    text = unicodedata.normalize("NFKC", str(text)).strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .!?,؟۔")


def is_word(text: str, words: set) -> bool:
    """True only if the WHOLE message is one of the words: 'stop' yes, 'stopwatch charger' no."""
    return clean(text) in words
