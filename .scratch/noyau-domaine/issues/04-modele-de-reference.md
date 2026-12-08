# 04 — Modèle de risque de référence

Status: resolved
Type: task
Blocked by: 02

`ml/baseline.py` : P(manquée) = 1 − Φ((marge − MCT) / sigma), sigma croissant avec l'horizon ; niveaux `faible` / `moyen` / `eleve` ; raisons lisibles. Paramètres non calibrés ; sert de base de comparaison au LightGBM.

## Comments

- 2026-12-08 : livré, couvert par `tests/test_baseline.py` (monotonie, P = 0,5 à réserve nulle, effet de l'horizon).
