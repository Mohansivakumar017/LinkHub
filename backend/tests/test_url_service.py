from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.application.services.url_service import (
    URLNotFoundError,
    URLPermissionDeniedError,
    URLService,
)


class FakeSession:
    async def commit(self) -> None:
        return None


class FakeMemberRepo:
    def __init__(self, allow: bool = True, role: str = "owner") -> None:
        self.allow = allow
        self.role = role

    async def get_membership(self, organization_id, user_id):
        if not self.allow:
            return None
        return SimpleNamespace(role=self.role)


class FakeURLRepo:
    def __init__(self) -> None:
        self.items: dict = {}

    async def create(self, **kwargs):
        item = SimpleNamespace(id=uuid4(), is_deleted=False, is_archived=False, archived_at=None, **kwargs)
        self.items[item.id] = item
        return item

    async def get_by_id(self, url_id):
        return self.items.get(url_id)

    async def get_active_by_ids_for_org(self, organization_id, ids):
        return [
            item
            for url_id in set(ids)
            if (item := self.items.get(url_id)) is not None
            and item.organization_id == organization_id
            and not item.is_deleted
        ]

    async def list_for_org(self, organization_id, include_deleted=False):
        return [i for i in self.items.values() if i.organization_id == organization_id and (include_deleted or not i.is_deleted)]

    async def update(self, item, **changes):
        for k, v in changes.items():
            setattr(item, k, v)
        return item

    async def soft_delete(self, item):
        item.is_deleted = True

    async def bulk_soft_delete(self, organization_id, ids):
        count = 0
        for i in ids:
            item = self.items.get(i)
            if item and item.organization_id == organization_id and not item.is_deleted:
                item.is_deleted = True
                count += 1
        return count

    async def is_alias_taken(self, alias: str):
        return any(
            i.short_code == alias and not i.is_deleted for i in self.items.values()
        )


class FakeCache:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {}

    async def get(self, short_code: str):
        return self.items.get(short_code)

    async def set(self, short_code: str, payload: dict):
        self.items[short_code] = payload

    async def delete(self, short_code: str):
        self.items.pop(short_code, None)


@pytest.mark.asyncio
async def test_url_lifecycle_and_bulk() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    cache = FakeCache()
    service = URLService(session=session, url_repo=repo, membership_repo=FakeMemberRepo(True), cache=cache)
    org_id = uuid4()
    user_id = uuid4()

    created = await service.create_url(
        organization_id=org_id,
        owner_user_id=user_id,
        original_url="https://example.com",
        custom_alias="acme-home",
        title="Acme",
        expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(days=1),
    )
    assert created.short_code == "acme-home"

    updated = await service.update_url(org_id, user_id, created.id, title="New Title")
    assert updated.title == "New Title"

    renamed = await service.update_url(
        org_id, user_id, created.id, custom_alias="new-home"
    )
    assert renamed.short_code == "new-home"
    assert renamed.custom_alias == "new-home"

    duplicate = await service.duplicate_url(org_id, user_id, created.id)
    assert duplicate.id != created.id

    await service.archive_url(org_id, user_id, created.id)
    assert created.is_archived is True

    await service.restore_url(org_id, user_id, created.id)
    assert created.is_archived is False

    deleted_count = await service.bulk_delete(org_id, user_id, [created.id, duplicate.id])
    assert deleted_count == 2
    assert "acme-home" not in cache.items


@pytest.mark.asyncio
async def test_clearing_custom_alias_assigns_generated_code_and_invalidates_old_cache() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    cache = FakeCache()
    service = URLService(
        session=session,
        url_repo=repo,
        membership_repo=FakeMemberRepo(True),
        cache=cache,
    )
    organization_id = uuid4()
    user_id = uuid4()
    created = await service.create_url(
        organization_id=organization_id,
        owner_user_id=user_id,
        original_url="https://example.com/campaign",
        custom_alias="campaign-link",
    )

    updated = await service.update_url(
        organization_id, user_id, created.id, custom_alias=None
    )

    assert updated.custom_alias is None
    assert updated.short_code != "campaign-link"
    assert 6 <= len(updated.short_code) <= 8
    assert "campaign-link" not in cache.items
    assert updated.short_code in cache.items


@pytest.mark.asyncio
async def test_bulk_delete_requires_manager_role() -> None:
    service = URLService(
        session=FakeSession(),
        url_repo=FakeURLRepo(),
        membership_repo=FakeMemberRepo(True, role="member"),
        cache=FakeCache(),
    )

    with pytest.raises(URLPermissionDeniedError, match="manager"):
        await service.bulk_delete(uuid4(), uuid4(), [uuid4()])


