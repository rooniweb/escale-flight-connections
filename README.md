# Escale — Missed-connection prediction for air travel

> *Personne ne devrait apprendre au comptoir qu'il a raté le dernier vol pour rejoindre un proche.*

**Escale** est une plateforme de données et d'IA qui repère, 60 à 120 minutes à l'avance, les passagers qui vont rater leur correspondance, puis prépare pour chacun une solution : vol de remplacement et message clair sur ses droits.

**Page du projet : https://escale-flight-connections-site.vercel.app/**

Projet personnel de démonstration. Vols et météo : **données publiques réelles**. Passagers : **entièrement synthétiques**. Aucun lien avec une compagnie aérienne.

## État d'avancement

Projet **en cours**. Ce README décrit l'architecture **cible** ; le **jalon 0 — noyau de domaine** est livré (ADR [0001](docs/adr/0001-noyau-de-domaine-avant-infrastructure.md)) et le **jalon 1 — socle données** a commencé par le chargeur BTS (ADR [0003](docs/adr/0003-chargeur-bts-fuseaux-injectables-heures-reelles.md)) et l'enveloppe commune des messages (ADR [0004](docs/adr/0004-enveloppe-event-id-sha256-json-canonique.md)) :

| Livré (code + tests) | Prévu |
|---|---|
| Contrats de données Pydantic (`quality/`) | Kafka, Delta Lake, Spark, Airflow, Snowflake |
| MCT, marge, cible « correspondance manquée » (`ml/connections.py`) | Replay BTS dans Kafka, mode live |
| Modèle de risque de **référence**, heuristique et non calibré (`ml/baseline.py`) | LightGBM + MLflow |
| API FastAPI sur un scénario **synthétique** (`api/`) | Agent de réacheminement, règles RPPA, serveur MCP |
| Générateur de journée de hub fictive (`synthetic/`) | Tableau de bord, observabilité |
| Conversion d'une journée BTS On-Time en `FlightLeg` UTC + heures réelles, quarantaine avec motif (`ingestion/bts.py`) | Référentiel des fuseaux et des aéroports américains |
| Enveloppe commune des messages : `event_id` SHA-256 du contenu métier, identique d'un replay à l'autre (`ingestion/envelope.py`) | Événements de replay (heures estimées sans fuite), publication Kafka ×20, `MERGE` Silver sur `event_id` |

Les **vols servis par l'API sont encore fictifs** (transporteur fictif `XX`) : le chargeur BTS est testé sur un échantillon **inventé** au format BTS et n'a pas encore été exécuté sur un vrai fichier BTS. Les valeurs de MCT sont des hypothèses de démonstration (ADR [0002](docs/adr/0002-mct-table-injectable-valeurs-de-demo.md)). Aucune performance de modèle n'est revendiquée à ce stade.

Documents : [PRD](docs/PRD.md) · [TRD](docs/TRD.md) · [glossaire](CONTEXT.md) · [ADR](docs/adr/)

### Démarrage rapide

```bash
pip install -e ".[dev]"
pytest -q                        # tests unitaires et d'API
uvicorn api.main:app --reload    # puis http://127.0.0.1:8000/docs
```

```bash
curl "http://127.0.0.1:8000/connections/at-risk?airport=YUL&min_level=eleve&limit=5"
```

