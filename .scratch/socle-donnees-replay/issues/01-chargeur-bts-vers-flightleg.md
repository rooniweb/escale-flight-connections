# 01 — Convertir une journée BTS en `FlightLeg`

Status: needs-triage
Type: task

Lire un fichier BTS On-Time (une journée), convertir les heures locales en UTC (fuseau par aéroport), produire des `FlightLeg` avec `data_origin="bts"`, rejeter vers une quarantaine les lignes invalides avec motif. Sans Kafka dans un premier temps (fonction pure + tests sur un petit échantillon).
