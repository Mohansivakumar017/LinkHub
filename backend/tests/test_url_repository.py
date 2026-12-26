from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.infrastructure.repositories.url_repository import URLRepository


class Result:
    def scalars(self):
        return self

    def all(self):
        return []


class FakeSession:
    statement = None

    async def execute(self, statement):
        self.statement = statement
        return Result()

    async def flush(self):
        return None


@pytest.mark.asyncio
async def test_list_search_includes_destination_and_stably_sorts_ties() -> None:
    session = FakeSession()

    await URLRepository(session).list_for_org(
        uuid4(),
        search="campaign",
        offset=50,
        limit=50,
        sort="created_at",
        descending=True,
    )

    compiled = str(session.statement.compile(dialect=postgresql.dialect()))
    assert "urls.original_url ILIKE" in compiled
    assert "ORDER BY urls.created_at DESC, urls.id DESC" in compiled
    assert "LIMIT" in compiled
    assert "OFFSET" in compiled


@pytest.mark.asyncio
async def test_list_supports_ascending_alias_order() -> None:
    session = FakeSession()

    await URLRepository(session).list_for_org(
        uuid4(), sort="short_code", descending=False
    )

    compiled = str(session.statement.compile(dialect=postgresql.dialect()))
    assert "ORDER BY urls.short_code ASC, urls.id ASC" in compiled


@pytest.mark.asyncio
async def test_bulk_delete_uses_single_organization_scoped_update() -> None:
    class UpdateResult:
        rowcount = 2

    class UpdateSession(FakeSession):
        async def execute(self, statement):
            self.statement = statement
            return UpdateResult()

    session = UpdateSession()
    deleted = await URLRepository(session).bulk_soft_delete(uuid4(), [uuid4(), uuid4()])

    compiled = str(session.statement.compile(dialect=postgresql.dialect()))
    assert deleted == 2
    assert "UPDATE urls SET is_deleted=%(is_deleted)s" in compiled
    assert "urls.organization_id" in compiled
    assert "urls.id IN" in compiled
    assert "urls.is_deleted IS false" in compiled
