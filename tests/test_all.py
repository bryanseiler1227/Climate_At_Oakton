"""Checks against the published Oakton numbers, plus cases the Oakton data never exercised."""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from climate_report import analysis, data, figures, llm, location, narrative, providers, report, stations  # noqa: E402

OAKTON = location.Site("Oakton College", 42.0636, -87.8664, "Oakton College, Des Plaines, Illinois")
OHARE = stations.Candidate("USW00094846", "CHICAGO OHARE INTL AP", 41.9602, -87.9316, 7.9,
                           "Chicago O'Hare International Airport", "international airport", 1946, 2026)


@pytest.fixture(scope="module")
def ohare():
    df = pd.read_csv(ROOT / "tests/data/ohare_temperature_1975_2025.csv.gz", parse_dates=["DATE"])
    return df.assign(PRCP=np.nan, SNOW=np.nan)


@pytest.fixture(scope="module")
def res(ohare):
    return analysis.run(ohare, 1975, 2025)


def ctx(res, site=OAKTON, station=OHARE, **k):
    return narrative.Context(site, station, res, "Test Author", **k)


def fake(start=1975, end=2025, warm=0.0, base=50.0, swing=25.0, seed=1, precip=True):
    d = pd.date_range(f"{start - 1}-12-01", f"{end}-12-31")
    rng = np.random.default_rng(seed)
    mean = base - swing * np.cos(2 * np.pi * (d.dayofyear - 20) / 365.25) + warm * (d.year - start) + rng.normal(0, 7, len(d))
    df = pd.DataFrame({"DATE": d, "TMAX": np.round(mean + 9), "TMIN": np.round(mean - 9)})
    df["PRCP"] = np.where(rng.random(len(d)) < 0.3, rng.exponential(0.35, len(d)).round(2), 0.0) if precip else np.nan
    df["SNOW"] = np.where(df.TMAX < 34, df.PRCP * 8, 0.0) if precip else np.nan
    return df


# ---- the published paper ----

def close(t, slope, r2, p=None, at2025=None, at2050=None):
    assert t.slope == pytest.approx(slope, abs=0.0006)
    assert t.r2 == pytest.approx(r2, abs=0.006)
    if p is not None:
        assert t.p == pytest.approx(p, abs=0.0006)
    if at2025:
        assert t.at(2025) == pytest.approx(at2025, abs=0.06)
    if at2050:
        assert t.at(2050) == pytest.approx(at2050, abs=0.06)


def test_paper_average_and_projection(res):
    close(res.annual, 0.077, 0.34, None, 52.3, 54.2)
    close(res.recent, 0.126, 0.26, None, 52.8, 55.96)


def test_paper_frost_free(res):
    close(res.frost_free, 0.622, 0.385, None, 257.7, 273.3)


def test_paper_deciles(res):
    want = {10: 0.083, 20: 0.071, 30: 0.077, 90: 0.009}
    for d, s in want.items():
        assert res.deciles[d].slope == pytest.approx(s, abs=0.0006)
    assert [round(res.deciles[d].p, 3) for d in (40, 50, 90)] == [0.166, 0.318, 0.653]


def test_paper_seasons(res):
    for name, slope, p2050 in [("Spring", 0.053, 51.63), ("Summer", 0.061, 75.41), ("Fall", 0.086, 57.35)]:
        assert res.seasons[name].slope == pytest.approx(slope, abs=0.0006)
        assert float(res.seasons[name].at(2050)) == pytest.approx(p2050, abs=0.02)


def test_paper_thresholds_stop_at_2024(res):
    """The published cold and heat thresholds used YEAR < 2025, so they leave 2025 out."""
    close(analysis.trend(res.cold.series.loc[:2024]), 0.187, 0.22, None, 13.25, 17.92)
    close(analysis.trend(res.heat.series.loc[:2024]), 0.002, 0.0002, 0.923)


