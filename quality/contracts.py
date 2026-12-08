"""Contrats de données du domaine Escale (Pydantic).

Ces modèles sont le point d'entrée de la couche Silver décrite dans le README :
un message qui ne les respecte pas est rejeté (plus tard : vers la table
``quarantine`` avec le motif). Toutes les heures sont en UTC, avec fuseau.

Vocabulaire : voir ``CONTEXT.md`` (vol entrant, vol sortant, correspondance,
temps minimum de correspondance, marge).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DataOrigin = Literal["synthetic", "bts", "opensky"]

_IATA_AIRPORT = r"^[A-Z]{3}$"


def require_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("l'horodatage doit être en UTC avec fuseau explicite")
    return value


class FlightLeg(BaseModel):
    """Un tronçon de vol (``fact_flight_leg``)."""

    model_config = ConfigDict(frozen=True)

    flight_id: str = Field(min_length=1)
    carrier: str = Field(pattern=r"^[A-Z0-9]{2}$")
    flight_number: str = Field(pattern=r"^[0-9]{1,4}$")
    origin: str = Field(pattern=_IATA_AIRPORT)
    destination: str = Field(pattern=_IATA_AIRPORT)
    scheduled_departure_utc: datetime
    scheduled_arrival_utc: datetime
    estimated_departure_utc: datetime | None = None
    estimated_arrival_utc: datetime | None = None
    arrival_terminal: str | None = None
    departure_terminal: str | None = None
    data_origin: DataOrigin

    @field_validator(
        "scheduled_departure_utc",
        "scheduled_arrival_utc",
        "estimated_departure_utc",
        "estimated_arrival_utc",
    )
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return None if value is None else require_utc(value)

    @model_validator(mode="after")
    def _coherence(self) -> "FlightLeg":
        if self.origin == self.destination:
            raise ValueError("origine et destination identiques")
        if self.scheduled_arrival_utc <= self.scheduled_departure_utc:
            raise ValueError("arrivée prévue antérieure ou égale au départ prévu")
        return self

    @property
    def predicted_arrival_utc(self) -> datetime:
        """Meilleure estimation disponible de l'heure d'arrivée."""
        return self.estimated_arrival_utc or self.scheduled_arrival_utc

    @property
    def predicted_departure_utc(self) -> datetime:
        """Meilleure estimation disponible de l'heure de départ."""
        return self.estimated_departure_utc or self.scheduled_departure_utc


class Itinerary(BaseModel):
    """Itinéraire d'un passager en transit (``pax.itineraries.raw``).

    Les passagers sont toujours synthétiques : aucun nom, aucune donnée
    personnelle, seulement un identifiant de réservation fictif.
    """

    model_config = ConfigDict(frozen=True)

    pnr_id: str = Field(min_length=1)
    passenger_count: int = Field(ge=1, le=9)
    flight_ids: tuple[str, ...] = Field(min_length=2)
    data_origin: Literal["synthetic"] = "synthetic"


class Connection(BaseModel):
    """Une correspondance : un vol entrant suivi d'un vol sortant (``fact_connection``)."""

    model_config = ConfigDict(frozen=True)

    pnr_id: str
    inbound_flight_id: str
    outbound_flight_id: str
    connection_airport: str = Field(pattern=_IATA_AIRPORT)
    min_connect_minutes: int = Field(gt=0)
