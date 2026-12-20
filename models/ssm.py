"""The state-space log-time model (v3, and v4 with re-tuned settings).

    log(time_ir) = m_r + a_i(t) + e_ir,     e_ir ~ N(0, noise^2)
    a_i(t') = a_i(t) + random walk,         Var grows with the gap t' - t

- a_i(t): runner i's ability on day t, in log-time units (lower = faster), relative to the pool.
- Between races ability drifts: the variance grows by drift^2 per 365 days, plus season_jump^2 for every
  season boundary crossed. A two-year gap (2020 was cancelled) widens it but never resets it.
- m_r: the race effect (course, distance, weather, day), estimated with everyone else in the race.
- Huber: a result more than `huber` noise SDs from expectation counts for less, so one bad day, a fall or a
  jog-in moves a rating only as far as a `huber`-SD result would.
- Debuts: a runner seen for the first time starts at the level of a typical debut with SD debut_sd.
- Field: only U SPORTS finishers with a time; races with fewer than `min_timed` of them are skipped.

The whole history is solved jointly (the smoothed posterior a full-covariance Kalman filter would carry), refit
before each prediction from everything seen so far.

Predictions: P(i ahead of j) = Phi((mu_j - mu_i) / sqrt(P_i + P_j + 2 noise^2)), each P carried forward to the
race date. Without Huber, scaling every variance by the same factor leaves the order unchanged, so tuning searches
the variance ratios and huber, then sets noise on the pairwise log loss.

`ratings` holds -100 * mu: roughly "% faster than the pool average".
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd
from scipy.stats import norm

from .common import Race, RatingModel


def fit_state_space(ath: np.ndarray, race: np.ndarray, y: np.ndarray, t_days: np.ndarray, season: np.ndarray,
                    noise: float, drift: float, season_jump: float, debut_sd: float, huber: float | None,
                    n_iter: int = 4, var_floor: float = 1e-10):
    """Posterior mode of the state-space log-time model given every observation so far.

    Observations k = 0..N-1 (one per athlete-race, in time order within each athlete): y_k = m[race_k] +
    x_k + e_k. Each observation has its own state x_k (the athlete's ability that day). Consecutive states
    of one athlete are linked by the random walk, x_k - x_prev ~ N(0, drift^2 dt/365 + season_jump^2 ds);
    an athlete's first state has the debut prior N(0, debut_sd^2). Race effects are free (a tiny ridge on
    their offset from each race's median time, for identification only).

    This is the joint Gaussian posterior that a full-covariance Kalman filter would carry; the last state
    of each athlete equals the filtered estimate on that day. Huber: iteratively reweighted (an outlying
    result's noise variance is inflated by |r| / (huber * noise)).

    Returns (x, m, factor, n_states) where factor solves the normal equations (for posterior variances).
    """
    import scipy.sparse as sp
    from scipy.sparse.linalg import splu

    N = len(y)
    R = int(race.max()) + 1
    # centre each race on its median time so the identification ridge on race effects is harmless
    med = np.array(pd.Series(y).groupby(race).median().reindex(range(R)).to_numpy())
    yc = y - med[race]
    # random-walk links between consecutive observations of the same athlete
    order = np.lexsort((t_days, ath))
    same = ath[order][1:] == ath[order][:-1]
    k1, k0 = order[1:][same], order[:-1][same]
    dt_ = np.maximum(t_days[k1] - t_days[k0], 0.0)
    ds_ = np.maximum(season[k1] - season[k0], 0.0)
    link_var = np.maximum(drift ** 2 * dt_ / 365.0 + season_jump ** 2 * ds_, var_floor)
    lp = 1.0 / link_var
    first = np.ones(N, bool)
    first[k1] = False
    s2 = noise ** 2
    # fixed part of the precision matrix: chain links + debut prior + race ridge
    rows = np.concatenate([k0, k1, k0, k1])
    cols = np.concatenate([k0, k1, k1, k0])
    vals = np.concatenate([lp, lp, -lp, -lp])
    fixed = sp.coo_matrix((vals, (rows, cols)), shape=(N + R, N + R)).tocsr()
    fixed = fixed + sp.diags(np.concatenate([np.where(first, 1.0 / debut_sd ** 2, 0.0), np.full(R, 1e-6 / s2)]))
    om = np.ones(N)
    obs_idx = np.arange(N)
    for it in range(n_iter if huber else 1):
        wv = om / s2
        A = sp.coo_matrix((np.concatenate([wv, wv, wv, wv]),
                           (np.concatenate([obs_idx, N + race, obs_idx, N + race]),
                            np.concatenate([obs_idx, N + race, N + race, obs_idx]))), shape=(N + R, N + R)).tocsr()
        H = (fixed + A).tocsc()
        b = np.concatenate([wv * yc, np.bincount(race, wv * yc, R)])
        fac = splu(H)
        sol = fac.solve(b)
        x, mc = sol[:N], sol[N:]
        if huber:
            r = np.abs(yc - x - mc[race]) / noise
            om = np.where(r <= huber, 1.0, huber / np.maximum(r, 1e-12))
    return x, mc + med, fac, N


class StateSpaceLogTime(RatingModel):
    """The state-space log-time model, refit on everything seen so far before each prediction.

    A newcomer is predicted at the level of a typical debut, which the fit learns. Race effects are
    re-estimated from all races (a course raced early in the season by mostly newcomers is corrected once
    those runners race elsewhere), and the correlations between runners who shared a race are kept.
    """
    name = "ssm"

    def __init__(self, noise: float = 0.025, drift: float = 0.025, season_jump: float = 0.025,
                 debut_sd: float = 0.2, huber: float | None = 2.0, field: str = "usports", min_timed: int = 5,
                 **kw):
        kw.setdefault("initial_rating", 0.0)
        super().__init__(**kw)
        if field not in ("usports", "all"):
            raise ValueError("field must be 'usports' or 'all'")
        self.noise, self.drift, self.season_jump = float(noise), float(drift), float(season_jump)
        self.debut_sd, self.huber, self.field, self.min_timed = float(debut_sd), huber, field, int(min_timed)
        self.obs: list[tuple[str, str, dt.date, int, float, str]] = []   # athlete, race, date, season, y, sex
        self.mu: dict[str, float] = {}
        self.season_of: dict[str, int] = {}
        self.race_effect: dict[str, float] = {}
        self._fits: dict[str, tuple] = {}         # sex -> (factor, last-state index per athlete, N)
        self._pv_cache: dict[str, float] = {}
        self._fit_key = None
        self._ctx: tuple[dt.date, int, str] | None = None

    def _plan_update(self, race: Race) -> dict:
        f = race.finishers(usports_only=(self.field == "usports"))
        f = f[f["time_s"].notna() & (f["time_s"] > 0)]
        if len(f) < self.min_timed:
            return {}
        return {a: (race.race_id, race.date, race.season, math.log(t), race.sex)
                for a, t in zip(f["athlete_id"], f["time_s"])}

    def _apply(self, athlete, payload, race):
        rid, d, season, y, sex = payload
        self.obs.append((athlete, rid, d, season, y, sex))
        self.season_of[athlete] = season
        self.ratings.setdefault(athlete, 0.0)

    def update_day(self, races):
        self._ctx = None
        super().update_day(races)

    def _ensure_fit(self) -> None:
        key = len(self.obs)
        if self._fit_key == key or not self.obs:
            return
        df = pd.DataFrame(self.obs, columns=["athlete_id", "race_id", "date", "season", "y", "sex"])
        d0 = min(df["date"])
        df["t"] = [(d - d0).days for d in df["date"]]
        self.mu, self.race_effect, self._fits, self._pv_cache = {}, {}, {}, {}
        for sex, g in df.groupby("sex"):
            ai, aids = pd.factorize(g["athlete_id"])
            ri, rids = pd.factorize(g["race_id"])
            t = g["t"].to_numpy(float)
            x, m, fac, N = fit_state_space(ai, ri, g["y"].to_numpy(), t, g["season"].to_numpy(float),
                                           self.noise, self.drift, self.season_jump, self.debut_sd, self.huber)
            last = pd.Series(np.arange(len(g))).groupby(ai).agg(lambda s: s.iloc[np.argmax(t[s.to_numpy()])])
            last_idx = {aids[i]: int(k) for i, k in last.items()}
            self.mu.update({a: float(x[k]) for a, k in last_idx.items()})
            self.race_effect.update(zip(rids, m))
            self._fits[sex] = (fac, last_idx, N)
        for a, v in self.mu.items():
            self.ratings[a] = -100.0 * v
        self._fit_key = key

    def _post_var(self, ids: list[str]) -> dict[str, float]:
        """Posterior variance of each athlete's last state (multiple-RHS solve on the stored factor)."""
        need = [a for a in ids if a in self.mu and a not in self._pv_cache]
        by_sex: dict[str, list[str]] = {}
        for a in need:
            by_sex.setdefault(self.sex_of.get(a, a[:1]), []).append(a)
        for sex, aa in by_sex.items():
            fac, last_idx, N = self._fits[sex]
            n = fac.shape[0]
            E = np.zeros((n, len(aa)))
            for j, a in enumerate(aa):
                E[last_idx[a], j] = 1.0
            Z = fac.solve(E)
            for j, a in enumerate(aa):
                self._pv_cache[a] = float(Z[last_idx[a], j])
        return {a: self._pv_cache.get(a, np.nan) for a in ids}

    def _context(self):
        if self._ctx is not None:
            return self._ctx
        d = (self._last_update_date + dt.timedelta(days=1)) if self._last_update_date else dt.date.min
        return d, (self.season if self.season is not None else 0), None

    def prior_var(self, athlete: str, date: dt.date, season: int, post: float | None = None) -> float:
        if athlete not in self.mu:
            return self.debut_sd ** 2
        days = max((date - self.last_date[athlete]).days, 0)
        seasons = max(season - self.season_of[athlete], 0)
        if post is None:
            post = self._post_var([athlete])[athlete]
        return post + self.drift ** 2 * days / 365.0 + self.season_jump ** 2 * seasons

    def _mean(self, athlete: str) -> float:
        """Predicted ability on the context date: the athlete's last state."""
        return self.mu.get(athlete, 0.0)

    def predict(self, race: Race) -> pd.DataFrame:
        self._ctx = (race.date, race.season, race.sex)
        return super().predict(race)

    def scores(self, athlete_ids):
        self._ensure_fit()
        s = math.sqrt(2.0) * self.noise
        return np.array([-self._mean(a) / s for a in athlete_ids], float)

    def rating_of(self, athlete: str) -> float:
        self._ensure_fit()
        return -100.0 * self._mean(athlete)

    def rating_sd(self, athlete: str) -> float:
        self._ensure_fit()
        d, season, _ = self._context()
        return 100.0 * math.sqrt(self.prior_var(athlete, d, season))

    def pair_prob_matrix(self, athlete_ids) -> np.ndarray:
        ids = list(athlete_ids)
        self._ensure_fit()
        d, season, _ = self._context()
        pv = self._post_var(ids)
        mu = np.array([self._mean(a) for a in ids])
        v = np.array([self.prior_var(a, d, season, pv.get(a)) for a in ids])
        z = (mu[None, :] - mu[:, None]) / np.sqrt(v[:, None] + v[None, :] + 2 * self.noise ** 2)
        return norm.cdf(z)

    def ratings_snapshot(self):
        self._ensure_fit()
        return super().ratings_snapshot()
