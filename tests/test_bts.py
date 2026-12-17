"""Chargeur BTS On-Time → ``FlightLeg``.

Les lignes ci-dessous sont **inventées** pour les tests (transporteur fictif
``XX``) ; seules les colonnes reprennent le format BTS, avec des colonnes en
plus ignorées par le chargeur et la virgule finale des fichiers BTS.
"""

from datetime import date, datetime, timezone

import pytest

from ingestion.bts import BTS_COLUMNS, parse_bts_rows, read_bts_csv
from ml.connections import is_connection_missed

TIMEZONES = {
    "ATL": "America/New_York",
    "BHM": "America/Chicago",
    "ORD": "America/Chicago",
    "DEN": "America/Denver",
    "PHX": "America/Phoenix",
    "LAX": "America/Los_Angeles",
}

HEADER = ("Year", *BTS_COLUMNS, "DepTime", "ArrTime")


def row(date_="2026-01-15", number="101", origin="ATL", dest="ORD", dep="0800", arr="0915",
        dep_delay="0.00", arr_delay="0.00", cancelled="0.00", diverted="0.00", carrier="XX") -> dict:
    values = dict(zip(BTS_COLUMNS, (date_, carrier, number, origin, dest, dep, arr,
                                    dep_delay, arr_delay, cancelled, diverted)))
    return {"Year": date_[:4], **values, "DepTime": "", "ArrTime": ""}


def utc(day: int, h: int, m: int = 0, month: int = 1) -> datetime:
    return datetime(2026, month, day, h, m, tzinfo=timezone.utc)


def parse(*rows: dict, **kw):
    return parse_bts_rows(rows, TIMEZONES, **kw)


def test_local_times_are_converted_to_utc():
    result = parse(row(dep="0800", arr="0915", dep_delay="12.00", arr_delay="5.00"))
    assert result.quarantine == ()
    flight = result.flights[0]
    assert flight.leg.scheduled_departure_utc == utc(15, 13, 0)  # 08:00 EST
    assert flight.leg.scheduled_arrival_utc == utc(15, 15, 15)  # 09:15 CST
    assert flight.leg.data_origin == "bts"
    assert flight.leg.flight_id == "XX101-2026-01-15-ATL-ORD"
    assert flight.leg.estimated_arrival_utc is None


def test_actual_times_are_schedule_plus_delay():
    flight = parse(row(dep_delay="12.00", arr_delay="-4.00")).flights[0]
    assert flight.actual_departure_utc == utc(15, 13, 12)
    assert flight.actual_arrival_utc == utc(15, 15, 11)
    assert not flight.cancelled and not flight.diverted


def test_overnight_arrival_rolls_to_next_day():
    leg = parse(row(origin="LAX", dest="ATL", dep="2245", arr="0610")).flights[0].leg
    assert leg.scheduled_departure_utc == utc(16, 6, 45)  # 22:45 PST le 15
    assert leg.scheduled_arrival_utc == utc(16, 11, 10)  # 06:10 EST le 16


def test_short_westward_hop_can_land_the_previous_local_day():
    leg = parse(row(origin="ATL", dest="BHM", dep="0005", arr="2355")).flights[0].leg
    assert leg.scheduled_departure_utc == utc(15, 5, 5)
    assert leg.scheduled_arrival_utc == utc(15, 5, 55)  # 23:55 CST le 14


def test_2400_means_midnight_at_the_end_of_the_day():
    leg = parse(row(origin="ORD", dest="DEN", dep="2210", arr="2400")).flights[0].leg
    assert leg.scheduled_arrival_utc == utc(16, 7, 0)  # 00:00 MST le 16


def test_daylight_saving_time_is_applied_per_airport():
    leg = parse(row(date_="2026-07-15", origin="DEN", dest="PHX", dep="1000", arr="1045")).flights[0].leg
    assert leg.scheduled_departure_utc == utc(15, 16, 0, month=7)  # MDT, UTC−6
    assert leg.scheduled_arrival_utc == utc(15, 17, 45, month=7)  # Phoenix reste à UTC−7


