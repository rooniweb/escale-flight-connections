# 03 — Générateur de journée de hub fictive et passagers synthétiques

Status: resolved
Type: task
Blocked by: 01, 02

`synthetic/flights.py` (vagues au hub, transporteur fictif `XX`, retards en mélange avec facteur `disruption`) et `synthetic/passengers.py` (itinéraires valides à la réservation, `SYN-…`, aucune donnée personnelle ; `build_demo_scenario` figé à `as_of`). Déterministe par graine.

## Comments

- 2026-12-08 : livré, couvert par `tests/test_synthetic.py`.
