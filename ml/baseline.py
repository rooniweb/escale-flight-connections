"""Modèle de risque de référence (baseline heuristique, non entraîné).

Idée : l'heure d'arrivée estimée du vol entrant est incertaine, et cette
incertitude grandit avec l'horizon (temps restant avant l'arrivée). On suppose
l'erreur d'estimation gaussienne, d'écart-type

    sigma = base_sigma + horizon_factor × minutes_avant_arrivée

et on calcule la probabilité que l'erreur dépasse la réserve disponible
(marge − MCT) :

    P(manquée) = 1 − Φ((marge − MCT) / sigma)

Les paramètres par défaut sont des **hypothèses non calibrées**. Ce modèle sert
de point de comparaison au futur modèle LightGBM (README §5) ; aucune
performance n'est revendiquée tant qu'une évaluation sur données historiques
n'a pas été publiée.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ml.connections import slack_minutes
from quality.contracts import Connection, FlightLeg

RiskLevel = Literal["faible", "moyen", "eleve"]

MODEL_NAME = "baseline-heuristique"
MODEL_VERSION = "0.1.0"


@dataclass(frozen=True)
class BaselineParams:
    base_sigma: float = 8.0
    horizon_factor: float = 0.12
    medium_threshold: float = 0.2
    high_threshold: float = 0.5


@dataclass(frozen=True)
class RiskAssessment:
    pnr_id: str
    connection_airport: str
    inbound_flight_id: str
    outbound_flight_id: str
    as_of_utc: datetime
    predicted_arrival_utc: datetime
    predicted_departure_utc: datetime
    slack_minutes: float
    min_connect_minutes: int
    buffer_minutes: float
    minutes_to_arrival: float
    probability_missed: float
    level: RiskLevel
    reasons: tuple[str, ...]
    model: str = MODEL_NAME
    model_version: str = MODEL_VERSION


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def level_for(probability: float, params: BaselineParams = BaselineParams()) -> RiskLevel:
    if probability >= params.high_threshold:
        return "eleve"
    if probability >= params.medium_threshold:
        return "moyen"
    return "faible"


def assess(
    connection: Connection,
    inbound: FlightLeg,
    outbound: FlightLeg,
    as_of_utc: datetime,
    params: BaselineParams = BaselineParams(),
) -> RiskAssessment:
    """Évalue le risque de correspondance manquée à l'instant ``as_of_utc``."""
    if connection.inbound_flight_id != inbound.flight_id:
        raise ValueError("le vol entrant ne correspond pas à la correspondance")
    if connection.outbound_flight_id != outbound.flight_id:
        raise ValueError("le vol sortant ne correspond pas à la correspondance")

    slack = slack_minutes(inbound, outbound)
    buffer = slack - connection.min_connect_minutes
    to_arrival = max(0.0, (inbound.predicted_arrival_utc - as_of_utc).total_seconds() / 60)
    sigma = params.base_sigma + params.horizon_factor * to_arrival
    probability = 1.0 - _normal_cdf(buffer / sigma)
    probability = min(1.0, max(0.0, probability))

    reasons: list[str] = []
    delay = inbound.predicted_arrival_utc - inbound.scheduled_arrival_utc
    delay_min = delay.total_seconds() / 60
    if delay_min >= 1:
        reasons.append(f"vol entrant estimé avec {delay_min:.0f} min de retard")
    if buffer < 0:
        reasons.append(
            f"marge prévue ({slack:.0f} min) inférieure au MCT ({connection.min_connect_minutes} min)"
        )
    else:
        reasons.append(
            f"réserve de {buffer:.0f} min au-delà du MCT ({connection.min_connect_minutes} min)"
        )
    if to_arrival > 0:
        reasons.append(f"arrivée dans {to_arrival:.0f} min : incertitude ±{sigma:.0f} min")

    return RiskAssessment(
        pnr_id=connection.pnr_id,
        connection_airport=connection.connection_airport,
        inbound_flight_id=inbound.flight_id,
        outbound_flight_id=outbound.flight_id,
        as_of_utc=as_of_utc,
        predicted_arrival_utc=inbound.predicted_arrival_utc,
        predicted_departure_utc=outbound.predicted_departure_utc,
        slack_minutes=round(slack, 1),
        min_connect_minutes=connection.min_connect_minutes,
        buffer_minutes=round(buffer, 1),
        minutes_to_arrival=round(to_arrival, 1),
        probability_missed=round(probability, 4),
        level=level_for(probability, params),
        reasons=tuple(reasons),
    )
