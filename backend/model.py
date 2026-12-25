"""
Match model.

Three views of team strength are built using only matches played before the one being predicted:
  1. goals ratings   - attack/defence from actual goals, recent matches weighted more
  2. shots ratings   - the same, mostly from an expected-goals estimate (shots and corners)
  3. Elo             - overall strength from results
A small Poisson regression, trained on past out-of-sample ratings from every league, combines them
into expected goals for each side. Every market is read from the single scoreline grid those give.
"""

import hashlib
import pickle

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson
from sklearn.linear_model import PoissonRegressor
from sklearn.preprocessing import StandardScaler

import data
from config import BASE, CACHE_DIR, LEAGUES

# Chosen on 2020/21-2023/24 only; 2024/25 onward is kept as the honest test
GOALS = {"decay": 0.002, "goal_share": 1.0}
SHOTS = {"decay": 0.003, "goal_share": 0.2}
SHRINK, NEW_TEAM, RHO, SIZE = 3.0, 0.15, -0.10, 11
# How fast the scoring level adapts: half-life in days, then how many matches of evidence it takes to move
LEVEL_HALF_LIFE, LEVEL_PRIOR_ALL, LEVEL_PRIOR_LEAGUE = 45, 300, 100
HISTORY_DAYS, TEST_FROM = 1500, "2024-07-01"
I, J = np.indices((SIZE, SIZE))
OUTCOMES = ("home_win", "draw", "away_win")


# ---------------------------------------------------------------- team ratings

def add_expected_goals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ("hs", "as", "hst", "ast", "hc", "ac"):
        df[c] = df[c].fillna(df[c].median())
    early = df[df["date"] < "2019-07-01"]
    early = early if len(early) > 300 else df

    def shots(d, s, st, c):
        return np.c_[np.ones(len(d)), d[st], d[s] - d[st], d[c]]

    X = np.r_[shots(early, "hs", "hst", "hc"), shots(early, "as", "ast", "ac")]
    beta = np.linalg.lstsq(X, np.r_[early["hg"], early["ag"]], rcond=None)[0]
    df["hxg"] = np.maximum(0.05, shots(df, "hs", "hst", "hc") @ beta)
    df["axg"] = np.maximum(0.05, shots(df, "as", "ast", "ac") @ beta)
    return df


class Ratings:
    """Attack and defence strength per team, fitted by weighted Poisson likelihood."""

    def __init__(self, df: pd.DataFrame, now, decay: float, goal_share: float):
        df = df[(df["date"] < now) & (df["date"] > now - pd.Timedelta(days=HISTORY_DAYS))]
        w = np.exp(-decay * (now - df["date"]).dt.days.values)
        teams = sorted(set(df["home"]) | set(df["away"]))
        self.ix = {t: i for i, t in enumerate(teams)}
        n = len(teams)
        h, a = df["home"].map(self.ix).values, df["away"].map(self.ix).values
        yh = (goal_share * df["hg"] + (1 - goal_share) * df["hxg"]).values
        ya = (goal_share * df["ag"] + (1 - goal_share) * df["axg"]).values
        seen = np.bincount(h, w, n) + np.bincount(a, w, n)
        prior = np.where(seen < 12, NEW_TEAM, 0.0)      # little top-flight data: assume below average

        def loss(p):
            atk, dfn, home, base = p[:n], p[n:2 * n], p[-2], p[-1]
            eh, ea = base + home + atk[h] + dfn[a], base + atk[a] + dfn[h]
            lh, la = np.exp(eh), np.exp(ea)
            value = (w * (lh - yh * eh + la - ya * ea)).sum()
            value += SHRINK / 2 * (((atk + prior) ** 2).sum() + ((dfn - prior) ** 2).sum())
            rh, ra = w * (lh - yh), w * (la - ya)
            g_atk = np.bincount(h, rh, n) + np.bincount(a, ra, n) + SHRINK * (atk + prior)
            g_dfn = np.bincount(a, rh, n) + np.bincount(h, ra, n) + SHRINK * (dfn - prior)
            return value, np.r_[g_atk, g_dfn, rh.sum(), rh.sum() + ra.sum()]

        p = minimize(loss, np.r_[np.zeros(2 * n), 0.2, 0.2], jac=True, method="L-BFGS-B").x
        self.atk, self.dfn, self.home, self.base = p[:n], p[n:2 * n], p[-2], p[-1]

    def goals(self, home: str, away: str) -> tuple:
        def atk(t): return self.atk[self.ix[t]] if t in self.ix else -NEW_TEAM
        def dfn(t): return self.dfn[self.ix[t]] if t in self.ix else NEW_TEAM
        return (float(np.exp(self.base + self.home + atk(home) + dfn(away))),
                float(np.exp(self.base + atk(away) + dfn(home))))


