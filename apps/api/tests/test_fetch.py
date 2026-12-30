import hashlib
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import fetch
import pytest

BODY = bytes(range(256)) * 1200
SHA256 = hashlib.sha256(BODY).hexdigest()


class BadLine(BaseHTTPRequestHandler):
    """Sends a third of what is asked for, then drops the line, or says nothing more."""

    asked: list[str]

    def log_message(self, format: str, *args: object) -> None:
        pass

    def do_GET(self) -> None:
        given = self.headers.get("Range", "")
        self.asked.append(given)
        if self.path == "/missing":
            return self.send_error(404)
        start = int(given.removeprefix("bytes=").rstrip("-") or 0) if self.path != "/forgetful" else 0
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(BODY) - start))
        self.end_headers()
        whole = self.path == "/forgetful" and len(self.asked) == 3
        self.wfile.write(BODY[start:] if whole else BODY[start : start + len(BODY) // 3 + 1])
        self.wfile.flush()
        if self.path == "/stalls" and start + len(BODY) // 3 + 1 < len(BODY):
            time.sleep(1)


@pytest.fixture
def line(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setattr(fetch, "SILENCE", 0.3)
    monkeypatch.setattr(fetch, "PAUSE", 0)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    BadLine.asked = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), BadLine)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.mark.parametrize("path", ["/drops", "/stalls"])
def test_a_download_goes_on_where_the_line_broke(line: str, path: str) -> None:
    third = len(BODY) // 3 + 1
    assert fetch.download(line + path, SHA256) == BODY
    assert BadLine.asked == ["", f"bytes={third}-", f"bytes={2 * third}-"]


def test_a_server_that_starts_over_is_not_mixed_up(line: str) -> None:
    assert fetch.download(f"{line}/forgetful", SHA256) == BODY


def test_what_is_missing_or_wrong_stops_the_build(line: str) -> None:
    with pytest.raises(SystemExit, match="404"):
        fetch.download(f"{line}/missing", SHA256)
    assert len(BadLine.asked) == 1
    with pytest.raises(SystemExit, match="checksum"):
        fetch.download(f"{line}/drops", "0" * 64)
