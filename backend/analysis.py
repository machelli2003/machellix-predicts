"""Writes the match preview. Every sentence is built from real results or the model's own numbers."""

import hashlib

import numpy as np
import pandas as pd

import data
from teams import show


def _whole(x) -> int:
    """Round halves up, so the text always matches the percentages on the page."""
    return int(x + 0.5)


def _plural(n: int, word: str) -> str:
    irregular = {"loss": "losses"}
    return f"{n or 'no'} {word if n == 1 else irregular.get(word, word + 's')}"


def _record(wins: int, draws: int, losses: int) -> str:
    return f"{_plural(wins, 'win')}, {_plural(draws, 'draw')} and {_plural(losses, 'loss')}"


def _view(df: pd.DataFrame, team: str) -> pd.DataFrame:
    """A team's matches from its own side."""
    h, a = df[df["home"] == team], df[df["away"] == team]
    v = pd.concat([
        pd.DataFrame({"date": h.date, "season": h.season, "opponent": h.away, "venue": "H",
                      "f": h.hg, "a": h.ag, "xf": h.hxg, "xa": h.axg}),
        pd.DataFrame({"date": a.date, "season": a.season, "opponent": a.home, "venue": "A",
                      "f": a.ag, "a": a.hg, "xf": a.axg, "xa": a.hxg})]).sort_values("date")
    v["r"] = np.where(v.f > v.a, "W", np.where(v.f == v.a, "D", "L"))
    return v


def team_facts(df: pd.DataFrame, team: str, venue: str) -> dict:
    v = _view(df, team)
    now = v[(v["season"] == df["season"].iloc[-1]) & (v["venue"] == venue)]
    last = v.tail(5)
    counts = now["r"].value_counts()
    return {
        "form": [{"result": r.r, "score": f"{int(r.f)}-{int(r.a)}", "opponent": r.opponent, "venue": r.venue,
                  "date": str(r.date.date())} for r in last.itertuples()],
        "form_points": int((last.r == "W").sum() * 3 + (last.r == "D").sum()),
        "scored": round(float(last.f.mean()), 1) if len(last) else None,
        "conceded": round(float(last.a.mean()), 1) if len(last) else None,
        "xg": round(float(last.xf.mean()), 2) if len(last) else None,
        "xg_against": round(float(last.xa.mean()), 2) if len(last) else None,
        "current_season": df["season"].iloc[-1] == data.season_label(data.current_season_start()),
        "venue_record": {k: int(counts.get(r, 0)) for k, r in (("wins", "W"), ("draws", "D"), ("losses", "L"))},
    }


def head_to_head(df: pd.DataFrame, home: str, away: str) -> dict:
    df = df[df["date"] > df["date"].max() - pd.DateOffset(years=6)]      # older squads say nothing useful
    m = df[((df.home == home) & (df.away == away)) | ((df.home == away) & (df.away == home))].tail(6)
    hw = int((((m.home == home) & (m.hg > m.ag)) | ((m.away == home) & (m.ag > m.hg))).sum())
    d = int((m.hg == m.ag).sum())
    return {"matches": len(m), "home_wins": hw, "draws": d, "away_wins": len(m) - hw - d,
            "avg_goals": round(float((m.hg + m.ag).mean()), 1) if len(m) else None,
            "recent": [{"date": str(r.date.date()), "home": r.home, "away": r.away,
                        "score": f"{int(r.hg)}-{int(r.ag)}"} for r in m[::-1].itertuples()]}


