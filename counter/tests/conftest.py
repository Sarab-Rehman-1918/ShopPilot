"""Test setup for Hannan's database tests (counter/tests and security/tests).

They reuse Ali's setup in backend/tests/conftest.py: a FRESH test database (shoppilot_pytest) with the
migrations and the two demo shops, and logins for both. Without PostgreSQL they are skipped (and in
GitHub Actions, where PostgreSQL runs next to the tests, they must run).
"""
import importlib
import os
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend.tests.conftest import abc, client, xyz  # noqa: F401  (Ali's fixtures, used by the tests)

BOT_SETTINGS = ("WA_VERIFY_TOKEN", "WA_APP_SECRET", "WA_ACCESS_TOKEN", "WA_PHONE_NUMBER_ID")


@pytest.fixture(scope="module")
def server(client):  # noqa: F811
    """The whole ShopPilot server (server/main.py) with the backend switched on, on the test database.
    Ali's conftest has already set DATABASE_URL and JWT_SECRET for it. The bot stays off."""
    with pytest.MonkeyPatch.context() as mp:
        for name in BOT_SETTINGS:
            mp.setenv(name, "")
        for m in [m for m in sys.modules if m in ("server.main", "counter.api") or m.startswith("backend.app")]:
            sys.modules.pop(m)
        with TestClient(importlib.import_module("server.main").app) as c:
            yield c


@pytest.fixture(scope="module")
def db(client):  # noqa: F811
    """A direct connection to the test database, for what the bot would do (log and status updates)."""
    engine = create_engine(os.environ["DATABASE_URL"], connect_args={"options": "-c timezone=Asia/Karachi"})
    yield engine
    engine.dispose()
