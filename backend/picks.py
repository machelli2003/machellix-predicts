"""The track record. Picks can change until kickoff, then they are locked and settled from the real score."""

import json
import threading
from datetime import datetime, timezone
from urllib.parse import quote_plus, unquote

from config import CACHE_DIR, MONGODB_URI
from data import write_safely

PATH = CACHE_DIR.parent / "data" / "picks.json"


def _now(): return datetime.now(timezone.utc)


def _time(s): return datetime.fromisoformat(s.replace("Z", "+00:00"))


def _escaped(uri: str) -> str:
    """Allow a raw '@' or other special character in the password."""
    scheme, _, rest = uri.partition("://")
    login, at, host = rest.rpartition("@")
    user, colon, password = login.partition(":")
    return f"{scheme}://{user}{colon}{quote_plus(unquote(password))}{at}{host}"


VOID = {"void": True}


def find_result(x: dict, finished: list):
    """The finished match for a saved pick: same teams, within three days of its kickoff."""
    for m in finished:
        if (m["home"], m["away"]) == (x["home"], x["away"]) and \
                abs((_time(m["kickoff"]) - _time(x["kickoff"])).total_seconds()) <= 3 * 86400:
            return m
    return None


def is_off(x: dict, off) -> bool:
    """Postponed or abandoned, or ten days old with no result anywhere. A later real result still replaces it."""
    return find_result(x, off) is not None or (_now() - _time(x["kickoff"])).total_seconds() > 10 * 86400


class Picks:
    def __init__(self, uri=MONGODB_URI, path=PATH):
        self.path, self.lock, self.mongo, self.items = path, threading.Lock(), None, {}
        if uri:
            try:
                from pymongo import MongoClient
                self.mongo = MongoClient(_escaped(uri), serverSelectionTimeoutMS=5000)["football_predictions"]["picks"]
                self.items = {d["_id"]: d for d in self.mongo.find()}
            except Exception as exc:
                self.mongo = None
                print(f"[picks] MongoDB unavailable, using a local file ({type(exc).__name__})")
        if self.mongo is None and path.exists():
            self.items = json.loads(path.read_text("utf-8"))

    def _write(self, changed: list):
        if self.mongo is not None:
            for k in changed:
                self.mongo.replace_one({"_id": k}, self.items[k], upsert=True)
        elif changed:
            self.path.parent.mkdir(exist_ok=True)
            write_safely(self.path, json.dumps(self.items, indent=1))

    def save_feedback(self, note: dict):
        note = {**note, "sent_at": _now().isoformat(timespec="seconds")}
        if self.mongo is not None:
            self.mongo.database["feedback"].insert_one(note)
            return
        path = self.path.with_name("feedback.json")
        with self.lock:
            notes = json.loads(path.read_text("utf-8")) if path.exists() else []
            write_safely(path, json.dumps([*notes, note], indent=1, ensure_ascii=False))

    def record(self, league: str, predictions: list):
        """predictions: (match, prediction) pairs. Matches that have kicked off are skipped."""
        changed = []
        with self.lock:
            for match, p in predictions:
                if match["state"] != "pre" or _time(match["kickoff"]) <= _now():
                    continue
                key = f"{league}-{match['id']}"
                changed.append(key)
                self.items[key] = {
                    "_id": key, "league": league, "home": match["home"], "away": match["away"],
                    "kickoff": match["kickoff"], "made_at": _now().isoformat(timespec="seconds"),
                    "outcome": p["outcome"], "pick": p["pick"], "confidence": p["confidence"],
                    "predicted_score": p["predicted_score"], "over_2_5": p["goals"]["overs"]["2.5"],
                    "btts": p["btts"]["yes"], "result": None}
            self._write(changed)

    def settle(self, league: str, finished: list, off=()):
        """finished: dicts with home, away, home_goals, away_goals and kickoff. off: called-off matches."""
        changed = []
        with self.lock:
            for key, x in self.items.items():
                if x["league"] != league or (x["result"] and not x["result"].get("void")):
                    continue
                m = find_result(x, finished)
                if m:
                    h, a = int(m["home_goals"]), int(m["away_goals"])
                    actual = "home_win" if h > a else "away_win" if a > h else "draw"
                    x["result"] = {"score": f"{h}-{a}", "outcome": actual, "correct": actual == x["pick"],
                                   "over_correct": (x["over_2_5"] > 50) == (h + a > 2),
                                   "btts_correct": (x["btts"] > 50) == (h > 0 and a > 0),
                                   "score_correct": x["predicted_score"] == f"{h}-{a}"}
                    changed.append(key)
                elif not x["result"] and is_off(x, off):
                    x["result"] = dict(VOID)
                    changed.append(key)
            self._write(changed)
        return len(changed)

    def summary(self, league: str, limit=30) -> dict:
        with self.lock:
            mine = [x for x in self.items.values() if x["league"] == league]
        done = [x["result"] for x in mine if x["result"] and not x["result"].get("void")]
        void = sum(1 for x in mine if x["result"] and x["result"].get("void"))

        def rate(k): return round(100 * sum(r[k] for r in done) / len(done), 1) if done else None

        locked = [x for x in mine if x["result"] or _time(x["kickoff"]) <= _now()]
        return {"settled": len(done), "pending": len(mine) - len(done) - void, "void": void,
                "outcome_accuracy": rate("correct"),
                "over_2_5_accuracy": rate("over_correct"), "btts_accuracy": rate("btts_correct"),
                "exact_scores": sum(r["score_correct"] for r in done),
                "recent": sorted(locked, key=lambda x: x["kickoff"], reverse=True)[:limit]}
