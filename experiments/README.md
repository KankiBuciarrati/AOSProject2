# Expériences reproductibles

Le protocole du détecteur mesure `detect_cycle` sur des graphes d'attente en chaîne, avec et sans cycle. La taille, les scénarios et le nombre de répétitions se règlent dans `configurations/detector_benchmark.json`.

Depuis la racine du projet, lancer :

```powershell
.\.venv\Scripts\python.exe experiments\run_detector_benchmark.py
```

Chaque lancement conserve les échantillons individuels en JSON Lines dans `results/raw/`, un résumé CSV dans `results/tables/` et un graphique SVG dans `results/figures/`. Les fichiers enregistrent l'identifiant d'exécution, le scénario, le nombre de nœuds et d'arêtes, le numéro de répétition, la durée mesurée, le nombre de cycles détectés ainsi que la version Python et la plateforme. Les temps dépendent de la machine et de sa charge; comparer des exécutions uniquement dans des conditions similaires.

Pour personnaliser une exécution :

```powershell
.\.venv\Scripts\python.exe experiments\run_detector_benchmark.py --config experiments\configurations\detector_benchmark.json --run-id detector_local_01
```

Le second protocole exécute les scénarios concurrents avec récupération pour 2, 5, 10, 15 et 20 workers. Chaque exécution utilise un identifiant unique et conserve son CSV brut, ses paramètres et son journal sans écraser les anciens résultats.

```powershell
.\.venv\Scripts\python.exe -m experiments.run_benchmarks
```

La latence de récupération est mesurée jusqu'à la fin du nettoyage du worker victime et à la libération de ses ressources. Le CSV contient également le nombre de cycles traités, le nombre de victimes et le nombre de workers terminés avec succès. Une mesure par taille est produite par lancement; répéter le lancement dans des conditions identiques pour évaluer la variabilité. Pour générer le graphique d'un résultat précis, fournir les chemins du CSV et du PNG:

```powershell
.\.venv\Scripts\python.exe -m experiments.generate_charts --csv experiments\results\simulation_<run-id>_raw.csv --output experiments\results\figures\simulation_<run-id>.svg
```

Pour résumer toutes les exécutions brutes conservées, calculer la moyenne, la médiane, le minimum et le maximum par nombre de workers :

```powershell
.\.venv\Scripts\python.exe -m experiments.aggregate_benchmarks
```

Le résumé est enregistré dans un nouveau CSV `simulation_aggregate_<horodatage>.csv`; les mesures brutes ne sont pas modifiées. Il peut être tracé avec `generate_charts` en passant ce CSV avec `--csv`.
