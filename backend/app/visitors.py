"""Who is asking, only to count tries. The address itself is never kept, saved or logged.

Behind Render every request comes from Render's own proxy, so there the address is read from CF-Connecting-IP. Cloudflare,
which stands in front of Render, always writes that header itself. X-Forwarded-For is not used: a visitor can add to it.
https://developers.cloudflare.com/fundamentals/reference/http-headers/
"""
import hashlib
import ipaddress
import secrets
import threading
import time
from collections import defaultdict

from fastapi import Request

from app.settings import settings

HOUR = 60 * 60
_secret = secrets.token_bytes(32)  # new at every start, so a code can never be turned back into an address


def visitor(request: Request) -> str:
    """A code for this visitor. It means nothing outside this one run of the server."""
    address = request.client.host if request.client else ""
    if settings.render:  # on a laptop anybody could write this header, so there it is not believed
        address = request.headers.get("cf-connecting-ip", "").strip() or address
    return hashlib.blake2b(_one_home(address).encode(), key=_secret).hexdigest()


def _one_home(address: str) -> str:
    """One home gets a whole block of IPv6 addresses (/64), so the block counts as one visitor."""
    try:
        if ipaddress.ip_address(address).version == 6:
            return str(ipaddress.ip_network(f"{address.split('%')[0]}/64", strict=False))
    except ValueError:
        pass
    return address


class HourLimit:
    """At most this many tries in one hour for each visitor. Only in memory: a restart starts again from zero."""

    def __init__(self, most: int):
        self.most = most
        self._lock = threading.Lock()
        self._used: dict[str, list[float]] = defaultdict(list)

    def has_turn(self, visitor: str, use_it: bool = False) -> bool:
        with self._lock:
            now = time.time()
            for name in list(self._used):
                self._used[name] = [when for when in self._used[name] if when > now - HOUR]
                if not self._used[name]:
                    del self._used[name]
            if len(self._used.get(visitor, [])) >= self.most:
                return False
            if use_it:
                self._used[visitor].append(now)
            return True

    def clear(self) -> None:
        self._used.clear()


uploads = HourLimit(6)
retests = HourLimit(20)