def test_loess_matches_reference(res):
    ref = pytest.importorskip("skmisc.loess")
    s = res.annual.series
    m = ref.loess(s.index.values.astype(float), s.values, span=0.75, degree=2, surface="direct", statistics="exact")
    m.fit()
    p = m.predict(s.index.values.astype(float), stderror=True)
    fit, lo, hi = analysis.loess(s, band=True)
    assert np.allclose(fit, p.values, atol=1e-6)
    ci = p.confidence(0.05)
    assert np.allclose(lo, ci.lower, atol=1e-3) and np.allclose(hi, ci.upper, atol=1e-3)


# ---- data rules ----

def test_api_quality_flags():
    df = data.parse_api('"STATION","DATE","TMAX","TMAX_ATTRIBUTES","TMIN","TMIN_ATTRIBUTES"\n'
                        '"X","2024-01-01","35",",,W,2400","28",",,W,2400"\n"X","2024-01-02","99",",X,W,2400","20",",,W,2400"\n')
    assert df.TMAX.tolist()[0] == 35 and np.isnan(df.TMAX[1]) and df.TMIN[1] == 20 and df.PRCP.isna().all()


def test_mirror_units():
    df = data.parse_mirror("ID,DATE,ELEMENT,DATA_VALUE,M_FLAG,Q_FLAG,S_FLAG,OBS_TIME\n"
                           "US1,20240101,TMAX,17,,,W,2400\nUS1,20240101,TMIN,0,,,W,2400\n"
                           "US1,20240101,PRCP,254,,,W,2400\nUS1,20240102,TMAX,900,,X,W,2400\nUS1,20240102,TMIN,-11,,,W,\n", True)
    assert df.TMAX[0] == 35 and df.TMIN[0] == 32 and df.PRCP[0] == 1.0 and np.isnan(df.TMAX[1]) and df.TMIN[1] == 30


def test_gappy_station_rejected():
    df = fake()
    assert data.reliability(df, ["TMAX", "TMIN"], 1975, 2025)[0]
    df.loc[df.DATE.dt.year.between(1980, 1990) & (df.DATE.dt.month == 1), "TMIN"] = np.nan
    assert not data.reliability(df, ["TMAX", "TMIN"], 1975, 2025)[0]


# ---- station order ----

def gh(rows):
    return pd.DataFrame(rows, columns=["id", "name", "lat", "lon", "first", "last"])


def ap(rows):
    return pd.DataFrame(rows, columns=["name", "latitude_deg", "longitude_deg", "intl"]).assign(type="x")


def test_international_first_then_outward():
    site = location.Site("X", 40, -90)
    g = gh([("USC1", "TOWN", 40.05, -90, 1900, 2026), ("USW2", "REGIONAL AP", 40.2, -90, 1950, 2026),
            ("USW3", "BIG INTL AP", 40.5, -90, 1950, 2026), ("USW4", "FAR INTL AP", 40.9, -90, 1950, 2026)])
    a = ap([("Regional Airport", 40.2, -90, False), ("Big International Airport", 40.5, -90, True),
            ("Far International Airport", 40.9, -90, True)])
    order = [c.station_id for c in stations.find(site, 1975, 2025, g, a).candidates]
    assert order == ["USW3", "USW2", "USW4", "USC1"]
    g.loc[g.id == "USW3", "first"] = 1998
    s = stations.find(site, 1975, 2025, g, a)
    assert s.candidates[0].station_id == "USW2" and "1998" in s.log[0]


def test_fixed_width_parsers():
    st = stations.parse_stations("USW00094846  41.9603  -87.9317  204.8 IL CHICAGO OHARE INTL AP                  72530\n")
    inv = stations.parse_inventory("USW00094846  41.9603  -87.9317 TMAX 1946 2026\nUSW00094846  41.9603  -87.9317 TMIN 1950 2025\n"
                                   "USW00000001  41.9603  -87.9317 TMAX 1946 2026\n")
    assert st.iloc[0].lat == 41.9603 and st.iloc[0].lon == -87.9317 and st.iloc[0]["name"] == "CHICAGO OHARE INTL AP"
    assert inv.values.tolist() == [["USW00094846", 1950, 2025]]


