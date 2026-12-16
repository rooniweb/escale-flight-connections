"""Conversion d'une journée BTS On-Time en tronçons de vol (``FlightLeg``).

Source visée : table « Reporting Carrier On-Time Performance (1987-present) »
du Bureau of Transportation Statistics (domaine public). Les heures y sont
**locales**, au format ``hhmm`` (``2400`` = minuit en fin de journée) ; les
retards sont en minutes, négatifs en cas d'avance.

Règles de conversion (ADR 0003) :

- le fuseau de chaque aéroport vient d'un référentiel **injectable**
  (code IATA → fuseau IANA) ; un aéroport absent du référentiel envoie la
  ligne en quarantaine plutôt que de supposer un fuseau ;
- ``FlightDate`` est la date locale du départ prévu ; l'arrivée prévue est la
  première occurrence de ``CRSArrTime`` (heure locale de destination) après le
  départ, ce qui couvre les vols de nuit ;
- heures réelles = heures prévues + retard. Elles restent **hors** du contrat
  ``FlightLeg`` (dont les champs ``estimated_*`` désignent une estimation
  disponible à un instant donné) : ce sont elles qui servent à calculer la
  cible « correspondance manquée » ;
- une ligne invalide n'interrompt pas le chargement : elle part en
  quarantaine avec son numéro de ligne et son motif.

Fonction pure, sans Kafka : premier maillon du replay prévu au jalon 1.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from quality.contracts import FlightLeg

FLIGHT_DATE = "FlightDate"
CARRIER = "IATA_CODE_Reporting_Airline"
FLIGHT_NUMBER = "Flight_Number_Reporting_Airline"
ORIGIN = "Origin"
DEST = "Dest"
CRS_DEP_TIME = "CRSDepTime"
CRS_ARR_TIME = "CRSArrTime"
DEP_DELAY = "DepDelay"
ARR_DELAY = "ArrDelay"
CANCELLED = "Cancelled"
DIVERTED = "Diverted"

BTS_COLUMNS = (
    FLIGHT_DATE, CARRIER, FLIGHT_NUMBER, ORIGIN, DEST, CRS_DEP_TIME, CRS_ARR_TIME,
    DEP_DELAY, ARR_DELAY, CANCELLED, DIVERTED,
)
REQUIRED_COLUMNS = BTS_COLUMNS[:7]


@dataclass(frozen=True)
class BtsFlight:
    """Un vol BTS : horaires prévus (``leg``) et heures réelles, en UTC."""

    leg: FlightLeg
    actual_departure_utc: datetime | None
    actual_arrival_utc: datetime | None
    cancelled: bool
    diverted: bool


@dataclass(frozen=True)
class QuarantinedRow:
    """Ligne rejetée, conservée telle quelle avec son motif."""

    line: int  # numéro de ligne dans le fichier, en-tête = ligne 1
    reason: str
    row: dict[str, str]


@dataclass(frozen=True)
class BtsLoadResult:
    flights: tuple[BtsFlight, ...]
    quarantine: tuple[QuarantinedRow, ...]


class _Rejected(Exception):
    """Motif de mise en quarantaine d'une ligne."""


def _zones(timezones: Mapping[str, str]) -> dict[str, ZoneInfo]:
    zones = {}
    for airport, name in timezones.items():
        try:
            zones[airport] = ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"fuseau IANA inconnu pour {airport} : {name!r}") from exc
    return zones


def _field(row: Mapping[str, str], column: str) -> str:
    return (row.get(column) or "").strip()


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise _Rejected(f"date invalide pour {FLIGHT_DATE} : {value!r}") from None


def _hhmm(value: str, column: str) -> tuple[time, int]:
    """Heure locale ``hhmm`` → (heure, décalage en jours) ; ``2400`` = minuit du lendemain."""
    if not value.isdigit() or len(value) > 4:
        raise _Rejected(f"heure invalide pour {column} : {value!r}")
    hours, minutes = divmod(int(value), 100)
    if (hours, minutes) == (24, 0):
        return time(0, 0), 1
    if hours > 23 or minutes > 59:
        raise _Rejected(f"heure invalide pour {column} : {value!r}")
    return time(hours, minutes), 0


def _number(value: str, column: str) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        raise _Rejected(f"nombre invalide pour {column} : {value!r}") from None


def _flag(value: str, column: str) -> bool:
    number = _number(value, column)
    if number not in (None, 0.0, 1.0):
        raise _Rejected(f"indicateur invalide pour {column} : {value!r}")
    return number == 1.0


