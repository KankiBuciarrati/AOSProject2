# AOSProject2 — Simulateur d’interblocages et Panic at The Station !

Ce dépôt contient deux applications liées à la gestion des ressources et aux interblocages :

- un simulateur pédagogique avec exécution en ligne de commande, tableau de bord web et interface Tkinter;
- **Panic at The Station !**, un jeu web autonome qui réutilise le détecteur DFS et la récupération du simulateur.

Le projet utilise Python 3.11 ou plus récent et la bibliothèque standard. Aucun paquet supplémentaire n’est requis pour exécuter les applications.

## Lancer le simulateur

Depuis la racine du dépôt :

```powershell
python -m src.deadlock_simulator --scenario deadlock
```

Scénarios disponibles : `safe`, `deadlock`, `philosophers`, `prevention`, `errors` et `multi_instance`. Ce dernier illustre un cycle apparent qui se résout grâce aux instances restantes, puis un véritable interblocage multi-instance avec récupération. Les options `--timeout`, `--check-interval` et `--log-file` règlent le délai des demandes, la fréquence du détecteur et le fichier journal.

Le tableau de bord du simulateur se lance séparément :

```powershell
python -m src.deadlock_simulator.web_gui
```

Il s’ouvre sur `http://127.0.0.1:8765`. L’interface Tkinter est disponible avec :

```powershell
python -m src.deadlock_simulator.gui
```

## Lancer Panic at The Station !

```powershell
python -m src.space_station_game
```

Le jeu s’ouvre sur `http://127.0.0.1:8766`. Le raccourci `station-game` est disponible après installation éditable :

```powershell
python -m pip install -e .
station-game
```

Le jeu propose quatre missions : panne d’oxygène, surchauffe du réacteur, amarrage d’urgence et incendie de laboratoire. Chaque mission a son équipage, ses ressources et sa contrainte de survie. Les jauges de chaleur, d’alignement ou de propagation évoluent pendant les actions.

Le joueur autorise les demandes de ressources et termine les interventions pour les libérer. Il peut aussi annuler une demande en attente ou relâcher les ressources d’une équipe avant la détection. Si un cycle d’attente survient, le moteur DFS le détecte et le joueur choisit une équipe à réinitialiser. Le bilan de fin indique pourquoi la mission a réussi ou échoué et quelles équipes n’ont pas terminé.

L’incendie est le scénario le plus complexe : quatre équipiers se partagent quatre ressources et peuvent former un cycle à quatre équipes. La scène de profil, les personnages et les équipements changent selon la mission.

## Moteur et modèle d’interblocage

Le simulateur partage un `ResourceManager` protégé par verrou entre les workers et le thread détecteur. Les demandes en attente sont ordonnées dans des files FIFO. Le graphe d’attente est construit à partir des allocations et demandes, puis parcouru par DFS pour détecter les cycles. La récupération choisit une victime, interrompt son attente et vérifie la libération de ses ressources.

La prévention par ordre total et l’algorithme du banquier sont également disponibles dans le simulateur. Le support des ressources à plusieurs instances est une extension du projet : dans ce cas, la détection utilise une réduction des allocations et demandes, car un simple cycle peut produire un faux positif.

Le jeu spatial possède ses propres règles et son propre serveur HTTP local. Il importe uniquement les fonctions communes de graphe d’attente, de détection DFS et de sélection de victime; il reste indépendant du simulateur interactif.

## Tests

Lancer tous les tests unitaires et d’intégration :

```powershell
python -m unittest discover -s tests -v
```

## Organisation du dépôt

- `src/deadlock_simulator/` : domaine, gestionnaire de ressources, graphe, détecteur, prévention, récupération, exécuteur et interfaces du simulateur.
- `src/space_station_game/` : règles des missions, serveur web local et interface de **Panic at The Station !**.
- `tests/` : tests unitaires et d’intégration des deux applications et de leurs composants.
- `experiments/` : paramètres, scripts et résultats des mesures.
- `docs/report/` et `docs/presentation/` : sources du rapport et des diapositives.
- `logs/` : journaux générés à l’exécution.
- `FileArchitecture.txt` : inventaire des fichiers principaux.
