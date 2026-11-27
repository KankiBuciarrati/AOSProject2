from __future__ import annotations

import argparse
import csv
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Génère un graphique SVG d'un benchmark de simulation.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("experiments/results/experimental_data.csv"),
        help="CSV de mesures à tracer",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("experiments/results/performance_simulation.svg"),
        help="Chemin du graphique SVG",
    )
    args = parser.parse_args()
    if not args.csv.exists():
        raise FileNotFoundError(f"Fichier de mesures introuvable: {args.csv}")

    with args.csv.open("r", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise ValueError(f"Aucune mesure à tracer dans {args.csv}")

    detection_column = (
        "temps_detection_dfs_ms_mean"
        if "temps_detection_dfs_ms_mean" in rows[0]
        else "temps_detection_dfs_ms"
    )
    duration_column = (
        "temps_total_simulation_s_mean"
        if "temps_total_simulation_s_mean" in rows[0]
        else "temps_total_simulation_s"
    )
    points = [
        (int(row["nb_processus"]), float(row[detection_column]), float(row[duration_column]))
        for row in rows
    ]
    points.sort(key=lambda item: item[0])

    width, height = 900, 520
    left, right, top, bottom = 90, 90, 60, 85
    plot_width, plot_height = width - left - right, height - top - bottom
    max_workers = max(item[0] for item in points) or 1
    max_detection = max(item[1] for item in points) or 1.0
    max_duration = max(item[2] for item in points) or 1.0

    def x_pos(workers: int) -> float:
        if len(points) == 1:
            return left + plot_width / 2
        return left + (workers - min(p[0] for p in points)) * plot_width / (max_workers - min(p[0] for p in points))

    def y_pos(value: float, maximum: float) -> float:
        return top + plot_height * (1 - value / maximum)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="450" y="30" text-anchor="middle" font-family="sans-serif" font-size="19">Mesures de simulation concurrente</text>',
    ]
    for tick in range(6):
        fraction = tick / 5
        y = top + plot_height * (1 - fraction)
        svg.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        svg.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" font-family="sans-serif" font-size="11">{max_detection*fraction:.3f}</text>')
        svg.append(f'<text x="{width-right+10}" y="{y+4:.1f}" text-anchor="start" font-family="sans-serif" font-size="11">{max_duration*fraction:.2f}</text>')

    for workers, _, _ in points:
        x = x_pos(workers)
        svg.append(f'<text x="{x:.1f}" y="{height-bottom+22}" text-anchor="middle" font-family="sans-serif" font-size="12">{workers}</text>')

    svg.extend([
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#111827"/>',
        f'<line x1="{width-right}" y1="{top}" x2="{width-right}" y2="{height-bottom}" stroke="#111827"/>',
        f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#111827"/>',
        f'<text x="{left + plot_width/2:.1f}" y="{height-25}" text-anchor="middle" font-family="sans-serif" font-size="13">Nombre de workers</text>',
        f'<text x="22" y="{top + plot_height/2:.1f}" transform="rotate(-90 22 {top + plot_height/2:.1f})" text-anchor="middle" font-family="sans-serif" font-size="12">Dernière détection DFS (ms)</text>',
        f'<text x="{width-18}" y="{top + plot_height/2:.1f}" transform="rotate(90 {width-18} {top + plot_height/2:.1f})" text-anchor="middle" font-family="sans-serif" font-size="12">Durée totale (s)</text>',
    ])

    detection_points = " ".join(f"{x_pos(n):.1f},{y_pos(ms, max_detection):.1f}" for n, ms, _ in points)
    duration_points = " ".join(f"{x_pos(n):.1f},{y_pos(seconds, max_duration):.1f}" for n, _, seconds in points)
    svg.append(f'<polyline points="{detection_points}" fill="none" stroke="#2563eb" stroke-width="2.5"/>')
    svg.append(f'<polyline points="{duration_points}" fill="none" stroke="#dc2626" stroke-width="2.5"/>')
    for n, ms, seconds in points:
        svg.append(f'<circle cx="{x_pos(n):.1f}" cy="{y_pos(ms, max_detection):.1f}" r="4" fill="#2563eb"/>')
        svg.append(f'<circle cx="{x_pos(n):.1f}" cy="{y_pos(seconds, max_duration):.1f}" r="4" fill="#dc2626"/>')
    svg.extend([
        f'<line x1="{left+100}" y1="{height-58}" x2="{left+128}" y2="{height-58}" stroke="#2563eb" stroke-width="3"/>',
        f'<text x="{left+136}" y="{height-54}" font-family="sans-serif" font-size="12">Détection DFS</text>',
        f'<line x1="{left+290}" y1="{height-58}" x2="{left+318}" y2="{height-58}" stroke="#dc2626" stroke-width="3"/>',
        f'<text x="{left+326}" y="{height-54}" font-family="sans-serif" font-size="12">Durée totale</text>',
        '</svg>',
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(svg), encoding="utf-8")
    print(f"Graphique: {args.output}")


if __name__ == "__main__":
    main()
