import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class FetchConfig:
    timeout_s: float = 8.0
    user_agent: str = "single-node-crawler/1.0"
    max_bytes: int = 1_500_000


@dataclass
class FetchResult:
    requested_url: str
    final_url: str
    status_code: int
    content_type: str
    body: bytes
    retryable_error: bool = False
    error: str | None = None


def _read_limited(resp, max_bytes: int, chunk_size: int = 65536) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = resp.read(chunk_size)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise ValueError("response body too large")
        chunks.append(chunk)
    return b"".join(chunks)


def fetch_url(url: str, config: FetchConfig) -> FetchResult:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https"):
        return FetchResult(
            requested_url=url,
            final_url=url,
            status_code=0,
            content_type="",
            body=b"",
            retryable_error=False,
            error="unsupported scheme",
        )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": config.user_agent,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=config.timeout_s) as resp:
            content_type = str(resp.headers.get("Content-Type", ""))
            status = int(getattr(resp, "status", 200))
            if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                return FetchResult(url, resp.geturl(), status, content_type, b"", False, "non-html content")
            content_length = resp.headers.get("Content-Length")
            if content_length and int(content_length) > config.max_bytes:
                return FetchResult(url, resp.geturl(), status, content_type, b"", False, "body too large")
            body = _read_limited(resp, config.max_bytes)
            return FetchResult(url, resp.geturl(), status, content_type, body)
    except urllib.error.HTTPError as e:
        code = int(e.code)
        retryable = code in (429, 500, 502, 503, 504)
        return FetchResult(url, url, code, "", b"", retryable, f"http error {code}")
    except (urllib.error.URLError, socket.timeout, TimeoutError, ssl.SSLError) as e:
        return FetchResult(url, url, 0, "", b"", True, f"network error: {e}")
    except Exception as e:
        return FetchResult(url, url, 0, "", b"", False, f"fetch error: {e}")

