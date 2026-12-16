# 01 — Convertir une journée BTS en `FlightLeg`

Status: resolved
Type: task

Lire un fichier BTS On-Time (une journée), convertir les heures locales en UTC (fuseau par aéroport), produire des `FlightLeg` avec `data_origin="bts"`, rejeter vers une quarantaine les lignes invalides avec motif. Sans Kafka dans un premier temps (fonction pure + tests sur un petit échantillon).

## Comments

- 2026-12-16 : livré, `ingestion/bts.py` (`read_bts_csv`, `parse_bts_rows`), couvert par `tests/test_bts.py`. Décisions : ADR 0003 (fuseaux injectables, arrivée = première occurrence après le départ, heures réelles = prévu + retard, portées par `BtsFlight` hors de `FlightLeg`). Échantillon de test **inventé** au format BTS (transporteur fictif `XX`). Restent ouverts : vérifier les noms de colonnes sur un vrai fichier BTS téléchargé ; choisir la source du référentiel des fuseaux et de `dim_airport` américains (question ouverte de la spec).
