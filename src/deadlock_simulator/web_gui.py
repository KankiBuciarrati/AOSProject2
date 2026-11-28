"""Local web dashboard for the deadlock simulator (stdlib only)."""

from __future__ import annotations

from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import threading
import time
import webbrowser

from .core.resource_manager import ResourceManager
from .core.banker import banker_demo
from .logging_config import configure_logging
from .scenarios import SCENARIOS


WEB_ROOT = Path(__file__).with_name("web")
logger = logging.getLogger("deadlock_simulator")


class DashboardLogHandler(logging.Handler):
    def __init__(self, store: "DashboardState") -> None:
        super().__init__()
        self.store = store

    def emit(self, record: logging.LogRecord) -> None:
        self.store.add_log(record.levelname, self.format(record))


class DashboardState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.manager: ResourceManager | None = None
        self.running = False
        self.stop_requested = False
        self.scenario: str | None = None
        self.results: dict[str, int] = {}
        self.logs: deque[dict[str, object]] = deque(maxlen=500)
        self.log_sequence = 0

    def add_log(self, level: str, message: str) -> None:
        with self.lock:
            self.log_sequence += 1
            self.logs.append({
                "id": self.log_sequence,
                "time": time.strftime("%H:%M:%S"),
                "level": level,
                "message": message,
            })

    def capture_manager(self, manager: ResourceManager) -> None:
        with self.lock:
            self.manager = manager
            stop_requested = self.stop_requested
        if stop_requested:
            manager.trigger_shutdown()

    def start(self, scenario: str) -> bool:
        with self.lock:
            if self.running or scenario not in SCENARIOS:
                return False
            self.manager = None
            self.running = True
            self.stop_requested = False
            self.scenario = scenario
            self.results = {}

        def run() -> None:
            try:
                code, results = SCENARIOS[scenario](on_manager_created=self.capture_manager)
                with self.lock:
                    self.results = results
                self.add_log("INFO", f"Simulation terminée · code {code} · {results}")
            except Exception as exc:
                logger.exception("Task: WebDashboard | Scenario '%s' failed: %s", scenario, exc)
            finally:
                with self.lock:
                    self.running = False

        threading.Thread(target=run, name="WebScenarioRunner", daemon=True).start()
        return True

    def stop(self) -> None:
        with self.lock:
            self.stop_requested = True
            manager = self.manager
        if manager is not None:
            manager.trigger_shutdown()

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            manager = self.manager
            running = self.running
            scenario = self.scenario
            results = dict(self.results)
            sequence = self.log_sequence
        if manager is None:
            return {
                "running": running, "scenario": scenario, "results": results,
                "processes": [], "resources": [], "allocations": [], "waits": [],
                "deadlocks": 0, "detection_ms": 0.0, "recovery_ms": 0.0,
                "deadlock_graph": None,
                "total_order_prevention": False,
                "event_id": sequence,
            }
        if not manager.lock.acquire(blocking=False):
            return {"running": running, "scenario": scenario, "results": results,
                    "busy": True, "event_id": sequence}
        try:
            processes = [
                {"id": pid, "state": process.state.value, "exit_code": process.exit_code,
                 "aborted": pid in manager.aborted}
                for pid, process in sorted(manager.processes.items())
            ]
            resources = [
                {"id": rid, "capacity": manager.capacity[rid], "available": available}
                for rid, available in sorted(manager.available.items())
            ]
            allocations = [
                {"process": pid, "resource": rid, "count": count}
                for pid, holdings in manager.allocations.items()
                for rid, count in holdings.items()
            ]
            waits = [
                {"resource": rid, "queue": list(queue)}
                for rid, queue in manager.wait_queues.items() if queue
            ]
            return {
                "running": running, "scenario": scenario, "results": results,
                "processes": processes, "resources": resources, "allocations": allocations,
                "waits": waits, "deadlocks": manager.deadlocks_detected,
                "deadlock_graph": manager.last_deadlock_snapshot,
                "detection_ms": manager.last_detection_ms, "recovery_ms": manager.last_recovery_ms,
                "total_order_prevention": manager.enforce_total_order,
                "event_id": sequence,
            }
        finally:
            manager.lock.release()

    def logs_since(self, sequence: int) -> list[dict[str, object]]:
        with self.lock:
            return [entry for entry in self.logs if int(entry["id"]) > sequence]


STATE = DashboardState()


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "DeadlockLab/1.0"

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

    def _body(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 4096:
            raise ValueError("Request body too large")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("JSON object expected")
        return data

    def do_GET(self) -> None:
        if self.path == "/api/state":
            self._json(STATE.snapshot())
            return
        if self.path == "/api/banker-demo":
            self._json(banker_demo())
            return
        if self.path.startswith("/api/logs"):
            from urllib.parse import parse_qs, urlparse
            query = parse_qs(urlparse(self.path).query)
            try:
                after = int(query.get("after", ["0"])[0])
            except ValueError:
                after = 0
            self._json(STATE.logs_since(after))
            return
        if self.path == "/api/benchmarks":
            from .gui import _latest_benchmark_csv
            path = _latest_benchmark_csv()
            if path is None:
                self._json({"file": None, "rows": []})
                return
            import csv
            with path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self._json({"file": path.name, "rows": rows})
            return
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        try:
            body = (WEB_ROOT / "index.html").read_bytes()
        except OSError:
            self.send_error(500, "Dashboard asset missing")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        try:
            data = self._body()
        except (ValueError, json.JSONDecodeError) as exc:
            self._json({"error": str(exc)}, 400)
            return
        if self.path == "/api/scenario":
            scenario = data.get("scenario")
            if isinstance(scenario, str):
                scenario = scenario.strip().lower().replace("-", "_").replace(" ", "_")
            if not isinstance(scenario, str) or scenario not in SCENARIOS:
                requested = repr(data.get("scenario"))
                available = ", ".join(sorted(SCENARIOS))
                self._json({
                    "error": f"Scénario inconnu ({requested}). Disponibles : {available}.",
                }, 400)
                return
            if not STATE.start(scenario):
                self._json({"error": "Une simulation est déjà en cours."}, 409)
                return
            self._json({"ok": True})
            return
        if self.path == "/api/stop":
            STATE.stop()
            self._json({"ok": True})
            return
        self.send_error(404)


def main() -> None:
    configure_logging("logs/simulation.log")
    handler = DashboardLogHandler(STATE)
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s", "%H:%M:%S"))
    logger.addHandler(handler)
    server = ThreadingHTTPServer(("127.0.0.1", 8765), DashboardHandler)
    url = "http://127.0.0.1:8765"
    print(f"Deadlock Lab est disponible sur {url} (Ctrl+C pour arrêter).")
    # Serve requests before asking Windows to open a browser. webbrowser.open()
    # can wait on browser startup; doing it first leaves the bound port hanging
    # without an active request loop and the page eventually times out.
    server_thread = threading.Thread(
        target=server.serve_forever,
        name="WebDashboardServer",
        daemon=True,
    )
    server_thread.start()
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        server_thread.join()
    except KeyboardInterrupt:
        print("\nArrêt du serveur web.")
    finally:
        STATE.stop()
        server.shutdown()
        server_thread.join(timeout=2.0)
        server.server_close()


if __name__ == "__main__":
    main()