def run_elo(df: pd.DataFrame, k=20.0, home_adv=60.0, carry=0.85):
    """Pre-match Elo gap for every row, plus the final ratings."""
    rating, gaps, season, previous = {}, np.zeros(len(df)), None, set()
    for i, r in enumerate(df.itertuples()):
        if r.season != season:
            season = r.season
            rows = df[df["season"] == season]
            current = set(rows["home"]) | set(rows["away"])
            stayed = [rating[t] for t in current & previous]
            floor = float(np.sort(stayed)[:3].mean()) if len(stayed) > 5 else 1500.0
            for t in current:
                rating[t] = 1500 + carry * (rating[t] - 1500) if t in previous else floor
            previous = current
        gap = rating[r.home] - rating[r.away]
        gaps[i] = gap
        expected = 1 / (1 + 10 ** (-(gap + home_adv) / 400))
        diff = r.hg - r.ag
        result = 0.5 if diff == 0 else float(diff > 0)
        step = k * (1 + 0.5 * np.log(max(1, abs(diff)))) * (result - expected)
        rating[r.home] += step
        rating[r.away] -= step
    return gaps, rating


# ---------------------------------------------------------------- scoreline grid

def grids(lh, la, rho=RHO) -> np.ndarray:
    """P(home goals, away goals) for each match, with the Dixon-Coles low-score correction."""
    lh, la, g = np.atleast_1d(lh).astype(float), np.atleast_1d(la).astype(float), np.arange(SIZE)
    m = poisson.pmf(g, lh[:, None])[:, :, None] * poisson.pmf(g, la[:, None])[:, None, :]
    if rho:
        m[:, 0, 0] *= np.maximum(0.01, 1 - lh * la * rho)
        m[:, 0, 1] *= np.maximum(0.01, 1 + lh * rho)
        m[:, 1, 0] *= np.maximum(0.01, 1 + la * rho)
        m[:, 1, 1] *= 1 - rho
    return m / m.sum((1, 2), keepdims=True)


def outcome_probs(m: np.ndarray) -> np.ndarray:
    return np.c_[m[:, I > J].sum(1), m[:, I == J].sum(1), m[:, I < J].sum(1)]


def percentages(values) -> list:
    """Percentages with one decimal that always add up to exactly 100."""
    raw = np.asarray(values, float) / np.sum(values) * 1000
    out = np.floor(raw).astype(int)
    for i in np.argsort(out - raw)[: 1000 - out.sum()]:
        out[i] += 1
    return [v / 10 for v in out.tolist()]


def match_goals(over_2_5: float) -> int:
    """Total goals to show in the predicted score. Taking the likeliest score every time gives 1-0 or 2-1
    for almost every match, so the total moves with the chance of over 2.5 instead: tight matches get 1 or 2,
    open ones 4 or more. 12 was chosen on 2020/21-2023/24, where it gives the same average as real matches."""
    return int(np.clip(np.floor(3 + 12 * (over_2_5 - 0.5)), 1, 6))


