"""Run with: pip install pytest httpx && pytest"""

from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import data
import live
import main
from config import team_name
from model import load_model
from picks import Picks, _escaped


@pytest.fixture(scope="module")
def model():
    return load_model()


def fd_rows(**extra):
    row = {"Date": "26/12/2026", "HomeTeam": "Hull", "AwayTeam": "Liverpool", "FTHG": 2, "FTAG": 1, "HTHG": 1,
           "HTAG": 0, "HS": 9, "AS": 14, "HST": 4, "AST": 5, "HC": 3, "AC": 7, "HR": 0, "AR": 0, "AvgH": 4.5}
    return pd.DataFrame([{**row, **extra}])


def event(state="pre", completed=False, home="Hull City", away="Liverpool", hg=0, ag=0, hours=5, clock="0'", details=()):
    when = datetime.now(timezone.utc) + timedelta(hours=hours)
    team = lambda i, n, where, s: {"homeAway": where, "score": str(s), "team": {"id": i, "displayName": n}}
    return {"id": "1", "date": when.strftime("%Y-%m-%dT%H:%MZ"), "competitions": [{
        "competitors": [team("10", home, "home", hg), team("20", away, "away", ag)], "details": list(details),
        "status": {"displayClock": clock, "type": {"state": state, "completed": completed, "shortDetail": ""}},
        "odds": [{"provider": {"displayName": "DraftKings"}, "moneyline": {
            "home": {"close": {"odds": "+350"}}, "draw": {"close": {"odds": "+280"}}, "away": {"close": {"odds": "-140"}}}}]}]}


def test_sync_keeps_the_season_and_both_years_fixtures():
    old = data.parse_results(fd_rows(Date="26/12/2025"), 2025, "epl")
    new = data.parse_results(fd_rows(), 2026, "epl")
    both = data.merge_results(old, new)
    assert list(both["season"]) == ["2025/26", "2026/27"]
    assert both["date"].iloc[1] == pd.Timestamp("2026-12-26")


def test_merge_never_loses_stored_values():
    old = data.parse_results(fd_rows(), 2026, "epl")
    new = data.parse_results(fd_rows(AvgH=None, FTHG=3), 2026, "epl")
    row = data.merge_results(old, new).iloc[0]
    assert row["odds_h"] == 4.5 and row["hg"] == 3


@pytest.mark.parametrize("league,feed,ours", [
    ("epl", "Hull City", "Hull"), ("epl", "Coventry City", "Coventry"), ("epl", "AFC Bournemouth", "Bournemouth"),
    ("laliga", "Alavés", "Alaves"), ("laliga", "Málaga", "Malaga"), ("bundesliga", "SV Elversberg", "Elversberg"),
    ("bundesliga", "Borussia Mönchengladbach", "M'gladbach"), ("ligue1", "Paris FC", "Paris FC"),
    ("ligue1", "Paris Saint-Germain", "Paris SG"), ("seriea", "Internazionale", "Inter")])
def test_team_names(model, league, feed, ours):
    assert team_name(feed, league, tuple(model.elo[league])) == ours


def test_markets_agree_with_each_other(model):
    p = model.predict("epl", "Arsenal", "Chelsea")
    o = p["outcome"]
    assert abs(sum(o.values()) - 100) < 0.05
    assert abs(p["double_chance"]["home_or_draw"] - o["home_win"] - o["draw"]) < 0.11
    h, a = map(int, p["predicted_score"].split("-"))
    assert p["pick"] == ("home_win" if h > a else "away_win" if a > h else "draw")


def test_live_follows_the_score(model):
    late = model.predict_live("epl", "Brentford", "Arsenal", 89, 3, 0)
    assert late["outcome"]["home_win"] > 99 and late["goals"]["over"] == 100
    level = model.predict_live("epl", "Brentford", "Arsenal", 89, 0, 0)
    assert level["pick"] == "draw"
    red = model.predict_live("epl", "Brentford", "Arsenal", 30, 0, 0, home_reds=1)
    even = model.predict_live("epl", "Brentford", "Arsenal", 30, 0, 0)
    assert red["outcome"]["home_win"] < even["outcome"]["home_win"]


def test_ratings_ignore_the_future(model):
    from model import GOALS, Ratings
    df, cut = model.df["epl"], pd.Timestamp("2025-01-01")
    changed = df.copy()
    changed.loc[changed["date"] >= cut, ["hg", "ag"]] = 9
    assert Ratings(df, cut, **GOALS).goals("Arsenal", "Chelsea") == Ratings(changed, cut, **GOALS).goals("Arsenal", "Chelsea")


