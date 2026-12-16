# ADR 0003 — Chargeur BTS : fuseaux injectables, heures réelles hors du contrat `FlightLeg`

- Statut : accepté
- Date : 2026-12-16

## Contexte

Le jalon 1 commence par la conversion d'une journée BTS On-Time en `FlightLeg` (ticket `.scratch/socle-donnees-replay/issues/01`). Le fichier BTS donne des heures **locales** `hhmm` sans fuseau ni date d'arrivée, et des heures **réelles** (via les retards) connues seulement après coup. Le contrat `FlightLeg` impose l'UTC et ne connaît que des heures prévues et des heures **estimées**. Le référentiel d'aéroports américains (`dim_airport`) reste une question ouverte de la spec du jalon.

## Décision

1. **Fuseaux injectables.** `ingestion/bts.py` reçoit un référentiel code IATA → fuseau IANA. Aucun fuseau n'est deviné : un aéroport absent part en quarantaine, un nom de fuseau inconnu est une erreur de configuration. Le dépôt ne livre pas encore de référentiel américain : le choix de sa source reste au mainteneur.
2. **Date d'arrivée.** `FlightDate` est la date locale du départ prévu ; l'arrivée prévue est la première occurrence de `CRSArrTime` (heure locale de destination) après le départ. Cela couvre les vols de nuit et les sauts courts vers l'ouest qui atterrissent « la veille » en heure locale.
3. **Heures réelles à part.** Heure réelle = heure prévue + retard BTS. Elle est portée par `BtsFlight` (`actual_departure_utc`, `actual_arrival_utc`), pas par les champs `estimated_*` de `FlightLeg` : une estimation est ce qu'on sait à un instant donné, l'heure réelle est la vérité terrain de la cible `is_connection_missed`. Vols annulés ou déroutés : gardés, sans heure réelle correspondante.
4. **Quarantaine en mémoire.** Une ligne invalide est rendue avec son numéro de ligne, son motif et son contenu brut ; le chargement continue. La table `quarantine` persistante viendra avec Silver.

## Conséquences

- Le contrat `FlightLeg` ne change pas ; le noyau de domaine (MCT, marge, cible) s'applique tel quel aux vols BTS.
- Le replay (prévu) devra dériver des heures **estimées** au fil du temps à partir des heures réelles, sans les révéler avant l'instant simulé, pour éviter toute fuite d'information dans l'évaluation.
- Les noms de colonnes suivent la table « Reporting Carrier On-Time Performance (1987-present) ». Ils doivent être vérifiés sur un vrai fichier BTS téléchargé avant le premier replay.
