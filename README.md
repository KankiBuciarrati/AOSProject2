# Détecteur et simulateur d’interblocages

Projet du module **Advanced Operating Systems**. L’application simule les demandes, allocations et libérations de ressources, construit un graphe d’attente, détecte les cycles et applique une politique de récupération.

## Démarrage

Python 3.11 ou plus récent est requis. Le cœur du projet n’a pas de dépendance externe.

```powershell
python -m src.deadlock_simulator --scenario deadlock
```

Après installation éditable (`python -m pip install -e .`), la commande `deadlock-sim` est disponible.

## Organisation

- `src/deadlock_simulator/domain/` : modèles de processus, ressources, événements et exceptions.
- `src/deadlock_simulator/core/` : gestion des ressources, construction du graphe d’attente, détection DFS, prévention, récupération et vérification d’état sûr du banquier.
- `src/deadlock_simulator/concurrency/` : `SimulationRunner`, workers et thread détecteur.
- `src/deadlock_simulator/scenarios/` : scénarios `safe`, `deadlock`, `philosophers`, `prevention` et `errors`.
- `tests/` : tests unitaires et d’intégration du gestionnaire, du graphe, du détecteur, du runner et des scénarios.
- `experiments/` : configurations, scripts, mesures brutes, tableaux et graphiques.
- `docs/report/` et `docs/presentation/` : sources LaTeX du rapport et de la présentation.

## Architecture concurrente

Le simulateur utilise des threads : un thread par worker et un thread détecteur périodique partagent un `ResourceManager`, dont l’état est protégé par un verrou. Les demandes sont placées dans des files FIFO par ressource. Le détecteur construit un graphe d’attente processus→processus et cherche les cycles par DFS pour le modèle du thème, où chaque ressource a une instance.

**Extension facultative :** le moteur accepte aussi plusieurs instances par ressource. Dans ce mode, il utilise une réduction des allocations et des demandes en attente, car un simple cycle peut produire un faux positif. Cette prise en charge multi-instance est un ajout au cahier des charges, pas une exigence du thème.

En cas de cycle, la politique choisit une victime et la marque comme abandonnée. La récupération est coopérative : le worker victime sort de sa demande et libère ses ressources dans son bloc de nettoyage. La terminaison vérifie ensuite que le worker ne détient plus de ressources. Le rapport devra justifier le choix des threads et discuter les limites de ce modèle.

## Modèle

Chaque ressource possède une capacité configurable (une instance par défaut). Les allocations et disponibilités sont suivies par ressource; les demandes concurrentes passent par une file FIFO. Les états de processus utilisent les codes `R`, `S`, `D`, `T`, `Z` et `I`; l’attente d’une ressource est représentée par `S`.

## Scénarios et options

```powershell
python -m src.deadlock_simulator --scenario safe
python -m src.deadlock_simulator --scenario deadlock
python -m src.deadlock_simulator --scenario prevention
```

Les autres scénarios sont `philosophers` et `errors`. Les options `--timeout`, `--check-interval` et `--log-file` règlent le délai des demandes, la fréquence de détection et le chemin du journal.

Le tableau de bord web se lance avec `python -m deadlock_simulator.web_gui` après l’installation éditable (ou `python -m src.deadlock_simulator.web_gui` depuis la racine). Il s’ouvre dans le navigateur sur `http://127.0.0.1:8765`; le serveur est limité à la machine locale et ne requiert aucune dépendance externe. Il présente le graphe d’allocation RAG, les conditions de Coffman et une démonstration de l’algorithme du banquier sur des demandes sûres et non sûres. Une interface Tkinter reste disponible avec `python -m deadlock_simulator.gui`.

## Tests et expériences

Installer le paquet en mode éditable, puis lancer la suite avec `python -m unittest discover -s tests`. Les tests couvrent les règles de gestion, le graphe d’attente, la détection de cycles, le runner, les erreurs de worker, les échecs de démarrage de thread, l’interruption, les entrées CLI et le repli vers la console si le fichier journal est indisponible.

Les benchmarks et leur protocole sont décrits dans `experiments/README.md`. Les résultats bruts, les tableaux et les graphiques sont conservés dans `experiments/results/` avec les paramètres associés. Les journaux d’exécution sont écrits dans `logs/`.
