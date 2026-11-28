from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import webbrowser

from .game import StationGame


WEB_ROOT = Path(__file__).with_name("web")
GAME = StationGame()
GAME_LOCK = threading.RLock()


class GameHandler(BaseHTTPRequestHandler):
    server_version = "StationGame/1.0"

    def log_message(self, format: str, *args: object) -> None:
        return

    def _json(self, value: object, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 2048:
            raise ValueError("Requête trop volumineuse.")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("Un objet JSON est attendu.")
        return data

    def do_GET(self) -> None:
        if self.path == "/api/state":
            self._json(GAME.snapshot())
            return
        if self.path not in {"/", "/index.html"}:
            self.send_error(404)
            return
        try:
            body = (WEB_ROOT / "index.html").read_bytes()
        except OSError:
            self.send_error(500, "Interface du jeu introuvable.")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        try:
            data = self._read_json()
            with GAME_LOCK:
                if self.path == "/api/request":
                    GAME.request_next(str(data.get("crew", "")))
                elif self.path == "/api/complete":
                    GAME.complete_task(str(data.get("crew", "")))
                elif self.path == "/api/recover":
                    GAME.recover(str(data.get("crew", "")))
                elif self.path == "/api/rollback":
                    GAME.rollback(str(data.get("crew", "")))
                elif self.path == "/api/cancel-wait":
                    GAME.cancel_wait(str(data.get("crew", "")))
                elif self.path == "/api/reset":
                    GAME.reset(str(data["scenario"]) if data.get("scenario") else None)
                elif self.path == "/api/scenario":
                    GAME.reset(str(data.get("scenario", "")))
                else:
                    self._json({"error": "Action inconnue."}, 404)
                    return
                self._json(GAME.snapshot())
        except (ValueError, json.JSONDecodeError) as exc:
            self._json({"error": str(exc)}, 400)


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8766), GameHandler)
    address = "http://127.0.0.1:8766"
    print(f"Panic at The Station ! lancé : {address} (Ctrl+C pour quitter).")
    try:
        webbrowser.open(address)
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nFin de la partie.")
    finally:
        server.server_close()