def _zone(zones: Mapping[str, ZoneInfo], airport: str) -> ZoneInfo:
    if airport not in zones:
        raise _Rejected(f"fuseau inconnu pour l'aéroport {airport}")
    return zones[airport]


def _to_utc(day: date, at: time, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, at, tzinfo=zone).astimezone(timezone.utc)


def _convert(row: Mapping[str, str], zones: Mapping[str, ZoneInfo]) -> BtsFlight:
    for column in REQUIRED_COLUMNS:
        if not _field(row, column):
            raise _Rejected(f"champ manquant : {column}")

    flight_date = _date(_field(row, FLIGHT_DATE))
    carrier = _field(row, CARRIER)
    number = _field(row, FLIGHT_NUMBER)
    origin = _field(row, ORIGIN)
    dest = _field(row, DEST)
    dep_time, dep_shift = _hhmm(_field(row, CRS_DEP_TIME), CRS_DEP_TIME)
    arr_time, _ = _hhmm(_field(row, CRS_ARR_TIME), CRS_ARR_TIME)
    origin_zone, dest_zone = _zone(zones, origin), _zone(zones, dest)

    departure_day = flight_date + timedelta(days=dep_shift)
    departure = _to_utc(departure_day, dep_time, origin_zone)
    # Arrivée prévue : première occurrence de l'heure locale d'arrivée après le départ.
    candidates = (
        _to_utc(departure_day + timedelta(days=shift), arr_time, dest_zone) for shift in (-1, 0, 1)
    )
    arrival = min((c for c in candidates if c > departure), default=departure)

    dep_delay = _number(_field(row, DEP_DELAY), DEP_DELAY)
    arr_delay = _number(_field(row, ARR_DELAY), ARR_DELAY)
    cancelled = _flag(_field(row, CANCELLED), CANCELLED)
    diverted = _flag(_field(row, DIVERTED), DIVERTED)

    try:
        leg = FlightLeg(
            flight_id=f"{carrier}{number}-{flight_date.isoformat()}-{origin}-{dest}",
            carrier=carrier,
            flight_number=number,
            origin=origin,
            destination=dest,
            scheduled_departure_utc=departure,
            scheduled_arrival_utc=arrival,
            data_origin="bts",
        )
    except ValidationError as exc:
        error = exc.errors()[0]
        where = ".".join(str(part) for part in error["loc"])
        raise _Rejected(f"contrat FlightLeg : {where + ' : ' if where else ''}{error['msg']}") from None

    actual_departure = None
    actual_arrival = None
    if not cancelled:
        if dep_delay is not None:
            actual_departure = departure + timedelta(minutes=dep_delay)
        if arr_delay is not None and not diverted:
            actual_arrival = arrival + timedelta(minutes=arr_delay)
    if actual_departure and actual_arrival and actual_arrival <= actual_departure:
        raise _Rejected("arrivée réelle antérieure ou égale au départ réel")

    return BtsFlight(leg, actual_departure, actual_arrival, cancelled, diverted)


def parse_bts_rows(
    rows: Iterable[Mapping[str, str]],
    timezones: Mapping[str, str],
    day: date | None = None,
) -> BtsLoadResult:
    """Convertit des lignes BTS (dictionnaires colonne → valeur) en ``BtsFlight``.

    ``timezones`` : code IATA → fuseau IANA (ex. ``{"ATL": "America/New_York"}``).
    ``day`` : si fourni, seules les lignes de cette date sont gardées ; les
    autres sont ignorées sans être mises en quarantaine.
    """
    zones = _zones(timezones)
    flights: list[BtsFlight] = []
    quarantine: list[QuarantinedRow] = []
    seen: dict[str, int] = {}

    for line, row in enumerate(rows, start=2):
        try:
            if day is not None and _date(_field(row, FLIGHT_DATE)) != day:
                continue
            flight = _convert(row, zones)
            first = seen.setdefault(flight.leg.flight_id, line)
            if first != line:
                raise _Rejected(f"doublon de {flight.leg.flight_id} (ligne {first})")
        except _Rejected as reason:
            quarantine.append(QuarantinedRow(line, str(reason), dict(row)))
            continue
        flights.append(flight)

    return BtsLoadResult(tuple(flights), tuple(quarantine))


def read_bts_csv(
    path: str | Path,
    timezones: Mapping[str, str],
    day: date | None = None,
    encoding: str = "utf-8",
) -> BtsLoadResult:
    """Lit un fichier CSV BTS On-Time (en-tête sur la première ligne)."""
    with open(path, newline="", encoding=encoding) as handle:
        return parse_bts_rows(csv.DictReader(handle), timezones, day)
