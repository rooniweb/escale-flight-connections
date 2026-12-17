# CONTEXT — Escale

Glossaire du domaine. Les noms de code (tables, champs, fonctions) suivent ces termes.

## Termes

| Terme | Identifiant dans le code | Définition |
|---|---|---|
| **Tronçon de vol** | `FlightLeg`, `fact_flight_leg` | Un vol entre deux aéroports, avec heures prévues et, si connues, heures estimées. Heures toujours en UTC. |
| **Vol entrant** | `inbound` | Tronçon qui amène le passager à l'aéroport de correspondance. |
| **Vol sortant** | `outbound` | Tronçon que le passager doit prendre ensuite depuis l'aéroport de correspondance. |
| **Correspondance** | `Connection`, `fact_connection` | Paire vol entrant → vol sortant d'un même itinéraire, à un aéroport de correspondance. |
| **Itinéraire** | `Itinerary`, `pnr_id` | Suite de vols d'une réservation. Dans Escale, toujours **synthétique** : aucun nom ni donnée personnelle. |
| **Passager en transit** | — | Voyageur d'un itinéraire comportant au moins une correspondance. |
| **Temps minimum de correspondance (MCT)** | `min_connect_minutes` | Durée minimale entre l'arrivée du vol entrant et le départ du vol sortant pour que la correspondance soit jugée réalisable. Dépend de l'aéroport, du type de correspondance (intérieure / internationale) et d'un éventuel changement de terminal. |
| **Marge** | `slack_minutes` | Départ (estimé, sinon prévu) du vol sortant − arrivée (estimée, sinon prévue) du vol entrant, en minutes. |
| **Réserve** | `buffer_minutes` | Marge − MCT. Négative : la correspondance n'est plus réalisable selon les estimations actuelles. |
| **Horizon** | `minutes_to_arrival` | Temps restant, à l'instant d'évaluation, avant l'arrivée estimée du vol entrant. |
| **Heure réelle** | `actual_departure_utc`, `actual_arrival_utc` | Heure effective de départ ou d'arrivée, connue après coup (BTS : heure prévue + retard). Vérité terrain de la cible ; à ne pas confondre avec une heure **estimée**, connue à un instant donné. |
| **Quarantaine** | `QuarantinedRow` (table `quarantine` prévue) | Ligne ou message rejeté par un contrôle, conservé avec son motif ; jamais chargé en Silver. |
| **Correspondance manquée** | `is_connection_missed` | Cible du modèle : marge **réelle** strictement inférieure au MCT. |
| **Risque de correspondance manquée** | `RiskAssessment`, `probability_missed`, `level` | Probabilité estimée qu'une correspondance soit manquée, et son niveau (`faible`, `moyen`, `eleve`). |
| **Réacheminement** | `find_alternatives` (prévu) | Recherche d'un vol de remplacement vers la même destination finale, MCT respecté. |
| **Proposition** | (prévu) | Réacheminement retenu + message au passager + droits calculés par règles déterministes. |
| **Enveloppe** | `Envelope`, `event_id` | Métadonnées communes à tout message Kafka : `event_id` (SHA-256 du contenu métier en JSON canonique, identique d'un replay à l'autre), `source`, `ingested_at`, `schema_version`. `event_id` identifie un message, pas un vol. |
| **Origine des données** | `data_origin` | `synthetic`, `bts` ou `opensky`. Toute réponse de l'API la porte. |

## Termes à éviter

- « Escale » pour désigner une correspondance : c'est le nom du projet. Dire **correspondance**.
- « Temps de connexion » : dire **MCT** ou **marge** selon le sens.
- « Client » pour un passager synthétique : dire **passager** ou **itinéraire**.
