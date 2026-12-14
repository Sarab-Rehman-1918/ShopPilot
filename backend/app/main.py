"""The ShopPilot backend API (Ali, WBS tasks "Backend setup and login", "Products", "Customers").

In the repo, server/main.py switches this on (only when DATABASE_URL and JWT_SECRET are set) and
puts it under /api/v1. Run the whole server from the repo root:
    py -m uvicorn server.main:app --reload
then open http://127.0.0.1:8000/api/v1/docs to try every request in the browser."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import errors
from .config import settings
from .routers import auth, catalogue, customers, health, products, shop


def create_app(prefix: str = "/api/v1") -> FastAPI:
    """prefix "/api/v1" = the backend on its own. server/main.py uses prefix "" and mounts it at /api/v1."""
    api = FastAPI(title="ShopPilot API", version=settings.app_version,
                  description="Week 2: login, shop settings, products, stock, customers. "
                              "Money is in rupees, tax included.")
    api.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    errors.install(api)
    for r in (health.router, auth.router, shop.router, catalogue.router, products.router, customers.router):
        api.include_router(r, prefix=prefix)
    return api


app = create_app()
