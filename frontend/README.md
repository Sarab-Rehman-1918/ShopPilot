# ShopPilot dashboard (frontend)
Owner: Shahwaiz
React + Vite + TypeScript. See PROJECT_STATUS.md for what is verified.
## Setup and verification (Node 20+)
    npm install
    npm run typecheck
    npm run lint
    npm test
    npm run build
    npm audit
## Ways to run (the page always shows which one: "Mock data" or "Live API: ...")
| Mode | Command | Config |
|---|---|---|
| Mock (MSW, sample files, no server) | `npm run dev:mock` | uses the committed `.env.mock`; first generates the MSW worker (`npm run mocks:init`, needs the install) |
| Live, Hannan's shared **test server** (demo data, not production) | `npm run dev:live` | copy `.env.live.example` to `.env.live` (Git ignores it). The page shows a red "Shared test server with demo data, not production" notice. The script pins port 5173 (the only origin the server allows) and stops with an error if that port is busy instead of silently using another. Opening the page makes no API call; the first call happens when you press Sign in. Never put passwords or tokens in the file |
| Live, any other backend | `npm run dev` | copy `.env.example` to `.env`; set `VITE_API_BASE_URL`, or `VITE_DEV_PROXY_TARGET` for a backend such as http://localhost:8000 |
Mock sign-in: phone +923000000001, password demo-password. Bill 2 can be marked delivered in mock mode. Mocks exist only in development (the worker is never in public/ or dist/; `npm run build` fails if mock code reaches dist/); a production build always uses the live API. Restart the dev server after changing any .env file. If `npm run dev` is used with no backend, sign-in reports "not API data" instead of working.
