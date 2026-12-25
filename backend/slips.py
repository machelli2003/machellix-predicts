"""Three accumulators a day, each worth about 5 odds. Once made they are never changed."""

import json
import math
import threading
from datetime import timedelta

from data import write_safely
from picks import VOID, find_result, is_off, _now, _time

SLIPS, LOW, HIGH = 3, 4.5, 5.6
MOST_LEGS = 5                                       # 5 matches, so never more than 10 teams on a slip
LEG_LOW, LEG_HIGH = 1.2, 3.0                        # price allowed per pick
AGREE = (50, 45, 0)                                 # chance both we and the bookmaker must give it, best first


def legs_for(match: dict, league: str, predict) -> list:
    """Every pick we can price for one match: our chance next to the bookmaker's, at the bookmaker's odds.
    predict(line) returns our prediction. Draws are left out: they are never the likeliest result here."""
    odds = match.get("odds")
    if not odds:
        return []
    goals = odds.get("goals")
    p = predict(goals["line"] if goals else 2.5)
    found = [(f"{side}_win", None, odds["decimal"][side], p["outcome"][f"{side}_win"], odds["implied"][side])
             for side in ("home", "away")]
    if goals:
        found += [(k, goals["line"], goals["decimal"][k], p["goals"][k], goals["implied"][k]) for k in ("over", "under")]
    return [{"league": league, "id": match["id"], "home": match["home"], "away": match["away"],
             "kickoff": match["kickoff"], "market": market, "line": line, "odds": price, "ours": ours,
             "theirs": theirs, "result": None}
            for market, line, price, ours, theirs in found if LEG_LOW <= price <= LEG_HIGH and ours > 0]


def _worth(leg) -> float:
    """Halfway between our chance and the bookmaker's, times the price. Following only our own number
    did worse on past seasons: where we disagree with the bookmaker, the bookmaker is right more often."""
    return (math.log(leg["ours"] / 100) + math.log(leg["theirs"] / 100)) / 2 + math.log(leg["odds"])


def _best_slip(legs: list, used: set):
    """The most worthwhile set of picks from different matches that multiplies to about 5."""
    legs = sorted((x for x in legs if x["id"] not in used), key=_worth, reverse=True)[:18]
    best, top = None, -math.inf

    def add(start, chosen, total, worth):
        nonlocal best, top
        if total >= LOW and worth > top:
            best, top = chosen, worth
        if len(chosen) == MOST_LEGS:
            return
        for i in range(start, len(legs)):
            x = legs[i]
            if total * x["odds"] <= HIGH and all(x["id"] != c["id"] for c in chosen):
                add(i + 1, [*chosen, x], total * x["odds"], worth + _worth(x))

    add(0, [], 1.0, 0.0)
    return best


def _three(legs: list):
    used, out = set(), []
    for _ in range(SLIPS):
        slip = _best_slip(legs, used)
        if not slip:
            return None
        used |= {x["id"] for x in slip}
        out.append(sorted(slip, key=lambda x: x["kickoff"]))
    return out


def build(legs: list):
    """(day, three slips) for the first day that has matches. No match is used twice. A day with
    too few good picks borrows from the next days; only if two weeks can't fill three slips do weaker picks get in."""
    days = sorted({x["kickoff"][:10] for x in legs})
    for least in AGREE:
        for last in days:
            slips = _three([x for x in legs if x["kickoff"][:10] <= last and min(x["ours"], x["theirs"]) >= least])
            if slips:
                return days[0], slips
    return None


def leg_result(leg: dict, h: int, a: int) -> dict:
    won = {"home_win": h > a, "away_win": a > h, "over": leg["line"] is not None and h + a > leg["line"],
           "under": leg["line"] is not None and h + a < leg["line"]}[leg["market"]]
    return {"score": f"{h}-{a}", "correct": won}


def status(legs: list) -> dict:
    """A void pick counts as odds of 1, the way bookmakers treat it."""
    results = [x["result"] for x in legs]
    live = [x for x in legs if not (x["result"] or {}).get("void")]
    lost = any(r and r.get("correct") is False for r in results)
    state = "lost" if lost else "open" if None in results else "won" if live else "void"
    return {"state": state, "odds": round(math.prod(x["odds"] for x in live), 2)}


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
        """True while some slip set still has a match to come."""
        with self.lock:
            return any(_time(x["kickoff"]) > _now() for d in self.items.values() for s in d["slips"] for x in s)

    def make(self, legs: list) -> bool:
        """Make the next day's slips unless that day already has them."""
        with self.lock:
            legs = [x for x in legs if _time(x["kickoff"]) > _now() + timedelta(minutes=5)]
            if not legs or min(x["kickoff"] for x in legs)[:10] in self.items:
                return False
            made = build(legs)
            if not made:
                return False
            day, slips = made
            item = {"_id": day, "made_at": _now().isoformat(timespec="seconds"), "slips": slips}
            if self.mongo is not None:              # another copy of the app may have made them first: keep those
                self.mongo.update_one({"_id": day}, {"$setOnInsert": {k: item[k] for k in ("made_at", "slips")}}, upsert=True)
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
