# PRD — Escale

Document d'exigences produit. Vocabulaire : [`CONTEXT.md`](../CONTEXT.md). Architecture : [`TRD.md`](TRD.md).

- Version : 0.3 — 2026-12-17
- Statut du projet : **en cours**. Le jalon 0 est livré ; le jalon 1 a commencé (chargeur BTS, enveloppe des messages, voir §9). Tout le reste de ce document décrit le produit **visé**.
- Nature : projet personnel de démonstration. Passagers entièrement synthétiques, aucune donnée de compagnie aérienne.

---

## 1. Problème

Quand un vol entrant arrive en retard, une partie de ses passagers en transit ne pourra pas prendre son vol sortant. Aujourd'hui, dans beaucoup d'opérations, ce constat se fait tard :

- le passager l'apprend en courant vers la porte, ou au comptoir de transfert ;
- les agents d'escale découvrent l'ampleur du problème au moment où la file se forme ;
- le centre de contrôle des opérations arbitre (retenir un vol sortant, réacheminer) avec une vue partielle des passagers concernés ;
- le calcul des droits du passager (indemnité, prise en charge) est fait à la main, de façon hétérogène.

Le délai entre « on pourrait savoir » (le retard du vol entrant est souvent connu bien avant l'atterrissage) et « on agit » est la cible d'Escale.

## 2. Vision

Repérer **60 à 120 minutes à l'avance** les correspondances susceptibles d'être manquées et préparer pour chaque passager concerné une **proposition** : réacheminement réaliste, message clair, droits calculés par des règles déterministes — jamais par le LLM.

## 3. Utilisateurs et besoins

| Utilisateur | Situation | Besoin principal | Ce qu'Escale lui donne |
|---|---|---|---|
| **Agent d'escale / de transfert** | Au sol, à l'aéroport de correspondance, sous pression de temps | Savoir quels passagers vont arriver trop tard, et quoi leur proposer | Liste priorisée des correspondances à risque à son aéroport, avec la raison et une proposition prête |
| **Centre de contrôle des opérations (CCO)** | Vue réseau, arbitrages (retenir un départ, réacheminer en masse) | Mesurer l'impact passagers d'un retard avant de décider | Vue agrégée par vol sortant : nombre de passagers à risque, horizon, niveau de risque |
| **Passager en transit** | En vol ou à l'arrivée, souvent sans information | Savoir tôt ce qui se passe et quelles sont ses options et ses droits | Message clair, en français ou en anglais, avec option de réacheminement et droits (envoyé par l'opérateur, pas par Escale directement) |
| **Ingénieur données / ML** (interne au projet) | Maintient le pipeline et le modèle | Données fiables, traçables, et un modèle évalué honnêtement | Contrats de schéma, quarantaine, métadonnées de pipeline, suivi d'expériences |

## 4. Objectifs

