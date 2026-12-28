# bot
Owner: Sarab
WhatsApp webhook, bot messages and templates.

| File | What it does |
|---|---|
| `webhook.py` | Receives everything from WhatsApp: text, voice notes, contact cards, pictures, button taps |
| `whatsapp.py` | Sends text, PDF bills with buttons and templates; downloads voice notes and pictures |
| `order_flow.py` | Forwarded order -> customer's name -> bill PDF to the customer. Also PIN, contact cards, STOP/START |
| `confirm_change.py` | The customer taps Confirm (numbered bill, stock, khata) or Change (new invoice, two at most) |
| `payment_check.py` | The customer's payment screenshot goes to the shopkeeper with Paid and Not paid |
| `change_reader.py` | Reads a change such as `2 ki jagah 1 AC` with Gemini. Never sees or sets a price |
| `set_pin.py` | Sets a shop's WhatsApp PIN, so a phone other than the owner's can use the bot |
| `messages.py` | Every message the bot says, in Roman Urdu (`py test_messages.py` checks it) |
| `tests/` | Automatic tests with a fake WhatsApp (`py -m pytest bot/tests`, from the repo root) |

## Settings
Put these in Azure App Settings (or a `.env` file on a laptop). Never on GitHub.
`WA_VERIFY_TOKEN`, `WA_APP_SECRET`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, and on the **test server only** `BOT_TEST_MODE=1`.
Real orders also need `DATABASE_URL` and `JWT_SECRET` (already there for the backend) and `GEMINI_API_KEY` (Abbas's parser).

## Test from a phone (test mode on)
| Send | The bot should answer |
|---|---|
| `test bill` | A sample PDF bill with Confirm and Change |
| Tap Confirm | `TEST: button mila: CONFIRM` |
| A voice note or picture | Without the database: `TEST: file mil gayi: ...`. With it, the real answer |
| A contact card | From a shopkeeper it is saved at once: `1 naye customer save` |

## Test a real order (demo shop)
1. Link your phone to the demo shop. Once, from the repo root, with the test server's `DATABASE_URL` and `JWT_SECRET`
   in `.env`: `py -m bot.set_pin --shop "ABC Traders (DEMO)"`. Then send that PIN to the bot.
2. Share a teammate's contact card with the bot (it is saved at once).
3. That teammate sends any message to the bot. Until Meta approves `invoice_pdf`, the bill only reaches people
   who wrote to the bot in the last 24 hours.
4. Forward `2 Alpha FN-100 fan` to the bot, then type the teammate's name. The PDF bill arrives on their phone.

5. On the teammate's phone: tap **Change**, write `2 ki jagah 1 fan`. A new invoice arrives. Tap **Confirm** on it.
   Both phones get the bill number, and the dashboard shows less stock and the khata.
6. From the teammate's phone, send any picture as the payment screenshot. Your phone gets it with **Paid** and
   **Not paid**. Tap **Paid**: the bill is paid, the khata goes down, and the teammate gets a receipt.
7. Send the order as a **voice note**. It goes the same way. (Hearing it needs `GEMINI_API_KEY`; `GROQ_API_KEY` is the backup.)
8. Write or say `<name> ka khata`, `Alpha FN-100 ka stock` and `<name> ka order deliver`.

## Fewer messages (every message costs about Rs 4)
Four messages to the shopkeeper are off: invoice sent, customer confirmed, payment recorded, delivered. The work is
still done. Instead his own message gets **blue ticks** (free): **blue ticks and no answer = done**. The bot writes to
him only when he must do something or something went wrong. To switch one on again: `SILENT` in `messages.py`.
Write the order and the name together (`Bilal ke liye 2 Alpha FN-100 fan`): that saves the bot's question.

## How the messages look
A *bold* headline, then one fact per line (`REPLIES` in `messages.py`). The bill message also lists the items
(`INVOICE_CARD`). Templates stay plain: Meta approves their exact text, so a change means submitting them again.

## Rules it follows
- A new order sent while the last one still waits for its customer's name replaces the last one.
- A name inside a **forwarded** message is ignored (it may be the shopkeeper's own). Only a name he types counts.
- An unsure item or two fitting customers are always asked, never guessed.
- The bill goes only to the phone saved for that customer. No number, no permission, STOP, budget used up or not
  delivered: the shopkeeper gets the PDF instead.
- The server must run as one process (as now), because messages from one phone are handled one by one.

- A button works only for that bill's own customer, and only on the newest invoice.
- A change is settled with the customer: he picks from a list if several products fit, and is asked once more if it is not
  clear. Only a discount or question, or a change still not clear, goes to the shopkeeper with a Change button.
- The shopkeeper hears of a change once: when the customer confirms, with what changed and the new bill.
- Only the shopkeeper decides whether money came. A screenshot changes nothing in the khata until he taps Paid.
- ANY picture from a customer counts as a payment screenshot, and for an invoice he has not confirmed it also confirms it.
- Khata, stock and delivered work only for the shopkeeper, and never in a forwarded message. If an order is waiting for
  its customer's name, the command is answered and the order keeps waiting.

## Not here yet
- Other messages from customers (a question, for example) get no answer.
- If less money came than the bill: tap Not paid, then write the real amount on the dashboard.
