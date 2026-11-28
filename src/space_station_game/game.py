from __future__ import annotations

from collections import deque
import threading
import time

try:
    from deadlock_simulator.core.detector import detect_cycle
    from deadlock_simulator.core.recovery import select_victim
    from deadlock_simulator.core.wait_for_graph import build_wait_for_graph
except ModuleNotFoundError:
    # Allows `python -m src.space_station_game` from a source checkout.
    from src.deadlock_simulator.core.detector import detect_cycle
    from src.deadlock_simulator.core.recovery import select_victim
    from src.deadlock_simulator.core.wait_for_graph import build_wait_for_graph


SCENARIOS: dict[str, dict[str, object]] = {
    "oxygen": {
        "title": "L’oxygène chute",
        "kicker": "MISSION 01 · SYSTÈMES VITAUX",
        "description": "La filtration est hors ligne. Coordonne les équipes avant que les réserves d’air s’épuisent.",
        "objective": "Rétablir l’oxygène et le courant",
        "success_summary": "Le régulateur d’oxygène et le bus électrique sont opérationnels avant l’épuisement des réserves.",
        "briefing": "Rochdi et Tarik demandent les deux mêmes systèmes dans un ordre opposé. Termine une intervention avant d’autoriser l’autre, ou détecte et résous l’interblocage.",
        "difficulty": "Initiation",
        "oxygen": 100,
        "oxygen_per_turn": 8,
        "hazard": None,
        "bays": {"life": "VIE & O₂", "control": "CENTRE DE CONTRÔLE", "energy": "ÉNERGIE"},
        "resources": {
            "O2_PANEL": {"name": "Régulateur O₂", "short": "O₂", "capacity": 1, "bay": "life", "kind": "tank"},
            "POWER_BUS": {"name": "Bus électrique", "short": "PWR", "capacity": 1, "bay": "energy", "kind": "console"},
        },
        "crews": {
            "life_support": {"name": "Rochdi", "role": "Spécialiste des systèmes vitaux", "task": "Relancer la filtration d’oxygène", "needs": ["O2_PANEL", "POWER_BUS"], "color": "cyan", "start_bay": "life"},
            "power": {"name": "Tarik", "role": "Spécialiste énergie", "task": "Rétablir le bus électrique", "needs": ["POWER_BUS", "O2_PANEL"], "color": "violet", "start_bay": "energy"},
        },
    },
    "reactor": {
        "title": "Surchauffe du réacteur",
        "kicker": "MISSION 02 · PANNES EN CASCADE",
        "description": "Le cœur thermique chauffe. Trois équipes doivent stabiliser le réacteur sans se bloquer mutuellement.",
        "objective": "Refroidir puis redémarrer le réacteur",
        "success_summary": "Le circuit de refroidissement, la génératrice et la console ont été stabilisés avant la surchauffe du cœur.",
        "briefing": "La maintenance, le refroidissement et le contrôle électrique partagent trois équipements. Chaque équipe doit obtenir deux ressources : une mauvaise séquence peut fermer une boucle d’attente.",
        "difficulty": "Intermédiaire",
        "oxygen": 100,
        "oxygen_per_turn": 8,
        "hazard": {"id": "heat", "label": "CHARGE THERMIQUE", "value": 48, "delta": 6, "direction": "up", "failure": 100, "message": "Le cœur du réacteur a surchauffé.", "effects": {"coolant": -42}},
        "bays": {"life": "REFROIDISSEMENT", "control": "CONTRÔLE RÉACTEUR", "energy": "CŒUR ÉNERGÉTIQUE"},
        "resources": {
            "GENERATOR": {"name": "Génératrice auxiliaire", "short": "GÉNÉ", "capacity": 1, "bay": "energy", "kind": "console"},
            "COOLING_LOOP": {"name": "Circuit de refroidissement", "short": "FROID", "capacity": 1, "bay": "life", "kind": "tank"},
            "CONTROL_CONSOLE": {"name": "Console du réacteur", "short": "CTRL", "capacity": 1, "bay": "control", "kind": "console"},
        },
        "crews": {
            "reactor_tech": {"name": "Dezak", "role": "Technicien réacteur", "task": "Stabiliser le cœur thermique", "needs": ["GENERATOR", "COOLING_LOOP"], "color": "violet", "start_bay": "energy"},
            "coolant": {"name": "Samy", "role": "Technicien des systèmes thermiques", "task": "Relancer la circulation du fluide", "needs": ["COOLING_LOOP", "CONTROL_CONSOLE"], "color": "cyan", "start_bay": "life"},
            "control": {"name": "Abderrahim", "role": "Opérateur de contrôle", "task": "Synchroniser la console réacteur", "needs": ["CONTROL_CONSOLE", "GENERATOR"], "color": "violet", "start_bay": "control"},
        },
    },
    "docking": {
        "title": "Cargo en approche",
        "kicker": "MISSION 03 · AMARRAGE D’URGENCE",
        "description": "Un cargo dérive vers la station. Coordonne le sas, le bras robotique et les communications pour l’arrimer.",
        "objective": "Sécuriser et arrimer le cargo",
        "success_summary": "Le cargo a été guidé et verrouillé avant qu’il ne dérive hors de portée.",
        "briefing": "L’équipe de sas, la robotique et le contrôle de vol ont chacune besoin de deux systèmes. Trois équipes et trois ressources créent plusieurs risques d’attente circulaire.",
        "difficulty": "Avancé",
        "oxygen": 96,
        "oxygen_per_turn": 8,
        "hazard": {"id": "alignment", "label": "ALIGNEMENT DU CARGO", "value": 100, "delta": -8, "direction": "down", "failure": 0, "message": "Le cargo a dérivé hors de portée.", "effects": {"flight": 22}},
        "bays": {"life": "SAS & ÉQUIPE EXTÉRIEURE", "control": "BRAS ROBOTIQUE", "energy": "COMMUNICATIONS"},
        "resources": {
            "AIRLOCK": {"name": "Sas d’amarrage", "short": "SAS", "capacity": 1, "bay": "life", "kind": "tank"},
            "ROBOT_ARM": {"name": "Bras robotique", "short": "BRAS", "capacity": 1, "bay": "control", "kind": "console"},
            "COMMS": {"name": "Antenne de guidage", "short": "COM", "capacity": 1, "bay": "energy", "kind": "console"},
        },
        "crews": {
            "eva": {"name": "Ilyes", "role": "Pilote de sortie extravéhiculaire", "task": "Sécuriser le sas et guider l’amarrage", "needs": ["AIRLOCK", "ROBOT_ARM"], "color": "cyan", "start_bay": "life"},
            "robotics": {"name": "Chahine", "role": "Opérateur du bras robotique", "task": "Saisir puis verrouiller le cargo", "needs": ["ROBOT_ARM", "COMMS"], "color": "violet", "start_bay": "control"},
            "flight": {"name": "Wassim", "role": "Contrôleur de vol", "task": "Guider le cargo jusqu’au sas", "needs": ["COMMS", "AIRLOCK"], "color": "cyan", "start_bay": "energy"},
        },
    },
    "fire": {
        "title": "Incendie en laboratoire",
        "kicker": "MISSION 04 · ALERTE ROUGE",
        "description": "Un feu s’est déclaré dans le laboratoire. Isole le courant et déploie l’eau avant que la fumée ne gagne le pont.",
        "objective": "Contenir le feu et sécuriser le laboratoire",
        "success_summary": "Le foyer a été éteint, le courant isolé et la ventilation sécurisée avant la propagation du feu.",
        "briefing": "L’équipe incendie, la maintenance et l’électricien se partagent extincteur, pompe et circuit électrique. Le temps est plus court et chaque intervention consomme davantage d’oxygène.",
        "difficulty": "Expert",
        "oxygen": 100,
        "oxygen_per_turn": 7,
        "hazard": {"id": "fire", "label": "PROPAGATION DU FEU", "value": 12, "delta": 7, "direction": "up", "failure": 100, "message": "Le feu s’est propagé au reste du pont.", "effects": {"fire_team": -45, "electrician": -20, "ventilation": -14}},
        "bays": {"life": "LABORATOIRE EN FEU", "control": "POMPE À EAU", "energy": "COUPURE ÉLECTRIQUE"},
        "resources": {
            "EXTINGUISHER": {"name": "Extincteur à mousse", "short": "MOUSSE", "capacity": 1, "bay": "life", "kind": "tank"},
            "WATER_PUMP": {"name": "Pompe anti-incendie", "short": "POMPE", "capacity": 1, "bay": "control", "kind": "console"},
            "POWER_CUTOFF": {"name": "Disjoncteur laboratoire", "short": "COUPURE", "capacity": 1, "bay": "energy", "kind": "console"},
            "VENT_DAMPER": {"name": "Volet de ventilation", "short": "VENTIL.", "capacity": 1, "bay": "control", "kind": "console"},
        },
        "crews": {
            "fire_team": {"name": "Mouhcine", "role": "Responsable incendie", "task": "Étouffer le foyer dans le laboratoire", "needs": ["EXTINGUISHER", "WATER_PUMP"], "color": "cyan", "start_bay": "life"},
            "maintenance": {"name": "Rayane", "role": "Technicien maintenance", "task": "Alimenter la pompe anti-incendie", "needs": ["WATER_PUMP", "POWER_CUTOFF"], "color": "violet", "start_bay": "control"},
            "electrician": {"name": "Mehdi", "role": "Spécialiste réseau électrique", "task": "Isoler le circuit et basculer la ventilation", "needs": ["POWER_CUTOFF", "VENT_DAMPER"], "color": "cyan", "start_bay": "energy"},
            "ventilation": {"name": "Brahim", "role": "Spécialiste ventilation", "task": "Fermer les conduits et sécuriser l’extraction", "needs": ["VENT_DAMPER", "EXTINGUISHER"], "color": "violet", "start_bay": "control"},
        },
    },
}


