# Security check
Owner: Abdul Hannan (WBS Week 3, "Security check", with the 2 demo shops ABC Traders and XYZ Electronics).
"The PIN lock works, no passwords appear in logs, one shop never sees another's data, and an invoice only
 goes to its own customer."

Checked on 14 Dec 2026 against `main` at d43e039 plus this branch. Most checks are automatic tests in
`security/tests/` and run on every push. Bug levels as in the test plan: **P0** stop, **P1** serious, **P2** small.

| Mark | Meaning |
|---|---|
| ✅ | Passes (automatic test, or checked by reading the code) |
| ❌ | Finding: not right yet (the test is marked `xfail` and turns into `XPASS` when fixed) |
| ⏳ | Not built yet: check again when the part is ready |

## 1. The PIN lock (Sarab's bot)
| # | Check | Result |
|---|---|---|
| 1.1 | A wrong PIN 3 times locks the number for 30 minutes (`PIN_TRIES`, `PIN_LOCK_MINUTES` in bot/messages.py) | ⏳ The bot does not have the PIN step yet (bot/webhook.py is the first version). Test plan A1-A3. |
| 1.2 | The lock is kept in the database, so a restart does not unlock it | ⏳ |
| 1.3 | The PIN is stored hashed, like passwords, and never written to the log | ⏳ |
| 1.4 | The right PIN links the number to exactly one shop; a number is never linked to two shops | ⏳ |

When Sarab's "Order to customer" (Week 3) has the PIN step, add its tests to `security/tests/test_security.py`.

## 2. No passwords in logs
| # | Check | Result |
|---|---|---|
| 2.1 | Dashboard passwords are stored only as a bcrypt hash | ✅ backend/app/security.py |
| 2.2 | Login (right, wrong, too long), tokens and the token secret never appear in the logs | ✅ `test_no_password_or_token_in_logs_or_error_answers` |
| 2.3 | An error answer never repeats the password that was sent | ✅ same test |
| 2.4 | The server log never shows what comes after `?` in an address (Meta's webhook check sends the verify token there) | ✅ fixed in this change: `HideQueryStrings` in server/main.py |
| 2.5 | The bot does not write customers' phone numbers or order text to the log | ✅ **S2** fixed by Sarab, 22 Dec 2026 ("WhatsApp connection"): only the type and `***4567`. The test now also reads the log |
| 2.6 | No password, token or key in the public repo (scans every file on every push) | ✅ `test_no_secrets_in_repo.py` |
| 2.7 | The backup job never shows the database password or the storage key, even when it fails | ✅ server/tests/test_ops.py |

## 3. One shop never sees another's data
| # | Check | Result |
|---|---|---|
| 3.1 | ABC tries **every** request in the API list that takes an id (product, customer, order, bill, payment) with XYZ's ids and a real body: every one is refused and XYZ's data is exactly the same afterwards | ✅ `test_every_request_with_another_shops_id_is_refused_and_changes_nothing`. To prove the test works, it was also run with XYZ asking for its own ids, and it reported every request. |
| 3.2 | Lists, reports, low-stock alerts and the message counter show only your own shop | ✅ `test_lists_and_reports_show_only_your_own_shop` |
| 3.3 | Changed, unsigned, expired or wrongly signed login tokens are refused; a token whose user and shop do not belong together is refused even with our real secret | ✅ `test_changed_fake_or_old_tokens_are_refused` |
| 3.4 | Wrong login says the same thing for an unknown phone and a wrong password | ✅ |
| 3.5 | The database itself keeps shops apart (links always include the shop) | ✅ Ali's design v1.3, and his tests |
| 3.6 | Too many wrong passwords lock the login for a while | ❌ **S1** |

## 4. An invoice only goes to its own customer
| # | Check | Result |
|---|---|---|
| 4.1 | A bill cannot use another shop's customer or product | ✅ `test_a_bill_cannot_use_another_shops_customer_or_product` |
| 4.2 | A bill's lines cannot be changed to another shop's product | ✅ `test_a_bill_cannot_be_moved_to_another_shops_product` |
| 4.3 | No invoice to a customer with no phone or no consent (Ali's T31-T32) | ✅ Ali's `test_send_is_refused_with_the_api_list_codes` |
| 4.4 | The bot sends the invoice to the phone saved on the bill's customer, never to a number typed in the chat | ⏳ Sarab's sending code is not built yet |
| 4.5 | A customer who wrote STOP gets no invoice | ⏳ needs the bot (test plan E7) |

## 5. Servers
| # | Check | Result |
|---|---|---|
| 5.1 | Team jobs (`/ops/...`, `/api/v1/jobs/...`) do not exist without a secret, and refuse a wrong one | ✅ `test_team_jobs_need_the_secret` |
| 5.2 | The WhatsApp webhook refuses messages without Meta's signature | ✅ server/tests/test_server.py |
| 5.3 | Production has its own database login, token secret and job secret, none shared with the test server | ⏳ server/PRODUCTION.md step 3 |
| 5.4 | HTTPS only on both web apps | ⏳ Azure setting, server/PRODUCTION.md step 3.2 (check the test server too) |
| 5.5 | Backups are in a separate resource group with a delete lock, and the server's key can only add files | ⏳ server/PRODUCTION.md step 2 |

## Findings
| ID | Level | Owner | What | Suggested fix |
|---|---|---|---|---|
| **S1** | P1 | Ali | `POST /auth/login` has no limit on wrong passwords, so someone can keep guessing a shop's password. | After 5 wrong passwords for one phone number, answer 429 for 15 minutes. Keep the count in the database (e.g. `users.failed_logins`, `users.locked_until`), not in memory. |
| ~~**S2**~~ ✅ fixed 22 Dec | P1 | Sarab | `bot/webhook.py` printed the sender's phone and the whole message text, and Meta's full answer, to the server log. Anyone who can open the Log stream reads customers' orders. | Log only the message id and type, and the last 4 digits of a phone (`***4567`). Never print a message body or Meta's answer. |
| ~~**S3**~~ ✅ fixed 22 Dec | P2 | Sarab | The bot remembered handled message ids only in memory (`seen_ids`). After a restart, a message Meta sends again is handled twice, and the list keeps growing. | Save each message in `message_log`; its `wa_message_id` is unique, and Ali's `POST /orders` already refuses a repeated id (409). |
| **S4** | P2 | Hannan, Ali | The API pages (`/docs`, `/api/v1/docs`) are open to anyone. Fine on the test server. | Before launch, decide if production should hide them. |

When a finding is fixed: remove the `xfail` mark from its test, tick it here, and close its row in the test plan's bug log.

**23 Dec 2026 (Hannan):** S2 and S3 are fixed in Sarab's "WhatsApp connection" (merged 22 Dec): the log shows only the message
type and the last 4 digits of the phone, and each message id is saved in `message_log`, so a repeat after a restart is not
handled twice (Sarab's test `bot/tests/test_webhook.py::test_database_stops_duplicates_after_a_restart`). Still open: **S1** (Ali) and **S4**.
