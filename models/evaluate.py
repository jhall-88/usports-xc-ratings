"""Walk-forward evaluation: every model predicts each championship race from earlier races only.

The score is the mean absolute error in places: each runner's predicted rank among the race's U SPORTS finishers
against their actual rank, averaged within a race, then over races (each race counts the same). Gaps between
models are paired over races, with 95% bootstrap intervals.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .common import Race, group_by_date

N_BOOT = 4000
SEED = 20261128
PROVISIONAL_BELOW = 2        # fewer earlier U SPORTS finishes than this: a provisional runner
PROB_MODELS = ("elo", "seb", "ssm", "ssm_v4", "ssm_v5")
WINDOWS = {"2017-19": range(2017, 2020), "2021-23": range(2021, 2024), "2024-26": range(2024, 2027)}


def window_of(race: Race, windows=WINDOWS) -> str | None:
    if not race.is_target:
        return None
    return next((w for w, seasons in windows.items() if race.season in seasons), None)


def walk(models: list, races: list[Race], windows=WINDOWS) -> dict[str, pd.DataFrame]:
    """Run every model through `races` in date order. Returns per-runner predictions and per-pair probabilities."""
    preds, pairs = [], []
    prior_fin: dict[str, int] = {}
    for day, day_races in group_by_date(races):
        season = day_races[0].season
        for m in models:
            if m.season != season:
                m.new_season(season)
        for race in day_races:
            w = window_of(race, windows)
            if w is None:
                continue
            actual = race.finishers(usports_only=True)
            act = actual[["athlete_id", "finish_rank", "place", "time_s", "name_raw", "team_code"]]
            for m in models:
                p = m.predict(race).merge(act, on="athlete_id", how="left")
                p["rating"] = [m.rating_of(a) for a in p["athlete_id"]]
                if m.name in PROB_MODELS:
                    P = m.pair_prob_matrix(actual["athlete_id"].tolist())
                    rk = actual["finish_rank"].to_numpy()
                    i, j = np.triu_indices(len(rk), 1)
                    keep = rk[i] != rk[j]
                    pairs.append(pd.DataFrame(dict(model=m.name, race_id=race.race_id, window=w,
                                                   p=P[i[keep], j[keep]], y=(rk[i[keep]] < rk[j[keep]]).astype(int))))
                p["prior_finishes"] = [prior_fin.get(a, 0) for a in p["athlete_id"]]
                p.insert(0, "model", m.name)
                p.insert(1, "race_id", race.race_id)
                for c, v in (("date", race.date.isoformat()), ("season", race.season), ("sex", race.sex),
                             ("meet_type", race.meet_type), ("conference", race.conference), ("window", w)):
                    p[c] = v
                preds.append(p)
        for m in models:
            m.update_day(day_races)
        for r in day_races:
            if r.rated:
                for a in r.finishers(usports_only=True)["athlete_id"]:
                    prior_fin[a] = prior_fin.get(a, 0) + 1
    preds = pd.concat(preds, ignore_index=True)
    preds["actual_rank"] = preds.groupby(["model", "race_id"])["finish_rank"].rank(method="average")
    preds["abs_err"] = (preds["pred_rank"] - preds["actual_rank"]).abs()
    preds["provisional"] = preds["prior_finishes"] < PROVISIONAL_BELOW
    pairs = pd.concat(pairs, ignore_index=True) if pairs else pd.DataFrame()
    return dict(predictions=preds, pairs=pairs)


def race_metrics(g: pd.DataFrame) -> dict:
    """Metrics of one model on one race, from its prediction rows."""
    pred = g["pred_rank"].to_numpy()
    actual = g["actual_rank"].to_numpy(float)
    fin = g["finish_rank"].to_numpy(float)
    n = len(g)
    out = dict(n=n, mae_place=float(np.mean(np.abs(pred - actual))), mae_random=(n * n - 1) / (3 * n),
               spearman=float(spearmanr(pred, actual).statistic) if n > 1 else np.nan)
    k = min(10, n)
    out["top10_overlap"] = len(set(np.where(pred <= k)[0]) & set(np.argsort(actual, kind="mergesort")[:k])) / k
    if n >= 3:
        fav = int(np.argmin(pred))
        out.update(winner_hit=float(fin[fav] == 1), winner_on_podium=float(fin[fav] <= 3),
                   podium_exact=float(set(np.where(pred <= 3)[0]) == set(np.where(fin <= 3)[0])))
    out["mae_provisional"] = g.loc[g["provisional"], "abs_err"].mean()
    out["mae_established"] = g.loc[~g["provisional"], "abs_err"].mean()
    return out


def score(preds: pd.DataFrame) -> pd.DataFrame:
    """One row per model and race."""
    keys = ["model", "race_id", "date", "season", "sex", "meet_type", "conference", "window"]
    rows = [{**dict(zip(keys, key)), **race_metrics(g)} for key, g in preds.groupby(keys, sort=False)]
    return pd.DataFrame(rows)


def boot_ci(x, n_boot=N_BOOT, seed=SEED) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    m = x[np.random.default_rng(seed).integers(0, len(x), size=(n_boot, len(x)))].mean(1)
    return float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


def summary(metrics: pd.DataFrame, window: str, ref: str = "ssm") -> pd.DataFrame:
    """Per model on one window: MAE with its interval, and the paired gap to `ref`."""
    m = metrics[metrics["window"] == window]
    wide = m.pivot_table(index="race_id", columns="model", values="mae_place")
    rows = []
    for model in wide.columns:
        g = m[m["model"] == model]
        lo, hi = boot_ci(wide[model])
        row = dict(window=window, model=model, races=len(g), runners=int(g["n"].sum()),
                   mae=wide[model].mean(), ci_lo=lo, ci_hi=hi)
        if model != ref and ref in wide:
            d = wide[model] - wide[ref]
            row.update(gap_vs_ref=d.mean(), gap_lo=boot_ci(d)[0], gap_hi=boot_ci(d)[1],
                       better_than_ref_in=int((d < 0).sum()), worse_than_ref_in=int((d > 0).sum()))
        row.update(mae_conference=g.loc[g["meet_type"] == "conference", "mae_place"].mean(),
                   mae_nationals=g.loc[g["meet_type"] == "nationals", "mae_place"].mean(),
                   spearman=g["spearman"].mean(), top10_overlap=g["top10_overlap"].mean(),
                   winner_hits=int(g["winner_hit"].sum()), podium_exact_hits=int(g["podium_exact"].sum()))
        rows.append(row)
    return pd.DataFrame(rows).sort_values("mae").reset_index(drop=True)


def log_loss(pairs: pd.DataFrame) -> pd.DataFrame:
    """Mean pairwise log loss per model and window (lower = better-calibrated probabilities)."""
    p = pairs["p"].clip(1e-9, 1 - 1e-9)
    ll = -(pairs["y"] * np.log(p) + (1 - pairs["y"]) * np.log(1 - p))
    return pairs.assign(log_loss=ll).groupby(["window", "model"], as_index=False)["log_loss"].mean()