def test_cancelled_and_diverted_flights_are_kept_without_actual_times():
    cancelled, diverted = parse(
        row(number="201", dep_delay="", arr_delay="", cancelled="1.00"),
        row(number="202", dep_delay="3.00", arr_delay="", diverted="1.00"),
    ).flights
    assert cancelled.cancelled and cancelled.actual_departure_utc is None
    assert cancelled.actual_arrival_utc is None
    assert diverted.diverted and diverted.actual_departure_utc == utc(15, 13, 3)
    assert diverted.actual_arrival_utc is None


def test_day_filter_skips_other_days_without_quarantine():
    result = parse(row(), row(date_="2026-01-16", number="102"), day=date(2026, 1, 15))
    assert [f.leg.flight_number for f in result.flights] == ["101"]
    assert result.quarantine == ()


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (row(origin="SJU"), "fuseau inconnu pour l'aéroport SJU"),
        (row(dep="2575"), "heure invalide"),
        (row(arr="9:15"), "heure invalide"),
        (row(date_="15/01/2026"), "date invalide"),
        (row(dest="ATL"), "origine et destination identiques"),
        (row(carrier="X"), "carrier"),
        (row(dep_delay="abc"), "nombre invalide"),
        (row(number=""), "champ manquant : Flight_Number_Reporting_Airline"),
        (row(dep_delay="0.00", arr_delay="-140.00"), "arrivée réelle antérieure"),
    ],
)
def test_invalid_rows_go_to_quarantine_with_a_reason(bad, reason):
    result = parse(row(number="100"), bad)
    assert len(result.flights) == 1
    (rejected,) = result.quarantine
    assert reason in rejected.reason
    assert rejected.line == 3  # en-tête = ligne 1
    assert rejected.row == bad


def test_missing_column_is_quarantined():
    incomplete = row()
    del incomplete["CRSArrTime"]
    (rejected,) = parse(incomplete).quarantine
    assert rejected.reason == "champ manquant : CRSArrTime"


def test_duplicate_flight_is_quarantined():
    result = parse(row(), row())
    assert len(result.flights) == 1
    assert "doublon de XX101-2026-01-15-ATL-ORD (ligne 2)" in result.quarantine[0].reason


def test_unknown_timezone_name_is_a_configuration_error():
    with pytest.raises(ValueError, match="fuseau IANA inconnu"):
        parse_bts_rows([], {"ATL": "Nowhere/City"})


def test_read_csv_file_in_bts_format(tmp_path):
    lines = [",".join(f'"{h}"' for h in HEADER) + ","]
    for r in (row(), row(number="102", origin="ORD", dest="DEN", dep="1100", arr="1230")):
        lines.append(",".join(f'"{r[h]}"' for h in HEADER) + ",")
    path = tmp_path / "bts.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = read_bts_csv(path, TIMEZONES)
    assert [f.leg.flight_id for f in result.flights] == [
        "XX101-2026-01-15-ATL-ORD",
        "XX102-2026-01-15-ORD-DEN",
    ]
    assert result.quarantine == ()


def test_actual_times_feed_the_missed_connection_target():
    inbound, outbound = parse(
        row(number="301", origin="ATL", dest="ORD", dep="0800", arr="0915", arr_delay="40.00"),
        row(number="302", origin="ORD", dest="DEN", dep="1015", arr="1145", dep_delay="5.00"),
    ).flights
    # Marge prévue 60 min ; marge réelle 10:20 − 09:55 = 25 min.
    assert not is_connection_missed(inbound.leg.scheduled_arrival_utc, outbound.leg.scheduled_departure_utc, 45)
    assert is_connection_missed(inbound.actual_arrival_utc, outbound.actual_departure_utc, 45)
