# TRD — Escale

Document d'exigences techniques. Produit : [`PRD.md`](PRD.md). Vocabulaire : [`CONTEXT.md`](../CONTEXT.md). Décisions : [`docs/adr/`](adr/).

- Version : 0.3 — 2026-12-17
- Chaque section distingue ce qui est **livré** (code et tests dans ce dépôt) de ce qui est **prévu** (conception, pas encore de code).

---

## 1. Vue d'ensemble

L'architecture cible est celle du [README](../README.md#2-architecture). Le jalon 0 en livre le cœur métier — contrats, MCT, modèle de référence, API — alimenté par un scénario synthétique au lieu du lac de données (ADR 0001). Le jalon 1 a commencé par le chargeur BTS (`ingestion/bts.py`, ADR 0003) et l'enveloppe commune des messages (`ingestion/envelope.py`, ADR 0004), pas encore branchés sur Kafka ni sur l'API.

```mermaid
flowchart LR
  classDef livre fill:#d8f0df,stroke:#2f7d4a,color:#13361f
  classDef prevu fill:#eef1f4,stroke:#8a96a3,color:#3a4652,stroke-dasharray: 4 3

  subgraph Sources
    A1[OpenSky<br/>vols temps réel]:::prevu
    A2[AeroDataBox<br/>horaires prévus]:::prevu
    A3[aviationweather.gov<br/>METAR]:::prevu
    A4[BTS On-Time<br/>historique US]:::prevu
    A5[synthetic/<br/>journée de hub fictive<br/>+ passagers]:::livre
  end

  subgraph Ingestion
    K[(Kafka<br/>topics *.raw)]:::prevu
  end

  subgraph Lac["Delta Lake"]
    B[Bronze]:::prevu
    S[Silver]:::prevu
    G[Gold]:::prevu
  end

  subgraph Noyau["Noyau de domaine (Python pur)"]
    QC[quality/contracts.py<br/>contrats Pydantic]:::livre
    CX[ml/connections.py<br/>MCT, marge, cible]:::livre
    BL[ml/baseline.py<br/>modèle de référence]:::livre
  end

  subgraph Services
    LG[LightGBM + MLflow]:::prevu
    RG[Moteur de règles RPPA]:::prevu
    AG[Agent LangGraph]:::prevu
    API[api/main.py<br/>FastAPI]:::livre
    MCP[Serveur MCP]:::prevu
    D[Tableau de bord]:::prevu
  end

  A1 & A2 & A3 & A4 --> K --> B --> S --> G
  QC -. contrat d'entrée .-> S
  A5 --> QC --> CX --> BL --> API
  G -.-> CX
  G --> LG --> AG
  RG --> AG --> API
  AG --> MCP
  API --> D
```

Légende : vert plein = livré ; gris pointillé = prévu.

## 2. Composants

| Composant | Dossier | Rôle | Statut |
|---|---|---|---|
| Contrats de données | `quality/contracts.py` | `FlightLeg`, `Itinerary`, `Connection` ; UTC obligatoire ; cohérence temporelle ; codes IATA | Livré |
| MCT et marge | `ml/connections.py` | `min_connect_minutes`, `slack_minutes`, `is_connection_missed`, `build_connection` | Livré |
| Modèle de référence | `ml/baseline.py` | `assess()` → `RiskAssessment` (probabilité, niveau, raisons) | Livré |
| Générateur synthétique | `synthetic/` | Journée de hub en vagues, retards en mélange, passagers sans données personnelles, scénario figé à `as_of` | Livré |
| API | `api/main.py` | Endpoints §6, fabrique `create_app(scenario)` | Livré |
| Chargeur BTS | `ingestion/bts.py` | Journée BTS On-Time → `FlightLeg` UTC + heures réelles (`BtsFlight`) ; lignes invalides en quarantaine avec motif | Livré (testé sur échantillon inventé ; pas encore exécuté sur un vrai fichier BTS) |
| Enveloppe des messages | `ingestion/envelope.py` | `Envelope`, `build_envelope` : `event_id` SHA-256 du contenu métier en JSON canonique, `source`, `ingested_at`, `schema_version` ; refus d'un `event_id` qui ne correspond pas au contenu | Livré (pas encore utilisée par un producteur) |
| Producteurs Kafka | `ingestion/` | opensky, schedules, metar, replay | Prévu |
| Jobs Spark | `streaming/` | Bronze, Silver | Prévu |
| DAG Airflow | `batch/dags/` | BTS, Gold, chargement Snowflake | Prévu |
| SQL entrepôt | `warehouse/` | Tables temporaires `TMP_*` | Prévu |
| Agent | `agent/` | Règles RPPA, outils, graphe LangGraph, serveur MCP | Prévu |
| Tableau de bord | `dashboard/` | Streamlit + pydeck | Prévu |
| Observabilité | `observability/` | Métriques pipeline, Phoenix | Prévu |

