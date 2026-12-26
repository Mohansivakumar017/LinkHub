from types import SimpleNamespace

from geoip2.errors import AddressNotFoundError
from maxminddb.errors import InvalidDatabaseError

from app.infrastructure import geoip


class FakeReader:
    def __init__(self, _database_path: str) -> None:
        self.lookups: list[str] = []

    def city(self, ip_address: str):
        self.lookups.append(ip_address)
        if ip_address == "192.0.2.1":
            raise AddressNotFoundError("address not found")
        return SimpleNamespace(
            country=SimpleNamespace(iso_code="US"),
            city=SimpleNamespace(name="Seattle"),
        )

    def close(self) -> None:
        pass


def test_geoip_resolver_uses_local_database_and_handles_unknown_addresses(
    monkeypatch,
) -> None:
    monkeypatch.setattr(geoip, "Reader", FakeReader)
    resolver = geoip.GeoIPLocationResolver("/local/GeoLite2-City.mmdb")

    assert resolver.lookup("203.0.113.12") == ("US", "Seattle")
    assert resolver.lookup("192.0.2.1") == (None, None)
    assert resolver.lookup("not-an-ip") == (None, None)


def test_geoip_resolver_is_disabled_without_database() -> None:
    resolver = geoip.GeoIPLocationResolver(None)

    assert resolver.lookup("203.0.113.12") == (None, None)


def test_geoip_resolver_disables_invalid_database_without_blocking_redirects(
    monkeypatch,
) -> None:
    def invalid_reader(_database_path: str):
        raise InvalidDatabaseError("invalid test database")

    monkeypatch.setattr(geoip, "Reader", invalid_reader)
    resolver = geoip.GeoIPLocationResolver("/invalid/database.mmdb")

    assert resolver.lookup("203.0.113.12") == (None, None)
