# Fixing backend bugs within 24 hours (WBS Week 5: Backend fixes)

During the team trial (Week 5) Hannan sorts every bug on the GitHub bug board each day and gives it an owner and a
priority (WBS "Bugs and retests"). Backend bugs come to me (Ali). The WBS rule: **fix within 24 hours**.

| Priority | Meaning | Start |
|---|---|---|
| **P0** | Money, stock or khata wrong; a bill number twice; one shop sees another shop's data; server down | At once |
| **P1** | A request fails or gives a wrong answer, but there is a way around it | Same day |
| **P2** | Small: wording, a field missing, slow | Within 24 hours, or agreed later |

## The routine for every bug (same order every time)

1. **Read the issue.** Which request, what was sent, what came back, what should have come back.
   If something is missing, ask in the issue. **No real customer names or phone numbers in issues**: the repo is public.
2. **Make a branch** from the newest `main`:
   ```
   git checkout main
   git pull
   git checkout -b ali/fix-<issue number>
   ```
3. **Write a test that fails** because of the bug, in the right `backend/tests/test_*.py` file. This proves you
   understood the bug, and stops it from ever coming back.
4. **Fix the code** until that test passes.
5. **Run ALL the tests:** `python -m pytest` (from the repo root). Nothing may fail.
6. If the bug touched money, stock, khata or bill numbers, **also run the stress test** on a demo shop:
   `python -m app.stress_test --url http://127.0.0.1:8000` (inside `backend`, with the server running).
7. **Commit and push:**
   ```
   git add backend
   git commit -m "Fix #<issue number>: <what was wrong, in a few words>"
   git push -u origin ali/fix-<issue number>
   ```
8. **Open a pull request.** Write `Fixes #<issue number>` in the description, so GitHub closes the issue when it is merged.
   Wait for the green ticks (both "Tests" and "Backend tests (with PostgreSQL)").
9. **Tell Hannan** in the issue that it is ready to retest (he retests every fix within a day).

## If the data itself is wrong (not only the code)

History (stock movements, khata) is never edited or deleted. Fix wrong numbers with a **new correcting row**:
- stock: `POST /products/{id}/stock-movements` with an `adjustment` and a reason that names the issue;
- a wrong bill: cancel it (`POST /bills/{id}/cancel`, with `refund_payments` if money must go back) and make a new one.
Write in the issue what was corrected.

## Tools

| Need | Command (inside `backend`) |
|---|---|
| Try many bills at once on a demo shop | `python -m app.stress_test --url <server> --bills 40 --workers 8` |
| A trial shop leaves and wants its data removed | `python -m app.delete_shop --list`, then `--shop-id <id>` (dry run), then `--confirm "<exact name>"` |
| Invoices stuck in "sent" | `python -m app.jobs expire-bills` |
| See the weekly summary without sending it | `python -m app.jobs weekly-summary` |

Before `delete_shop` on the online database: check that `DATABASE_URL` in your `.env` is the database you mean, and
tell Sarab and Hannan first. Deleting cannot be undone.
