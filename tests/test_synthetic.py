from ml.connections import min_connect_minutes
from synthetic.flights import CARRIER, HUB, DelayProfile, generate_hub_day
from synthetic.passengers import MAX_SCHEDULED_SLACK_MINUTES, build_demo_scenario, generate_itineraries


def test_generator_is_deterministic():
    assert generate_hub_day(seed=1) == generate_hub_day(seed=1)
    assert generate_hub_day(seed=1) != generate_hub_day(seed=2)


def test_all_flights_are_flagged_synthetic_and_fictitious_carrier():
    legs = generate_hub_day()
    assert legs and all(l.data_origin == "synthetic" and l.carrier == CARRIER for l in legs)
    assert len({l.flight_id for l in legs}) == len(legs)
    assert all(HUB in (l.origin, l.destination) for l in legs)


def test_disruption_increases_average_delay():
    def mean_delay(d):
        legs = [l for l in generate_hub_day(profile=DelayProfile(disruption=d)) if l.destination == HUB]
        return sum((l.predicted_arrival_utc - l.scheduled_arrival_utc).total_seconds() for l in legs) / len(legs)
    assert mean_delay(3.0) > mean_delay(1.0)


def test_itineraries_are_legal_connections_at_booking():
    legs = generate_hub_day()
    by_id = {l.flight_id: l for l in legs}
    itins = generate_itineraries(legs, count=100)
    assert len(itins) == 100
    assert len({i.pnr_id for i in itins}) == 100
    for itin in itins:
        a, b = (by_id[f] for f in itin.flight_ids)
        slack = (b.scheduled_departure_utc - a.scheduled_arrival_utc).total_seconds() / 60
        assert min_connect_minutes(a, b) <= slack <= MAX_SCHEDULED_SLACK_MINUTES
        assert b.destination != a.origin


def test_scenario_keeps_only_connections_not_yet_departed():
    s = build_demo_scenario()
    assert s.data_origin == "synthetic" and s.connections
    for c in s.connections:
        assert s.flights[c.outbound_flight_id].predicted_departure_utc > s.as_of_utc
