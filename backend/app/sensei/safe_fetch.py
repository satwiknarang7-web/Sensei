"""Fetch a web page or file for a student without letting them reach places they shouldn't.

Refuses anything but http(s) on ports 80/443, any address that is private, loopback, link-local,
multicast or reserved (including cloud metadata at 169.254.169.254), checks every redirect the same way,
and checks the address actually connected to (so a DNS answer that changes between the check and the
connection can't sneak through). Responses are capped in size and time.
"""

import ipaddress
import socket
from dataclasses import dataclass
from typing import Sequence
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3 import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.connection import HTTPConnection, HTTPSConnection

USER_AGENT = "SenseiBot/1.0 (+study notes for students)"
MAX_REDIRECTS = 5


class FetchError(Exception):
    """The message is safe to show to the student."""


@dataclass
class Fetched:
    url: str
    content_type: str
    body: bytes


def _bad_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return not addr.is_global or addr.is_multicast or addr.is_reserved


def check_url(url: str) -> str:
    """Validate a URL and its DNS answers. Returns the URL, or raises FetchError."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise FetchError("Only http and https links are supported.")
    if not parts.hostname:
        raise FetchError("That link has no website address.")
    if parts.username or parts.password:
        raise FetchError("Links with a username or password aren't supported.")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in (80, 443):
        raise FetchError("Only websites on the standard ports are supported.")
    try:
        answers = socket.getaddrinfo(parts.hostname, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise FetchError("That website couldn't be found.")
    ips = {a[4][0] for a in answers}
    if not ips or any(_bad_ip(ip) for ip in ips):
        raise FetchError("That address isn't allowed.")
    return url.strip()


class BlockedAddress(OSError):
    pass


def _checked(sock):
    try:
        ip = sock.getpeername()[0]
    except OSError:
        ip = None
    if ip is None or _bad_ip(ip):
        sock.close()
        raise BlockedAddress("blocked address")
    return sock


class _GuardedHTTPConnection(HTTPConnection):
    def _new_conn(self):  # runs right after the TCP connect, before any request bytes are sent
        return _checked(super()._new_conn())


class _GuardedHTTPSConnection(HTTPSConnection):
    def _new_conn(self):
        return _checked(super()._new_conn())


class _GuardedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _GuardedHTTPConnection


class _GuardedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _GuardedHTTPSConnection


class _GuardedAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": _GuardedHTTPPool, "https": _GuardedHTTPSPool}


def _blocked(exc: BaseException) -> bool:
    seen = 0
    while exc is not None and seen < 10:
        if isinstance(exc, BlockedAddress) or "blocked address" in str(exc):
            return True
        exc = exc.__cause__ or exc.__context__ or (exc.args[0] if exc.args and isinstance(exc.args[0], BaseException) else None)
        seen += 1
    return False


def guarded_session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False  # never route through a proxy from the environment
    adapter = _GuardedAdapter(max_retries=0)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def fetch(url: str, *, max_bytes: int, timeout: float = 15.0,
          allowed_types: Sequence[str] = ("text/html", "text/plain", "application/xhtml+xml")) -> Fetched:
    current = url
    session = guarded_session()
    for _ in range(MAX_REDIRECTS + 1):
        check_url(current)
        try:
            resp = session.get(current, stream=True, timeout=timeout, allow_redirects=False,
                               headers={"User-Agent": USER_AGENT, "Accept": ", ".join(allowed_types)})
        except requests.RequestException as exc:
            if _blocked(exc):
                raise FetchError("That address isn't allowed.")
            raise FetchError("That website didn't respond.")
        try:
            if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("location")
                if not location:
                    raise FetchError("That website sent a broken redirect.")
                current = urljoin(current, location)
                continue
            if resp.status_code >= 400:
                raise FetchError(f"That website answered with an error ({resp.status_code}).")
            content_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            if allowed_types and content_type not in allowed_types:
                raise FetchError("That link isn't a web page Sensei can read.")
            declared = resp.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > max_bytes:
                raise FetchError("That page is too large.")
            chunks, total = [], 0
            for chunk in resp.iter_content(64 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise FetchError("That page is too large.")
                chunks.append(chunk)
            return Fetched(url=current, content_type=content_type, body=b"".join(chunks))
        finally:
            resp.close()
    raise FetchError("That website redirected too many times.")
