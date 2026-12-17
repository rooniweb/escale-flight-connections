"""Enveloppe commune des messages Kafka (README §3.1, ADR 0004).

Chaque message publié sur un topic ``*.raw`` porte :

- ``event_id`` : empreinte SHA-256 du **contenu métier** (``payload``) mis en
  JSON canonique ; elle ne dépend ni de l'heure d'ingestion, ni de la source,
  ni de l'ordre des clés. Rejouer deux fois la même journée donne donc les
  mêmes ``event_id`` : c'est la clé du dédoublonnage et du ``MERGE`` idempotent
  prévus en Silver ;
- ``source`` : système d'origine (``bts``, ``opensky``…) ;
- ``ingested_at`` : instant d'ingestion, en UTC ;
- ``schema_version`` : version du schéma du ``payload``.

JSON canonique : clés triées, séparateurs sans espace, UTF-8, ``NaN`` refusé,
heures en UTC au format ISO 8601 terminé par ``Z`` (celui de Pydantic). Une
heure sans fuseau ou hors UTC est refusée, comme dans les contrats.

Fonctions pures, sans Kafka : le producteur replay (prévu) s'en servira.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quality.contracts import require_utc

_Payload = Mapping[str, Any] | BaseModel


def _plain(value: Any) -> Any:
    """Valeur → équivalent JSON natif (dict, list, str, nombre, booléen, None)."""
    if isinstance(value, BaseModel):
        return _plain(value.model_dump())
    if isinstance(value, datetime):
        return require_utc(value).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("les clés du contenu métier doivent être des chaînes")
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, str | int | float):
        return value
    raise TypeError(f"type non pris en charge dans le contenu métier : {type(value).__name__}")


def canonical_json(payload: _Payload) -> str:
    """Contenu métier en JSON canonique : même contenu → même texte."""
    return json.dumps(
        _plain(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def event_id_of(payload: _Payload) -> str:
    """``event_id`` : SHA-256 (hexadécimal) du contenu métier en JSON canonique."""
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


class Envelope(BaseModel):
    """Message d'un topic ``*.raw`` : enveloppe commune + contenu métier."""

    model_config = ConfigDict(frozen=True)

    event_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    source: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    ingested_at: datetime
    schema_version: int = Field(ge=1)
    payload: dict[str, Any]

    @field_validator("ingested_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return require_utc(value)

    @model_validator(mode="after")
    def _event_id_matches_payload(self) -> Envelope:
        if self.event_id != event_id_of(self.payload):
            raise ValueError("event_id ne correspond pas au contenu métier")
        return self


def build_envelope(
    payload: _Payload,
    *,
    source: str,
    schema_version: int,
    ingested_at: datetime,
) -> Envelope:
    """Enveloppe un contenu métier ; le ``payload`` est stocké sous sa forme JSON native."""
    plain = _plain(payload)
    return Envelope(
        event_id=event_id_of(plain),
        source=source,
        ingested_at=ingested_at,
        schema_version=schema_version,
        payload=plain,
    )
