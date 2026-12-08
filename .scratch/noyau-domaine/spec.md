# Spec — Jalon 0 : noyau de domaine

Décision : ADR 0001, ADR 0002. Exigences : PRD M1 à M6.

## But

Écrire et tester les règles métier (contrats, MCT, marge, cible, risque) et les servir par une API, sans infrastructure, sur un scénario **synthétique** reproductible.

## Hors périmètre

Kafka, Delta Lake, Spark, Airflow, Snowflake, LightGBM, agent, tableau de bord.

## Critères de fin

- `pytest` vert ; CI GitHub Actions.
- Toute réponse de l'API porte `data_origin` et la version du modèle.
- Les valeurs de MCT et les paramètres du modèle de référence sont documentés comme hypothèses non calibrées.
