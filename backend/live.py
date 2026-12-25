"""Live scores, fixtures, standings and odds from ESPN's public feed."""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from config import LEAGUES, team_name
from web import fetch as download, reason

HOST = "https://site.api.espn.com/apis"
_cache, _locks, _guard = {}, {}, threading.Lock()


def _cached(key, ttl, fetch):
    """Fetch at most once per ttl. If the feed is down, keep the last good answer and try again in a minute."""
    with _guard:
        lock = _locks.setdefault(key, threading.Lock())
    with lock:
        fresh_until, value = _cache.get(key, (0, None))
        if time.time() < fresh_until:
            return value
        try:
            value = fetch()
        except Exception as exc:
            print(f"[live] {' '.join(key)}: {reason(exc)}, trying again in a minute")
            ttl = min(ttl, 60)
        _cache[key] = (time.time() + ttl, value)
        return value


def _get(url):
    return download(url).json()


def minute_of(clock: str) -> int:
    """\"67'\" -> 67, \"90'+4'\" -> 94, \"45'+2'\" -> 45 (first-half added time)."""
    n = [int(x) for x in re.findall(r"\d+", clock or "")]
    if not n:
        return 0
    return n[0] + n[1] if len(n) > 1 and n[0] >= 90 else n[0]


def _decimal(american):
    try:
        v = float(str(american).replace("+", ""))
    except ValueError:
        return 2.0 if str(american).upper() == "EVEN" else None
    return None if v == 0 else round(1 + (v / 100 if v > 0 else 100 / -v), 2)


def _goals(o):
    """Over/under prices. Only half lines (2.5, 3.5): whole ones can refund, so they don't fit a slip."""
    total = o.get("total") or {}
    for when in ("close", "open"):
        over, under = ((total.get(k) or {}).get(when) or {} for k in ("over", "under"))
        line, other = (re.sub("[^0-9.]", "", str(q.get("line", ""))) for q in (over, under))
        price = {"over": _decimal(over.get("odds")), "under": _decimal(under.get("odds"))}
        if line == other and re.fullmatch(r"[0-6]\.5", line) and all(price.values()):
            sure = sum(1 / v for v in price.values())
            return {"line": float(line), "decimal": price,
                    "implied": {k: round(100 / v / sure, 1) for k, v in price.items()}}
    return None


def _odds(comp):
    for o in comp.get("odds") or []:
        line, price = (o or {}).get("moneyline") or {}, {}
        for side in ("home", "draw", "away"):
            quote = line.get(side) or {}
            price[side] = _decimal((quote.get("close") or {}).get("odds") or (quote.get("open") or {}).get("odds"))
        if all(price.values()):
            total = sum(1 / v for v in price.values())
            return {"provider": (o.get("provider") or {}).get("displayName", "Bookmaker"), "decimal": price,
                    "implied": {k: round(100 / v / total, 1) for k, v in price.items()}, "goals": _goals(o)}
    return None


def parse_event(event: dict, league: str, known=()) -> dict:
    comp = event["competitions"][0]
    side = {c["homeAway"]: c for c in comp["competitors"]}
    status, kind = comp["status"], comp["status"]["type"]
    reds = {k: sum(1 for d in comp.get("details") or [] if d.get("redCard")
                   and str((d.get("team") or {}).get("id")) == str(c["team"].get("id"))) for k, c in side.items()}
    state = kind.get("state", "pre")
    if state == "post" and not kind.get("completed"):
        state = "off"                                   # postponed or abandoned: never settle these
    return {
        "id": event.get("id"), "kickoff": event["date"],
        "home": team_name(side["home"]["team"]["displayName"], league, known),
        "away": team_name(side["away"]["team"]["displayName"], league, known),
        "state": state, "status": kind.get("shortDetail", ""), "minute": minute_of(status.get("displayClock", "")),
        "home_goals": int(side["home"].get("score") or 0), "away_goals": int(side["away"].get("score") or 0),
        "home_reds": reds["home"], "away_reds": reds["away"],
        "venue": (comp.get("venue") or {}).get("fullName", ""), "odds": _odds(comp),
    }


def matches(league: str, known=()) -> list:
    """Matches from two days ago to two weeks ahead, in kickoff order."""
    today, espn = datetime.now(timezone.utc).date(), LEAGUES[league]["espn"]

    def day(offset):
        d = f"{today + timedelta(days=offset):%Y%m%d}"
        url = f"{HOST}/site/v2/sports/soccer/{espn}/scoreboard?dates={d}"
        return _cached((league, d), 45 if offset in (-1, 0) else 1800, lambda: _get(url).get("events", [])) or []

    with ThreadPoolExecutor(8) as pool:
        days = list(pool.map(day, range(-2, 15)))
    found = {}
    for event in (e for d in days for e in d):
        try:
            m = parse_event(event, league, known)
            found[m["id"]] = m
        except (KeyError, ValueError, TypeError, IndexError):
            continue
    return sorted(found.values(), key=lambda m: m["kickoff"])


def parse_standings(payload: dict, league: str, known=()) -> list:
    rows = []
    for group in payload.get("children") or [payload]:
        for e in (group.get("standings") or {}).get("entries", []):
            s = {x.get("name"): x.get("value") for x in e.get("stats", [])}
            v = lambda k: int(s.get(k) or 0)
            rows.append({"position": v("rank"), "team": team_name(e["team"]["displayName"], league, known),
                         "played": v("gamesPlayed"), "wins": v("wins"), "draws": v("ties"), "losses": v("losses"),
                         "goals_for": v("pointsFor"), "goals_against": v("pointsAgainst"),
                         "goal_difference": v("pointDifferential"), "points": v("points")})
    return sorted(rows, key=lambda r: r["position"])


def standings(league: str, known=()) -> list:
    url = f"{HOST}/v2/sports/soccer/{LEAGUES[league]['espn']}/standings"
    rows = _cached((league, "table"), 600, lambda: parse_standings(_get(url), league, known)) or []
    return rows if len(rows) == LEAGUES[league]["teams"] else []
