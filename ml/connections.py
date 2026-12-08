"""Temps minimum de correspondance (MCT) et marge de correspondance.

Les valeurs de ``DEMO_MCT_TABLE`` sont des **hypothèses de démonstration**,
choisies pour être plausibles. Ce ne sont pas les MCT publiés par les aéroports
ou les compagnies. Elles sont injectables : un jeu de référence réel pourra les
remplacer sans changer le code (voir ADR 0002).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from quality.contracts import Connection, FlightLeg

ConnectionType = Literal["domestic", "international"]


@dataclass(frozen=True)
class Airport:
    """Entrée minimale de ``dim_airport``."""

    iata: str
    country: str


@dataclass(frozen=True)
class MctRule:
    """MCT d'un aéroport, en minutes, par type de correspondance."""

    domestic: int
    international: int
    terminal_change_extra: int = 0


@dataclass(frozen=True)
class MctTable:
    """Table de MCT par aéroport, avec une règle par défaut."""

    rules: dict[str, MctRule] = field(default_factory=dict)
    default: MctRule = MctRule(domestic=45, international=75, terminal_change_extra=15)

    def rule_for(self, airport: str) -> MctRule:
        return self.rules.get(airport, self.default)


# Hypothèses de démonstration — PAS des valeurs officielles.
DEMO_MCT_TABLE = MctTable(
    rules={
        "YUL": MctRule(domestic=45, international=70, terminal_change_extra=15),
        "YYZ": MctRule(domestic=50, international=80, terminal_change_extra=20),
    }
)

DEMO_AIRPORTS: dict[str, Airport] = {
    a.iata: a
    for a in (
        Airport("YUL", "CA"),
        Airport("YYZ", "CA"),
        Airport("YVR", "CA"),
        Airport("YQB", "CA"),
        Airport("YOW", "CA"),
        Airport("YHZ", "CA"),
        Airport("YYC", "CA"),
        Airport("CDG", "FR"),
        Airport("LHR", "GB"),
        Airport("JFK", "US"),
        Airport("BOS", "US"),
        Airport("DSS", "SN"),
        Airport("CMN", "MA"),
    )
}


def connection_type(
    inbound: FlightLeg, outbound: FlightLeg, airports: dict[str, Airport]
) -> ConnectionType:
    """Correspondance intérieure si les trois aéroports sont dans le même pays."""
    codes = (inbound.origin, inbound.destination, outbound.destination)
    unknown = sorted(code for code in codes if code not in airports)
    if unknown:
        raise ValueError(f"aéroport(s) absent(s) du référentiel : {', '.join(unknown)}")
    countries = {airports[code].country for code in codes}
    return "domestic" if len(countries) == 1 else "international"


def min_connect_minutes(
    inbound: FlightLeg,
    outbound: FlightLeg,
    table: MctTable = DEMO_MCT_TABLE,
    airports: dict[str, Airport] = DEMO_AIRPORTS,
) -> int:
    """MCT applicable à une paire vol entrant / vol sortant."""
    if inbound.destination != outbound.origin:
        raise ValueError(
            f"vols non connectés : {inbound.flight_id} arrive à {inbound.destination}, "
            f"{outbound.flight_id} part de {outbound.origin}"
        )
    rule = table.rule_for(inbound.destination)
    kind = connection_type(inbound, outbound, airports)
    minutes = rule.domestic if kind == "domestic" else rule.international
    if (
        inbound.arrival_terminal
        and outbound.departure_terminal
        and inbound.arrival_terminal != outbound.departure_terminal
    ):
        minutes += rule.terminal_change_extra
    return minutes


def slack_minutes(inbound: FlightLeg, outbound: FlightLeg) -> float:
    """Marge prévue : départ prévu/estimé du sortant − arrivée prévue/estimée de l'entrant."""
    delta = outbound.predicted_departure_utc - inbound.predicted_arrival_utc
    return delta.total_seconds() / 60


def is_connection_missed(
    actual_arrival_utc: datetime, actual_departure_utc: datetime, min_connect: int
) -> bool:
    """Cible du modèle (README §5) : marge réelle inférieure au MCT."""
    slack = (actual_departure_utc - actual_arrival_utc).total_seconds() / 60
    return slack < min_connect


def build_connection(
    pnr_id: str,
    inbound: FlightLeg,
    outbound: FlightLeg,
    table: MctTable = DEMO_MCT_TABLE,
    airports: dict[str, Airport] = DEMO_AIRPORTS,
) -> Connection:
    return Connection(
        pnr_id=pnr_id,
        inbound_flight_id=inbound.flight_id,
        outbound_flight_id=outbound.flight_id,
        connection_airport=inbound.destination,
        min_connect_minutes=min_connect_minutes(inbound, outbound, table, airports),
    )