Chargeur BTS (fichier CSV « Reporting Carrier On-Time Performance » à télécharger soi-même ; fuseaux fournis par l'appelant) :

```python
from datetime import date
from ingestion.bts import read_bts_csv

result = read_bts_csv("bts.csv", timezones={"ATL": "America/New_York", "ORD": "America/Chicago"},
                      day=date(2024, 1, 15))
result.flights     # BtsFlight : leg (FlightLeg, horaires prévus en UTC) + heures réelles
result.quarantine  # lignes rejetées : numéro de ligne, motif, contenu brut
```

Enveloppe commune d'un message (avant publication Kafka, prévue) :

```python
from datetime import datetime, timezone
from ingestion.envelope import build_envelope

message = build_envelope(result.flights[0].leg, source="bts", schema_version=1,
                         ingested_at=datetime.now(timezone.utc))
message.event_id  # SHA-256 du contenu métier : identique d'un replay à l'autre
```

---

## 1. Ce que fait le système

1. **Absorbe** en continu les vols (positions, départs, arrivées), les horaires prévus et la météo des aéroports.
2. **Structure** ces données dans un lac de données en couches (brute → nettoyée → métier), avec contrôles de qualité et métadonnées.
3. **Prédit** le risque de correspondance manquée pour chaque passager en transit.
4. **Propose** une solution via un agent IA : réacheminement possible et message prêt à envoyer, avec le montant d'indemnisation calculé par des **règles déterministes** (jamais par le LLM).
5. **Surveille** sa propre santé : fraîcheur des données, latence, volumes, erreurs.

---

## 2. Architecture

![Architecture d'Escale](docs/schema-architecture.svg)

<sub>Schéma modifiable : ouvrir <code>docs/schema-architecture.excalidraw</code> sur <a href="https://excalidraw.com">excalidraw.com</a>.</sub>

### Deux modes de fonctionnement

| Mode | Usage | Données |
|---|---|---|
| **Replay** (démo principale) | Rejoue une journée de forte perturbation, accélérée ×20, dans Kafka. Reproductible, sans quota d'API. | BTS On-Time (vols US réels : horaires prévus et réels, causes de retard) |
| **Live** (preuve temps réel) | Suit un aéroport (ex. Montréal-Trudeau, CYUL) en direct. | OpenSky (heures réelles) + instantanés AeroDataBox (heures prévues) + METAR |

> **Pourquoi le replay d'abord :** aucune source gratuite ne fournit à la fois les horaires prévus et réels de tous les vols canadiens. BTS les fournit pour les vols intérieurs américains, en domaine public. Le mode live sur Montréal se construit en parallèle et accumule ses propres données dès le premier jour : en hiver, une vraie tempête finira par être capturée.

---

## 3. Flux de données

### 3.1 Topics Kafka

| Topic | Producteur | Clé | Fréquence |
|---|---|---|---|
| `flights.events.raw` | `opensky_producer` | `icao24 + firstSeen` | 5 min |
| `schedules.snapshots.raw` | `schedules_snapshot` | `flight_number + date` | 2 à 4 fois / jour |
| `weather.metar.raw` | `metar_producer` | `station + observation_time` | 30 min |
| `replay.flights.raw` | `replay_producer` | `carrier + flight + date` | accéléré |
| `pax.itineraries.raw` | `synthetic_pax` | `pnr_id` | à la génération |

Chaque message porte une enveloppe commune : `event_id` (hash SHA-256 du contenu métier en JSON canonique), `source`, `ingested_at`, `schema_version`. L'enveloppe est livrée (`ingestion/envelope.py`, ADR [0004](docs/adr/0004-enveloppe-event-id-sha256-json-canonique.md)) ; les topics et producteurs sont prévus.

### 3.2 Couches du lac (Delta Lake)

| Couche | Rôle | Règles |
|---|---|---|
| **Bronze** | Copie fidèle de chaque message | Append-only, partitionné par `source / date`, jamais modifié |
| **Silver** | Données fiables | Contrats de schéma, dédoublonnage par `event_id`, `MERGE` idempotent, fuseaux en UTC, codes aéroports normalisés (IATA ↔ ICAO) |
| **Gold** | Tables métier | `fact_flight_leg`, `fact_connection`, `fact_connection_risk`, `dim_airport`, `dim_carrier`, `pipeline_health` |

Les tables Gold sont chargées dans **Snowflake** en ELT pour l'analytique et le tableau de bord.

### 3.3 Modèle Gold (extrait)

```sql
-- Correspondances à risque, recalculées à chaque micro-lot
CREATE OR REPLACE TEMPORARY TABLE TMP_CONNECTIONS_AT_RISK AS
SELECT
    c.pnr_id,
    c.inbound_flight_id,
    c.outbound_flight_id,
    c.connection_airport,
    c.min_connect_minutes,
    i.predicted_arrival_utc,
    o.scheduled_departure_utc,
    DATEDIFF('minute', i.predicted_arrival_utc, o.scheduled_departure_utc) AS slack_minutes
FROM gold.fact_connection      c
JOIN gold.fact_flight_leg      i ON i.flight_id = c.inbound_flight_id
JOIN gold.fact_flight_leg      o ON o.flight_id = c.outbound_flight_id
WHERE o.scheduled_departure_utc > CURRENT_TIMESTAMP();
```

---

## 4. Qualité, métadonnées et surveillance

- **Contrats de schéma** (Pydantic) appliqués à l'entrée de Silver ; les messages rejetés partent dans une table `quarantine` avec le motif.
- **Contrôles** à chaque lot : complétude, unicité de `event_id`, cohérence temporelle (arrivée > départ), plages de valeurs, fraîcheur par source.
- **Métadonnées** : table `pipeline_metadata` (source, version de schéma, nombre de lignes, horodatage, statut) à chaque exécution.
- **Santé du pipeline** : retard de consommation Kafka, latence de bout en bout, volumes et taux de rejet, affichés dans le tableau de bord.
- **Traçage de l'agent** : Phoenix (chaque appel d'outil et chaque décision).

---

## 5. Prédiction

- **Cible** : la correspondance est-elle manquée ? (`slack_minutes < min_connect_minutes` à l'arrivée réelle).
- **Variables** : retard courant du vol entrant, historique de la ligne et de l'aéroport, heure, météo (vent, visibilité, neige), congestion de l'aéroport, marge prévue de correspondance.
- **Modèle** : LightGBM, suivi des expériences et versions dans MLflow.
- **Évaluation honnête** : PR-AUC, rappel à 60 et 120 minutes avant l'arrivée, découpage temporel (entraînement sur le passé, test sur des journées jamais vues).

---

## 6. Agent de réacheminement

L'agent (LangGraph) ne fait **jamais** de calcul réglementaire lui-même. Il orchestre des outils :

| Outil | Rôle |
|---|---|
| `find_alternatives(pnr_id)` | Cherche les vols de remplacement réalistes (même destination, marge de correspondance respectée) |
| `compute_rights(pnr_id)` | Moteur de règles **déterministe** : catégorie de perturbation et indemnité minimale selon le Règlement sur la protection des passagers aériens (RPPA) |
| `draft_message(pnr_id, option)` | Rédige un message clair, en français ou en anglais |
| `explain_risk(pnr_id)` | Résume pourquoi le passager est à risque (variables principales du modèle) |

Les outils sont exposés via **FastAPI** et un **serveur MCP**, utilisables par n'importe quel client compatible.

> **Règles RPPA codées (gros transporteur, perturbation sous son contrôle, retard à l'arrivée finale)** : 400 $ de 3 à 6 h, 700 $ de 6 à 9 h, 1 000 $ au-delà de 9 h. Source : DORS/2019-150, art. 19. À revérifier à chaque mise à jour du règlement ; un test unitaire fige chaque montant.

---

## 7. Stack

| Domaine | Outils |
|---|---|
| Ingestion | Python, Apache Kafka (KRaft) |
| Lac de données | Delta Lake, MinIO en local → S3 ou ADLS en nuage |
| Traitement | PySpark, Spark Structured Streaming ; portage sur Databricks |
| Orchestration | Apache Airflow |
| Entrepôt | Snowflake |
| ML | LightGBM, MLflow |
| IA | LangGraph, FastMCP, Phoenix |
| Services | FastAPI, Streamlit (carte pydeck) |
| Exécution | Docker Compose |

---

## 8. Arborescence

```
escale-flight-connections/
├── docker-compose.yml        # Kafka, MinIO, Spark, Airflow, MLflow, API, dashboard
├── ingestion/                # chargeur BTS, enveloppe des messages ; producteurs Kafka (opensky, schedules, metar, replay)
├── synthetic/                # générateur de passagers et d'itinéraires
├── streaming/                # jobs Spark : bronze, silver
├── batch/dags/               # DAG Airflow : BTS, gold, chargement Snowflake
├── quality/                  # contrats Pydantic, contrôles, quarantaine
├── warehouse/                # SQL Snowflake (tables temporaires TMP_*)
├── ml/                       # features, entraînement, prédiction
├── agent/                    # règles RPPA, outils, graphe LangGraph, serveur MCP
├── api/                      # FastAPI
├── dashboard/                # Streamlit : carte, cas passagers, santé du pipeline
├── observability/            # métriques pipeline, configuration Phoenix
├── tests/                    # tests unitaires (règles RPPA, contrats, idempotence)
├── docs/                     # PRD, TRD, ADR
└── .scratch/                 # tickets (suivi local en markdown)
```

Présents aujourd'hui : `quality/`, `synthetic/`, `ml/`, `api/`, `ingestion/` (chargeur BTS et enveloppe des messages seulement), `tests/`, `docs/`, `.scratch/`. Les autres dossiers sont prévus.

---

## 9. Feuille de route

| Semaine | Livrable | Critère de fin |
|---|---|---|
| **0 — Noyau de domaine** (livré) | Contrats, MCT, modèle de référence, API sur scénario synthétique | Tests verts en CI |
| **1 — Socle données** (en cours : chargeur BTS → `FlightLeg` et enveloppe des messages livrés) | Kafka + producteurs replay et OpenSky, Bronze et Silver en Delta, contrôles qualité | Une journée BTS rejouée de bout en bout, zéro doublon après deux replays |
| **2 — Prédiction** | Gold, chargement Snowflake, modèle LightGBM, MLflow | Résultats PR-AUC publiés, y compris les limites |
| **3 — Agent et vitrine** | Règles RPPA testées, agent LangGraph, API, serveur MCP, tableau de bord | Démo vidéo de 2 minutes, README final, page portfolio |
| **Ensuite** | Portage Databricks, déploiement en nuage, mode live Montréal | Pipeline en ligne qui accumule ses propres données |

---

## 10. Limites assumées

- Les passagers sont **synthétiques** : aucune donnée personnelle réelle.
- Les données BTS couvrent les vols intérieurs **américains** ; le mode live Montréal dépend des quotas des API gratuites.
- Le modèle prédit un risque, pas une certitude ; ses performances sont publiées telles quelles.
- Les règles RPPA sont simplifiées (catégories de perturbation, cas particuliers) et ne constituent pas un avis juridique.

## Sources et licences

- OpenSky Network : authentification OAuth2 (client credentials), quotas journaliers, conditions d'utilisation à respecter.
- BTS — Airline On-Time Performance Data : domaine public (US DOT).
- aviationweather.gov : données METAR publiques.
- AeroDataBox : offre gratuite limitée en unités ; usage parcimonieux (instantanés).
- Règlement sur la protection des passagers aériens, DORS/2019-150.

Le code de ce dépôt est publié sous licence [MIT](LICENSE).
