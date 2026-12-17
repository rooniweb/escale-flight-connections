"""Enveloppe commune des messages : ``event_id`` déterministe du contenu métier."""

import hashlib
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from ingestion.bts import parse_bts_rows
from ingestion.envelope import Envelope, build_envelope, canonical_json, event_id_of
from tests.test_bts import TIMEZONES, row

INGESTED = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def wrap(payload, **kw):
    return build_envelope(
        payload,
        source=kw.pop("source", "bts"),
        schema_version=kw.pop("schema_version", 1),
        ingested_at=kw.pop("ingested_at", INGESTED),
    )


def test_event_id_is_the_sha256_of_the_canonical_json():
    payload = {"b": 1, "a": "Montréal", "c": [True, None, 2.5]}
    expected = '{"a":"Montréal","b":1,"c":[true,null,2.5]}'
    assert canonical_json(payload) == expected
    assert event_id_of(payload) == hashlib.sha256(expected.encode("utf-8")).hexdigest()


def test_key_order_does_not_change_the_event_id():
    assert event_id_of({"a": 1, "b": {"x": 1, "y": 2}}) == event_id_of({"b": {"y": 2, "x": 1}, "a": 1})


def test_ingestion_time_and_source_do_not_change_the_event_id():
    first = wrap({"flight": "XX101"})
    again = wrap({"flight": "XX101"}, source="replay", ingested_at=INGESTED + timedelta(hours=3))
    assert first.event_id == again.event_id


def test_any_change_in_the_business_content_changes_the_event_id():
    departure = datetime(2026, 1, 15, 13, 0, tzinfo=timezone.utc)
    assert event_id_of({"dep": departure}) != event_id_of({"dep": departure + timedelta(minutes=1)})
    assert event_id_of({"n": 1}) != event_id_of({"n": "1"})


def test_times_are_canonical_utc_and_must_be_utc():
    same_instant = (
        datetime(2026, 1, 15, 13, 0, tzinfo=timezone.utc),
        datetime(2026, 1, 15, 13, 0, tzinfo=ZoneInfo("UTC")),
    )
    assert {canonical_json({"t": t}) for t in same_instant} == {'{"t":"2026-01-15T13:00:00Z"}'}
    assert canonical_json({"d": date(2026, 1, 15)}) == '{"d":"2026-01-15"}'
    with pytest.raises(ValueError, match="UTC"):
        event_id_of({"t": datetime(2026, 1, 15, 13, 0)})
    with pytest.raises(ValueError, match="UTC"):
        event_id_of({"t": datetime(2026, 1, 15, 8, 0, tzinfo=ZoneInfo("America/New_York"))})


def test_unsupported_values_are_refused():
    with pytest.raises(TypeError, match="set"):
        event_id_of({"codes": {"ATL", "ORD"}})
    with pytest.raises(TypeError, match="clés"):
        event_id_of({1: "x"})
    with pytest.raises(ValueError):
        event_id_of({"delay": float("nan")})


def test_a_flight_leg_and_its_json_form_have_the_same_event_id():
    leg = parse_bts_rows([row()], TIMEZONES).flights[0].leg
    assert event_id_of(leg) == event_id_of(leg.model_dump(mode="json"))
    assert wrap(leg).payload == leg.model_dump(mode="json")


def test_envelope_survives_a_json_round_trip():
    leg = parse_bts_rows([row()], TIMEZONES).flights[0].leg
    message = wrap(leg)
    assert Envelope.model_validate_json(message.model_dump_json()) == message


def test_tampered_payload_is_rejected():
    message = wrap({"flight": "XX101"})
    with pytest.raises(ValidationError, match="event_id ne correspond pas"):
        Envelope(**{**message.model_dump(), "payload": {"flight": "XX102"}})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ingested_at", datetime(2026, 1, 15, 12, 0)),
        ("schema_version", 0),
        ("source", "BTS"),
        ("event_id", "abc"),
    ],
)
def test_invalid_envelope_fields_are_rejected(field, value):
    message = wrap({"flight": "XX101"})
    with pytest.raises(ValidationError, match=field):
        Envelope(**{**message.model_dump(), field: value})


def test_two_replays_of_the_same_bts_day_give_the_same_event_ids():
    rows = [row(), row(number="102", origin="ORD", dest="DEN", dep="1100", arr="1230")]

    def replay(at: datetime) -> list[str]:
        legs = [flight.leg for flight in parse_bts_rows(rows, TIMEZONES).flights]
        return [wrap(leg, ingested_at=at).event_id for leg in legs]

    first, second = replay(INGESTED), replay(INGESTED + timedelta(days=1))
    assert first == second
    assert len(set(first + second)) == len(rows)  # dédoublonnage par event_id : zéro doublon
