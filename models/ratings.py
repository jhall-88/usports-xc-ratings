"""Rating tables from one walk-forward pass of the v5 model: season-end ratings and pre-championship projections.

    ends, preds = walk(races, model)
    season_end_table(ends, races)      one row per U SPORTS athlete x season, after the season's last race day
    prechamp_table(preds)              each U SPORTS finisher's rating going into a conference final or Nationals

`rating` is -100 x the log-time ability (higher = faster, about "% faster than the pool average"). The display
scale is an equivalent time on a standard course:

    equiv_time_s = ref_time_s(sex, season) x exp(-rating / 100 - median ability of the season's rated runners)

so the season's median rated runner shows as 34:00 (men 10 km to 2019), 26:50 (men 8 km from 2020) or 32:30
(women 8 km). It is display only: no model reads it.
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pandas as pd

from .common import Race, group_by_date

# Reference times of the season's median rated runner: round numbers near the median U SPORTS time at Nationals.
# Men race 8 km from 2020: 34:00 x (8/10)^1.06 (Riegel's exponent) = 26:50.
DISTANCE_CHANGE_SEASON = 2020
REF_TIME_S = {"M": 34 * 60.0, "F": 32 * 60.0 + 30.0}
REF_TIME_S_8K = {"M": 26 * 60.0 + 50.0, "F": REF_TIME_S["F"]}
STD_DIST = {"M": "10 km", "F": "8 km"}
STD_DIST_8K = {"M": "8 km", "F": "8 km"}
PROVISIONAL_BELOW = 2        # fewer earlier rated U SPORTS finishes than this: provisional
CHUNK = 250                  # athletes per posterior-variance solve (memory)


def ref_time_s(sex: str, season: int) -> float:
    return (REF_TIME_S_8K if int(season) >= DISTANCE_CHANGE_SEASON else REF_TIME_S)[sex]


def std_dist(sex: str, season: int) -> str:
    return (STD_DIST_8K if int(season) >= DISTANCE_CHANGE_SEASON else STD_DIST)[sex]


def window_of(season: int, first: int = 2010, last_fitted: int = 2023) -> str:
    """The first season only warms the model up; v5's settings were fitted or chosen on seasons up to 2023; later
    seasons were seen before v5 was finalised, so they are a check, not a test."""
    if season == first:
        return "burn-in"
    return "in-sample" if season <= last_fitted else "check (already seen)"


def score(rating) -> int | None:
    """Display score: round(rating x 100), half up on the printed rating (13.555 -> 1356)."""
    if rating is None or pd.isna(rating):
        return None
    return int((Decimal(str(rating)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def mmss(s) -> str:
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ""
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def display_name(raw: str) -> str:
    """'Pennock, Russell' -> 'Russell Pennock'; all-caps or all-lower words title-cased ('McDonald' kept)."""
    n = " ".join(str(raw).split())
    if "," in n:
        last, _, first = n.partition(",")
        n = f"{first.strip()} {last.strip()}".strip()

    def fix(w: str) -> str:
        if len(w) > 1 and (w.isupper() or w.islower()):
            return "-".join(x[:1].upper() + x[1:].lower() for x in w.split("-"))
        return w
    return " ".join(fix(w) for w in n.split(" "))


def _fill_post_var(m, ids) -> None:
    """Fill the model's posterior-variance cache in chunks (one multi-RHS solve per chunk)."""
    ids = [a for a in dict.fromkeys(ids) if a in m.mu and a not in m._pv_cache]
    for k in range(0, len(ids), CHUNK):
        m._post_var(ids[k:k + CHUNK])


