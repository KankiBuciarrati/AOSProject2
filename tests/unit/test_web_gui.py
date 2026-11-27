"""Tests for the local web dashboard API and simulation state."""

from http.server import ThreadingHTTPServer
import json
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from deadlock_simulator import web_gui


class WebDashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = web_gui.DashboardState()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), web_gui.DashboardHandler)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.patch_state = patch.object(web_gui, "STATE", self.state)
        self.patch_state.start()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.patch_state.stop()

    def test_dashboard_and_state_routes_are_served(self) -> None:
        with urlopen(self.base_url + "/") as response:
            page = response.read().decode("utf-8")
        with urlopen(self.base_url + "/api/state") as response:
            state = json.load(response)
        with urlopen(self.base_url + "/api/banker-demo") as response:
            banker = json.load(response)

        self.assertIn("Graphe d’allocation des ressources · RAG", page)
        self.assertIn("Ressource → processus : allouée", page)
        self.assertIn("Processus → ressource : demande", page)
        self.assertIn("Conditions de Coffman", page)
        self.assertEqual(len(banker["examples"]), 2)
        self.assertTrue(banker["examples"][0]["accepted"])
        self.assertFalse(banker["examples"][1]["accepted"])
        self.assertEqual(state["processes"], [])
        self.assertFalse(state["running"])

    def test_unknown_scenario_is_rejected(self) -> None:
        request = Request(
            self.base_url + "/api/scenario",
            data=b'{"scenario":"unknown"}',
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 400)

    def test_safe_scenario_finishes_and_populates_state(self) -> None:
        self.assertTrue(self.state.start("safe"))
        self.assertFalse(self.state.start("deadlock"))
        deadline = time.monotonic() + 5
        while self.state.snapshot()["running"] and time.monotonic() < deadline:
            time.sleep(0.02)

        snapshot = self.state.snapshot()
        self.assertFalse(snapshot["running"])
        self.assertEqual(snapshot["scenario"], "safe")
        self.assertEqual(snapshot["results"], {"P1": 0, "P2": 0})
        self.assertTrue(snapshot["resources"])


if __name__ == "__main__":
    unittest.main()