1. **Anticiper** : signaler une correspondance à risque assez tôt pour agir (horizon cible 60–120 min avant l'arrivée du vol entrant).
2. **Prioriser** : classer les correspondances par probabilité d'être manquées, pas seulement par retard du vol entrant.
3. **Proposer** : pour chaque correspondance à risque élevé, une proposition complète et vérifiable.
4. **Être digne de confiance** : chaque chiffre affiché est traçable (données sources, version du modèle, règles appliquées) ; les droits sont calculés par règles testées.
5. **Démontrer** une chaîne données + IA complète et reproductible (mode replay).

### Non-objectifs

- Remplacer les systèmes de réservation ou de contrôle des départs d'une compagnie.
- Réémettre des billets ou modifier une réservation.
- Envoyer des messages aux passagers (Escale rédige, l'opérateur envoie).
- Donner un avis juridique : les règles de droits sont simplifiées.

## 5. Périmètre

### Dans le périmètre

- Ingestion de vols (replay BTS, puis live OpenSky + horaires + METAR), lac Bronze / Silver / Gold, contrôles qualité.
- Passagers et itinéraires synthétiques.
- Calcul du MCT, de la marge, de la cible « correspondance manquée ».
- Modèle de risque (référence heuristique, puis LightGBM).
- Agent de réacheminement outillé (alternatives, droits RPPA, message, explication).
- API FastAPI + serveur MCP, tableau de bord (carte, cas passagers, santé du pipeline).

### Hors périmètre

- Données personnelles réelles, données propriétaires de compagnie.
- Correspondances multi-transporteurs avec accords réels, bagages, assistance PMR.
- Optimisation globale du réseau (rotation des avions, équipages).
- Règlements autres que le RPPA canadien (ex. CE 261) — envisageables plus tard.

## 6. Exigences (MoSCoW)

Statut : **Livré** (testé), **En cours** (en partie livré) ou **Prévu**.

### Must have

| ID | Exigence | Statut |
|---|---|---|
| M1 | Contrats de données pour les tronçons de vol, itinéraires et correspondances ; heures UTC obligatoires ; cohérence arrivée > départ | Livré |
| M2 | Calcul du MCT par aéroport, type de correspondance et changement de terminal, à partir d'une table injectable | Livré (valeurs de démonstration, ADR 0002) |
| M3 | Calcul de la marge et de la cible « correspondance manquée » (marge réelle < MCT) | Livré |
| M4 | Score de risque par correspondance, avec niveau et raisons lisibles | Livré (modèle de référence heuristique) |
| M5 | API : liste des correspondances à risque filtrable par aéroport et niveau ; détail par `pnr_id` ; évaluation ponctuelle | Livré (scénario synthétique en mémoire) |
| M6 | Chaque réponse indique l'origine des données et la version du modèle | Livré |
| M7 | Replay d'une journée BTS de bout en bout dans Kafka → Bronze → Silver, idempotent (zéro doublon après deux replays) | En cours (conversion BTS → `FlightLeg` et enveloppe des messages à `event_id` déterministe livrées ; Kafka, Bronze, Silver prévus) |
| M8 | Modèle LightGBM entraîné et évalué sur découpage temporel, comparé au modèle de référence, résultats publiés avec leurs limites | Prévu |
| M9 | Moteur de règles RPPA déterministe, chaque montant figé par un test | Prévu |
| M10 | Recherche de réacheminement : même destination finale, MCT respecté | Prévu |

### Should have

| ID | Exigence | Statut |
|---|---|---|
| S1 | Agent LangGraph orchestrant `find_alternatives`, `compute_rights`, `draft_message`, `explain_risk` ; tracé dans Phoenix | Prévu |
| S2 | Serveur MCP exposant les mêmes outils | Prévu |
| S3 | Tableau de bord : carte, liste des cas, santé du pipeline | Prévu |
| S4 | Vue agrégée par vol sortant pour le CCO | Prévu |
| S5 | Quarantaine des messages rejetés avec motif, table `pipeline_metadata` | En cours (quarantaine en mémoire du chargeur BTS ; tables `quarantine` et `pipeline_metadata` prévues) |

### Could have

| ID | Exigence | Statut |
|---|---|---|
| C1 | Mode live sur un aéroport (OpenSky + instantanés d'horaires + METAR) | Prévu |
| C2 | Chargement Snowflake des tables Gold | Prévu |
| C3 | Portage Databricks, déploiement en nuage | Prévu |
| C4 | Messages bilingues français / anglais | Prévu |

### Won't have (cette version)

- Envoi direct de messages aux passagers.
- Modification de réservations.
- Données personnelles réelles.

## 7. Critères d'acceptation

### Jalon 0 (livré — vérifiés par `pytest`)

- Un tronçon dont l'arrivée prévue précède le départ, dont l'origine égale la destination ou dont une heure n'est pas en UTC est rejeté.
- Le MCT d'une correspondance intérieure sans changement de terminal vaut la règle intérieure de l'aéroport ; un changement de terminal ajoute le supplément ; un aéroport sans règle reçoit la règle par défaut ; un aéroport absent du référentiel provoque une erreur explicite.
- Une correspondance est « manquée » si et seulement si la marge réelle est strictement inférieure au MCT.
- La probabilité de risque croît avec le retard du vol entrant ; elle vaut 0,5 quand la réserve est nulle ; plus l'horizon est long, plus elle se rapproche de 0,5.
- `GET /connections/at-risk` renvoie des éléments triés par probabilité décroissante, tous au niveau demandé ou au-dessus, tous marqués `data_origin = synthetic`.
- `GET /connections/{pnr_id}` renvoie 404 pour un identifiant inconnu ; `POST /risk/score` renvoie 422 pour des vols non connectés ou une heure sans fuseau.
- Le générateur produit la même journée pour la même graine, et seulement des correspondances valides à la réservation.

### Jalon 1 — chargeur BTS (livré — vérifié par `pytest` sur un échantillon inventé au format BTS)

- Les heures locales `hhmm` sont converties en UTC avec le fuseau de chaque aéroport, heure d'été comprise ; `2400` vaut minuit en fin de journée.
- L'arrivée prévue est la première occurrence de l'heure locale d'arrivée après le départ (vols de nuit, sauts courts vers l'ouest).
- Heures réelles = heures prévues + retard ; un vol annulé n'a pas d'heure réelle, un vol dérouté n'a pas d'heure réelle d'arrivée.
- Une ligne invalide (champ manquant, heure ou date illisible, aéroport sans fuseau, contrat `FlightLeg` non respecté, arrivée réelle avant le départ réel, doublon) part en quarantaine avec son numéro de ligne et son motif, sans interrompre le chargement.

### Jalon 1 — enveloppe des messages (livré — vérifié par `pytest`)

- `event_id` est le SHA-256 du contenu métier en JSON canonique : il ne dépend ni de l'ordre des clés, ni de `ingested_at`, ni de `source` ; tout changement du contenu le change.
- Une heure sans fuseau ou hors UTC dans le contenu, ou une valeur non sérialisable, est refusée.
- Un message dont l'`event_id` ne correspond pas au contenu est rejeté ; un message survit à un aller-retour JSON sans changer d'`event_id`.
- Deux chargements de la même journée BTS (échantillon inventé) donnent les mêmes `event_id`.

### Jalons suivants (prévus)

- **Socle données** : une journée BTS rejouée de bout en bout ; deux replays successifs ne créent aucun doublon en Silver ; chaque exécution écrit une ligne dans `pipeline_metadata`.
- **Prédiction** : PR-AUC et rappel aux horizons 60 et 120 min publiés pour le LightGBM **et** le modèle de référence, sur des journées jamais vues à l'entraînement.
- **Agent** : pour une correspondance à risque élevé, l'agent renvoie une alternative respectant le MCT, un montant RPPA identique à celui du moteur de règles, et un message ; chaque appel d'outil est tracé.

## 8. Métriques

Définies ici ; **aucune valeur n'est revendiquée** tant qu'elle n'a pas été mesurée et publiée.

| Famille | Métrique | Définition |
|---|---|---|
| Modèle | PR-AUC | Aire sous la courbe précision-rappel de `probability_missed` contre la cible, sur un jeu de test temporel |
| Modèle | Rappel à l'horizon H | Part des correspondances réellement manquées signalées `moyen` ou `eleve` au moins H minutes (60, 120) avant l'arrivée du vol entrant |
| Modèle | Précision au niveau `eleve` | Part des correspondances signalées `eleve` réellement manquées |
| Modèle | Gain sur la référence | Écart de PR-AUC entre LightGBM et le modèle de référence, même jeu de test |
| Produit | Délai d'anticipation | Temps médian entre le premier signalement `eleve` et l'arrivée du vol entrant |
| Produit | Couverture des propositions | Part des correspondances `eleve` disposant d'une proposition complète (alternative + droits + message) |
| Données | Fraîcheur par source | Âge du dernier message reçu, par source |
| Données | Taux de rejet | Messages en quarantaine / messages reçus, par source et par lot |
| Données | Doublons Silver | Nombre de `event_id` en double après replay (attendu : zéro) |
| Système | Latence de bout en bout | Temps entre l'ingestion d'un événement de vol et la mise à jour du risque servi par l'API |

## 9. Feuille de route

| Jalon | Contenu | Critère de fin | Statut |
|---|---|---|---|
| **0 — Noyau de domaine** | Contrats, MCT, marge, cible, modèle de référence, API sur scénario synthétique, générateur de journée fictive | Tests verts, ADR 0001 et 0002 | **Livré** (2026-12-08) |
| **1 — Socle données** | Kafka, producteurs replay et OpenSky, Bronze et Silver Delta, contrôles qualité, quarantaine | Une journée BTS rejouée de bout en bout, zéro doublon après deux replays | **En cours** (chargeur BTS livré le 2026-12-16, enveloppe des messages le 2026-12-17) |
| **2 — Prédiction** | Gold, chargement Snowflake, features, LightGBM, MLflow, évaluation temporelle | PR-AUC publiée avec ses limites, comparaison au modèle de référence | Prévu |
| **3 — Agent et vitrine** | Règles RPPA testées, réacheminement, agent LangGraph, serveur MCP, tableau de bord | Démonstration bout en bout sur un cas passager | Prévu |
| **Ensuite** | Mode live, portage Databricks, déploiement en nuage | Pipeline en ligne qui accumule ses propres données | Prévu |

## 10. Risques produit et hypothèses

- **Données** : aucune source gratuite ne donne horaires prévus et réels pour tous les vols d'un aéroport canadien ; d'où le replay BTS (vols intérieurs américains) en démonstration principale.
- **MCT** : valeurs de démonstration (ADR 0002) ; les résultats du modèle en dépendent.
- **Passagers synthétiques** : la répartition des correspondances ne reflète pas un vrai réseau ; les métriques produit restent indicatives.
- **Droits** : règles RPPA simplifiées, pas un avis juridique ; à revérifier à chaque mise à jour du règlement.
- **Confiance** : un modèle mal calibré peut sur-alerter les agents ; le niveau `eleve` doit rester rare et justifié.
