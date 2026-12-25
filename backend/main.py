"""Football prediction API. Start with: python main.py"""

import os
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from functools import lru_cache

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import analysis
import data
import live
from config import ADMIN_KEY, BASE, CORS_ORIGINS, DEFAULT_LEAGUE, HOST, LEAGUES, PORT, SYNC_HOURS
from model import load_model
from picks import Picks
from slips import Slips, legs_for
from teams import TEAMS


class State:
    model = None
    picks = None
    slips = None
    synced_at = None


state, sync_lock = State(), threading.Lock()


# ---------------------------------------------------------------- background work

def sync_and_refit() -> bool:
    """Pull new results and refit if anything changed. The old model keeps serving meanwhile."""
    with sync_lock:
        changed = [k for k in LEAGUES if data.sync(k)]
        if changed:
            state.model = load_model()
            simulate.cache_clear()
        state.synced_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return bool(changed)


def update_picks():
    """Save a pick for every match in the next three days, and settle the finished ones."""
    for league in state.model.df:
        try:
            update_league_picks(league)
        except Exception as exc:                    # one league's trouble must not stop the others
            print(f"[picks] {league}: {type(exc).__name__}: {exc}")


def update_league_picks(league: str):
    found = live.matches(league, known(league))
    state.picks.record(league, [(m, state.model.predict(league, m["home"], m["away"]))
                                for m in found if m["state"] == "pre" and picks_window(m)])
    df = state.model.df[league].tail(60)
    results = [{"home": r.home, "away": r.away, "home_goals": r.hg, "away_goals": r.ag,
                "kickoff": f"{r.date.date()}T15:00:00+00:00"} for r in df.itertuples()]
    finished, off = [m for m in found if m["state"] == "post"] + results, [m for m in found if m["state"] == "off"]
    state.picks.settle(league, finished, off)
    state.slips.settle(league, finished, off)


def make_slips():
    """Three 5-odds slips for the next day with matches. Does nothing if that day already has them."""
    legs = []
    for league in state.model.df:
        for m in live.matches(league, known(league)):
            if m["state"] == "pre":
                legs += legs_for(m, league, lambda line: state.model.predict(league, m["home"], m["away"], line))
    state.slips.make(legs)


def picks_window(m) -> bool:
    return m["kickoff"] <= time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() + 3 * 86400))


def worker():
    next_sync = 0.0
    while True:
        try:
            if time.time() >= next_sync:
                next_sync = time.time() + SYNC_HOURS * 3600
                sync_and_refit()
            update_picks()
            make_slips()
        except Exception as exc:
            print(f"[worker] {type(exc).__name__}: {exc}")
        time.sleep(600)


@asynccontextmanager
async def lifespan(_):
    state.model, state.picks = load_model(), Picks()
    state.slips = Slips(state.picks)
    threading.Thread(target=worker, daemon=True).start()
    yield


app = FastAPI(title="Machellix Predict", version="5.0", lifespan=lifespan)


# ---------------------------------------------------------------- limits

hits, hits_lock = defaultdict(deque), threading.Lock()
LIMITS = {"/api/feedback": (10, 3600)}              # everything else under /api: 120 a minute


def visitor(request: Request) -> str:
    # On Render, Cloudflare sets this header itself, so visitors can't fake it
    if os.getenv("RENDER"):
        return request.headers.get("cf-connecting-ip") or "unknown"
    return request.client.host if request.client else "unknown"


def too_many(who: str, path: str, now: float) -> bool:
    most, seconds = LIMITS.get(path, (120, 60))
    with hits_lock:
        if len(hits) > 5000:
            for k in [k for k, q in hits.items() if not q or q[-1] < now - 3600]:
                del hits[k]
        q = hits[(who, path if path in LIMITS else "")]
        while q and q[0] < now - seconds:
            q.popleft()
        if len(q) >= most:
            return True
        q.append(now)
        return False


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path != "/api/health" and too_many(visitor(request), path, time.time()):
        return JSONResponse({"detail": "Too many requests. Wait a minute and try again."}, 429)
    response = await call_next(request)
    if path == "/":
        response.headers["Cache-Control"] = "no-cache"      # testers always get the newest version
    return response


# Added last so it wraps everything: even an error reply must carry these headers or the browser hides it
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["GET", "POST"], allow_headers=["*"])


# ---------------------------------------------------------------- helpers

def check(league: str) -> str:
    if league not in state.model.df:
        raise HTTPException(404, f"Unknown league '{league}'. Choose from: {', '.join(state.model.df)}")
    return league


def known(league: str) -> tuple:
    return tuple(state.model.elo[league])


def table(league: str) -> list:
    return live.standings(league, known(league)) or state.model.table(league)


@lru_cache(maxsize=16)
def simulate(league: str) -> list:
    return state.model.simulate_season(league)


