"""Générateur de journée de hub **fictive** (vols et retards synthétiques).

Usage : tests et démonstration du jalon 0, en attendant le replay BTS
(README §2). Tous les vols produits portent ``data_origin="synthetic"`` et le
transporteur fictif ``XX``. Les aéroports sont de vrais codes IATA (géographie
publique) mais les horaires, numéros de vol et retards sont inventés.

Le générateur est déterministe : même graine → même journée.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from quality.contracts import FlightLeg

CARRIER = "XX"  # transporteur fictif
HUB = "YUL"
DOMESTIC_SPOKES = ("YYZ", "YVR", "YQB", "YOW", "YHZ", "YYC")
INTERNATIONAL_SPOKES = ("CDG", "LHR", "JFK", "BOS", "DSS", "CMN")

# Durées de vol approximatives depuis/vers le hub, en minutes (ordre de grandeur).
BLOCK_MINUTES = {
    "YYZ": 75, "YVR": 330, "YQB": 50, "YOW": 45, "YHZ": 105, "YYC": 290,
    "CDG": 420, "LHR": 400, "JFK": 85, "BOS": 75, "DSS": 480, "CMN": 430,
}


@dataclass(frozen=True)
class DelayProfile:
    """Mélange de retards : la plupart à l'heure, une traîne de retards longs.

    ``disruption`` multiplie la probabilité et l'ampleur des retards
    (1.0 = journée ordinaire, 3.0 = forte perturbation).
    """

    disruption: float = 1.0
    p_delayed: float = 0.25
    p_severe: float = 0.05
    mean_delay: float = 30.0
    mean_severe: float = 90.0

    def sample(self, rng: random.Random) -> float:
        u = rng.random()
        p_severe = min(0.5, self.p_severe * self.disruption)
        p_delayed = min(0.9 - p_severe, self.p_delayed * self.disruption)
        if u < p_severe:
            return rng.expovariate(1 / (self.mean_severe * self.disruption))
        if u < p_severe + p_delayed:
            return rng.expovariate(1 / (self.mean_delay * self.disruption))
        return rng.uniform(-10, 10)


def _utc(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=timezone.utc)


def _terminal(spoke: str) -> str:
    return "A" if spoke in DOMESTIC_SPOKES else "B"


def generate_hub_day(
    day: date = date(2026, 1, 15),
    seed: int = 42,
    banks: tuple[int, ...] = (10, 13, 16, 19, 22),
    profile: DelayProfile = DelayProfile(),
) -> list[FlightLeg]:
    """Génère les vols d'une journée organisée en vagues (banks) au hub.

    Pour chaque vague (heure UTC), un vol arrive au hub depuis chaque
    aéroport périphérique dans les 30 minutes précédant la vague, puis un vol
    repart vers chaque aéroport entre 45 et 150 minutes après la vague.
    """
    rng = random.Random(seed)
    spokes = DOMESTIC_SPOKES + INTERNATIONAL_SPOKES
    legs: list[FlightLeg] = []
    number = 100

    for bank_hour in banks:
        bank = _utc(day, bank_hour)
        for spoke in spokes:
            number += 1
            arr = bank - timedelta(minutes=rng.randint(0, 30))
            dep = arr - timedelta(minutes=BLOCK_MINUTES[spoke])
            delay = profile.sample(rng)
            legs.append(
                FlightLeg(
                    flight_id=f"{CARRIER}{number}-{day.isoformat()}",
                    carrier=CARRIER,
                    flight_number=str(number),
                    origin=spoke,
                    destination=HUB,
                    scheduled_departure_utc=dep,
                    scheduled_arrival_utc=arr,
                    estimated_departure_utc=dep + timedelta(minutes=max(0.0, delay)),
                    estimated_arrival_utc=arr + timedelta(minutes=round(delay)),
                    arrival_terminal=_terminal(spoke),
                    data_origin="synthetic",
                )
            )
        for spoke in spokes:
            number += 1
            dep = bank + timedelta(minutes=rng.randint(45, 150))
            arr = dep + timedelta(minutes=BLOCK_MINUTES[spoke])
            dep_delay = rng.expovariate(1 / 10) if rng.random() < 0.15 else 0.0
            legs.append(
                FlightLeg(
                    flight_id=f"{CARRIER}{number}-{day.isoformat()}",
                    carrier=CARRIER,
                    flight_number=str(number),
                    origin=HUB,
                    destination=spoke,
                    scheduled_departure_utc=dep,
                    scheduled_arrival_utc=arr,
                    estimated_departure_utc=dep + timedelta(minutes=round(dep_delay)),
                    departure_terminal=_terminal(spoke),
                    data_origin="synthetic",
                )
            )
    return legs
