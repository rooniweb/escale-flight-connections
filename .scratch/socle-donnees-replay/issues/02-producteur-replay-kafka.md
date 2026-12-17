# 02 — Producteur replay Kafka

Status: claimed
Type: task
Blocked by: 01

`ingestion/replay_producer` : publier la journée sur `replay.flights.raw` à vitesse accélérée (×20), enveloppe commune (`event_id` SHA-256 du contenu métier, `source`, `ingested_at`, `schema_version`).

## Comments

- 2026-12-17 : première partie livrée, l'enveloppe commune : `ingestion/envelope.py` (`build_envelope`, `event_id_of`, `Envelope`), couverte par `tests/test_envelope.py`. Décision : ADR 0004 (`event_id` = SHA-256 du `payload` en JSON canonique, sans `source` ni `ingested_at` ; le contrat `Envelope` refuse un `event_id` qui ne correspond pas au contenu). Deux chargements de la même journée BTS donnent les mêmes `event_id` (test). Restent ouverts : (1) les événements du replay et leur contenu, avec des heures estimées dérivées des heures réelles sans les révéler avant l'instant simulé (ADR 0003) — hypothèse d'estimation à décider et à consigner dans un ADR ; (2) le cadencement ×20 ; (3) la publication sur Kafka, qui attend le `docker-compose` du ticket 04.
