"""Three accumulators a day, 5 picks each, every pick above 60%. They are locked at the first kickoff."""

import json
import math
import threading
from datetime import timedelta
from functools import lru_cache

import numpy as np

from data import write_safely
from model import I, J, grids, outcome_probs
from picks import VOID, find_result, is_off, _now, _time

RULES = 3                                           # raise this when the rules change: slips not yet started are remade
SLIPS, PICKS = 3, 5                                 # 5 picks from 5 matches, so never more than 10 teams on a slip
SURE = 60                                           # our own chance for every pick must be above this
AIM, SHORTEST = 5.6, 1.1                            # total odds stay around 5 or below; under 1.10 a pick adds nothing
MOST_SAME, MOST_GOALS = 2, 2                        # per slip, so it stays a mix
GOALS = {"over", "under", "btts"}
DOUBLE = {"home_or_draw": ("home", "draw"), "away_or_draw": ("draw", "away"), "home_or_away": ("home", "away")}
LINES = (0.5, 1.5, 2.5, 3.5, 4.5, 5.5)


@lru_cache(maxsize=1)
def _pairs():
    """Scoreline grids for many pairs of expected goals, to find the pair a bookmaker's prices point to."""
    x = np.arange(0.2, 4.4, 0.05)
    h, a = (v.ravel() for v in np.meshgrid(x, x, indexing="ij"))
    m = grids(h, a)
    return outcome_probs(m)[:, [0, 2]], m


def _margin(chances, prices) -> float:
    """The power that turns the bookmaker's chances back into their prices. It adds little to near-certain picks."""
    low, high, target = 0.3, 1.0, sum(1 / v for v in prices)
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if sum(c ** mid for c in chances) > target else (low, mid)
    return high


def price_list(odds: dict, predict) -> dict:
    """{(market, line): (our chance, bookmaker's chance, odds, about)} for one match. The feed prices the result and
    one goals line. The rest ("about") is worked out from those prices."""
    price, fair, goals = odds["decimal"], odds["implied"], odds.get("goals")
    p = predict(goals["line"] if goals else 2.5)
    out = {(m, None): (p["outcome"][m], fair[k], price[k], False)
           for m, k in (("home_win", "home"), ("draw", "draw"), ("away_win", "away"))}
    for m, (x, y) in DOUBLE.items():
        out[m, None] = (p["double_chance"][m], round(fair[x] + fair[y], 1), round(1 / (1 / price[x] + 1 / price[y]), 2), True)
    if not goals:
        return out
    wins, m = _pairs()
    over = m[:, I + J > goals["line"]].sum(1)
    miss = ((wins - np.array([fair["home"], fair["away"]]) / 100) ** 2).sum(1) + (over - goals["implied"]["over"] / 100) ** 2
    grid = m[miss.argmin()]
    power = _margin([v / 100 for v in goals["implied"].values()], goals["decimal"].values())

    def about(ours, chance): return ours, round(100 * chance, 1), round(1 / chance ** power, 2), True

    for line in LINES:
        ours, theirs = predict(line)["goals"], float(grid[I + J > line].sum())
        out["over", line], out["under", line] = about(ours["over"], theirs), about(ours["under"], 1 - theirs)
    for k in ("over", "under"):
        out[k, goals["line"]] = (p["goals"][k], goals["implied"][k], goals["decimal"][k], False)
    out["btts", None] = about(p["btts"]["yes"], float(grid[(I > 0) & (J > 0)].sum()))
    return out


def first_picks(prices: dict, goals_line) -> list:
    """Our first predictions for a match, each followed by its safer versions:
    the result, then that side or a draw; the goals line, then an easier line; both to score, then over 1.5."""
    ours = lambda m, line=None: prices[m, line][0]
    result = max(("home_win", "draw", "away_win"), key=ours)
    cover = {"home_win": "home_or_draw", "away_win": "away_or_draw",
             "draw": max(("home_or_draw", "away_or_draw"), key=ours)}[result]
    chains = [[(result, None), (cover, None)], [("home_or_away", None)]]
    if goals_line:
        side = "over" if ours("over", goals_line) >= 50 else "under"
        step = -1 if side == "over" else 1
        chains.append([(side, goals_line + step * n) for n in range(4) if (side, goals_line + step * n) in prices])
        if ours("btts") >= 50:
            chains.append([("btts", None), ("over", 1.5)])
    return chains


def sure_picks(prices: dict, goals_line) -> list:
    """Every first prediction above 60%, or the first safer version of it that is. Returns [(pick, first pick)]."""
    found = {}
    for chain in first_picks(prices, goals_line):
        pick = next((k for k in chain if prices[k][0] > SURE), None)
        if pick and prices[pick][2] >= SHORTEST:
            found.setdefault(pick, chain[0])
    return list(found.items())


def legs_for(match: dict, league: str, predict) -> list:
    """The picks from one match that are good enough for a slip. predict(line) returns our prediction."""
    odds = match.get("odds")
    if not odds:
        return []
    prices, legs = price_list(odds, predict), []
    for (market, line), first in sure_picks(prices, (odds.get("goals") or {}).get("line")):
        ours, theirs, cost, about = prices[market, line]
        legs.append({"league": league, "id": match["id"], "home": match["home"], "away": match["away"],
                     "kickoff": match["kickoff"], "market": market, "line": line, "odds": cost, "about": about,
                     "ours": ours, "theirs": theirs, "result": None,
                     "first": None if first == (market, line) else
                     {"market": first[0], "line": first[1], "ours": prices[first][0]}})
    return legs


def _chance(leg) -> float:
    """Halfway between our chance and the bookmaker's, which was closest to what really happened."""
    return math.sqrt(leg["ours"] * leg["theirs"]) / 100