# ---- wording follows the statistics ----

CASES = {"warming": dict(warm=0.08), "cooling": dict(warm=-0.08), "flat": dict(warm=0.0),
         "tropical": dict(warm=0.05, base=80, swing=3), "short": dict(warm=0.05, start=1995),
         "no_precip": dict(warm=0.05, precip=False)}


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("south", [False, True])
def test_report_builds(case, south, tmp_path):
    k = dict(CASES[case])
    df = fake(**k)
    r = analysis.run(df, k.get("start", 1975), 2025, south)
    c = ctx(r, location.Site("Test Woods", -35 if south else 40, -90))
    blocks = narrative.build(c)
    figs = figures.make_all(r, c.name, OHARE.label, tmp_path / "f") if not south else None
    text = narrative.plain(blocks)
    assert not re.search(r"\bnan\b|\bNone\b(?! of)|\binf\b", text) and "Oakton" not in text.replace("Climate at Oakton College", "")
    keys = [b[1] for b in blocks if b[0] == "fig"]
    if figs:
        assert set(keys) <= set(figs)
        report.write_docx(blocks, figs, c, tmp_path / "r.docx")
    if case == "cooling":
        assert "significant cooling trend" in text and "warming cold season" not in text and "heightened attention" not in text
    if case == "tropical":
        assert "Freezing temperatures are rare" in text and "frost" not in keys
    if case == "no_precip":
        assert "too incomplete to test" in text and "precip" not in keys
    if case == "short":
        assert "30-year" in text and "50-year" not in text


def test_southern_seasons():
    m = analysis.seasonal_means(fake(), 1975, 2025, southern=True)
    assert m["Summer"].mean() < m["Winter"].mean()      # fake() is a northern climate, so the labels swap


# ---- the language model's leash ----

def reply(content, stop="end_turn"):
    return NS(content=content, stop_reason=stop)


def text(s):
    return NS(type="text", text=s)


def sections(rec, url="https://example.gov/oak"):
    return json.dumps({"site_context": "A forest.", "implications": "Plan ahead.",
                       "recommendations": [{"topic": "Trees", "text": rec}],
                       "species": [{"common_name": "bur oak", "scientific_name": "Quercus macrocarpa", "claim": "grows here", "source_url": url}]})


class Client:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.messages = NS(create=self.create)

    def create(self, **k):
        self.calls.append(k)
        return self.replies.pop(0)


HIT = NS(type="web_search_tool_result", content=[NS(url="https://example.gov/oak", title="Oaks")])
NOTES = text("Bur oak grows here https://example.gov/oak on 120 acres.")


PAGE = "Bur oak is common in this preserve. " * 30


def write(res, client, page=PAGE):
    return llm.write_sections(ctx(res), providers.Claude(client), say=lambda *_: None, opener=lambda url: page)


def test_llm_rejects_invented_numbers_then_accepts(res):
    cl = Client(reply([HIT], "pause_turn"), reply([NOTES]), reply([text(sections("*Quercus macrocarpa* will lose 47.3% of its range."))]),
                reply([text(sections("*Quercus macrocarpa* covers 120 acres."))]))
    out = write(res, cl)
    assert out["problems"] == [] and "120 acres" in out["recommendations"][0]["text"]
    assert "47.3" in cl.calls[3]["messages"][0]["content"]
    assert out["sources"] == [{"url": "https://example.gov/oak", "title": "Oaks"}]
    body = narrative.plain(narrative.build(ctx(res, llm=out)))
    assert "should be reviewed" in body and "drafted by Claude (Anthropic)" in body


def test_llm_unsourced_species_is_reported(res, tmp_path):
    bad = reply([text(sections("Watch *Quercus macrocarpa*.", "https://made-up.example/"))])
    out = write(res, Client(reply([HIT, NOTES]), bad, bad))
    assert len(out["problems"]) == 1
    report.write_checklist(ctx(res), out, None, tmp_path / "c.md")
    assert "made-up.example" in (tmp_path / "c.md").read_text()


