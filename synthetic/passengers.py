"""Générateur d'itinéraires de passagers **synthétiques** et scénario de démo.

Aucun nom, aucune donnée personnelle : un passager n'est qu'un identifiant de
réservation fictif (``SYN-…``), un nombre de voyageurs et une suite de vols.
Seules les correspondances valides à la réservation sont générées (marge
prévue ≥ MCT, au plus 4 h).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timezone

from ml.connections import build_connection, min_connect_minutes
from quality.contracts import Connection, FlightLeg, Itinerary
from synthetic.flights import HUB, DelayProfile, generate_hub_day

MAX_SCHEDULED_SLACK_MINUTES = 240


def generate_itineraries(
    legs: list[FlightLeg], count: int = 300, seed: int = 7, hub: str = HUB
) -> list[Itinerary]:
    rng = random.Random(seed)
    inbound = [leg for leg in legs if leg.destination == hub]
    outbound = [leg for leg in legs if leg.origin == hub]
    itineraries: list[Itinerary] = []
    attempts = 0
    while len(itineraries) < count and attempts < count * 20:
        attempts += 1
        arriving = rng.choice(inbound)
        candidates = []
        for leaving in outbound:
            if leaving.destination == arriving.origin:
                continue
            slack = (leaving.scheduled_departure_utc - arriving.scheduled_arrival_utc).total_seconds() / 60
            if min_connect_minutes(arriving, leaving) <= slack <= MAX_SCHEDULED_SLACK_MINUTES:
                candidates.append(leaving)
        if not candidates:
            continue
        leaving = rng.choice(candidates)
        itineraries.append(
            Itinerary(
                pnr_id=f"SYN-{len(itineraries) + 1:05d}",
                passenger_count=rng.choices([1, 2, 3, 4], weights=[60, 25, 10, 5])[0],
                flight_ids=(arriving.flight_id, leaving.flight_id),
            )
        )
    return itineraries


@dataclass(frozen=True)
class Scenario:
    """Une journée fictive complète, figée à l'instant ``as_of_utc``."""

    name: str
    as_of_utc: datetime
    flights: dict[str, FlightLeg]
    itineraries: tuple[Itinerary, ...]
    connections: tuple[Connection, ...]
    data_origin: str = "synthetic"


def build_demo_scenario(
    day: date = date(2026, 1, 15),
    seed: int = 42,
    disruption: float = 2.0,
    passengers: int = 300,
    as_of_hour: int = 15,
) -> Scenario:
    """Scénario de démonstration : journée perturbée au hub, vue à ``as_of_hour`` UTC.

    Seules les correspondances dont le vol sortant n'est pas encore parti
    (selon son départ estimé) à l'instant ``as_of`` sont retenues.
    """
    legs = generate_hub_day(day=day, seed=seed, profile=DelayProfile(disruption=disruption))
    flights = {leg.flight_id: leg for leg in legs}
    itineraries = generate_itineraries(legs, count=passengers, seed=seed + 1)
    as_of = datetime.combine(day, time(as_of_hour), tzinfo=timezone.utc)

    kept_itineraries: list[Itinerary] = []
    connections: list[Connection] = []
    for itin in itineraries:
        inbound, outbound = (flights[fid] for fid in itin.flight_ids)
        if outbound.predicted_departure_utc <= as_of:
            continue
        kept_itineraries.append(itin)
        connections.append(build_connection(itin.pnr_id, inbound, outbound))

    return Scenario(
        name=f"demo-{day.isoformat()}-seed{seed}",
        as_of_utc=as_of,
        flights=flights,
        itineraries=tuple(kept_itineraries),
        connections=tuple(connections),
    )
