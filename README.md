# ShopPilot
WhatsApp billing, stock and khata assistant for electronics shops (Hall Road, Lahore).

## Folders
- backend/  Ali Khan
- bot/      Sarab
- ai/       Abbas
- pdf/      Abdul Hannan
- frontend/ Shahwaiz
- server/   Abdul Hannan (joins the parts, test server, deploys on every push: see server/README.md;
            production server, nightly backups and launch day: see server/PRODUCTION.md)
- counter/  Abdul Hannan (message counter: WhatsApp cost per shop and per bill, budget warnings)
- security/ Abdul Hannan (security check: security/CHECKLIST.md and its tests)
- fulltest/ Abdul Hannan (Full test: 50 demo orders from forward to delivery, with stock and khata checks;
            bug board and daily bug sort: see fulltest/BUGS.md)
- docs/     Week 1 shared files

Shared files in the root: `requirements.txt` (add your part's Python libraries here), `Dockerfile`,
`pytest.ini`, `.github/workflows/`.

## Rules
- Run `git pull` before every push.
- Work in your own folder.
- Never commit .env files, tokens, passwords or real customer data.