def markets(grid: np.ndarray, line: float, total: int, hg=0, ag=0) -> dict:
    """Every market from one grid. total is the goals to aim for in the predicted score;
    hg/ag are goals already scored (in-play)."""
    H, A = I + hg, J + ag

    def pct(mask): return round(float(grid[mask].sum()) * 100, 1)

    o = percentages([grid[H > A].sum(), grid[H == A].sum(), grid[H < A].sum()])
    pick = OUTCOMES[int(np.argmax(o))]
    region = {"home_win": H > A, "draw": H == A, "away_win": H < A}[pick]
    order = np.argsort(grid, axis=None)[::-1][:5]
    # The likeliest score that fits the pick and the number of goals we expect
    gap = np.where(region & (grid > 1e-9), np.abs(H + A - total), np.inf)
    best = np.argmax(np.where(gap == gap.min(), grid, -1))
    score = lambda k: f"{H.flat[k]}-{A.flat[k]}"
    overs = {str(x): pct(H + A > x) for x in (0.5, 1.5, 2.5, 3.5, 4.5)}
    # Whole-number lines refund on an exact hit, so compare only the winning sides
    over, under = grid[H + A > line].sum(), grid[H + A < line].sum()
    over_pct, under_pct = percentages([over, under])
    top = max(o)
    return {
        "outcome": dict(zip(OUTCOMES, o)),
        "pick": pick,
        "confidence": "High" if top >= 60 else "Medium" if top >= 45 else "Low",
        "predicted_score": score(best),
        "top_scores": [{"score": score(k), "probability": round(float(grid.flat[k]) * 100, 1)} for k in order],
        "goals": {"line": line, "over": over_pct, "under": under_pct, "overs": overs},
        "btts": dict(zip(("yes", "no"), percentages(
            [grid[(H > 0) & (A > 0)].sum(), grid[(H == 0) | (A == 0)].sum()]))),
        "double_chance": {"home_or_draw": round(o[0] + o[1], 1), "away_or_draw": round(o[1] + o[2], 1),
                          "home_or_away": round(o[0] + o[2], 1)},
        "clean_sheet": {"home": pct(A == 0), "away": pct(H == 0)},
        "win_and_over_2_5": {"home": pct((H > A) & (H + A > 2)), "away": pct((A > H) & (H + A > 2))},
    }


# ---------------------------------------------------------------- the model

def _walk_forward(df: pd.DataFrame) -> pd.DataFrame:
    """Ratings for every match since 2017, refitted monthly on earlier matches only."""
    month, rows = df["date"].dt.to_period("M"), []
    for m in month[df["date"] >= "2017-07-01"].unique():
        g, s = (Ratings(df, m.start_time, **cfg) for cfg in (GOALS, SHOTS))
        for r in df[month == m].itertuples():
            rows.append((r.Index, *g.goals(r.home, r.away), *s.goals(r.home, r.away)))
    out = pd.DataFrame(rows, columns=["i", "gh", "ga", "sh", "sa"]).set_index("i")
    return df.join(out, how="inner")


def _inputs(gh, ga, sh, sa, elo) -> np.ndarray:
    return np.c_[np.log(gh), np.log(sh), np.log(ga), np.log(sa), np.asarray(elo) / 100]


class Combiner:
    def __init__(self, past: pd.DataFrame):
        X = _inputs(past.gh, past.ga, past.sh, past.sa, past.elo)
        self.scale = StandardScaler().fit(X)
        X = self.scale.transform(X)
        self.home = PoissonRegressor(alpha=0.01, max_iter=500).fit(X, past.hg)
        self.away = PoissonRegressor(alpha=0.01, max_iter=500).fit(X, past.ag)

    def __call__(self, *ratings) -> tuple:
        X = self.scale.transform(_inputs(*ratings))
        return self.home.predict(X), self.away.predict(X)