@pytest.mark.asyncio
async def test_create_url_normalizes_timezone_aware_expiration() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    service = URLService(
        session=session,
        url_repo=repo,
        membership_repo=FakeMemberRepo(True),
        cache=FakeCache(),
    )
    expiration = datetime(2030, 1, 2, 3, 4, tzinfo=UTC)

    created = await service.create_url(
        organization_id=uuid4(),
        owner_user_id=uuid4(),
        original_url="https://example.com",
        expires_at=expiration,
    )

    assert created.expires_at == expiration.replace(tzinfo=None)


@pytest.mark.asyncio
async def test_create_url_rejects_past_expiration() -> None:
    service = URLService(
        session=FakeSession(),
        url_repo=FakeURLRepo(),
        membership_repo=FakeMemberRepo(True),
        cache=FakeCache(),
    )

    with pytest.raises(ValueError, match="expiration must be in the future"):
        await service.create_url(
            uuid4(),
            uuid4(),
            original_url="https://example.com",
            expires_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "unsafe_url",
    ["javascript:alert(1)", "data:text/html,hello", "ftp://example.com/file"],
)
async def test_create_and_update_reject_non_http_redirect_targets(
    unsafe_url: str,
) -> None:
    service = URLService(
        session=FakeSession(),
        url_repo=FakeURLRepo(),
        membership_repo=FakeMemberRepo(True),
        cache=FakeCache(),
    )
    organization_id = uuid4()
    user_id = uuid4()

    with pytest.raises(ValueError, match="must use http or https"):
        await service.create_url(
            organization_id, user_id, original_url=unsafe_url
        )

    valid = await service.create_url(
        organization_id,
        user_id,
        original_url="https://example.com/safe",
    )
    with pytest.raises(ValueError, match="must use http or https"):
        await service.update_url(
            organization_id, user_id, valid.id, original_url=unsafe_url
        )


@pytest.mark.asyncio
async def test_not_found_raises() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    service = URLService(session=session, url_repo=repo, membership_repo=FakeMemberRepo(True), cache=FakeCache())
    with pytest.raises(URLNotFoundError):
        await service.delete_url(uuid4(), uuid4(), uuid4())


@pytest.mark.asyncio
async def test_soft_deleted_alias_can_be_reused() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    cache = FakeCache()
    service = URLService(
        session=session,
        url_repo=repo,
        membership_repo=FakeMemberRepo(True),
        cache=cache,
    )
    organization_id = uuid4()
    user_id = uuid4()
    original = await service.create_url(
        organization_id=organization_id,
        owner_user_id=user_id,
        original_url="https://example.com/old",
        custom_alias="campaign-link",
    )
    await service.delete_url(organization_id, user_id, original.id)
    cache.items["campaign-link"] = {
        "id": str(original.id),
        "short_code": "campaign-link",
        "one_time": True,
        "click_limit": 1,
        "cacheable": True,
    }

    replacement = await service.create_url(
        organization_id=organization_id,
        owner_user_id=user_id,
        original_url="https://example.com/new",
        custom_alias="campaign-link",
        one_time=True,
    )
    assert replacement.short_code == "campaign-link"
    assert original.is_deleted is True
    assert "campaign-link" not in cache.items


@pytest.mark.asyncio
async def test_resolve_uses_cache() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    cache = FakeCache()
    service = URLService(session=session, url_repo=repo, membership_repo=FakeMemberRepo(True), cache=cache)
    org_id = uuid4()
    user_id = uuid4()

    created = await service.create_url(
        organization_id=org_id,
        owner_user_id=user_id,
        original_url="https://example.com/x",
        custom_alias="route-x",
    )
    first = await service.resolve_short_code(created.short_code)
    assert first["original_url"] == "https://example.com/x"

    repo.items.pop(created.id)
    second = await service.resolve_short_code(created.short_code)
    assert second["short_code"] == created.short_code


@pytest.mark.asyncio
async def test_get_url_looks_up_directly_and_checks_organization_membership() -> None:
    session = FakeSession()
    repo = FakeURLRepo()
    membership = FakeMemberRepo(True)
    service = URLService(
        session=session,
        url_repo=repo,
        membership_repo=membership,
        cache=FakeCache(),
    )
    organization_id = uuid4()
    user_id = uuid4()
    created = await service.create_url(
        organization_id=organization_id,
        owner_user_id=user_id,
        original_url="https://example.com/old-link",
    )

    found = await service.get_url(organization_id, user_id, created.id)

    assert found is created

    membership.allow = False
    with pytest.raises(URLPermissionDeniedError, match="organization access denied"):
        await service.get_url(organization_id, user_id, created.id)

    membership.allow = True
    with pytest.raises(URLNotFoundError, match="url not found"):
        await service.get_url(uuid4(), user_id, created.id)
    created.is_deleted = True
    with pytest.raises(URLNotFoundError, match="url not found"):
        await service.get_url(organization_id, user_id, created.id)
