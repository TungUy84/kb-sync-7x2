"""Local chat server for OptiBot. Run: python app.py -> http://localhost:8000"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import webbrowser

from ask import ask

HTML_PATH = Path(__file__).parent / "static" / "index.html"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path not in ("/", "/index.html"):
            self._send(404, "text/plain; charset=utf-8", b"Not found")
            return
        self._send(200, "text/html; charset=utf-8", HTML_PATH.read_bytes())

    def do_POST(self) -> None:
        if self.path != "/ask":
            self._send(404, "application/json", b'{"error":"Not found"}')
            return
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        question = str(body.get("q", "")).strip()
        if not question:
            self._send(400, "application/json", b'{"error":"Question is required"}')
            return
        try:
            answer = ask(question)
        except Exception as exc:
            answer = f"Error: {exc}"
        self._send(200, "application/json", json.dumps({"answer": answer}).encode())

    def _send(self, code: int, ctype: str, data: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_) -> None:
        pass


if __name__ == "__main__":
    url = "http://localhost:8000"
    print(f"OptiBot UI running at {url}")
    webbrowser.open(url)
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
