"""Anonymous HTTPS with public-address pinning, no proxies, and no redirects."""

import ipaddress
import socket
import ssl
from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPException, HTTPSConnection
from queue import Empty, Queue
from threading import Event, Thread, Timer
from time import monotonic
from urllib.parse import urlsplit

from app.ingestion.file_scanner import ImportProblem

HOSTS = {"api.github.com", "codeload.github.com"}


@dataclass(frozen=True)
class Deadline:
    end: float

    def remaining(self) -> float:
        remaining = self.end - monotonic()
        if remaining <= 0:
            raise ImportProblem("GitHub import timed out. Retry with a smaller repository.")
        return remaining


def public_address(host: str, deadline: Deadline) -> str:
    # getaddrinfo has no portable timeout. A daemon resolver cannot hold a job open.
    answers = Queue(maxsize=1)

    def resolve():
        try:
            answers.put(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
        except OSError as exc:
            answers.put(exc)

    Thread(target=resolve, daemon=True, name="nce-dns").start()
    try:
        result = answers.get(timeout=deadline.remaining())
    except Empty as exc:
        raise ImportProblem("GitHub DNS lookup timed out. Retry later.") from exc
    if isinstance(result, OSError) or not result:
        raise ImportProblem("GitHub could not be resolved. Check network access.")
    addresses = [item[4][0] for item in result]
    try:
        parsed = [ipaddress.ip_address(address) for address in addresses]
        if not all(ip.is_global and not ip.is_multicast and not ip.is_reserved
                   and "%" not in str(ip)
                   and (not getattr(ip, "ipv4_mapped", None) or ip.ipv4_mapped.is_global)
                   and (not getattr(ip, "sixtofour", None) or ip.sixtofour.is_global)
                   and (not getattr(ip, "teredo", None) or all(part.is_global for part in ip.teredo))
                   for ip in parsed):
            raise ValueError
    except ValueError as exc:
        raise ImportProblem("GitHub resolved to a non-public address; import blocked.") from exc
    return addresses[0]


class PinnedConnection(HTTPSConnection):
    def __init__(self, host: str, address: str, deadline: Deadline):
        super().__init__(host, timeout=deadline.remaining(), context=ssl.create_default_context())
        self.address = address
        self.deadline = deadline

    def connect(self):
        raw = socket.create_connection((self.address, 443), self.deadline.remaining())
        try:
            raw.settimeout(self.deadline.remaining())
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class PublicHTTPS:
    @contextmanager
    def open(self, url: str, deadline: Deadline, *, accept: str = "application/octet-stream"):
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.netloc not in HOSTS or parsed.fragment
                or any(ord(char) < 32 or ord(char) > 126 for char in url)):
            raise ImportProblem("Unsupported GitHub download destination.")
        address = public_address(parsed.netloc, deadline)
        connection = PinnedConnection(parsed.netloc, address, deadline)
        timer = None
        expired = Event()
        try:
            connection.connect()
            sock = connection.sock

            def abort():
                expired.set()
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            # Also bounds response headers and slow streaming bodies, not only idle reads.
            timer = Timer(deadline.remaining(), abort)
            timer.daemon = True
            timer.start()
            target = parsed.path + ("?" + parsed.query if parsed.query else "")
            connection.request("GET", target, headers={
                "Accept": accept, "Accept-Encoding": "identity",
                "User-Agent": "Neural-Codebase-Explorer",
                "X-GitHub-Api-Version": "2022-11-28",
            })
            with connection.getresponse() as response:
                yield response
                if expired.is_set():
                    raise ImportProblem("GitHub import timed out. Retry with a smaller repository.")
                deadline.remaining()
        except (OSError, HTTPException) as exc:
            if expired.is_set():
                raise ImportProblem("GitHub import timed out. Retry with a smaller repository.") from exc
            deadline.remaining()  # Distinguish total timeout from other network failures.
            raise ImportProblem("GitHub download failed. Check network access and retry.") from exc
        finally:
            if timer is not None:
                timer.cancel()
            connection.close()


def require_status(response, expected: int = 200) -> None:
    if response.status == expected:
        return
    if response.status == 404:
        raise ImportProblem("Public repository not found. Check the URL and public visibility.")
    if response.status in {401, 403, 429}:
        raise ImportProblem("GitHub denied the request or its anonymous rate limit was reached. Retry later.")
    if response.status in {301, 302, 307, 308}:
        raise ImportProblem("Repository moved. Use its current canonical GitHub URL.")
    if response.status == 409:
        raise ImportProblem("The GitHub repository has no downloadable default-branch commit.")
    raise ImportProblem("GitHub could not provide this repository. Retry later.")


class BoundedReader:
    """Limit bytes delivered to consumers, including tar headers and ignored data."""

    def __init__(self, stream, limit: int, deadline: Deadline, message: str):
        self.stream, self.limit, self.deadline, self.message = stream, limit, deadline, message
        self.total = 0

    def read(self, size: int = -1) -> bytes:
        self.deadline.remaining()
        size = min(size if size >= 0 else self.limit + 1, self.limit - self.total + 1)
        data = self.stream.read(size)
        self.total += len(data)
        self.deadline.remaining()
        if self.total > self.limit:
            raise ImportProblem(self.message)
        return data