def preview(league: str, home: str, away: str, p: dict, hf: dict, af: dict, h2h: dict) -> dict:
    """Headline, short preview and verdict. Wording varies by fixture but never changes for the same one."""
    H, A = show(home), show(away)
    seed = int(hashlib.md5(f"{home}{away}".encode()).hexdigest(), 16)

    def say(*options, salt=0): return options[(seed >> salt) % len(options)]

    o, pick = p["outcome"], p["pick"]
    top, xg = o[pick], p["expected_goals"]
    side, other = (H, A) if pick == "home_win" else (A, H)
    place = "at home" if pick == "home_win" else "away from home"

    if pick == "draw":
        headline = say(f"Little to separate {H} and {A}", f"{H} and {A} look evenly matched")
    elif top >= 60:
        headline = say(f"{side} should have too much for {other}", f"{side} strong favourites against {other}")
    elif top >= 45:
        headline = say(f"{side} have the edge over {other}", f"{side} favoured, but {other} can make it awkward")
    else:
        headline = say(f"{side} marginal favourites in a tight one", f"Fine margins, with {side} just ahead")

    text = []
    if pick == "draw":
        text.append(f"The model can't split these two: {_whole(o['home_win'])}% {H}, {_whole(o['away_win'])}% {A}, "
                    f"and the draw at {_whole(top)}%.")
    elif top >= 60:
        text.append(say(f"{side} go into this one as clear favourites {place}, winning about {_whole(top)} times in 100.",
                        f"This is {side}'s game to lose. The model puts their chances {place} at {_whole(top)}%."))
    elif top >= 45:
        text.append(say(f"{side} are favoured {place} at {_whole(top)}%, though this is far from settled.",
                        f"The numbers lean towards {side}, who win this about {_whole(top)}% of the time."))
    else:
        text.append(f"This is close. {side} are slight favourites at {_whole(top)}%, so any result would be no surprise.")

    def form_line(name, f, games):
        r = [x["result"] for x in f["form"]]
        w, l = r.count("W"), r.count("L")
        if len(r) < 5:
            return ""
        tail = f"scoring {f['scored']} and conceding {f['conceded']} a game"
        if w >= 4:
            return f"{name} are flying, with {w} wins from {games}, {tail}."
        if l >= 4:
            return f"{name} are struggling, with {l} defeats in {games}, {tail}."
        if l == 0:
            return f"{name} are unbeaten in {games}, {tail}."
        if w == 0:
            return f"{name} are without a win in {games}, {tail}."
        return f"{name} have {_record(w, r.count('D'), l)} from {games}, {tail}."

    text += [form_line(H, hf, "their last five league games"), form_line(A, af, "their last five")]

    hv, av = hf["venue_record"], af["venue_record"]
    if sum(hv.values()) >= 4 and sum(av.values()) >= 4:
        when = "this season" if hf["current_season"] else "last season"
        text.append(f"At home {when} {H} have {_record(**hv)}. On the road, {A} have {_record(**av)}.")

    # Where results and underlying chances disagree
    for name, f in ((H, hf), (A, af)):
        if len(f["form"]) == 5 and abs(f["scored"] - f["xg"]) >= 0.7:
            text.append(f"{name}'s recent scoring is running {'ahead of' if f['scored'] > f['xg'] else 'behind'} "
                        f"their chances ({f['scored']} goals a game from about {f['xg']:.1f} expected), "
                        f"so {'expect that to cool' if f['scored'] > f['xg'] else 'there may be more to come'}.")
            break

    if h2h["matches"] >= 4:
        n, hw, aw = h2h["matches"], h2h["home_wins"], h2h["away_wins"]
        if abs(hw - aw) >= 2:
            text.append(f"{H if hw > aw else A} have won {max(hw, aw)} of the last {n} league meetings.")
        else:
            text.append(f"The last {n} league meetings are split {hw}-{h2h['draws']}-{aw} "
                        f"({H} wins, draws, {A} wins).")

    over, btts = p["goals"]["overs"]["2.5"], p["btts"]["yes"]
    if over >= 55:
        goals = f"Goals look likely: {xg['total']:.1f} expected, and over 2.5 at {_whole(over)}%."
    elif over <= 45:
        goals = f"Don't expect a goal fest: {xg['total']:.1f} expected, with under 2.5 at {_whole(100 - over)}%."
    else:
        goals = f"The goals line is close to a coin flip, with {xg['total']:.1f} expected and over 2.5 at {_whole(over)}%."
    if btts >= 55:
        goals += f" Both teams are backed to score ({_whole(btts)}%)."
    elif btts <= 45:
        goals += f" At least one side is likely to draw a blank ({_whole(100 - btts)}%)."
    text.append(goals)

    result = "Draw" if pick == "draw" else f"{side} to win"
    return {"headline": headline, "summary": text[0], "text": " ".join(t for t in text if t),
            "verdict": f"{result}. Predicted score: {H} {p['predicted_score']} {A}."}


def live_comment(league, home, away, p, minute, hg, ag) -> dict:
    H, A = show(home), show(away)
    o, pick = p["outcome"], p["pick"]
    name = {"home_win": f"a {H} win", "draw": "a draw", "away_win": f"a {A} win"}[pick]
    state = ("level" if hg == ag else f"{H if hg > ag else A} ahead")
    if o[pick] >= 90:
        view = f"{name[0].upper()}{name[1:]} is close to certain at {min(o[pick], 99.9):.1f}%"
    else:
        view = f"{name[0].upper()}{name[1:]} is the likeliest result at {_whole(o[pick])}%"
    more = 100 * (1 - np.exp(-p["expected_goals"]["total"]))
    summary = (f"{state[0].upper()}{state[1:]} after {minute} minutes. {view}. "
               f"There is a {_whole(more)}% chance of at least one more goal.")
    return {"headline": f"{H} {hg}-{ag} {A}, {minute} min", "summary": summary, "text": summary,
            "verdict": f"Most likely final score: {p['top_scores'][0]['score']}."}
