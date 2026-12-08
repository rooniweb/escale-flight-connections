from datetime import timedelta

import pytest

from ml.baseline import BaselineParams, assess, level_for
from ml.connections import build_connection
from tests.conftest import make_leg, utc


def _case(inbound_delay_min: int, as_of_h: int = 10, as_of_m: int = 0):
    a = make_leg("IN", "YYZ", "YUL", utc(9), utc(10, 15),
                 estimated_arrival_utc=utc(10, 15) + timedelta(minutes=inbound_delay_min))
    b = make_leg("OUT", "YUL", "YQB", utc(11, 30), utc(12, 20))
    c = build_connection("SYN-1", a, b)
    return assess(c, a, b, utc(as_of_h, as_of_m))


def test_probability_increases_with_inbound_delay():
    probs = [_case(d).probability_missed for d in (0, 20, 40, 60, 90)]
    assert probs == sorted(probs)
    assert probs[0] < 0.2 and probs[-1] > 0.5


def test_zero_buffer_gives_one_half():
    # marge 75 min, MCT 45 → retard de 30 min = réserve nulle
    assert _case(30).probability_missed == pytest.approx(0.5)


def test_longer_horizon_pulls_probability_toward_one_half():
    early, late = _case(0, as_of_h=7), _case(0, as_of_h=10, as_of_m=10)
    assert early.minutes_to_arrival > late.minutes_to_arrival
    assert 0.5 > early.probability_missed > late.probability_missed


def test_assessment_explains_itself():
    r = _case(60)
    assert r.level == "eleve"
    assert any("retard" in reason for reason in r.reasons)
    assert any("inférieure au MCT" in reason for reason in r.reasons)
    assert r.slack_minutes == 15 and r.buffer_minutes == -30


def test_already_arrived_has_no_horizon():
    assert _case(0, as_of_h=11).minutes_to_arrival == 0


@pytest.mark.parametrize("p, level", [(0.0, "faible"), (0.19, "faible"), (0.2, "moyen"), (0.5, "eleve")])
def test_levels(p, level):
    assert level_for(p, BaselineParams()) == level


def test_mismatched_flights_rejected():
    a = make_leg("IN", "YYZ", "YUL", utc(9), utc(10))
    b = make_leg("OUT", "YUL", "YQB", utc(11), utc(12))
    c = build_connection("SYN-1", a, b)
    with pytest.raises(ValueError):
        assess(c, b, a, utc(9))