def test_season_chances_add_up(model):
    rows = model.simulate_season("epl", runs=500)
    assert len(rows) == 20
    assert abs(sum(r["title"] for r in rows) - 100) < 1.5
    assert abs(sum(r["relegation"] for r in rows) - 300) < 1.5


def test_clock():
    assert [live.minute_of(c) for c in ("67'", "90'+4'", "45'+2'", "")] == [67, 94, 45, 0]


def test_event_parsing():
    m = live.parse_event(event("in", hg=1, clock="50'", details=[{"redCard": True, "team": {"id": "20"}}]), "epl")
    assert (m["home"], m["minute"], m["home_goals"], m["away_reds"]) == ("Hull", 50, 1, 1)
    assert m["odds"]["decimal"]["home"] == 4.5 and 99.7 < sum(m["odds"]["implied"].values()) < 100.3
    assert live.parse_event(event("post", completed=False), "epl")["state"] == "off"


def test_picks_lock_and_settle(tmp_path, model):
    picks = Picks(uri="", path=tmp_path / "p.json")
    p = model.predict("epl", "Hull", "Liverpool")
    m = live.parse_event(event(), "epl")
    picks.record("epl", [(m, p)])
    started = live.parse_event(event(hours=-1), "epl")
    picks.record("epl", [({**started, "id": "2"}, p)])
    assert len(picks.items) == 1                                    # nothing saved after kickoff
    assert picks.settle("epl", [live.parse_event(event("post", True, hg=0, ag=1), "epl")]) == 1
    again = Picks(uri="", path=tmp_path / "p.json").summary("epl")
    assert again["settled"] == 1 and again["outcome_accuracy"] == 100.0


def test_api(model, tmp_path, monkeypatch):
    main.state.model, main.state.picks = model, Picks(uri="", path=tmp_path / "p.json")
    monkeypatch.setattr(live, "matches", lambda league, known=(): [live.parse_event(event(), league, known)])
    monkeypatch.setattr(live, "standings", lambda league, known=(): [])
    c = TestClient(main.app)                                        # no "with": background worker stays off
    for path in ("health", "leagues", "epl/table", "epl/matches", "epl/season", "epl/record"):
        assert c.get(f"/api/{path}").status_code == 200, path
    body = {"home": "Hull", "away": "Liverpool"}
    r = c.post("/api/predict", json=body).json()
    assert r["market"]["provider"] == "DraftKings" and r["analysis"]["text"]
    r = c.post("/api/predict-live", json={**body, "minute": 80, "home_goals": 2, "away_goals": 0})
    assert r.json()["pick"] == "home_win"
    assert c.post("/api/predict", json={"home": "Hull", "away": "Nobody"}).status_code == 404
    assert c.get("/api/nope/table").status_code == 404
    assert c.post("/api/admin/refresh").status_code == 403


def test_mongo_password_with_symbols():
    assert _escaped("mongodb+srv://me:p@ss@host.net/?a=b") == "mongodb+srv://me:p%40ss@host.net/?a=b"
    assert _escaped("mongodb+srv://me:p%40ss@host.net/") == "mongodb+srv://me:p%40ss@host.net/"
    assert _escaped("mongodb://localhost:27017") == "mongodb://localhost:27017"


def test_every_current_team_has_a_name_and_colours(model):
    from teams import TEAMS
    assert not [t for league in model.df for t in model.teams(league) if t not in TEAMS]


def test_save_survives_a_brief_windows_lock(tmp_path, monkeypatch):
    real, calls = data.os.replace, []

    def flaky(a, b):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("in use")
        return real(a, b)

    monkeypatch.setattr(data.os, "replace", flaky)
    monkeypatch.setattr(data.time, "sleep", lambda s: None)
    data.write_safely(tmp_path / "x.json", "ok")
    assert (tmp_path / "x.json").read_text() == "ok"


def test_feedback_and_limits(model, tmp_path):
    main.state.model, main.state.picks = model, Picks(uri="", path=tmp_path / "p.json")
    main.hits.clear()
    c = TestClient(main.app)
    assert c.post("/api/feedback", json={"message": "Nice, Kofi"}).status_code == 201
    assert "Nice, Kofi" in (tmp_path / "feedback.json").read_text("utf-8")
    assert c.post("/api/feedback", json={"message": ""}).status_code == 422
    codes = [c.post("/api/feedback", json={"message": "again"}).status_code for _ in range(12)]
    assert codes[0] == 201 and codes[-1] == 429
    blocked = c.post("/api/feedback", json={"message": "again"}, headers={"Origin": "http://localhost:3000"})
    assert blocked.status_code == 429 and blocked.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert c.get("/api/health").status_code == 200
    main.hits.clear()
