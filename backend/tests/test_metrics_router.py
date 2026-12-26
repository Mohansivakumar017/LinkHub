from typing import cast

from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ClauseElement

import app.presentation.api.metrics as metrics_module
from app.core.metrics import ACTIVE_USER_ACCOUNTS
from app.presentation.api.metrics import metrics


class ActiveUserCountSession:
    query: object | None = None

    async def scalar(self, _query: object) -> int:
        self.query = _query
        return 7


async def test_metrics_endpoint_updates_active_user_account_gauge(monkeypatch) -> None:
    monkeypatch.setattr(metrics_module, "_last_active_user_refresh", None)
    session = ActiveUserCountSession()
    response = await metrics(session=cast(AsyncSession, session))
    try:
        assert response.status_code == 200
        assert b"linkhub_active_user_accounts 7.0" in response.body
        assert session.query is not None
        query = str(
            cast(ClauseElement, session.query).compile(
                dialect=postgresql.dialect()
            )
        )
        assert "users.is_active IS true" in query
    finally:
        ACTIVE_USER_ACCOUNTS.set(0)


async def test_metrics_endpoint_survives_active_account_query_failure(
    monkeypatch,
) -> None:
    monkeypatch.setattr(metrics_module, "_last_active_user_refresh", None)

    class FailedSession:
        async def scalar(self, _query: object) -> int:
            raise SQLAlchemyError("database unavailable")

    response = await metrics(session=cast(AsyncSession, FailedSession()))
    try:
        assert response.status_code == 200
        assert b"linkhub_active_user_accounts NaN" in response.body
        assert b"linkhub_active_user_account_query_errors_total" in response.body
    finally:
        ACTIVE_USER_ACCOUNTS.set(0)
