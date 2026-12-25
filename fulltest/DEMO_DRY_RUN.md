# Demo dry run

Owner: Abdul Hannan. WBS Week 6 (4-10 Jan 2027), task "Demo dry run":
"Run the full demo twice, with phones ready and the backup video."

Uses: Ali's demo reset and demo day steps (docs/RUNBOOK.md section 4), Shahwaiz's Demo view
(a fixed click path on the dashboard), Abbas's Demo video (the backup).
Do the dry run **twice**, at least one day before the real demo, then once more on the morning if
anything changed.

## Who holds what (the team agrees this before the first run)

| Role | Holds | Suggested |
|---|---|---|
| Presenter | Talks; shows the slides | Sarab |
| Shopkeeper | Phone A: the shop owner's WhatsApp (forwards the order, taps Paid) | |
| Customer | Phone B: a demo customer's WhatsApp (gets the invoice, taps Confirm, sends a screenshot) | |
| Dashboard | Laptop with the dashboard, logged in as ABC Traders (DEMO), on the projector | Shahwaiz |
| Backup | Second laptop with the backup video **downloaded** (not streamed), and the timer | Abbas |
| Checker | Runs the checks below, writes the times and problems | Hannan |

## The evening before
- [ ] Phones A and B charged, WhatsApp logged in, mobile data on, one hotspot as a spare.
- [ ] The order to forward is ready on phone A (a text and a voice note), e.g. demo order
      `<phone B customer's name> ke liye 1 Gree GEH 800 heater, cash` (in stock in the demo catalogue).
- [ ] Backup video copied to the backup laptop and to a USB stick.
- [ ] Dashboard address and demo login written on paper (not in the group chat).

## The morning of the demo (and before each dry run)
1. Reset the demo data: GitHub → **Actions** → **Backend jobs** → **Run workflow** → `reset-demo`.
2. Check everything in one go:
   ```
   py fulltest/demo_check.py https://<demo server>
   ```
   It must say **READY for the demo**. It checks the server, the bot, the database, the 3 demo bills
   (Bilal no. 1 confirmed, Usman sent, Sana draft) and that XYZ sees none of ABC's data.
   "Usman: ... expired" means the reset was more than 24 hours ago: reset again.
3. Open on the dashboard laptop: login → orders board → Bilal's bill (PDF opens) → khata → reports.
4. Link the two phones (bot/README.md, "Test a real order"). Do it after **every** reset:
   - **Phone A** (shopkeeper): the demo owner's number is made up, so phone A is linked with the shop's PIN.
     Once: `py -m bot.set_pin --shop "ABC Traders (DEMO)"` (from the repo root, with the test server's
     `DATABASE_URL` and `JWT_SECRET` in your own `.env`). Then phone A sends the PIN to the bot.
   - **Phone B** (customer): from phone A, share phone B's **contact card** with the bot and tap **Haan**.
     That saves phone B as a customer who agreed to get bills on WhatsApp. The demo customers have made-up
     numbers, so the invoice can only reach a customer added this way.
   - **Phone B sends the bot any message** (for example `salam`). Until Meta approves the `invoice_pdf`
     template, an invoice only reaches someone who wrote to the bot in the last 24 hours.
5. Send the demo order once as a practice (then reset again), so you know the bot answers on this network.

## The demo, step by step (write the time each step takes)

| # | Who | Does | Everyone should see | If it fails |
|---|---|---|---|---|
| 1 | Presenter | The problem: hand bills, register, khata (1 slide) | | |
| 2 | Dashboard | Shows the stock list and Bilal's paid bill | Products with stock, bill no. 1, PDF | Show the PDF sample: `<server>/pdf/sample.pdf?status=confirmed` |
| 3 | Shopkeeper | Forwards the order to ShopPilot and types the customer's name | The bot answers that the invoice was sent | Wait 15 s once, then play the backup video from this step |
| 4 | Customer | Opens the invoice PDF on phone B, taps **Confirm** | Phone B: thanks; phone A: confirmed; dashboard: the bill gets the next number | Backup video |
| 5 | Dashboard | Refreshes: stock of the item down by 1, khata of the customer up by the total | Numbers change on the projector | Open the product and the khata by hand |
| 6 | Customer | Sends a payment screenshot | Phone A: Paid / Not paid buttons | Record the payment as cash on the dashboard |
| 7 | Shopkeeper | Taps **Paid**, then marks it delivered | Khata back to 0, bill paid and delivered | Do it on the dashboard. ("Delivered" from chat needs Abbas's chat commands in the bot; until then use the dashboard) |
| 8 | Shopkeeper | Sends a **voice note** order | The same flow from a voice note | Skip; say it is in the video. (Until Sarab connects Abbas's voice_orders.py to the bot, the bot does not take voice orders: show the video) |
| 9 | Presenter | Cost per bill and plans (finance plan), the trial numbers | | |

A run passes when steps 2-7 work without the backup video, in under 8 minutes.

## Record of the two dry runs

| | Dry run 1 | Dry run 2 |
|---|---|---|
| Date and time | | |
| demo_check says READY | | |
| Steps that needed the backup | | |
| Total time | | |
| Problems (each one is also a bug on the bug board, fulltest/BUGS.md) | | |

## After every dry run
- Reset the demo data again (step 1), so the next run starts clean, and run `demo_check.py`.
- Any problem: a bug on the bug board the same day, with its owner. P0 before the real demo.
