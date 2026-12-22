# Bugs and retests

Owner: Abdul Hannan. WBS Week 5 (28 Dec - 3 Jan), task "Bugs and retests":
"From launch day, sort bugs every day, give each an owner and retest each fix within a day."

The bug board is the repo's **GitHub Issues** with the label `bug`. Never put passwords, tokens, real
customer names or real phone numbers in an issue: the repo is public.

## Levels

| Level | What it means | Fixed by |
|---|---|---|
| **P0** | A real bill, stock or khata is wrong, money is counted twice, a customer gets someone else's bill, or the flow stops (no invoice, Confirm does nothing) | the same day |
| **P1** | Something is wrong but there is a way around it (wrong Urdu text, a report total off, the dashboard needs a refresh) | within 2 days |
| **P2** | Small: looks, wording, slow but works | when there is time |

## The life of a bug

1. **Anyone** finds it → GitHub → Issues → New issue → **Bug** form. One bug per issue.
2. **Hannan, every evening** (the daily sort): runs `py fulltest/bug_board.py`, then for each new bug
   adds the level label (`P0`, `P1` or `P2`) and assigns **one** owner (Sarab bot, Ali backend,
   Abbas AI and voice, Shahwaiz dashboard, Hannan PDF, server, counter).
3. **The owner** fixes it in a pull request and writes `Bug #<number>` in the description. Not
   `Fixes #<number>`: that closes the issue on merge, before it is retested. When the fix is on the
   test server (or, after a release, on production), the owner adds the label **`retest`**.
4. **Hannan retests within a day** of the `retest` label: the same steps as in the issue, plus the
   test plan case it belongs to.
   - Works → comment "Retested OK on <date>, <server>" → **Close**.
   - Still wrong → comment what happened → remove `retest` (back to the owner).
5. Not a bug after all → close it as **Not planned**.

`py fulltest/bug_board.py --csv bugs.csv` writes the rows for the **Bug log** tab of the test plan
(Found on, Level, Owner, Status, Fixed on, Retested on, Days to retest). The command ends with an error
code when a P0 is open or a retest is late, so nothing is missed.

## Set up once (Sarab, as the repo owner)

Repo → Issues → Labels → **New label**, four times:

| Label | Colour | Description |
|---|---|---|
| `P0` | red `#B60205` | Wrong bill, stock or khata, or the flow stops. Fix the same day |
| `P1` | orange `#D93F0B` | Wrong, with a way around it. Fix within 2 days |
| `P2` | yellow `#FBCA04` | Small. Fix when there is time |
| `retest` | blue `#1D76DB` | Fixed: waiting for Hannan's retest |

The `bug` label is already there. To add levels and owners, Hannan needs **Triage** access:
repo → Settings → Collaborators → Hannan → role **Triage** (or Write).
