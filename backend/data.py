"""Results and odds: load the league CSVs and keep them in step with football-data.co.uk."""

import io
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd

from config import DATA_DIR, LEAGUES, team_name
from web import fetch, reason

FIRST_SEASON = 2014
STATS = {"hg": "FTHG", "ag": "FTAG", "hthg": "HTHG", "htag": "HTAG", "hs": "HS", "as": "AS",
         "hst": "HST", "ast": "AST", "hc": "HC", "ac": "AC", "hr": "HR", "ar": "AR"}
# Market average where available, then older average, then Bet365
ODDS = {"odds_h": ("AvgH", "BbAvH", "B365H"), "odds_d": ("AvgD", "BbAvD", "B365D"),
        "odds_a": ("AvgA", "BbAvA", "B365A"), "odds_over": ("Avg>2.5", "BbAv>2.5", "B365>2.5"),
        "odds_under": ("Avg<2.5", "BbAv<2.5", "B365<2.5")}
COLUMNS = ["season", "date", "home", "away", *STATS, *ODDS]


def season_label(start: int) -> str:
    return f"{start}/{(start + 1) % 100:02d}"


def current_season_start(today=None) -> int:
    today = today or date.today()
    return today.year if today.month >= 7 else today.year - 1


def parse_results(raw: pd.DataFrame, start: int, league: str) -> pd.DataFrame:
    """Turn a football-data.co.uk table into our columns. Rows without a final score are dropped."""
    raw = raw.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
    when = pd.to_datetime(raw["Date"], dayfirst="/" in str(raw["Date"].iloc[0]) if len(raw) else True,
                          format="mixed", errors="coerce")
    raw, when = raw[when.notna()], when[when.notna()]
    out = pd.DataFrame(index=raw.index)
    out["date"] = when.dt.normalize()
    out["season"] = season_label(start)
    out["home"] = [team_name(str(t).strip(), league) for t in raw["HomeTeam"]]
    out["away"] = [team_name(str(t).strip(), league) for t in raw["AwayTeam"]]
    for col, src in STATS.items():
        out[col] = pd.to_numeric(raw[src], errors="coerce") if src in raw else float("nan")
    for col, sources in ODDS.items():
        value = pd.Series(float("nan"), index=raw.index)
        for src in sources:
            if src in raw:
                value = value.fillna(pd.to_numeric(raw[src], errors="coerce"))
        out[col] = value
    return out[COLUMNS].reset_index(drop=True)


def merge_results(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """New rows win, but never let a missing value wipe out one we already have."""
    key = ["season", "home", "away"]
    if old.empty:
        merged = new
    else:
        merged = new.set_index(key).combine_first(old.set_index(key)).reset_index()
    return merged[COLUMNS].sort_values(["date", "home"]).reset_index(drop=True)


def load(league: str) -> pd.DataFrame:
    path = DATA_DIR / f"{league}.csv"
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(path, parse_dates=["date"])


def save(df: pd.DataFrame, league: str):
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"{league}.csv"
    write_safely(path, df.to_csv(index=False, date_format="%Y-%m-%d", lineterminator="\n"))


def write_safely(path, text: str):
    """Write to a temp file, then swap it in, so a crash never leaves a half-written file.
    On Windows an antivirus scan can hold the old file for a moment, so try again before giving up."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, "utf-8", newline="")
    for wait in (0.1, 0.3, 1, 3, 0):
        try:
            return os.replace(tmp, path)
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


def _download(league: str, start: int) -> pd.DataFrame:
    code = f"{start % 100:02d}{(start + 1) % 100:02d}"
    url = f"https://www.football-data.co.uk/mmz4281/{code}/{LEAGUES[league]['fd']}.csv"
    try:
        r = fetch(url, timeout=20)
        raw = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig", errors="replace")), on_bad_lines="skip")
        return parse_results(raw, start, league)
    except Exception as exc:
        print(f"[sync] {league} {season_label(start)}: {reason(exc)}, keeping the results we have")
        return pd.DataFrame(columns=COLUMNS)


def sync(league: str) -> bool:
    """Fetch the last two seasons (all seasons until odds are filled in). True if anything changed."""
    old = load(league)
    now = current_season_start()
    odds_seasons = set(old.loc[old["odds_h"].notna(), "season"])
    wanted = [s for s in range(FIRST_SEASON, now + 1)
              if s >= now - 1 or season_label(s) not in odds_seasons]
    with ThreadPoolExecutor(4) as pool:
        frames = [f for f in pool.map(lambda s: _download(league, s), wanted) if not f.empty]
    if not frames:
        return False
    merged = merge_results(old, pd.concat(frames, ignore_index=True))
    if len(merged) == len(old) and merged.reset_index(drop=True).equals(old[COLUMNS].reset_index(drop=True)):
        return False
    save(merged, league)
    print(f"[sync] {league}: {len(old)} -> {len(merged)} matches")
    return True
