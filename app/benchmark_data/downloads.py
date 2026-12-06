"""Bounded downloads from the verified public paper hosts used by Phase 3B."""

import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

USER_AGENT = "AdaptiveRAGCorpus/1.0 (public academic paper acquisition)"
MAX_BYTES = 32 * 1024 * 1024
MAX_ROBOTS_BYTES = 512 * 1024
RETRIABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
REDIRECT_STATUS = {301, 302, 303, 307, 308}
ALLOWED_HOSTS = {
    "aclanthology.org", "proceedings.mlr.press", "raw.githubusercontent.com",
    "www.usenix.org", "usenix.org", "arxiv.org",
}


class AcquisitionError(Exception):
    """A source or file could not be acquired under the download policy."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def paper_host(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname
    if (parts.scheme != "https" or host not in ALLOWED_HOSTS or parts.port
            or parts.username or parts.password or parts.fragment):
        raise AcquisitionError(f"Unapproved paper URL: {url}")
    path = parts.path
    if host == "arxiv.org":
        valid_path = bool(re.fullmatch(r"/pdf/\d{4}\.\d{4,5}(v\d+)?(?:\.pdf)?", path))
    elif host == "raw.githubusercontent.com":
        valid_path = path.startswith("/mlresearch/") and path.endswith(".pdf")
    elif host in ("www.usenix.org", "usenix.org"):
        valid_path = path.startswith(("/system/files/", "/sites/default/files/"))
        valid_path = valid_path and path.endswith(".pdf")
    else:
        valid_path = path.endswith(".pdf")
    if not valid_path:
        raise AcquisitionError(f"URL does not identify a paper PDF: {url}")
    return host


def retry_delay(value: str | None, attempt: int) -> float:
    if value:
        try:
            return float(max(0, int(value)))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                raise AcquisitionError("Invalid Retry-After header") from None
    return float(2 ** attempt)


def validate_payload(data: bytes, max_bytes: int = MAX_BYTES) -> None:
    if not data or len(data) > max_bytes:
        raise AcquisitionError("Empty PDF or response size exceeded the configured limit")
    if not data.startswith(b"%PDF-"):
        raise AcquisitionError("Response does not have a PDF header")


class PaperDownloader:
    def __init__(
        self, *, timeout: float = 20, max_bytes: int = MAX_BYTES,
        attempts: int = 3, interval: float = 1.0,
        opener=None, sleeper=time.sleep, clock=time.monotonic,
    ):
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.attempts = attempts
        self.interval = interval
        self.opener = opener if opener is not None else build_opener(NoRedirect())
        self.sleep = sleeper
        self.clock = clock
        self.rules = {}
        self.last_request = {}

    def _open(self, url: str):
        host = urlsplit(url).hostname
        rules = self.rules.get(host)
        crawl = (rules.crawl_delay(USER_AGENT) or 0) if rules else 0
        request_rate = rules.request_rate(USER_AGENT) if rules else None
        if request_rate and request_rate.requests > 0:
            crawl = max(crawl, request_rate.seconds / request_rate.requests)
        elapsed = self.clock() - self.last_request.get(host, -float("inf"))
        wait = max(self.interval, crawl) - elapsed
        if wait > 0:
            self.sleep(wait)
        self.last_request[host] = self.clock()
        request = Request(url, headers={"User-Agent": USER_AGENT})
        return self.opener.open(request, timeout=self.timeout)

    def _robots(self, host: str) -> RobotFileParser:
        if host not in self.rules:
            url = f"https://{host}/robots.txt"
            try:
                with self._open(url) as response:
                    raw = response.read(MAX_ROBOTS_BYTES + 1)
                    if len(raw) > MAX_ROBOTS_BYTES:
                        raise AcquisitionError(f"Oversized robots response from {host}")
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                raw = b""
            parser = RobotFileParser(url)
            parser.parse(raw.decode("utf-8", errors="replace").splitlines())
            self.rules[host] = parser
        return self.rules[host]

    def _download_once(self, url: str) -> tuple[bytes, str]:
        for _ in range(4):
            host = paper_host(url)
            if not self._robots(host).can_fetch(USER_AGENT, url):
                raise AcquisitionError(f"Robots policy disallows {url}")
            try:
                with self._open(url) as response:
                    content_type = response.headers.get("Content-Type", "")
                    media_type = content_type.split(";", 1)[0].lower().strip()
                    if media_type not in (
                        "", "application/pdf", "application/octet-stream",
                        "binary/octet-stream",
                    ):
                        raise AcquisitionError(f"Unexpected media type {media_type}")
                    size = response.headers.get("Content-Length")
                    if size and size.isdigit() and int(size) > self.max_bytes:
                        raise AcquisitionError("Response Content-Length exceeds PDF limit")
                    data = response.read(self.max_bytes + 1)
                    validate_payload(data, self.max_bytes)
                    return data, url
            except HTTPError as exc:
                if exc.code not in REDIRECT_STATUS or not exc.headers.get("Location"):
                    raise
                url = urljoin(url, exc.headers["Location"])
                exc.close()
        raise AcquisitionError("Publisher redirect limit exceeded")

    def fetch(self, url: str) -> tuple[bytes, str]:
        for attempt in range(self.attempts):
            try:
                return self._download_once(url)
            except HTTPError as exc:
                status = exc.code
                try:
                    if status not in RETRIABLE_STATUS or attempt + 1 == self.attempts:
                        raise AcquisitionError(f"HTTP {status} from official source") from exc
                    delay = retry_delay(exc.headers.get("Retry-After"), attempt)
                    if delay > 120:
                        raise AcquisitionError(
                            "Publisher requested a retry delay longer than 120 seconds"
                        ) from exc
                finally:
                    exc.close()
            except (URLError, TimeoutError, OSError) as exc:
                if attempt + 1 == self.attempts:
                    raise AcquisitionError(f"Network error: {exc}") from exc
                delay = retry_delay(None, attempt)
            self.sleep(delay)
        raise AcquisitionError("No attempts configured")
