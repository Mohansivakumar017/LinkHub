import atexit
import ipaddress
import logging
from functools import lru_cache

from geoip2.database import Reader
from geoip2.errors import AddressNotFoundError, GeoIP2Error
from maxminddb.errors import InvalidDatabaseError

logger = logging.getLogger(__name__)


class GeoIPLocationResolver:
    def __init__(self, database_path: str | None) -> None:
        self._reader: Reader | None = None
        self._disabled = not database_path
        if database_path:
            try:
                self._reader = Reader(database_path)
                atexit.register(self._reader.close)
            except (InvalidDatabaseError, OSError, GeoIP2Error) as exc:
                self._disabled = True
                logger.error(
                    "geoip_database_unavailable",
                    extra={"error_type": type(exc).__name__},
                )

    def lookup(self, ip_address: str | None) -> tuple[str | None, str | None]:
        if self._disabled or self._reader is None or ip_address is None:
            return None, None
        try:
            parsed_ip = str(ipaddress.ip_address(ip_address))
            record = self._reader.city(parsed_ip)
        except AddressNotFoundError:
            return None, None
        except (InvalidDatabaseError, ValueError, OSError, GeoIP2Error) as exc:
            self._disabled = True
            logger.error(
                "geoip_lookup_failed",
                extra={"error_type": type(exc).__name__},
            )
            return None, None
        return record.country.iso_code, record.city.name


@lru_cache(maxsize=4)
def get_geoip_location_resolver(
    database_path: str | None,
) -> GeoIPLocationResolver:
    return GeoIPLocationResolver(database_path)
