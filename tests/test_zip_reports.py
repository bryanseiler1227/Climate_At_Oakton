"""Regression checks for the location, downloadable analysis, and local account flow."""
import json
import shutil
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd
import pytest

from climate_report import analysis, data, location, r_analysis, stations


def test_mount_baldy_uses_census_point(monkeypatch):
    # The postal service returned a coastal coordinate for the mountain ZIP.
    def postal_response(*args, **kwargs):
        return json.dumps({"post code": "91759", "places": [
            {"place name": "Mt Baldy", "state abbreviation": "CA",
             "latitude": "33.7866", "longitude": "-118.2987"}]})

    monkeypatch.setattr(location, "fetch", postal_response)
    site = location.lookup_zip("91759")
    assert site.lat == pytest.approx(34.263699)
    assert site.lon == pytest.approx(-117.699574)
    assert "02108" in location.zip_points()


def test_reject_different_station():
    with pytest.raises(ValueError, match="station"):
        data.parse_api("STATION,DATE,TMAX,TMIN\nUSW1,2025-01-01,50,40\n", "USW2")
    with pytest.raises(ValueError, match="station"):
        data.parse_mirror("USW1,20250101,TMAX,120,,,W,2400\n", True, "USW2")


@pytest.mark.skipif(not shutil.which("Rscript"), reason="R is optional for the Python CLI")
def test_downloaded_r_matches_oakton(tmp_path):
    df = pd.read_csv(Path(__file__).parent / "data/ohare_temperature_1975_2025.csv.gz", parse_dates=["DATE"])
    df = df.assign(PRCP=np.nan, SNOW=np.nan)
    site = location.Site("Des Plaines, IL (60016)", 42.05, -87.89)
    station = stations.Candidate("USW00094846", "Chicago O'Hare", 41.96, -87.93, 7)
    r = r_analysis.run(df, 1975, 2025, site, station, tmp_path)
    original = analysis.run(df, 1975, 2025)
    for name in ("annual", "recent", "cold", "heat", "frost_free"):
        result = getattr(r, name)
        reference = getattr(original, name)
        assert result.slope == pytest.approx(reference.slope)
        assert result.p == pytest.approx(reference.p)
    for name, season in r.seasons.items():
        np.testing.assert_allclose(season.series, original.seasons[name].series)
    assert r.precip is None and r.snow is None
    assert "USW00094846" in (tmp_path / "climate_analysis.R").read_text()


def test_direct_connection_and_session_boundaries(monkeypatch, tmp_path):
    pytest.importorskip("flask")
    jwt = pytest.importorskip("jwt")
    from cryptography.hazmat.primitives.asymmetric import rsa
    from climate_report import chat_account as chat
    import web_app

    monkeypatch.setattr(chat.ChatGPT, "status", lambda self: "signed out")
    app = web_app.create_app(local=True, storage=tmp_path)
    client, other = app.test_client(), app.test_client()
    base = "http://127.0.0.1:8000"
    response = client.get("/api/account/connect", base_url=base)
    query = parse_qs(urlparse(response.location).query)
    assert query["client_id"] == ["dynamic_agent_client"]
    assert query["redirect_uri"] == [base + "/auth/callback"]
    assert query["code_challenge_method"] == ["S256"]
    callback = "/auth/callback?code=test&client_id=oaiapp_test&state=" + query["state"][0]
    assert "failed" in other.get(callback, base_url=base).location
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = dict(iss=chat.ISSUER, sub="visitor", aud="oaiapp_test", nonce=query["nonce"][0], exp=time.time() + 300)
    token = jwt.encode(claims, private, algorithm="RS256")
    monkeypatch.setattr(chat.KEYS, "get_signing_key_from_jwt", lambda token: SimpleNamespace(key=private.public_key()))
    monkeypatch.setattr(chat.Accounts, "exchange", lambda self, **kw: dict(
        id_token=token, access_token="test-only", scope=chat.PLAN, expires=time.time() + 600))
    assert client.get(callback, base_url=base).location == "/"
    assert "failed" in client.get(callback, base_url=base).location
    assert b"Linked ChatGPT" in client.get("/", base_url=base).data
    assert b"Linked ChatGPT" not in other.get("/", base_url=base).data
    assert client.post("/reports", base_url=base, json={"zip": "60016", "mode": "codex"}).status_code == 403
    assert client.post("/api/account/disconnect", base_url=base, headers={"Origin": base}).status_code == 302
    assert b"Linked ChatGPT" not in client.get("/", base_url=base).data


def test_web_job_is_private_and_uses_the_chosen_zip(tmp_path, monkeypatch):
    pytest.importorskip("flask")
    pytest.importorskip("jwt")
    import web_app

    def generate(job, out, provider, progress):
        assert provider is None
        out.mkdir()
        script = out / "climate_analysis.R"
        script.write_text(job.postal_code)
        return {"zip": job.postal_code}, {"script": script}

    monkeypatch.setattr(web_app, "generate_report", generate)
    app = web_app.create_app(local=True, storage=tmp_path)
    client, other = app.test_client(), app.test_client()
    base = "http://127.0.0.1:8000"
    for postal_code in ("02108", "91759"):
        result = client.post("/reports", base_url=base, headers={"Origin": base}, json={"zip": postal_code})
        assert result.status_code == 202
        route = "/reports/" + result.json["id"]
        for attempt in range(100):
            status = client.get(route, base_url=base).json
            if status["state"] == "ready":
                break
            time.sleep(.01)
        assert status["facts"]["zip"] == postal_code
        path = status["downloads"]["script"]
        assert client.get(path, base_url=base).data.decode() == postal_code
        assert other.get(route, base_url=base).status_code == 404
        assert other.get(path, base_url=base).status_code == 404
    assert client.get("/source.zip", base_url=base).status_code == 404
