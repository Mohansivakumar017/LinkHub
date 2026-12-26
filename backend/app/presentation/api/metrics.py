import asyncio
import logging
from time import monotonic

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.metrics import (
    ACTIVE_USER_ACCOUNT_QUERY_ERRORS,
    ACTIVE_USER_ACCOUNTS,
    CONTENT_TYPE_LATEST,
    metrics_payload,
)
from app.infrastructure.db.session import get_db_session
from app.infrastructure.repositories.admin_repository import AdminRepository

router = APIRouter(tags=["monitoring"])
logger = logging.getLogger("linkhub.metrics")
_ACTIVE_USER_REFRESH_INTERVAL_SECONDS = 60
_active_user_refresh_lock = asyncio.Lock()
_last_active_user_refresh: float | None = None


async def _refresh_active_user_metric(session: AsyncSession) -> None:
    global _last_active_user_refresh

    async with _active_user_refresh_lock:
        now = monotonic()
        if (
            _last_active_user_refresh is not None
            and now - _last_active_user_refresh
            < _ACTIVE_USER_REFRESH_INTERVAL_SECONDS
        ):
            return
        try:
            active_users = await AdminRepository(session).active_user_count()
        except (OSError, SQLAlchemyError):
            ACTIVE_USER_ACCOUNTS.set(float("nan"))
            ACTIVE_USER_ACCOUNT_QUERY_ERRORS.inc()
            _last_active_user_refresh = monotonic()
            logger.exception("active_user_account_metric_refresh_failed")
            return
        ACTIVE_USER_ACCOUNTS.set(active_users)
        _last_active_user_refresh = monotonic()


@router.get("/metrics", include_in_schema=False)
async def metrics(session: AsyncSession = Depends(get_db_session)) -> Response:
    """Expose application metrics for Prometheus scraping."""
    await _refresh_active_user_metric(session)
    return Response(content=metrics_payload(), media_type=CONTENT_TYPE_LATEST)
