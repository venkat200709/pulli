import argparse
import hashlib
import json
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

ANSWERS = Path(__file__).parent / "answers"


def key_of(body: dict[str, Any]) -> str:
    asked = {name: body.get(name) for name in ("model", "system", "prompt", "format", "options")}
    return hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()[:16]


def pieces(text: str, size: int = 12) -> list[str]:
    return [text[at : at + size] for at in range(0, len(text), size)]


class Recorded(BaseHTTPRequestHandler):
    used: ClassVar[set[str]] = set()
    upstream: str | None = None
    delay = 0.0

    def log_message(self, *_: object) -> None:
        return

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        names = {json.loads(path.read_text())["model"]: json.loads(path.read_text()) for path in ANSWERS.glob("*.json")}
        if self.upstream:
            with urllib.request.urlopen(self.upstream + self.path) as response:
                return self._send(200, response.read())
        models = [{"name": name, "digest": item["digest"]} for name, item in names.items()]
        return self._send(200, json.dumps({"models": models}).encode())

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        path = ANSWERS / f"{key_of(body)}.json"
        if not path.exists():
            if not self.upstream:
                message = f"no recorded answer for this prompt, {path.name}. Record it with tests/recorded/ollama.py"
                return self._send(500, json.dumps({"error": message}).encode())
            path.write_text(json.dumps(self._ask(body), indent=2) + "\n")
        self.used.add(path.name)
        self._replay(json.loads(path.read_text()))
        return None

    def _ask(self, body: dict[str, Any]) -> dict[str, Any]:
        with urllib.request.urlopen(f"{self.upstream}/api/tags") as response:
            models = {item["name"]: item["digest"] for item in json.load(response)["models"]}
        data = json.dumps({**body, "stream": False}).encode()
        request = urllib.request.Request(f"{self.upstream}/api/generate", data, {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=900) as response:
            answer = json.load(response)
        kept = ("response", "done_reason", "prompt_eval_count", "eval_count", "total_duration")
        asked = {"model": body["model"], "digest": models[body["model"]], "prompt": body["prompt"]}
        return {**asked, **{name: answer.get(name) for name in kept}}

    def _replay(self, answer: dict[str, Any]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for piece in pieces(answer["response"]):
            time.sleep(self.delay)
            self.wfile.write(json.dumps({"response": piece, "done": False}).encode() + b"\n")
            self.wfile.flush()
        last = {name: answer[name] for name in ("done_reason", "prompt_eval_count", "eval_count", "total_duration")}
        self.wfile.write(json.dumps({"response": "", "done": True, **last}).encode() + b"\n")


def serve(port: int, upstream: str | None = None, delay: float = 0.0, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    handler = type("Handler", (Recorded,), {"upstream": upstream, "delay": delay})
    return ThreadingHTTPServer((host, port), handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=11435)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--record-from")
    parser.add_argument("--delay", type=float, default=0.0)
    given = parser.parse_args()
    serve(given.port, given.record_from, given.delay, given.host).serve_forever()