class StationGame:
    """Turn-based scenarios using the project's real wait-for graph and DFS detector."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.scenario_id = "oxygen"
        self.reset()

    @property
    def scenario(self) -> dict[str, object]:
        return SCENARIOS[self.scenario_id]

    def reset(self, scenario_id: str | None = None) -> None:
        with self.lock:
            if scenario_id is not None:
                if scenario_id not in SCENARIOS:
                    raise ValueError("Ce scénario n’existe pas.")
                self.scenario_id = scenario_id
            config = self.scenario
            resource_config = config["resources"]
            crew_config = config["crews"]
            self.turn = 0
            self.oxygen = int(config["oxygen"])
            self.hazard_value = int(config["hazard"]["value"]) if config["hazard"] else None
            self.phase = "running"
            self.loss_reason: str | None = None
            self.failure_type: str | None = None
            self.resources = {key: int(value["capacity"]) for key, value in resource_config.items()}
            self.allocations: dict[str, dict[str, int]] = {}
            self.wait_queues = {key: deque() for key in resource_config}
            self.crews = {
                key: {**blueprint, "needs": list(blueprint["needs"]), "progress": 0, "status": "ready"}
                for key, blueprint in crew_config.items()
            }
            self.cycle: list[str] = []
            self.recommended_victim: str | None = None
            self.rollbacks = 0
            self.events = [{"time": self._clock(), "text": str(config["description"])}]

    @staticmethod
    def _clock() -> str:
        return time.strftime("%H:%M:%S")

    def _log(self, message: str) -> None:
        self.events.append({"time": self._clock(), "text": message})
        self.events = self.events[-30:]

    def _spend_turn(self, message: str, hazard_adjustment: int = 0) -> None:
        self.turn += 1
        self.oxygen = max(0, self.oxygen - int(self.scenario["oxygen_per_turn"]))
        self._log(message)
        hazard = self.scenario["hazard"]
        if hazard:
            previous = int(self.hazard_value or 0)
            self.hazard_value = max(0, min(100, previous + int(hazard["delta"]) + hazard_adjustment))
            current = self.hazard_value
            self._log(f"{hazard['label'].capitalize()} : {current}%.")
            failed = current >= int(hazard["failure"]) if hazard["direction"] == "up" else current <= int(hazard["failure"])
            if failed and self.phase not in {"won", "lost"}:
                self.phase = "lost"
                self.loss_reason = str(hazard["message"])
                self.failure_type = str(hazard["id"])
                self._log(str(hazard["message"]))
        if self.oxygen == 0 and self.phase not in {"won", "lost"}:
            self.phase = "lost"
            self.loss_reason = "Les réserves d’oxygène sont épuisées."
            self.failure_type = "oxygen"
            self._log("Réserves d’oxygène épuisées. Mission échouée.")

    def _waiting_queues(self) -> dict[str, deque[str]]:
        return {key: queue for key, queue in self.wait_queues.items() if queue}

    def _remove_from_queues(self, crew_id: str) -> None:
        for queue in self.wait_queues.values():
            try:
                queue.remove(crew_id)
            except ValueError:
                pass

    def _grant(self, crew_id: str, resource_id: str) -> None:
        self.resources[resource_id] -= 1
        holding = self.allocations.setdefault(crew_id, {})
        holding[resource_id] = holding.get(resource_id, 0) + 1
        crew = self.crews[crew_id]
        crew["progress"] += 1
        crew["status"] = "ready_to_finish" if crew["progress"] == len(crew["needs"]) else "working"

    def _wake_waiters(self) -> None:
        if self.phase != "running":
            return
        resource_config = self.scenario["resources"]
        for resource_id, queue in self.wait_queues.items():
            while queue and self.resources[resource_id] > 0:
                crew_id = queue.popleft()
                if self.crews[crew_id]["status"] != "waiting":
                    continue
                self._grant(crew_id, resource_id)
                self._log(f"{self.crews[crew_id]['name']} obtient {resource_config[resource_id]['name']} après libération.")

    def _release_all(self, crew_id: str) -> list[str]:
        held = list(self.allocations.pop(crew_id, {}))
        for resource_id in held:
            self.resources[resource_id] += 1
        self._remove_from_queues(crew_id)
        return held

    def _inspect_deadlock(self) -> None:
        if self.phase != "running":
            return
        graph = build_wait_for_graph(self.allocations, self._waiting_queues())
        cycle, _elapsed_ms = detect_cycle(graph)
        if cycle:
            self.cycle = cycle
            self.recommended_victim = select_victim(cycle, self.allocations)
            self.phase = "recovery"
            names = " ↔ ".join(self.crews[item]["name"] for item in cycle)
            self._log(f"Interblocage détecté : {names}. Choisissez une équipe à relancer.")

    def request_next(self, crew_id: str) -> None:
        with self.lock:
            if self.phase != "running":
                raise ValueError("La mission n’accepte pas cette action maintenant.")
            crew = self.crews.get(crew_id)
            if crew is None or crew["status"] not in {"ready", "working"}:
                raise ValueError("Cette équipe ne peut pas demander de ressource maintenant.")
            resource_id = crew["needs"][crew["progress"]]
            resource_config = self.scenario["resources"]
            queue = self.wait_queues[resource_id]
            if self.resources[resource_id] > 0 and (not queue or queue[0] == crew_id):
                self._remove_from_queues(crew_id)
                self._grant(crew_id, resource_id)
                self._spend_turn(f"Autorisation accordée : {crew['name']} prend {resource_config[resource_id]['name']}.")
            else:
                if crew_id not in queue:
                    queue.append(crew_id)
                crew["status"] = "waiting"
                self._spend_turn(f"Demande en attente : {crew['name']} attend {resource_config[resource_id]['name']}.")
                self._inspect_deadlock()

    def complete_task(self, crew_id: str) -> None:
        with self.lock:
            crew = self.crews.get(crew_id)
            if self.phase != "running" or crew is None or crew["status"] != "ready_to_finish":
                raise ValueError("L’équipe n’a pas encore toutes les ressources pour terminer.")
            held = self._release_all(crew_id)
            crew["status"] = "complete"
            names = [self.scenario["resources"][key]["short"] for key in held]
            effect = int((self.scenario["hazard"] or {}).get("effects", {}).get(crew_id, 0))
            self._spend_turn(f"Intervention terminée : {crew['name']} libère {', '.join(names)}.", effect)
            self._wake_waiters()
            if all(item["status"] == "complete" for item in self.crews.values()) and self.phase == "running":
                self.phase = "won"
                self._log("Objectif atteint. La station est sécurisée.")

    def cancel_wait(self, crew_id: str) -> None:
        with self.lock:
            crew = self.crews.get(crew_id)
            if self.phase != "running" or crew is None or crew["status"] != "waiting":
                raise ValueError("Cette équipe n’a pas de demande en attente à annuler.")
            self._remove_from_queues(crew_id)
            crew["status"] = "working" if crew["progress"] else "ready"
            self._spend_turn(f"Demande annulée : {crew['name']} quitte la file d’attente.")

    def rollback(self, crew_id: str) -> None:
        with self.lock:
            crew = self.crews.get(crew_id)
            if self.phase != "running" or crew is None or crew["status"] not in {"working", "ready_to_finish"} or not crew["progress"]:
                raise ValueError("Cette équipe ne détient aucune ressource à relâcher.")
            held = self._release_all(crew_id)
            crew["progress"] = 0
            crew["status"] = "ready"
            self.rollbacks += 1
            names = [self.scenario["resources"][key]["short"] for key in held]
            self._spend_turn(f"Relâchement préventif : {crew['name']} abandonne {', '.join(names)} pour éviter un blocage.")
            self._wake_waiters()

    def recover(self, crew_id: str) -> None:
        with self.lock:
            if self.phase != "recovery" or crew_id not in self.cycle:
                raise ValueError("Choisissez une équipe prise dans l’interblocage.")
            crew = self.crews[crew_id]
            held = self._release_all(crew_id)
            crew["progress"] = 0
            crew["status"] = "ready"
            self.rollbacks += 1
            self.phase = "running"
            self.cycle = []
            self.recommended_victim = None
            names = [self.scenario["resources"][key]["short"] for key in held]
            self._spend_turn(f"Intervention réinitialisée : {crew['name']} repart sans ses ressources {', '.join(names)}.")
            self._wake_waiters()

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            config = self.scenario
            resource_config = config["resources"]
            crew_rows = []
            for crew_id, crew in self.crews.items():
                held = list(self.allocations.get(crew_id, {}))
                progress = int(crew["progress"])
                next_resource = crew["needs"][progress] if progress < len(crew["needs"]) else None
                crew_rows.append({
                    "id": crew_id, "name": crew["name"], "role": crew["role"], "task": crew["task"],
                    "status": crew["status"],
                    "held": [resource_config[key]["name"] for key in held], "held_ids": held,
                    "next_resource": next_resource,
                    "next_resource_name": resource_config[next_resource]["name"] if next_resource else None,
                    "progress": progress, "total": len(crew["needs"]), "color": crew["color"],
                    "start_bay": crew["start_bay"],
                })
            resource_rows = []
            for resource_id, resource in resource_config.items():
                holders = [crew_id for crew_id, held in self.allocations.items() if held.get(resource_id, 0)]
                resource_rows.append({
                    "id": resource_id, "name": resource["name"], "short": resource["short"],
                    "capacity": resource["capacity"], "available": self.resources[resource_id],
                    "bay": resource["bay"], "kind": resource["kind"],
                    "holders": [self.crews[crew_id]["name"] for crew_id in holders],
                    "queue": [self.crews[crew_id]["name"] for crew_id in self.wait_queues[resource_id]],
                })
            result_summary = None
            if self.phase == "won":
                result_summary = str(config["success_summary"])
                if self.rollbacks:
                    if self.rollbacks == 1:
                        result_summary += " Une équipe a été réinitialisée pendant la récupération."
                    else:
                        result_summary += f" {self.rollbacks} équipes ont été réinitialisées pendant la récupération."
                else:
                    result_summary += " Aucune équipe n’a dû être relancée."
                result_summary += f" Il restait {self.oxygen}% d’oxygène."
            elif self.phase == "lost":
                unfinished = [crew["name"] for crew in self.crews.values() if crew["status"] != "complete"]
                result_summary = self.loss_reason or "La mission a échoué avant que l’objectif soit atteint."
                if unfinished:
                    result_summary += " Interventions inachevées : " + ", ".join(unfinished) + "."
                else:
                    result_summary += " Toutes les interventions étaient terminées, mais la station a dépassé sa limite de survie."
            return {
                "scenario_id": self.scenario_id,
                "scenario": {key: config[key] for key in ("title", "kicker", "description", "objective", "briefing", "difficulty", "oxygen", "oxygen_per_turn", "bays")},
                "scenario_catalog": [{"id": key, "title": value["title"], "difficulty": value["difficulty"], "description": value["description"], "crew_count": len(value["crews"])} for key, value in SCENARIOS.items()],
                "hazard": ({**config["hazard"], "value": self.hazard_value} if config["hazard"] else None),
                "turn": self.turn, "oxygen": self.oxygen,
                "score": self.oxygen + 100 * sum(c["status"] == "complete" for c in self.crews.values()) - 10 * self.rollbacks,
                "phase": self.phase, "crews": crew_rows, "resources": resource_rows,
                "cycle": [self.crews[crew_id]["name"] for crew_id in self.cycle],
                "cycle_ids": list(self.cycle), "recommended_victim": self.recommended_victim,
                "events": list(self.events), "rollbacks": self.rollbacks,
                "result_summary": result_summary,
                "failure_type": self.failure_type,
            }
