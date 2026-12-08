import pytest

from ml.connections import (
    MctRule,
    MctTable,
    build_connection,
    connection_type,
    DEMO_AIRPORTS,
    is_connection_missed,
    min_connect_minutes,
    slack_minutes,
)
from tests.conftest import make_leg, utc

TABLE = MctTable(rules={"YUL": MctRule(domestic=45, international=70, terminal_change_extra=15)})


def test_domestic_connection_same_terminal(inbound, outbound_domestic):
    assert connection_type(inbound, outbound_domestic, DEMO_AIRPORTS) == "domestic"
    assert min_connect_minutes(inbound, outbound_domestic, TABLE) == 45


def test_international_connection_with_terminal_change(inbound):
    out = make_leg("OUT", "YUL", "CDG", utc(12), utc(19), departure_terminal="B")
    assert min_connect_minutes(inbound, out, TABLE) == 70 + 15


def test_unknown_airport_uses_default_rule():
    a = make_leg("IN", "YQB", "YYZ", utc(9), utc(10))
    b = make_leg("OUT", "YYZ", "YVR", utc(11), utc(16))
    assert min_connect_minutes(a, b, TABLE) == TABLE.default.domestic


def test_airport_missing_from_reference_is_explicit_error(inbound):
    out = make_leg("OUT", "YUL", "NRT", utc(12), utc(20))
    with pytest.raises(ValueError, match="NRT"):
        min_connect_minutes(inbound, out, TABLE)


def test_disconnected_flights_are_rejected(inbound):
    out = make_leg("OUT", "YYZ", "YVR", utc(12), utc(17))
    with pytest.raises(ValueError, match="non connectés"):
        min_connect_minutes(inbound, out, TABLE)


def test_slack_uses_estimates_when_available():
    a = make_leg("IN", "YYZ", "YUL", utc(9), utc(10), estimated_arrival_utc=utc(10, 30))
    b = make_leg("OUT", "YUL", "YQB", utc(11), utc(12), estimated_departure_utc=utc(11, 10))
    assert slack_minutes(a, b) == 40


@pytest.mark.parametrize("dep_minute, missed", [(44, True), (45, False), (50, False)])
def test_missed_label_is_strictly_below_mct(dep_minute, missed):
    assert is_connection_missed(utc(10), utc(10, dep_minute), 45) is missed


def test_build_connection(inbound, outbound_domestic):
    c = build_connection("SYN-1", inbound, outbound_domestic, TABLE)
    assert (c.connection_airport, c.min_connect_minutes) == ("YUL", 45)