def _three(legs: list, uses: int):
    """Three slips of the safest picks, best slip first. A match can be on this many slips, with a different pick each time."""
    ranked, used, out = sorted(legs, key=_chance, reverse=True), [], []
    for _ in range(SLIPS):
        slip, total = [], 1.0
        for x in ranked:
            kinds = [c["market"] for c in slip]
            if (any(x["id"] == c["id"] for c in slip) or x in used or sum(x["id"] == c["id"] for c in used) >= uses
                    or kinds.count(x["market"]) >= MOST_SAME or total * x["odds"] > AIM
                    or (x["market"] in GOALS and sum(k in GOALS for k in kinds) >= MOST_GOALS)):
                continue
            slip.append(x)
            total *= x["odds"]
            if len(slip) == PICKS:
                break
        if len(slip) < PICKS:
            return None
        used += slip
        out.append(sorted(slip, key=lambda x: x["kickoff"]))
    return out


def build(legs: list):
    """(day, three slips) for the first day that has matches. A day with too few matches first lets a match be on
    two slips, then borrows from the next days."""
    days = sorted({x["kickoff"][:10] for x in legs})
    for last in days:
        pool = [x for x in legs if x["kickoff"][:10] <= last]
        for uses in (1, 2):
            slips = _three(pool, uses)
            if slips:
                return days[0], slips
    return None


def leg_result(leg: dict, h: int, a: int) -> dict:
    line = leg["line"] or 0
    won = {"home_win": h > a, "draw": h == a, "away_win": a > h, "home_or_draw": h >= a, "away_or_draw": a >= h,
           "home_or_away": h != a, "over": h + a > line, "under": h + a < line, "btts": h > 0 and a > 0}[leg["market"]]
    return {"score": f"{h}-{a}", "correct": won}


def status(legs: list) -> dict:
    """A void pick counts as odds of 1, the way bookmakers treat it."""
    results = [x["result"] for x in legs]
    live = [x for x in legs if not (x["result"] or {}).get("void")]
    lost = any(r and r.get("correct") is False for r in results)
    state = "lost" if lost else "open" if None in results else "won" if live else "void"
    return {"state": state, "odds": round(math.prod(x["odds"] for x in live), 2),
            "chance": round(100 * math.prod(_chance(x) for x in live), 1)}


def _started(item: dict) -> bool:
    return any(_time(x["kickoff"]) <= _now() for s in item["slips"] for x in s)


def _outdated(item: dict) -> bool:
    """Made under older rules, and nothing on it has kicked off, so it may still be replaced."""
    return item.get("rules", 1) < RULES and not _started(item)


class Slips:
    """Kept next to the picks: the same database, or a file when there is none."""

    def __init__(self, picks):
        self.lock, self.items = threading.Lock(), {}
        self.path = picks.path.with_name("slips.json")
        self.mongo = picks.mongo.database["slips"] if picks.mongo is not None else None
        if self.mongo is not None:
            self.items = {d["_id"]: d for d in self.mongo.find()}
        elif self.path.exists():
            self.items = json.loads(self.path.read_text("utf-8"))

    def _save(self, keys):
        if self.mongo is not None:
            for k in keys:
                self.mongo.replace_one({"_id": k}, self.items[k], upsert=True)
        elif keys:
            self.path.parent.mkdir(exist_ok=True)
            write_safely(self.path, json.dumps(self.items, indent=1))

    def ready(self) -> bool:
        """True while some slip set still has a match to come and none needs remaking."""
        with self.lock:
            return not any(map(_outdated, self.items.values())) and any(_time(x["kickoff"]) > _now() for d in self.items.values() for s in d["slips"] for x in s)

    def make(self, legs: list) -> bool:
        """Make the next day's slips unless that day already has them under the current rules."""
        with self.lock:
            legs = [x for x in legs if _time(x["kickoff"]) > _now() + timedelta(minutes=5)]
            if not legs:
                return False
            old = self.items.get(min(x["kickoff"] for x in legs)[:10])
            if old and not _outdated(old):
                return False
            made = build(legs)
            if not made:
                return False
            day, slips = made
            item = {"_id": day, "made_at": _now().isoformat(timespec="seconds"), "rules": RULES, "slips": slips}
            if self.mongo is not None:              # another copy of the app may have made them first: keep those
                self.mongo.delete_one({"_id": day, "rules": {"$not": {"$gte": RULES}}})
                self.mongo.update_one({"_id": day}, {"$setOnInsert": {k: item[k] for k in ("made_at", "rules", "slips")}}, upsert=True)
                item = self.mongo.find_one({"_id": day})
            self.items[day] = item
            if self.mongo is None:
                self._save([day])
            return True

    def settle(self, league: str, finished: list, off=()) -> int:
        changed = set()
        with self.lock:
            for day, d in self.items.items():
                for x in (x for s in d["slips"] for x in s if x["league"] == league):
                    if x["result"] and not x["result"].get("void"):
                        continue
                    m = find_result(x, finished)
                    if m:
                        x["result"] = leg_result(x, int(m["home_goals"]), int(m["away_goals"]))
                    elif not x["result"] and is_off(x, off):
                        x["result"] = dict(VOID)
                    else:
                        continue
                    changed.add(day)
            self._save(changed)
        return len(changed)

    def summary(self, limit=14) -> dict:
        with self.lock:
            days = [{"day": k, "made_at": d["made_at"], "slips": [
                {**status(s), "legs": [dict(x) for x in s]} for s in d["slips"]]} for k, d in sorted(self.items.items(), reverse=True)]
        done = [s for d in days for s in d["slips"] if s["state"] in ("won", "lost")]
        return {"won": sum(s["state"] == "won" for s in done), "settled": len(done), "days": days[:limit]}