## 3. Flux de données

### 3.1 Jalon 0 (livré)

1. `synthetic.flights.generate_hub_day(day, seed, banks, profile)` produit des `FlightLeg` autour du hub fictif (`YUL`, transporteur fictif `XX`) : pour chaque vague, un vol arrive de chaque aéroport périphérique puis un vol repart vers chacun. Le retard du vol entrant suit un mélange (à l'heure / retard modéré / retard sévère), amplifié par `disruption`.
2. `synthetic.passengers.generate_itineraries` crée des itinéraires valides à la réservation (MCT ≤ marge prévue ≤ 240 min, pas d'aller-retour).
3. `build_demo_scenario(as_of_hour)` fige la journée à un instant donné et ne garde que les correspondances dont le vol sortant n'est pas parti.
4. L'API évalue chaque correspondance à la demande avec `ml.baseline.assess`.

Déterminisme : même graine → même scénario → mêmes réponses API.

### 3.2 Jalon 1 — chargeur BTS (livré, ADR 0003)

`ingestion.bts.read_bts_csv(path, timezones, day=None)` (ou `parse_bts_rows` sur des lignes déjà lues) renvoie `BtsLoadResult(flights, quarantine)`.

| Colonne BTS | Usage |
|---|---|
| `FlightDate` | date locale du départ prévu ; filtre `day` optionnel (les autres jours sont ignorés, pas mis en quarantaine) |
| `IATA_CODE_Reporting_Airline`, `Flight_Number_Reporting_Airline` | `carrier`, `flight_number` |
| `Origin`, `Dest` | codes IATA ; fuseau lu dans le référentiel `timezones` (IATA → IANA) injecté par l'appelant |
| `CRSDepTime`, `CRSArrTime` | heures locales `hhmm` → UTC ; arrivée = première occurrence après le départ |
| `DepDelay`, `ArrDelay` | heures réelles = prévues + retard (minutes, négatif si avance) |
| `Cancelled`, `Diverted` | annulé : aucune heure réelle ; dérouté : pas d'heure réelle d'arrivée |

- `flight_id` = `{carrier}{flight_number}-{FlightDate}-{Origin}-{Dest}` ; un second `flight_id` identique est mis en quarantaine comme doublon.
- `data_origin = "bts"` ; les champs `estimated_*` du `FlightLeg` restent vides : les estimations au fil du temps relèvent du replay (prévu).
- Quarantaine : `QuarantinedRow(line, reason, row)`, en mémoire ; motifs : champ manquant, date, heure, nombre ou indicateur illisible, aéroport sans fuseau, contrat `FlightLeg`, arrivée réelle antérieure ou égale au départ réel, doublon.
- Un nom de fuseau IANA inconnu dans le référentiel lève `ValueError` (erreur de configuration, pas de ligne).
- Les colonnes suivent la table « Reporting Carrier On-Time Performance (1987-present) » ; à vérifier sur un vrai fichier téléchargé avant le premier replay.

### 3.3 Jalon 1 — enveloppe commune des messages (livré, ADR 0004)

`ingestion.envelope.build_envelope(payload, source=…, schema_version=…, ingested_at=…)` renvoie une `Envelope` (Pydantic, figée) dont le `payload` est stocké sous sa forme JSON native.

- `event_id` = SHA-256 hexadécimal de `canonical_json(payload)` : clés triées, séparateurs `,` et `:` sans espace, UTF-8, `NaN` refusé ; heures UTC en ISO 8601 terminé par `Z` (format JSON de Pydantic), dates `AAAA-MM-JJ`.
- `source`, `ingested_at` et `schema_version` n'entrent pas dans l'empreinte : deux replays de la même journée donnent les mêmes `event_id`.
- Refus : heure sans fuseau ou hors UTC, type non sérialisable, clé non textuelle (`ValueError` / `TypeError`) ; à la validation d'une `Envelope`, `event_id` qui ne correspond pas au `payload`, `ingested_at` hors UTC, `schema_version` < 1, `source` hors `[a-z][a-z0-9_]*`.
- Le `payload` accepte un dictionnaire ou un modèle Pydantic (ex. `FlightLeg`) ; un `FlightLeg` et sa forme `model_dump(mode="json")` ont le même `event_id`.

### 3.4 Cible (prévu)

Conforme au README §3 : topics Kafka `*.raw` avec enveloppe commune (`event_id` SHA-256 du contenu métier, `source`, `ingested_at`, `schema_version` — livrée, §3.3) ; Bronze append-only partitionné par `source / date` ; Silver validé par les contrats de `quality/contracts.py`, dédoublonné par `event_id`, `MERGE` idempotent, UTC ; Gold `fact_flight_leg`, `fact_connection`, `fact_connection_risk`, `dim_airport`, `dim_carrier`, `pipeline_health`.

Point d'intégration : les jobs Silver/Gold appellent les fonctions du noyau (contrats, `min_connect_minutes`, `slack_minutes`) au lieu de les réimplémenter en SQL, pour qu'une règle n'existe qu'à un endroit.

## 4. Prédiction

### 4.1 Cible

`is_connection_missed(actual_arrival, actual_departure, mct)` : marge réelle strictement inférieure au MCT (README §5). Livré.

### 4.2 MCT (livré, ADR 0002)

`MctTable` injectable : par aéroport, une valeur intérieure, une valeur internationale et un supplément de changement de terminal ; une règle par défaut sinon. Type de correspondance : intérieure si origine, correspondance et destination sont dans le même pays. **Les valeurs livrées sont des hypothèses de démonstration.**

### 4.3 Modèle de référence (livré)

On suppose l'erreur sur l'heure d'arrivée estimée gaussienne, d'écart-type croissant avec l'horizon :

```
réserve   = marge − MCT
sigma     = base_sigma + horizon_factor × minutes_avant_arrivée
P(manquée) = 1 − Φ(réserve / sigma)
niveau    = eleve si P ≥ 0,5 ; moyen si P ≥ 0,2 ; faible sinon
```

Paramètres par défaut (`base_sigma = 8`, `horizon_factor = 0,12`, seuils 0,2 / 0,5) : **non calibrés**, choisis pour un comportement lisible. Propriétés vérifiées par tests : monotonie en fonction du retard, P = 0,5 à réserve nulle, rapprochement de 0,5 quand l'horizon s'allonge. Aucune performance n'est revendiquée.

### 4.4 Modèle appris (prévu)

- LightGBM, suivi MLflow (paramètres, jeu de données, version du code, métriques).
- Variables : retard courant du vol entrant, réserve, horizon, historique ligne / aéroport, heure, météo (vent, visibilité, neige), congestion.
- Évaluation : découpage temporel, PR-AUC, rappel aux horizons 60 et 120 min, comparaison au modèle de référence **sur le même jeu de test**. Calibration vérifiée (courbe de fiabilité) avant d'utiliser les seuils de niveau.
- Le contrat de sortie reste `RiskAssessment` : l'API ne change pas quand le modèle change ; `model` et `model_version` l'indiquent.

## 5. Réacheminement (prévu)

L'agent LangGraph n'effectue **aucun calcul réglementaire**. Il orchestre des outils déterministes :

| Outil | Entrée | Sortie | Règle |
|---|---|---|---|
| `find_alternatives(pnr_id)` | correspondance à risque | vols sortants candidats | même destination finale, départ ≥ arrivée estimée + MCT, tri par heure d'arrivée finale |
| `compute_rights(pnr_id, option)` | retard à l'arrivée finale | catégorie, montant minimal | RPPA (DORS/2019-150, art. 19) simplifié ; chaque montant figé par un test |
| `draft_message(pnr_id, option)` | option retenue, droits | message FR / EN | gabarit + LLM pour la formulation ; montants injectés, jamais générés |
| `explain_risk(pnr_id)` | `RiskAssessment` | résumé | réutilise `reasons` du modèle |

Garde-fous : validation de la sortie de l'agent contre les sorties des outils (un montant différent de `compute_rights` est rejeté) ; traçage Phoenix de chaque appel.

## 6. API

### 6.1 Livré (`api/main.py`)

| Méthode | Chemin | Paramètres | Réponse |
|---|---|---|---|
| GET | `/health` | — | état, scénario, `data_origin`, `as_of_utc`, nombres de vols et correspondances, modèle |
| GET | `/connections/at-risk` | `airport` (IATA), `min_level` (`faible`/`moyen`/`eleve`, défaut `moyen`), `limit` (1–500, défaut 50) | liste triée par probabilité décroissante |
| GET | `/connections/{pnr_id}` | — | `RiskOut` ; 404 si inconnu |
| POST | `/risk/score` | `inbound`, `outbound` (`FlightLeg`), `as_of_utc` (UTC), `pnr_id` optionnel | `RiskOut` ; 422 si vols non connectés, aéroport hors référentiel ou heure sans fuseau |

`RiskOut` : identifiants, heures prévues/estimées, `slack_minutes`, `min_connect_minutes`, `buffer_minutes`, `minutes_to_arrival`, `probability_missed`, `level`, `reasons`, `model`, `model_version`, `data_origin`.

Lancement : `uvicorn api.main:app --reload` ; documentation OpenAPI sur `/docs`.

### 6.2 Prévu

- `GET /flights/{flight_id}/at-risk` : vue par vol sortant pour le CCO.
- `GET /connections/{pnr_id}/proposal` : proposition de l'agent.
- Lecture depuis Gold / Snowflake au lieu du scénario en mémoire, avec un `as_of` réel.
- Serveur MCP (FastMCP) exposant les outils du §5.

## 7. Sécurité et confidentialité

- **Aucune donnée personnelle** : les passagers sont synthétiques et sans nom ; les contrats imposent `data_origin`.
- **Secrets** : jetons OpenSky (OAuth2 client credentials), clé AeroDataBox, identifiants Snowflake via variables d'environnement, jamais dans le dépôt (`.env` ignoré).
- **Entrées API** : validées par Pydantic (codes IATA, UTC, cohérence temporelle) ; bornes sur `limit`.
- **Prévu** : authentification de l'API (jeton) avant tout déploiement public ; limitation de débit ; validation des actions de l'agent (lecture seule, aucun envoi de message) ; isolation réseau des services Docker Compose.

## 8. Observabilité

- **Livré** : chaque réponse expose `model`, `model_version`, `data_origin`, `as_of_utc` ; `/health` résume le scénario chargé.
- **Prévu** : table `pipeline_metadata` par exécution ; retard de consommation Kafka ; fraîcheur par source ; taux de rejet ; latence de bout en bout ; traçage Phoenix de l'agent ; journaux structurés de l'API.

## 9. Tests

- **Livré** : `pytest` — 76 tests unitaires et d'API (`tests/`) : contrats, MCT, cible, modèle de référence, générateur, endpoints, chargeur BTS (conversion UTC, heure d'été, vols de nuit, heures réelles, quarantaine), enveloppe des messages (`event_id` déterministe, refus d'un contenu altéré). Intégration continue GitHub Actions (`.github/workflows/tests.yml`) sur Python 3.11 et 3.13.
- **Prévu** : tests d'idempotence de bout en bout en Silver (deux replays → zéro doublon ; l'égalité des `event_id` entre deux chargements n'est testée, pour l'instant, qu'au niveau de l'enveloppe) ; tests de contrat sur messages Kafka réels échantillonnés ; tests de non-régression du modèle (seuil minimal relatif à la référence) ; un test par montant RPPA ; tests de l'agent sur des cas figés.

## 10. Déploiement

- **Livré** : installation locale (`pip install -e ".[dev]"`), API lancée avec uvicorn.
- **Prévu** : `docker-compose.yml` (Kafka KRaft, MinIO, Spark, Airflow, MLflow, API, tableau de bord) ; puis portage Databricks et stockage objet en nuage (README §9).

## 11. Risques techniques

| Risque | Effet | Atténuation |
|---|---|---|
| Absence d'horaires prévus + réels gratuits pour les vols canadiens | Pas de vérité terrain en mode live | Replay BTS en démo principale ; accumulation propre en mode live |
| Quotas des API gratuites (OpenSky, AeroDataBox) | Trous dans les données live | Instantanés parcimonieux, fraîcheur surveillée |
| MCT de démonstration | Cible et métriques biaisées | Table injectable (ADR 0002), mention explicite dans toute évaluation |
| Fuite temporelle dans les features | Évaluation trop optimiste | Découpage temporel strict, features calculées à `as_of` |
| Modèle mal calibré | Sur-alerte, perte de confiance | Courbe de fiabilité, comparaison à la référence, seuils revus |
| Règles dupliquées entre Python et SQL/Spark | Résultats divergents | Noyau unique appelé par les jobs (ADR 0001) |
| LLM qui invente un montant ou un vol | Information fausse au passager | Montants et vols issus des outils uniquement, validation de sortie |
| Évolution du RPPA | Montants faux | Tests figeant chaque montant, revue à chaque mise à jour |
| Colonnes BTS pas encore vérifiées sur un fichier réel | Lignes toutes en quarantaine (« champ manquant ») | Vérification sur un vrai fichier avant le premier replay ; motif explicite par ligne |
