from datetime import datetime

import pytest
from pydantic import ValidationError

from quality.contracts import Itinerary
from tests.conftest import make_leg, utc


def test_valid_leg_predicted_times_fall_back_to_schedule():
    leg = make_leg("F1", "YYZ", "YUL", utc(9), utc(10))
    assert leg.predicted_arrival_utc == utc(10)
    assert leg.predicted_departure_utc == utc(9)


def test_estimated_arrival_overrides_schedule():
    leg = make_leg("F1", "YYZ", "YUL", utc(9), utc(10), estimated_arrival_utc=utc(10, 40))
    assert leg.predicted_arrival_utc == utc(10, 40)


def test_arrival_before_departure_is_rejected():
    with pytest.raises(ValidationError, match="arrivée prévue"):
        make_leg("F1", "YYZ", "YUL", utc(10), utc(9))


def test_same_origin_and_destination_is_rejected():
    with pytest.raises(ValidationError, match="identiques"):
        make_leg("F1", "YUL", "YUL", utc(9), utc(10))


def test_naive_timestamp_is_rejected():
    with pytest.raises(ValidationError, match="UTC"):
        make_leg("F1", "YYZ", "YUL", datetime(2026, 1, 15, 9), utc(10))


@pytest.mark.parametrize("code", ["yul", "YU", "CYUL"])
def test_airport_code_must_be_iata(code):
    with pytest.raises(ValidationError):
        make_leg("F1", code, "YYZ", utc(9), utc(10))


def test_itinerary_needs_two_flights_and_is_synthetic():
    with pytest.raises(ValidationError):
        Itinerary(pnr_id="SYN-1", passenger_count=1, flight_ids=("A",))
    assert Itinerary(pnr_id="SYN-1", passenger_count=1, flight_ids=("A", "B")).data_origin == "synthetic"
