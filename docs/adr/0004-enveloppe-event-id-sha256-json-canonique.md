# ADR 0004 — Enveloppe des messages : `event_id` = SHA-256 du contenu métier en JSON canonique

- Statut : accepté
- Date : 2026-12-17

## Contexte

Le critère de fin du jalon 1 exige zéro doublon en Silver après deux replays de la même journée. Le dédoublonnage et le `MERGE` idempotent prévus en Silver reposent sur l'`event_id` de l'enveloppe commune (README §3.1, ticket `.scratch/socle-donnees-replay/issues/02`). Un même événement doit donc recevoir le même identifiant d'un replay à l'autre, quel que soit l'instant d'ingestion, et un consommateur doit pouvoir recalculer cet identifiant à partir du message JSON reçu.

## Décision

1. **Empreinte du contenu métier seul.** `event_id` = SHA-256 (hexadécimal) du `payload`. Ni `source`, ni `ingested_at`, ni `schema_version` n'entrent dans le calcul.
2. **JSON canonique.** Clés triées, séparateurs sans espace, UTF-8, `NaN` refusé ; heures en UTC au format ISO 8601 terminé par `Z` (le format JSON de Pydantic), dates en `AAAA-MM-JJ`. Une heure sans fuseau ou hors UTC est refusée, comme dans les contrats.
3. **Contrôle à la lecture.** Le `payload` est stocké sous sa forme JSON native ; le contrat `Envelope` vérifie que `event_id` correspond au `payload`. Un message altéré ou mal construit est rejeté (futur motif de quarantaine).
4. **Fonctions pures, sans Kafka** : `ingestion/envelope.py` (`build_envelope`, `event_id_of`, `canonical_json`, `Envelope`).

## Conséquences

- Deux replays de la même journée BTS donnent les mêmes `event_id` (vérifié par test au niveau de l'enveloppe). Le dédoublonnage effectif en Silver reste à construire (ticket 03).
- Changer la forme canonique ou le contenu d'un `payload` change tous ses `event_id` : à traiter comme un changement de `schema_version`, avec reprise de Silver.
- `event_id` dédoublonne des messages, il n'identifie pas un vol : une mise à jour du même vol (nouvelle heure estimée) est un autre contenu, donc un autre `event_id`. Le vol est identifié par la clé Kafka (`carrier + flight + date`).
- Deux topics dont les contenus seraient identiques au caractère près partageraient un `event_id` : le dédoublonnage Silver se fera par topic.