def walk(races: list[Race], m) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One walk-forward pass. Returns (season-end snapshots, championship predictions).

    Each championship is predicted from races on earlier dates only; the snapshot is taken after each season's last
    race day, with the posterior sd of every runner who raced that season."""
    preds, ends = [], []
    prior_fin: dict[str, int] = {}
    days = group_by_date(races)
    for k, (_, day_races) in enumerate(days):
        season = day_races[0].season
        if m.season != season:
            m.new_season(season)
        for race in day_races:
            if not race.is_target:
                continue
            fin = race.finishers(usports_only=True)
            if fin.empty:
                continue
            p = m.predict(race)
            act = fin[["athlete_id", "finish_rank", "place", "time_s", "name_raw", "team_code"]]
            q = p.merge(act.rename(columns={"place": "overall_place"}), on="athlete_id", how="left")
            q["rating"] = [m.rating_of(a) for a in q["athlete_id"]]
            q["prior_finishes"] = [prior_fin.get(a, 0) for a in q["athlete_id"]]
            q["race_id"], q["date"], q["season"], q["sex"] = race.race_id, race.date.isoformat(), race.season, race.sex
            q["meet_type"], q["conference"], q["window"] = race.meet_type, race.conference, window_of(race.season)
            preds.append(q)
        m.update_day(day_races)
        for r in day_races:
            if r.rated:
                for a in r.finishers(usports_only=True)["athlete_id"]:
                    prior_fin[a] = prior_fin.get(a, 0) + 1
        if k == len(days) - 1 or days[k + 1][1][0].season != season:
            m._ensure_fit()
            ran = {a for r in races if r.season == season and r.rated for a in r.finishers(True)["athlete_id"]}
            _fill_post_var(m, sorted(ran))
            snap = m.ratings_snapshot()
            snap["rating_sd"] = [100.0 * math.sqrt(m._pv_cache[a]) if a in m._pv_cache else np.nan
                                 for a in snap["athlete_id"]]
            ends.append(snap.assign(season=season))
            print(f"season {season} done", flush=True)
    preds = pd.concat(preds, ignore_index=True)
    preds["actual_rank"] = preds.groupby("race_id")["finish_rank"].rank(method="average")
    return pd.concat(ends, ignore_index=True), preds


def season_rows(races: list[Race]) -> pd.DataFrame:
    """Per athlete x season, from the data: rated races finished as a U SPORTS athlete, latest team, name."""
    rows = []
    for r in races:
        if not r.rated:
            continue
        f_ = r.finishers(usports_only=True)
        for a, n, t in zip(f_["athlete_id"], f_["name_raw"], f_["team_code"]):
            rows.append((r.season, r.sex, a, n, t, r.date))
    df = pd.DataFrame(rows, columns=["season", "sex", "athlete_id", "name", "team_code", "date"])
    df = df.sort_values("date")
    g = df.groupby(["season", "sex", "athlete_id"])
    out = g.agg(name=("name", lambda s: display_name(s.mode().iat[0])), races_season=("date", "size")).reset_index()
    team = df[df["team_code"] != ""].groupby(["season", "athlete_id"])["team_code"].last()
    out["team"] = [team.get((s, a), "") for s, a in zip(out["season"], out["athlete_id"])]
    return out


def season_end_table(ends: pd.DataFrame, races: list[Race]) -> pd.DataFrame:
    """Season-end ratings, ranked within season and sex; a runner the model has never timed has no rating."""
    lt = ends[["season", "athlete_id", "rating", "rating_sd", "n_races"]].rename(columns={"n_races": "career_timed_races"})
    t = season_rows(races).merge(lt, on=["season", "athlete_id"], how="left")
    seen = t["rating_sd"].notna()
    t.loc[~seen, ["rating", "rating_sd"]] = np.nan
    rows = []
    for (season, sex), g in t.groupby(["season", "sex"]):
        g = g.copy()
        a = -g["rating"] / 100.0                              # log-time ability, lower = faster
        med = a[seen.loc[g.index]].median()
        g["equiv_time_s"] = ref_time_s(sex, season) * np.exp(a - med)
        g = g.sort_values(["rating", "athlete_id"], ascending=[False, True], na_position="last")
        g["rank"] = np.where(g["rating"].notna(), np.arange(1, len(g) + 1), np.nan)
        g["pct_vs_median"] = -100.0 * (a - med)
        rows.append(g)
    t = pd.concat(rows, ignore_index=True)
    t["provisional"] = t["career_timed_races"].fillna(0) < PROVISIONAL_BELOW
    t["equiv_time"] = t["equiv_time_s"].map(mmss)
    t["std_distance"] = [std_dist(sx, se) for sx, se in zip(t["sex"], t["season"])]
    cols = ["season", "sex", "rank", "name", "team", "equiv_time", "std_distance", "pct_vs_median", "rating",
            "rating_sd", "races_season", "career_timed_races", "provisional", "athlete_id"]
    t = t[cols].sort_values(["sex", "season", "rank"], na_position="last").reset_index(drop=True)
    t["rank"] = t["rank"].astype("Int64")
    for c in ("pct_vs_median", "rating", "rating_sd"):
        t[c] = t[c].round(3)
    return t


def race_label(season: int, meet_type: str, conference: str, sex: str) -> str:
    c = "NAT" if meet_type == "nationals" else (conference or "CONF")
    return f"{season} {c} {sex}"


def prechamp_table(preds: pd.DataFrame, first_season: int = 2011) -> pd.DataFrame:
    """Every U SPORTS finisher of every championship from `first_season`: predicted and actual place among U SPORTS
    finishers (ties share a .5 place) and the rating going in."""
    p = preds[preds["season"] >= first_season]
    out = p[["window", "season", "race_id", "date", "sex", "meet_type", "conference", "athlete_id", "name_raw",
             "team_code", "rating", "prior_finishes", "pred_rank", "actual_rank", "overall_place"]].copy()
    out["label"] = [race_label(s, mt, c, sx) for s, mt, c, sx in
                    zip(out["season"], out["meet_type"], out["conference"], out["sex"])]
    out = out.rename(columns={"name_raw": "name", "team_code": "team", "pred_rank": "pred_place",
                              "actual_rank": "actual_place"})
    out["name"] = out["name"].map(display_name)
    out["rating"] = out["rating"].round(3)
    cols = ["window", "label", "race_id", "date", "pred_place", "name", "team", "rating", "prior_finishes",
            "actual_place", "overall_place", "athlete_id"]
    return out[cols].sort_values(["date", "race_id", "pred_place"]).reset_index(drop=True)
