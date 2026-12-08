# 03 — Bronze append-only et Silver idempotent

Status: needs-triage
Type: task
Blocked by: 02

Jobs Spark Structured Streaming : Bronze partitionné par `source / date` ; Silver validé par les contrats, `MERGE` sur `event_id`. Test : deux replays → zéro doublon.