def _out_of_sample(past: pd.DataFrame) -> tuple:
    """Expected goals for every match since 2019, each season from a combiner trained only on earlier ones.
    Also returns the newest of those combiners, which is the one used for live predictions."""
    parts, start, combine = [], pd.Timestamp("2019-07-01"), None
    while start <= past["date"].max():
        end = start + pd.DateOffset(years=1)
        season = past[(past["date"] >= start) & (past["date"] < end)]
        if len(season):
            combine = Combiner(past[past["date"] < start])
            lh, la = combine(season.gh, season.ga, season.sh, season.sa, season.elo)
            parts.append(season.assign(lh=lh, la=la))
        start = end
    return pd.concat(parts).sort_values("date").reset_index(drop=True), combine


def scoring_level(d: pd.DataFrame) -> tuple:
    """How freely each league is scoring compared with what we expected, from earlier days only.
    1.08 means 8% more goals than expected lately. Returns the level for every row, and the level now."""
    day = (d["date"] - d["date"].min()).dt.days.values
    league, expected, scored = d["league"].values, (d.lh + d.la).values, (d.hg + d.ag).values
    typical = 2.8                                       # goals in an average match
    sums = {k: np.zeros(2) for k in ["all", *LEAGUES]}  # recent goals scored, goals expected

    def now(k):
        a, n = LEVEL_PRIOR_ALL * typical, LEVEL_PRIOR_LEAGUE * typical
        overall = (a + sums["all"][0]) / (a + sums["all"][1])
        return (n * overall + sums[k][0]) / (n + sums[k][1])

    levels, i = np.ones(len(d)), 0
    while i < len(d):
        j = i + int(np.searchsorted(day[i:], day[i], side="right"))
        if i:
            fade = 0.5 ** ((day[i] - day[i - 1]) / LEVEL_HALF_LIFE)
            for v in sums.values():
                v *= fade
        levels[i:j] = [now(k) for k in league[i:j]]
        for q in range(i, j):
            for k in ("all", league[q]):
                sums[k] += (scored[q], expected[q])
        i = j
    return levels, {k: float(now(k)) for k in LEAGUES}


