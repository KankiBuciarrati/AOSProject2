from __future__ import annotations

import csv
import logging
from pathlib import Path
import threading
from collections.abc import Callable
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from .core.resource_manager import ResourceManager
from .logging_config import LOG_FORMAT, configure_logging
from .scenarios import (
    run_deadlock,
    run_errors,
    run_philosophers,
    run_prevention,
    run_safe,
)


def _latest_benchmark_csv(results_dir: Path = Path("experiments/results")) -> Path | None:
    run_files = list(results_dir.glob("simulation_*_raw.csv"))
    if run_files:
        return max(run_files, key=lambda path: path.stat().st_mtime)
    legacy_csv = results_dir / "experimental_data.csv"
    return legacy_csv if legacy_csv.exists() else None


class TkLogHandler(logging.Handler):
    """Streams simulator logs safely to the Tkinter ScrolledText widget."""

    def __init__(self, widget: scrolledtext.ScrolledText) -> None:
        super().__init__()
        self.widget = widget

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        level = record.levelname

        def _append() -> None:
            self.widget.configure(state="normal")
            self.widget.insert(tk.END, msg + "\n", level)
            self.widget.see(tk.END)
            self.widget.configure(state="disabled")

        self.widget.after(0, _append)


class BasicDeadlockGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Deadlock Lab | Simulateur d'interblocages")
        self.root.geometry("1380x860")
        self.root.minsize(1120, 720)
        self.root.configure(bg="#0b1120")

        self.active_rm: ResourceManager | None = None
        self.is_running = False
        self._stop_requested = False
        self._close_requested = False

        self._build_ui()
        self._setup_logging()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_state()

    def _build_ui(self) -> None:
        colors = {
            "bg": "#0b1120", "sidebar": "#101a2b", "panel": "#121f33",
            "panel_alt": "#0e192a", "border": "#24354d", "text": "#e7eef8",
            "muted": "#8fa3bb", "accent": "#42d6c5", "blue": "#75a7ff",
            "green": "#55d6a7", "amber": "#ffc66d", "red": "#ff7185",
        }
        self.colors = colors
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Lab.Treeview", background=colors["panel_alt"], foreground=colors["text"],
            fieldbackground=colors["panel_alt"], borderwidth=0, bordercolor=colors["panel_alt"],
            lightcolor=colors["panel_alt"], darkcolor=colors["panel_alt"], relief="flat", rowheight=29,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Lab.Treeview.Heading", background=colors["panel"], foreground=colors["muted"],
            relief="flat", font=("Segoe UI", 9, "bold"), padding=(8, 8),
        )
        style.layout("Lab.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.map("Lab.Treeview", background=[("selected", "#183b4b")])
        style.configure(
            "Lab.Horizontal.TScrollbar", background=colors["panel"], troughcolor=colors["panel_alt"],
            bordercolor=colors["panel_alt"], arrowcolor=colors["muted"],
        )
        style.configure(
            "Lab.Vertical.TScrollbar", background=colors["panel"], troughcolor=colors["panel_alt"],
            bordercolor=colors["panel_alt"], arrowcolor=colors["muted"],
        )

        header = tk.Frame(self.root, bg=colors["bg"], padx=28, pady=20)
        header.pack(fill=tk.X)
        brand = tk.Frame(header, bg=colors["bg"])
        brand.pack(side=tk.LEFT)
        tk.Label(brand, text="DL", bg=colors["accent"], fg=colors["bg"],
                 font=("Segoe UI", 12, "bold"), width=3, pady=5).pack(side=tk.LEFT, padx=(0, 13))
        titles = tk.Frame(brand, bg=colors["bg"])
        titles.pack(side=tk.LEFT)
        tk.Label(titles, text="DEADLOCK LAB", bg=colors["bg"], fg=colors["text"],
                 font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(titles, text="Simulateur de ressources et de détection d’interblocages",
                 bg=colors["bg"], fg=colors["muted"], font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))
        self.status_dot = tk.Label(header, text="●  PRÊT", bg=colors["bg"], fg=colors["green"],
                                   font=("Segoe UI", 10, "bold"))
        self.status_dot.pack(side=tk.RIGHT, padx=4)

        body = tk.Frame(self.root, bg=colors["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        sidebar = tk.Frame(body, bg=colors["sidebar"], width=285, padx=18, pady=18,
                           highlightthickness=1, highlightbackground=colors["border"])
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        sidebar.grid_propagate(False)
        tk.Label(sidebar, text="SCÉNARIOS", bg=colors["sidebar"], fg=colors["muted"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(sidebar, text="Choisir une simulation", bg=colors["sidebar"], fg=colors["text"],
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=(0, 15))

        scenarios = [
            ("01", "Exécution sûre", "Sans interblocage", run_safe, colors["green"]),
            ("02", "Interblocage", "Détection et récupération", run_deadlock, colors["red"]),
            ("03", "Philosophes", "Concurrence circulaire", run_philosophers, colors["amber"]),
            ("04", "Prévention", "Ordre global des ressources", run_prevention, colors["blue"]),
            ("05", "Erreurs contrôlées", "Timeout et ressource absente", run_errors, colors["accent"]),
        ]
        self.scenario_buttons: list[tk.Button] = []
        for number, title, hint, fn, tint in scenarios:
            item = tk.Frame(sidebar, bg=colors["panel"], padx=10, pady=9,
                            highlightthickness=1, highlightbackground=colors["border"])
            item.pack(fill=tk.X, pady=4)
            button = tk.Button(
                item, text=f"{number}   {title}\n       {hint}", anchor="w", justify=tk.LEFT,
                bg=colors["panel"], fg=colors["text"], activebackground="#1a2a40",
                activeforeground=colors["text"], disabledforeground="#60718a",
                font=("Segoe UI", 9, "bold"), relief=tk.FLAT, bd=0, cursor="hand2",
                padx=2, pady=1, command=lambda f=fn, name=title: self.start_scenario(f, name),
            )
            button.pack(fill=tk.X)
            self.scenario_buttons.append(button)
            tk.Frame(item, bg=tint, height=2).place(relx=0, rely=1, relwidth=0.28, anchor="sw")

        tk.Frame(sidebar, bg=colors["border"], height=1).pack(fill=tk.X, pady=13)
        self.stop_btn = tk.Button(
            sidebar, text="■   Arrêter la simulation", bg="#3a1f32", fg="#ff9aaa",
            activebackground="#54263a", activeforeground="#ffffff", disabledforeground="#6f6672",
            font=("Segoe UI", 9, "bold"), relief=tk.FLAT, bd=0, pady=10,
            state="disabled", cursor="hand2", command=self.stop_simulation,
        )
        self.stop_btn.pack(fill=tk.X, pady=(0, 7))
        tk.Button(
            sidebar, text="▤   Voir les benchmarks", bg=colors["panel"], fg=colors["text"],
            activebackground="#1a2a40", activeforeground=colors["text"],
            font=("Segoe UI", 9, "bold"), relief=tk.FLAT, bd=0, pady=10,
            cursor="hand2", command=self.show_csv,
        ).pack(fill=tk.X, pady=3)
        tk.Button(
            sidebar, text="⌫   Effacer les logs", bg=colors["panel"], fg=colors["muted"],
            activebackground="#1a2a40", activeforeground=colors["text"],
            font=("Segoe UI", 9), relief=tk.FLAT, bd=0, pady=9,
            cursor="hand2", command=self.clear_logs,
        ).pack(fill=tk.X, pady=3)
        tk.Label(sidebar, text="AOS  •  SYSTÈMES D’EXPLOITATION", bg=colors["sidebar"],
                 fg="#60718a", font=("Segoe UI", 8, "bold")).pack(side=tk.BOTTOM, anchor="w")

        dashboard = tk.Frame(body, bg=colors["bg"])
        dashboard.grid(row=0, column=1, sticky="nsew")
        for column in range(4):
            dashboard.grid_columnconfigure(column, weight=1, uniform="metric")
        dashboard.grid_rowconfigure(2, weight=1)

        self.metric_values: dict[str, tk.Label] = {}
        metrics = [
            ("processes", "PROCESSUS", "0", colors["blue"]),
            ("allocations", "RESSOURCES ATTRIBUÉES", "0", colors["accent"]),
            ("waiting", "EN ATTENTE", "0", colors["amber"]),
            ("deadlocks", "INTERBLOCAGES", "0", colors["red"]),
        ]
        for col, (key, title, value, tint) in enumerate(metrics):
            card = tk.Frame(dashboard, bg=colors["panel"], padx=15, pady=12,
                            highlightthickness=1, highlightbackground=colors["border"])
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 6, 6), pady=(0, 12))
            tk.Label(card, text=title, bg=colors["panel"], fg=colors["muted"],
                     font=("Segoe UI", 8, "bold")).pack(anchor="w")
            number = tk.Label(card, text=value, bg=colors["panel"], fg=tint,
                              font=("Segoe UI", 22, "bold"))
            number.pack(anchor="w", pady=(5, 0))
            self.metric_values[key] = number

        live = tk.Frame(dashboard, bg=colors["panel"], padx=14, pady=12,
                        highlightthickness=1, highlightbackground=colors["border"])
        live.grid(row=1, column=0, columnspan=4, sticky="nsew", pady=(0, 12))
        live.grid_columnconfigure(0, weight=1, uniform="live")
        live.grid_columnconfigure(1, weight=1, uniform="live")
        live.grid_rowconfigure(1, weight=1)
        tk.Label(live, text="ÉTAT DU SYSTÈME", bg=colors["panel"], fg=colors["text"],
                 font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 9))
        self.detector_lbl = tk.Label(live, text="DFS  ·  aucune détection", bg=colors["panel"],
                                     fg=colors["muted"], font=("Segoe UI", 9))
        self.detector_lbl.grid(row=0, column=1, sticky="e", pady=(0, 9))
        allocations = tk.Frame(live, bg=colors["panel_alt"], padx=9, pady=8)
        allocations.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        waits = tk.Frame(live, bg=colors["panel_alt"], padx=9, pady=8)
        waits.grid(row=1, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(allocations, text="ALLOCATIONS ACTIVES", bg=colors["panel_alt"], fg=colors["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 5))
        tk.Label(waits, text="FILES D’ATTENTE FIFO", bg=colors["panel_alt"], fg=colors["muted"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 5))
        self.alloc_tree = ttk.Treeview(allocations, columns=("process", "resources"), show="headings",
                                       style="Lab.Treeview", height=4)
        self.alloc_tree.heading("process", text="Processus")
        self.alloc_tree.heading("resources", text="Ressources détenues")
        self.alloc_tree.column("process", width=100, stretch=False)
        self.alloc_tree.column("resources", width=260)
        self.alloc_tree.pack(fill=tk.BOTH, expand=True)
        self.wait_tree = ttk.Treeview(waits, columns=("resource", "queue"), show="headings",
                                      style="Lab.Treeview", height=4)
        self.wait_tree.heading("resource", text="Ressource")
        self.wait_tree.heading("queue", text="Ordre FIFO")
        self.wait_tree.column("resource", width=100, stretch=False)
        self.wait_tree.column("queue", width=260)
        self.wait_tree.pack(fill=tk.BOTH, expand=True)

        logs = tk.Frame(dashboard, bg=colors["panel"], padx=14, pady=12,
                        highlightthickness=1, highlightbackground=colors["border"])
        logs.grid(row=2, column=0, columnspan=4, sticky="nsew")
        logs.grid_rowconfigure(1, weight=1)
        logs.grid_columnconfigure(0, weight=1)
        log_heading = tk.Frame(logs, bg=colors["panel"])
        log_heading.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tk.Label(log_heading, text="JOURNAL D’EXÉCUTION", bg=colors["panel"], fg=colors["text"],
                 font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        tk.Label(log_heading, text="logs/simulation.log", bg=colors["panel"], fg=colors["muted"],
                 font=("Consolas", 8)).pack(side=tk.RIGHT)
        self.log_text = scrolledtext.ScrolledText(
            logs, bg=colors["panel_alt"], fg=colors["text"], insertbackground=colors["text"],
            font=("Cascadia Mono", 9), state="disabled", wrap=tk.NONE,
            relief=tk.FLAT, bd=0, padx=10, pady=8,
        )
        self.log_text.grid(row=1, column=0, sticky="nsew")
        self.log_text.tag_config("INFO", foreground="#a9bfd6")
        self.log_text.tag_config("WARNING", foreground=colors["amber"])
        self.log_text.tag_config("ERROR", foreground=colors["red"])
        self.log_text.tag_config("CRITICAL", foreground="#ffffff", background="#8b2439")

    def _setup_logging(self) -> None:
        logger = configure_logging("logs/simulation.log")
        gui_handler = TkLogHandler(self.log_text)
        gui_handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(gui_handler)

    def _poll_state(self) -> None:
        rm = self.active_rm
        if rm is not None and rm.lock.acquire(blocking=False):
            try:
                allocs = {pid: dict(res) for pid, res in rm.allocations.items()}
                waits = {res: list(q) for res, q in rm.wait_queues.items() if q}
                aborted = sorted(rm.aborted)
                cycles = rm.deadlocks_detected
                dfs_ms = rm.last_detection_ms
                process_count = len(rm.processes)
            finally:
                rm.lock.release()
        else:
            allocs, waits, aborted, cycles, dfs_ms, process_count = {}, {}, [], 0, 0.0, 0

        allocation_count = sum(count for held in allocs.values() for count in held.values())
        waiting_count = sum(len(queue) for queue in waits.values())
        self.metric_values["processes"].config(text=str(process_count))
        self.metric_values["allocations"].config(text=str(allocation_count))
        self.metric_values["waiting"].config(text=str(waiting_count))
        self.metric_values["deadlocks"].config(text=str(cycles))

        for tree in (self.alloc_tree, self.wait_tree):
            tree.delete(*tree.get_children())
        if allocs:
            for pid, held in sorted(allocs.items()):
                items = "   ·   ".join(f"{res} × {count}" for res, count in sorted(held.items()))
                self.alloc_tree.insert("", tk.END, values=(pid, items))
        else:
            self.alloc_tree.insert("", tk.END, values=("—", "Aucune ressource attribuée"))
        if waits:
            for res_id, queue in sorted(waits.items()):
                self.wait_tree.insert("", tk.END, values=(res_id, "  →  ".join(queue)))
        else:
            self.wait_tree.insert("", tk.END, values=("—", "Aucune file d’attente"))
        if aborted:
            self.detector_lbl.config(text=f"DFS  ·  {dfs_ms:.3f} ms  ·  Victime : {', '.join(aborted)}",
                                     fg=self.colors["red"])
        elif cycles:
            self.detector_lbl.config(text=f"DFS  ·  dernière détection : {dfs_ms:.3f} ms",
                                     fg=self.colors["amber"])
        else:
            self.detector_lbl.config(text="DFS  ·  aucune détection", fg=self.colors["muted"])

        self.root.after(150, self._poll_state)

    def _set_status(self, text: str, color: str) -> None:
        self.status_dot.config(text=f"●  {text}", fg=color)

    def start_scenario(self, fn: Callable[..., tuple[int, dict[str, int]]], label: str) -> None:
        if self.is_running:
            return
        self.is_running = True
        self.active_rm = None
        self._stop_requested = False
        self._set_status(f"EN COURS · {label.upper()}", self.colors["amber"])
        for btn in self.scenario_buttons:
            btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def _run() -> None:
            try:
                fn(on_manager_created=self._capture_manager)
            except Exception as exc:
                logger.exception(f"Task: GUI | Scenario '{label}' failed: {exc} | Code: 1")
            finally:
                self.root.after(0, self._on_done)

        worker = threading.Thread(target=_run, name="GUIScenarioRunner", daemon=True)
        try:
            worker.start()
        except RuntimeError as exc:
            logger.exception(f"Task: GUI | Could not start scenario '{label}': {exc} | Code: 1")
            self._on_done()

    def _capture_manager(self, manager: ResourceManager) -> None:
        self.root.after(0, self._set_active_manager, manager)

    def _set_active_manager(self, manager: ResourceManager) -> None:
        self.active_rm = manager
        if self._stop_requested or self._close_requested:
            manager.trigger_shutdown()

    def stop_simulation(self) -> None:
        self._stop_requested = True
        if self.active_rm is not None:
            self.active_rm.trigger_shutdown()
            self._set_status("ARRÊT EN COURS", self.colors["red"])

    def _on_close(self) -> None:
        if not self.is_running:
            self.root.destroy()
            return
        self._close_requested = True
        self._stop_requested = True
        self._set_status("ARRÊT AVANT FERMETURE", self.colors["red"])
        if self.active_rm is not None:
            self.active_rm.trigger_shutdown()

    def _on_done(self) -> None:
        self.is_running = False
        self._set_status("TERMINÉ", self.colors["green"])
        for btn in self.scenario_buttons:
            btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        if self._close_requested:
            self.root.destroy()

    def clear_logs(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")

    def show_csv(self) -> None:
        csv_path = _latest_benchmark_csv()
        if csv_path is None:
            messagebox.showinfo(
                "No CSV Found",
                "Run `python -m experiments.run_benchmarks` first to generate benchmark results.",
            )
            return

        with csv_path.open("r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        if not rows:
            return

        win = tk.Toplevel(self.root)
        win.title(f"Benchmarks | {csv_path.name}")
        win.geometry("1120x520")
        win.minsize(760, 360)
        win.configure(bg=self.colors["bg"])
        win.transient(self.root)

        heading = tk.Frame(win, bg=self.colors["bg"], padx=18, pady=14)
        heading.pack(fill=tk.X)
        tk.Label(heading, text="RÉSULTATS DU BENCHMARK", bg=self.colors["bg"],
                 fg=self.colors["text"], font=("Segoe UI", 13, "bold")).pack(anchor="w")
        tk.Label(heading, text=csv_path.name, bg=self.colors["bg"], fg=self.colors["muted"],
                 font=("Consolas", 9)).pack(anchor="w", pady=(3, 0))

        headers = rows[0]
        container = tk.Frame(win, bg=self.colors["panel"], padx=1, pady=1)
        container.pack(fill=tk.BOTH, expand=True, padx=18, pady=(0, 18))
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)
        tree = ttk.Treeview(container, columns=headers, show="headings", style="Lab.Treeview")
        for h in headers:
            tree.heading(h, text=h)
            tree.column(h, width=min(260, max(110, len(h) * 9)), anchor="center", stretch=True)
        for index, row in enumerate(rows[1:]):
            tree.insert("", tk.END, values=row, tags=("even" if index % 2 == 0 else "odd",))
        tree.tag_configure("even", background=self.colors["panel_alt"])
        tree.tag_configure("odd", background=self.colors["panel"])
        scrollbar_y = ttk.Scrollbar(container, orient=tk.VERTICAL, command=tree.yview,
                                    style="Lab.Vertical.TScrollbar")
        scrollbar_x = ttk.Scrollbar(container, orient=tk.HORIZONTAL, command=tree.xview,
                                    style="Lab.Horizontal.TScrollbar")
        tree.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scrollbar_y.grid(row=0, column=1, sticky="ns")
        scrollbar_x.grid(row=1, column=0, sticky="ew")


def main() -> None:
    root = tk.Tk()
    BasicDeadlockGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
