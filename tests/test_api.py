import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from synthetic.passengers import build_demo_scenario

LEVEL_RANK = {"faible": 0, "moyen": 1, "eleve": 2}


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app(build_demo_scenario()))


def test_health_declares_synthetic_data(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["data_origin"] == "synthetic"
    assert body["connections"] > 0


def test_at_risk_is_sorted_and_filtered(client):
    body = client.get("/connections/at-risk", params={"min_level": "moyen", "airport": "YUL"}).json()
    probs = [i["probability_missed"] for i in body["items"]]
    assert probs == sorted(probs, reverse=True)
    assert all(LEVEL_RANK[i["level"]] >= 1 for i in body["items"])
    assert all(i["data_origin"] == "synthetic" for i in body["items"])
    assert body["count"] == len(body["items"])


def test_at_risk_limit_and_unknown_airport(client):
    assert client.get("/connections/at-risk", params={"limit": 3, "min_level": "faible"}).json()["count"] == 3
    assert client.get("/connections/at-risk", params={"airport": "YYZ"}).json()["count"] == 0
    assert client.get("/connections/at-risk", params={"airport": "yul"}).status_code == 422


def test_connection_detail_and_404(client):
    pnr = client.get("/connections/at-risk", params={"min_level": "faible", "limit": 1}).json()["items"][0]["pnr_id"]
    detail = client.get(f"/connections/{pnr}").json()
    assert detail["pnr_id"] == pnr and detail["reasons"]
    assert client.get("/connections/SYN-99999").status_code == 404


def _leg(fid, o, d, dep, arr, **kw):
    return {"flight_id": fid, "carrier": "XX", "flight_number": "1", "origin": o, "destination": d,
            "scheduled_departure_utc": dep, "scheduled_arrival_utc": arr, "data_origin": "synthetic", **kw}


def test_score_endpoint():
    client = TestClient(create_app(build_demo_scenario(passengers=10)))
    body = {
        "inbound": _leg("IN", "YYZ", "YUL", "2026-01-15T09:00:00Z", "2026-01-15T10:15:00Z",
                        estimated_arrival_utc="2026-01-15T11:15:00Z"),
        "outbound": _leg("OUT", "YUL", "YQB", "2026-01-15T11:30:00Z", "2026-01-15T12:20:00Z"),
        "as_of_utc": "2026-01-15T10:00:00Z",
    }
    r = client.post("/risk/score", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["level"] == "eleve" and r.json()["min_connect_minutes"] == 45


def test_score_rejects_disconnected_or_naive(client):
    body = {
        "inbound": _leg("IN", "YYZ", "YUL", "2026-01-15T09:00:00Z", "2026-01-15T10:15:00Z"),
        "outbound": _leg("OUT", "YOW", "YQB", "2026-01-15T11:30:00Z", "2026-01-15T12:20:00Z"),
        "as_of_utc": "2026-01-15T10:00:00Z",
    }
    assert client.post("/risk/score", json=body).status_code == 422
    body["outbound"]["origin"] = "YUL"
    body["as_of_utc"] = "2026-01-15T10:00:00"
    assert client.post("/risk/score", json=body).status_code == 422