class Model:
    """Everything needed to predict any supported league."""

    def __init__(self):
        self.df, self.goals, self.shots, self.elo, past = {}, {}, {}, {}, []
        for league in LEAGUES:
            df = data.load(league)
            if len(df) < 300:
                continue
            df = add_expected_goals(df)
            gaps, self.elo[league] = run_elo(df)
            df["elo"], df["league"] = gaps, league
            self.df[league] = df
            past.append(_walk_forward(df))
            now = df["date"].max() + pd.Timedelta(days=1)
            self.goals[league], self.shots[league] = Ratings(df, now, **GOALS), Ratings(df, now, **SHOTS)
        past = pd.concat(past).sort_values("date").reset_index(drop=True)
        tested, self.combine = _out_of_sample(past)
        levels, self.level = scoring_level(tested)
        tested["lh"] *= levels
        tested["la"] *= levels
        self.performance = self._backtest(tested)

    # ---- predicting
    def expected_goals(self, league: str, home: str, away: str) -> tuple:
        elo = self.elo[league]
        floor = float(np.mean(sorted(elo.values())[:3]))
        gap = elo.get(home, floor) - elo.get(away, floor)
        lh, la = self.combine(*([v] for v in (*self.goals[league].goals(home, away),
                                              *self.shots[league].goals(home, away), gap)))
        return float(lh[0]) * self.level[league], float(la[0]) * self.level[league]

    def predict(self, league: str, home: str, away: str, line=2.5) -> dict:
        lh, la = self.expected_goals(league, home, away)
        grid = grids(lh, la)[0]
        return {"expected_goals": {"home": round(lh, 2), "away": round(la, 2), "total": round(lh + la, 2)},
                **markets(grid, line, match_goals(grid[I + J > 2].sum()))}

    def predict_live(self, league, home, away, minute, hg, ag, line=2.5, home_reds=0, away_reds=0) -> dict:
        lh, la = self.expected_goals(league, home, away)
        left = self.time_left(league, minute)
        full = match_goals(grids(lh, la)[0][I + J > 2].sum())
        total = hg + ag + round(full * left)            # what is on the board, plus a fair share of the rest
        # Rule of thumb: each red card costs a side about a third of its goals and lifts the opponent's
        lh *= left * 0.67 ** home_reds * 1.25 ** away_reds
        la *= left * 0.67 ** away_reds * 1.25 ** home_reds
        return {"expected_goals": {"home": round(lh, 2), "away": round(la, 2), "total": round(lh + la, 2)},
                **markets(grids(lh, la, rho=0)[0], line, total, hg, ag)}

    def time_left(self, league: str, minute: float) -> float:
        """Share of a match's goals still to come, from this league's own half-time scores."""
        df = self.df[league]
        first = float((df["hthg"].sum() + df["htag"].sum()) / (df["hg"].sum() + df["ag"].sum()))
        if minute <= 45:
            return 1 - first * minute / 47
        return max(0.004, (1 - first) * (1 - (minute - 45) / 50))      # about 5 added minutes

    # ---- season
    def teams(self, league: str) -> list:
        df = self.df[league]
        now = df[df["season"] == df["season"].iloc[-1]]
        return sorted(set(now["home"]) | set(now["away"]))

    def table(self, league: str) -> list:
        df = self.df[league]
        now, rows = df[df["season"] == df["season"].iloc[-1]], []
        for t in self.teams(league):
            h, a = now[now["home"] == t], now[now["away"] == t]
            f, c = np.r_[h.hg, a.ag], np.r_[h.ag, a.hg]
            w, d = int((f > c).sum()), int((f == c).sum())
            rows.append({"team": t, "played": len(f), "wins": w, "draws": d, "losses": len(f) - w - d,
                         "goals_for": int(f.sum()), "goals_against": int(c.sum()),
                         "goal_difference": int(f.sum() - c.sum()), "points": 3 * w + d})
        rows.sort(key=lambda r: (-r["points"], -r["goal_difference"], -r["goals_for"], r["team"]))
        return [{"position": i + 1, **r} for i, r in enumerate(rows)]

    def simulate_season(self, league: str, runs=10000) -> list:
        """Play the remaining fixtures many times. Ties are split on goal difference, then goals."""
        table, cfg, rng = self.table(league), LEAGUES[league], np.random.default_rng(7)
        teams = [r["team"] for r in table]
        ix, n = {t: i for i, t in enumerate(teams)}, len(teams)
        df = self.df[league]
        now = df[df["season"] == df["season"].iloc[-1]]
        done = set(zip(now["home"], now["away"]))
        pts, gd, gf = (np.tile(np.array([r[k] for r in table], float), (runs, 1))
                       for k in ("points", "goal_difference", "goals_for"))
        # Strengths are estimates and squads change, so nudge every team's strength in each run
        form = rng.normal(0, 0.12, (runs, n))
        for h in teams:
            for a in teams:
                if h == a or (h, a) in done:
                    continue
                lh, la = self.expected_goals(league, h, a)
                i, j = ix[h], ix[a]
                tilt = np.exp((form[:, i] - form[:, j]) / 2)
                x, y = rng.poisson(lh * tilt), rng.poisson(la / tilt)
                pts[:, i] += np.where(x > y, 3, x == y)
                pts[:, j] += np.where(y > x, 3, x == y)
                gd[:, i] += x - y
                gd[:, j] += y - x
                gf[:, i] += x
                gf[:, j] += y
        place = np.argsort(np.argsort(-(pts * 1e6 + gd * 1e3 + gf + rng.random(pts.shape) * 0.5), 1), 1) + 1
        out = [{"team": t, "points_now": table[i]["points"], "expected_points": round(float(pts[:, i].mean()), 1),
                "title": round(float((place[:, i] == 1).mean()) * 100, 1),
                "top": round(float((place[:, i] <= cfg["top"]).mean()) * 100, 1),
                "relegation": round(float((place[:, i] > n - cfg["releg"]).mean()) * 100, 1)}
               for t, i in ix.items()]
        return sorted(out, key=lambda r: -r["expected_points"])

    # ---- honest record
    @staticmethod
    def _backtest(tested: pd.DataFrame) -> dict:
        test, before = tested[tested["date"] >= TEST_FROM], tested[tested["date"] < TEST_FROM]
        report = {k: _score(g, before[before["league"] == k]) for k, g in test.groupby("league")}
        report["all"] = _score(test, before)
        return report


