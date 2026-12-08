# 02 — MCT, marge et cible « correspondance manquée »

Status: resolved
Type: task
Blocked by: 01

`ml/connections.py` : `MctTable` injectable (intérieur / international / changement de terminal, règle par défaut), `min_connect_minutes`, `slack_minutes`, `is_connection_missed`, `build_connection`. Valeurs de démonstration (ADR 0002).

## Comments

- 2026-12-08 : livré, couvert par `tests/test_connections.py`. Aéroport hors référentiel → erreur explicite.
