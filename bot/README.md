# bot
Owner: Sarab
WhatsApp webhook, bot messages and templates.

| File | What it does |
|---|---|
| `webhook.py` | Receives everything from WhatsApp: text, voice notes, contact cards, pictures, button taps |
| `whatsapp.py` | Sends text, PDF bills with buttons and templates; downloads voice notes and pictures |
| `messages.py` | Every message the bot says, in Roman Urdu (`py test_messages.py` checks it) |
| `tests/` | Automatic tests with a fake WhatsApp (`py -m pytest bot/tests`, from the repo root) |

## Settings
Put these in Azure App Settings (or a `.env` file on a laptop). Never on GitHub.
`WA_VERIFY_TOKEN`, `WA_APP_SECRET`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, and on the **test server only** `BOT_TEST_MODE=1`.

## Test from a phone (test mode on)
| Send | The bot should answer |
|---|---|
| `test bill` | A sample PDF bill with Confirm and Change |
| Tap Confirm | `TEST: button mila: CONFIRM` |
| A voice note or picture | `TEST: file mil gayi: ...` |
| A contact card | `TEST: 1 contact mile, ...` |

## Not here yet
The order steps (customer name, real bill, Confirm, Paid) are the next task, "Order to customer". STOP and START are
not saved yet. Voice notes are received, but turning them into text is Abbas's "Voice to text".
