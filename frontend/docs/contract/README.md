# docs/contract
- `shoppilot_api.yaml`: Ali's Week 1 contract, **v0.1.0** baseline (60 sample files live in `src/mocks/fixtures`). Request/response bodies are blank in this file.
- `openapi_0.4.0.json`: the live test server's OpenAPI export, **backend 0.4.0**, saved from the Swagger UI by Shahwaiz on 2026-12-19. It describes request bodies and parameters. **Every JSON success response has an empty schema** and the PDF response has no content type, so response shapes are still taken from the samples and are unverified against the live server.
- The spec contains no secrets (`x-jobs-secret` is only a header name). **Never call `POST /jobs/{name}`, especially `reset-demo`.**
- Comparison and decisions: `docs/OPENAPI_DISCREPANCY_REPORT.md`.
