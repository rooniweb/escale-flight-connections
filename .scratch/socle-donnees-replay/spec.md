# Spec — Jalon 1 : socle données (replay BTS)

Exigences : PRD M7, S5. Architecture : README §2–§4, TRD §3.2–§3.4.

## But

Rejouer une journée BTS On-Time dans Kafka puis Bronze → Silver (Delta Lake), avec les contrats de `quality/contracts.py` à l'entrée de Silver.

## Critère de fin

Une journée BTS rejouée de bout en bout ; zéro doublon en Silver après deux replays ; une ligne `pipeline_metadata` par exécution.

## Questions ouvertes

- Quelle journée BTS retenir (forte perturbation) ? À choisir par le mainteneur.
- Référentiel MCT et `dim_airport` pour les aéroports américains : étendre la table de démonstration (ADR 0002) ou une source publique ?
