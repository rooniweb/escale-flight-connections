# 01 — Contrats de données Pydantic

Status: resolved
Type: task

Contrats `FlightLeg`, `Itinerary`, `Connection` dans `quality/contracts.py` : UTC obligatoire, codes IATA, arrivée > départ, origine ≠ destination, `data_origin` obligatoire.

## Comments

- 2026-12-08 : livré, couvert par `tests/test_contracts.py`.
