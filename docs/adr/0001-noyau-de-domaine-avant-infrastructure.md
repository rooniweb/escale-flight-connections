# ADR 0001 — Un noyau de domaine en Python pur avant l'infrastructure de streaming

- Statut : accepté
- Date : 2026-12-08

## Contexte

Le README décrit une architecture cible complète (Kafka, Delta Lake, Spark, Airflow, Snowflake, LightGBM/MLflow, agent LangGraph, FastAPI, MCP). Aucune de ces briques n'existait dans le dépôt. Commencer par l'infrastructure retarde le moment où une règle métier (MCT, marge, cible « correspondance manquée ») est écrite, testée et discutable.

## Décision

1. Construire d'abord un **jalon 0** : un noyau de domaine en Python pur, sans dépendance d'infrastructure :
   - `quality/contracts.py` : contrats Pydantic (`FlightLeg`, `Itinerary`, `Connection`) — ceux qui serviront à l'entrée de Silver ;
   - `ml/connections.py` : MCT, marge, cible `is_connection_missed` ;
   - `ml/baseline.py` : modèle de risque de référence, heuristique et non entraîné ;
   - `api/main.py` : API FastAPI servant ces calculs.
2. Alimenter ce jalon par un **générateur de journée de hub fictive** (`synthetic/`), clairement marqué `data_origin="synthetic"` avec un transporteur fictif `XX`. Il ne remplace pas le replay BTS : il permet de tester sans quota ni téléchargement.
3. Les jobs Spark, le DAG Airflow et l'agent appelleront **ces mêmes fonctions** plutôt que de réécrire les règles (par exemple via des UDF ou en amont du chargement Gold).

## Conséquences

- Les règles métier sont testées unitairement dès maintenant (40 tests au jalon 0).
- Le modèle de référence fixe une base de comparaison : le futur LightGBM devra faire mieux que lui sur la même évaluation temporelle pour être retenu.
- Le README garde l'architecture cible ; sa feuille de route ajoute ce jalon 0. Les composants non livrés restent signalés comme **prévus**.
- Écart assumé avec le README (« vols : données publiques réelles ») pour ce jalon seulement : les vols sont fictifs jusqu'au branchement du replay BTS.