def full_prediction(league: str, home: str, away: str, line: float) -> dict:
    df = state.model.df[league]
    p = state.model.predict(league, home, away, line)
    hf, af = analysis.team_facts(df, home, "H"), analysis.team_facts(df, away, "A")
    h2h = analysis.head_to_head(df, home, away)
    fixture = next((m for m in live.matches(league, known(league))
                    if (m["home"], m["away"]) == (home, away) and m["state"] == "pre"), None)
    return {"league": league, "home": home, "away": away, "kickoff": fixture and fixture["kickoff"],
            "venue": fixture and fixture["venue"], "market": fixture and fixture["odds"], "live": None, **p,
            "teams": {"home": hf, "away": af}, "head_to_head": h2h,
            "analysis": analysis.preview(league, home, away, p, hf, af, h2h)}


# ---------------------------------------------------------------- routes

class Match(BaseModel):
    league: str = DEFAULT_LEAGUE
    home: str
    away: str
    line: float = Field(2.5, ge=0.5, le=6.5)


class Feedback(BaseModel):
    message: str = Field(min_length=3, max_length=2000)
    name: str = Field("", max_length=80)
    page: str = Field("", max_length=80)


class LiveMatch(Match):
    minute: int = Field(ge=0, le=130)
    home_goals: int = Field(ge=0, le=15)
    away_goals: int = Field(ge=0, le=15)
    home_reds: int = Field(0, ge=0, le=4)
    away_reds: int = Field(0, ge=0, le=4)


def check_match(m: Match):
    check(m.league)
    teams = set(known(m.league))
    for t in (m.home, m.away):
        if t not in teams:
            raise HTTPException(404, f"Unknown team '{t}'")
    if m.home == m.away:
        raise HTTPException(422, "Pick two different teams")


@app.get("/api/health")
def health():
    return {"status": "ok", "synced_at": state.synced_at,
            "storage": "mongodb" if state.picks.mongo is not None else "file",
            "results_to": {k: str(d["date"].max().date()) for k, d in state.model.df.items()}}


@app.get("/api/leagues")
def leagues():
    return [{"id": k, **{f: LEAGUES[k][f] for f in ("name", "country", "teams", "top", "releg")},
             "clubs": {t: {"name": TEAMS[t][0], "colours": TEAMS[t][1:]} for t in known(k) if t in TEAMS}}
            for k in state.model.df]


@app.get("/api/slips")
def get_slips():
    """The daily 5-odds slips, newest first. Made on the spot if the server has only just woken up."""
    if not state.slips.ready():
        make_slips()
    return state.slips.summary()


@app.get("/api/{league}/table")
def get_table(league: str):
    return table(check(league))


@app.get("/api/{league}/matches")
def get_matches(league: str):
    """Recent, live and upcoming matches. Live and upcoming ones carry a short prediction."""
    out = []
    for m in live.matches(check(league), known(league)):
        if m["state"] in ("pre", "in"):
            p = (state.model.predict(league, m["home"], m["away"]) if m["state"] == "pre" else
                 state.model.predict_live(league, m["home"], m["away"], m["minute"], m["home_goals"],
                                          m["away_goals"], home_reds=m["home_reds"], away_reds=m["away_reds"]))
            m = {**m, "prediction": {k: p[k] for k in ("outcome", "pick", "confidence", "predicted_score")}}
        out.append(m)
    return out


@app.get("/api/{league}/season")
def get_season(league: str):
    df = state.model.df[check(league)]
    return {"season": df["season"].iloc[-1], "results_to": str(df["date"].max().date()), "teams": simulate(league)}


@app.get("/api/{league}/record")
def get_record(league: str, limit: int = Query(30, ge=1, le=200)):
    perf = state.model.performance
    return {"live": state.picks.summary(check(league), limit), "backtest": perf.get(league), "all_leagues": perf["all"]}


@app.post("/api/predict")
def predict(m: Match):
    check_match(m)
    return full_prediction(m.league, m.home, m.away, m.line)


@app.post("/api/predict-live")
def predict_live(m: LiveMatch):
    check_match(m)
    base = full_prediction(m.league, m.home, m.away, m.line)
    p = state.model.predict_live(m.league, m.home, m.away, m.minute, m.home_goals, m.away_goals, m.line,
                                 m.home_reds, m.away_reds)
    return {**base, **p, "market": None,
            "live": m.model_dump(include={"minute", "home_goals", "away_goals", "home_reds", "away_reds"}),
            "analysis": analysis.live_comment(m.league, m.home, m.away, p, m.minute, m.home_goals, m.away_goals)}


@app.post("/api/feedback", status_code=201)
def send_feedback(f: Feedback):
    state.picks.save_feedback(f.model_dump())
    return {"saved": True}


@app.post("/api/admin/refresh")
def refresh(x_admin_key: str = Header("")):
    if not ADMIN_KEY or not secrets.compare_digest(x_admin_key.encode(), ADMIN_KEY.encode()):
        raise HTTPException(403, "Set ADMIN_KEY in backend/.env and send it as X-Admin-Key")
    return {"new_results": sync_and_refit()}


dist = BASE.parent / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="site")

if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