def _result(df): return np.where(df.hg > df.ag, 0, np.where(df.hg == df.ag, 1, 2))


def _log_loss(p, y): return float(-np.log(np.clip(p[np.arange(len(y)), y], 1e-9, 1)).mean())


def _score(d: pd.DataFrame, before: pd.DataFrame) -> dict:
    m, y = grids(d.lh, d.la), _result(d)
    p = outcome_probs(m)
    top, hit = p.max(1), p.argmax(1) == y
    over, btts = m[:, I + J > 2].sum(1), m[:, (I > 0) & (J > 0)].sum(1)
    base = np.bincount(_result(before), minlength=3) / len(before)
    bands = []
    for lo, hi in ((0.33, 0.45), (0.45, 0.6), (0.6, 0.75), (0.75, 1.01)):
        k = (top >= lo) & (top < hi)
        if k.sum() >= 15:
            bands.append({"band": f"{lo:.0%}-{min(hi, 1):.0%}", "matches": int(k.sum()),
                          "predicted": round(float(top[k].mean()) * 100, 1),
                          "actual": round(float(hit[k].mean()) * 100, 1)})
    out = {
        "matches": len(d), "from": str(d.date.min().date()), "to": str(d.date.max().date()),
        "outcome_accuracy": round(float(hit.mean()) * 100, 1),
        "always_home_accuracy": round(float((y == 0).mean()) * 100, 1),
        "over_2_5_accuracy": round(float(((over > 0.5) == (d.hg + d.ag > 2.5)).mean()) * 100, 1),
        "btts_accuracy": round(float(((btts > 0.5) == ((d.hg > 0) & (d.ag > 0))).mean()) * 100, 1),
        "goals_expected": round(float((d.lh + d.la).mean()), 2),
        "goals_scored": round(float((d.hg + d.ag).mean()), 2),
        "log_loss": round(_log_loss(p, y), 4),
        "baseline_log_loss": round(_log_loss(np.tile(base, (len(d), 1)), y), 4),
        "calibration": bands, "market": None,
    }
    priced = d[["odds_h", "odds_d", "odds_a"]].notna().all(axis=1).values
    if priced.sum() >= 100:                                     # needs odds from the first sync
        odds = d.loc[priced, ["odds_h", "odds_d", "odds_a"]].values
        fair, q, yy = (1 / odds) / (1 / odds).sum(1, keepdims=True), p[priced], y[priced]
        won = np.arange(3) == yy[:, None]
        bets = q * odds > 1.05
        profit = np.where(won, odds - 1, -1)[bets]
        out["market"] = {"matches": int(priced.sum()), "model_log_loss": round(_log_loss(q, yy), 4),
                         "bookmaker_log_loss": round(_log_loss(fair, yy), 4),
                         "bookmaker_accuracy": round(float((fair.argmax(1) == yy).mean()) * 100, 1),
                         "value_bets": int(bets.sum()),
                         "value_bet_roi": round(float(profit.mean()) * 100, 1) if bets.any() else None}
    return out


def load_model() -> Model:
    """Load the saved model, or rebuild it when the data or this file has changed."""
    h = hashlib.sha256()
    for f in [BASE / "model.py", *(data.DATA_DIR / f"{k}.csv" for k in LEAGUES)]:
        if f.exists():
            h.update(f.read_bytes())
    path, key = CACHE_DIR / "model.pkl", h.hexdigest()
    try:
        saved_key, saved = pickle.loads(path.read_bytes())
        if saved_key == key:
            return saved
    except Exception:
        pass
    print("[model] training...")
    model = Model()
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_bytes(pickle.dumps((key, model)))
    print("[model] ready")
    return model
