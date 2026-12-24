# bot
Owner: Sarab
WhatsApp webhook, bot messages and templates.

| File | What it does |
|---|---|
| `webhook.py` | Receives everything from WhatsApp: text, voice notes, contact cards, pictures, button taps |
| `whatsapp.py` | Sends text, PDF bills with buttons and templates; downloads voice notes and pictures |
| `order_flow.py` | Forwarded order -> customer's name -> bill PDF to the customer. Also PIN, contact cards, STOP/START |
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
| A voice note or picture | `TEST: file mil gayi: ...` |
| A contact card | From a shopkeeper: `1 contact mil gaye ...` with Haan and Nahi |

## Test a real order (demo shop)
1. Link your phone to the demo shop. Once, from the repo root, with the test server's `DATABASE_URL` and `JWT_SECRET`
   in `.env`: `py -m bot.set_pin --shop "ABC Traders (DEMO)"`. Then send that PIN to the bot.
2. Share a teammate's contact card with the bot and tap **Haan**.
3. That teammate sends any message to the bot. Until Meta approves `invoice_pdf`, the bill only reaches people
   who wrote to the bot in the last 24 hours.
4. Forward `2 Alpha FN-100 fan` to the bot, then type the teammate's name. The PDF bill arrives on their phone.

## Rules it follows
- A name inside a **forwarded** message is ignored (it may be the shopkeeper's own). Only a name he types counts.
- An unsure item or two fitting customers are always asked, never guessed.
- The bill goes only to the phone saved for that customer. No number, no permission, STOP, budget used up or not
  delivered: the shopkeeper gets the PDF instead.
- The server must run as one process (as now), because messages from one phone are handled one by one.

## Not here yet
- After the customer taps Confirm or Change: the task "Confirm and change". Other customer messages get no answer yet.
- Voice orders: Abbas's "Voice to text", then call `new_order(its text, "whatsapp_voice")` in `order_flow.py`.
- "Ali ka khata" and other chat commands: Abbas's "Chat commands".
