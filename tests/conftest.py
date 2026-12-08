from datetime import datetime, timezone

import pytest

from quality.contracts import FlightLeg


def utc(h: int, m: int = 0) -> datetime:
    return datetime(2026, 1, 15, h, m, tzinfo=timezone.utc)


def make_leg(flight_id: str, origin: str, destination: str, dep: datetime, arr: datetime, **kw) -> FlightLeg:
    return FlightLeg(
        flight_id=flight_id,
        carrier="XX",
        flight_number=kw.pop("flight_number", "1"),
        origin=origin,
        destination=destination,
        scheduled_departure_utc=dep,
        scheduled_arrival_utc=arr,
        data_origin="synthetic",
        **kw,
    )


@pytest.fixture
def inbound() -> FlightLeg:
    return make_leg("IN", "YYZ", "YUL", utc(9, 0), utc(10, 15), arrival_terminal="A")


@pytest.fixture
def outbound_domestic() -> FlightLeg:
    return make_leg("OUT", "YUL", "YQB", utc(11, 30), utc(12, 20), departure_terminal="A")
