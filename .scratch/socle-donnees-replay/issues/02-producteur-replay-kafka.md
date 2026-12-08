# 02 — Producteur replay Kafka

Status: needs-triage
Type: task
Blocked by: 01

`ingestion/replay_producer` : publier la journée sur `replay.flights.raw` à vitesse accélérée (×20), enveloppe commune (`event_id` SHA-256 du contenu métier, `source`, `ingested_at`, `schema_version`).