@pytest.mark.parametrize("page,problems,unread", [(None, 1, 0), ("Nothing about trees. " * 40, 1, 0), ("", 0, 1), (PAGE, 0, 0)])
def test_cited_pages_are_opened(res, page, problems, unread):
    good = reply([text(sections("Watch *Quercus macrocarpa*."))])
    out = write(res, Client(reply([HIT, NOTES]), good, good), page)
    assert (len(out["problems"]), len(out["unread"])) == (problems, unread)


def test_llm_refusal_raises(res):
    with pytest.raises(providers.LLMError):
        write(res, Client(reply([HIT, NOTES]), reply([], "refusal")))


# ---- ChatGPT sign-in, against a stand-in for the codex command ----

FAKE_CODEX = r"""#!{python}
import json, os, sys
from pathlib import Path
home, a = Path({home!r}), sys.argv[1:]
state = home / "state"
if a == ["login", "status"]:
    s = state.read_text() if state.exists() else ""
    print("Logged in using " + s if s else "Not logged in", file=sys.stderr); sys.exit(0 if s else 1)
if a == ["login"]:
    state.write_text("ChatGPT"); sys.exit()
if a[:2] == ["exec", "--help"]:
    print("--output-schema --ephemeral --ignore-user-config --ignore-rules --web-search"); sys.exit()
if a == ["features", "list"]:
    print("shell_tool  stable  true\napps  stable  true"); sys.exit()
prompt = sys.stdin.read()
with open(home / "log", "a") as f:
    f.write(json.dumps(dict(args=a, keys=[k for k in os.environ if k.endswith("API_KEY")])) + "\n")
if (home / "limit").exists():
    print(json.dumps(dict(type="turn.failed", error=dict(message="You've hit your usage limit.")))); sys.exit(1)
schema = json.loads(Path(a[a.index("--output-schema") + 1]).read_text())
answer = {research!r} if "notes" in schema["properties"] else {sections!r}
Path(a[a.index("-o") + 1]).write_text(answer)
"""


@pytest.fixture
def codex(tmp_path, monkeypatch):
    if sys.platform == "win32":
        pytest.skip("the stand-in is a Unix script")
    research = json.dumps({"notes": "Bur oak https://example.gov/oak", "sources": [{"title": "Oaks", "url": "https://example.gov/oak"}]})
    f = tmp_path / "codex"
    f.write_text(FAKE_CODEX.format(python=sys.executable, home=str(tmp_path), research=research,
                                   sections=sections("Watch *Quercus macrocarpa*.")).replace("\r", ""))
    f.chmod(0o755)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    return providers.ChatGPT(str(f)), tmp_path


def test_chatgpt_sign_in_and_write(res, codex):
    gpt, home = codex
    assert gpt.status() == "signed out"
    with pytest.raises(providers.LLMError, match="signed in"):
        gpt.ask("x", obj_schema())
    assert gpt.sign_in() and gpt.status() == "chatgpt"
    out = llm.write_sections(ctx(res), gpt, say=lambda *_: None, opener=lambda url: PAGE)
    calls = [json.loads(x) for x in (home / "log").read_text().splitlines()]
    assert out["problems"] == [] and [c["args"][c["args"].index("--web-search") + 1] for c in calls] == ["live", "disabled"]
    assert all(c["keys"] == [] and "shell_tool" in c["args"] and "read-only" in c["args"] for c in calls)
    assert "drafted by ChatGPT (OpenAI)" in narrative.plain(narrative.build(ctx(res, llm=out)))


def test_api_key_login_is_not_mistaken_for_chatgpt(codex):
    gpt, home = codex
    (home / "state").write_text("an API key - sk-***")
    assert gpt.status() == "other"


def test_usage_limit_is_explained(codex):
    gpt, home = codex
    gpt.sign_in()
    (home / "limit").touch()
    with pytest.raises(providers.LLMError, match="usage limit"):
        gpt.ask("x", obj_schema())


def obj_schema():
    return providers.obj(names=providers.TEXT)
