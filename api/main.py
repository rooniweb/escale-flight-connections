"""API FastAPI — jalon 0.

Sert le risque de correspondance manquée calculé par le modèle de référence
(``ml.baseline``) sur un scénario **synthétique** chargé en mémoire. Chaque
réponse porte ``data_origin`` pour qu'aucun résultat ne soit pris pour une
donnée réelle.

Lancer : ``uvicorn api.main:app --reload``
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from ml.baseline import MODEL_NAME, MODEL_VERSION, RiskAssessment, assess
from ml.connections import build_connection
from quality.contracts import FlightLeg, require_utc
from synthetic.passengers import Scenario, build_demo_scenario

LevelFilter = Literal["faible", "moyen", "eleve"]
_LEVEL_RANK = {"faible": 0, "moyen": 1, "eleve": 2}


class RiskOut(BaseModel):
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
    level: LevelFilter
    reasons: list[str]
    model: str
    model_version: str
    data_origin: str

    @classmethod
    def from_assessment(cls, a: RiskAssessment, data_origin: str) -> "RiskOut":
        return cls(**{**a.__dict__, "reasons": list(a.reasons), "data_origin": data_origin})


class AtRiskOut(BaseModel):
    scenario: str
    as_of_utc: datetime
    data_origin: str
    count: int
    items: list[RiskOut]


class ScoreIn(BaseModel):
    """Évaluation ponctuelle d'une paire de vols fournie par l'appelant."""

    pnr_id: str = Field(default="ADHOC", min_length=1)
    inbound: FlightLeg
    outbound: FlightLeg
    as_of_utc: datetime

    @field_validator("as_of_utc")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return require_utc(value)


def create_app(scenario: Scenario | None = None) -> FastAPI:
    scenario = scenario or build_demo_scenario()
    app = FastAPI(
        title="Escale API",
        version="0.1.0",
        description=(
            "Risque de correspondance manquée — jalon 0. "
            "Données entièrement synthétiques ; modèle de référence non calibré."
        ),
    )
    by_pnr = {c.pnr_id: c for c in scenario.connections}

    def _assess(pnr_id: str) -> RiskOut:
        c = by_pnr[pnr_id]
        a = assess(c, scenario.flights[c.inbound_flight_id], scenario.flights[c.outbound_flight_id], scenario.as_of_utc)
        return RiskOut.from_assessment(a, scenario.data_origin)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "scenario": scenario.name,
            "data_origin": scenario.data_origin,
            "as_of_utc": scenario.as_of_utc,
            "flights": len(scenario.flights),
            "connections": len(scenario.connections),
            "model": MODEL_NAME,
            "model_version": MODEL_VERSION,
        }

    @app.get("/connections/at-risk", response_model=AtRiskOut)
    def connections_at_risk(
        airport: str | None = Query(default=None, pattern=r"^[A-Z]{3}$"),
        min_level: LevelFilter = "moyen",
        limit: int = Query(default=50, ge=1, le=500),
    ) -> AtRiskOut:
        items = [
            _assess(pnr)
            for pnr, c in by_pnr.items()
            if airport is None or c.connection_airport == airport
        ]
        items = [i for i in items if _LEVEL_RANK[i.level] >= _LEVEL_RANK[min_level]]
        items.sort(key=lambda i: (-i.probability_missed, i.predicted_departure_utc, i.pnr_id))
        items = items[:limit]
        return AtRiskOut(
            scenario=scenario.name,
            as_of_utc=scenario.as_of_utc,
            data_origin=scenario.data_origin,
            count=len(items),
            items=items,
        )

    @app.get("/connections/{pnr_id}", response_model=RiskOut)
    def connection_risk(pnr_id: str) -> RiskOut:
        if pnr_id not in by_pnr:
            raise HTTPException(status_code=404, detail=f"correspondance inconnue : {pnr_id}")
        return _assess(pnr_id)

    @app.post("/risk/score", response_model=RiskOut)
    def score(body: ScoreIn) -> RiskOut:
        try:
            connection = build_connection(body.pnr_id, body.inbound, body.outbound)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        origin = "synthetic" if "synthetic" in {body.inbound.data_origin, body.outbound.data_origin} else body.inbound.data_origin
        a = assess(connection, body.inbound, body.outbound, body.as_of_utc)
        return RiskOut.from_assessment(a, origin)

    return app


app = create_app()
