"""Seb Saville's 2021 z-score rating, the benchmark every model has to beat.

His formula as a clean walk-forward model: K = 800 for a runner's first race, then K_after (400 in his sheet;
this project's tuned version uses 600), and the time mean and SD over the race's field.

    new = R + K * (Phi(z) - E)
    z   = (mean_time - time) / sd_time            (field of the race)
    E   = 1 / (1 + 10 ** ((mean_R_field - R) / 400))

An exact replica of his spreadsheet, quirks included, was checked against his cached values (99.8% of
runner-races within one point). The replica needs his workbook, which isn't redistributed, so it isn't here.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.stats import norm

from .common import Race, RatingModel


def seb_update(R, time_s, mean_t, sd_t, mean_R, K):
    """Seb's update for arrays of runners. Returns the new ratings."""
    R = np.asarray(R, float)
    z = (mean_t - np.asarray(time_s, float)) / sd_t
    E = 1.0 / (1.0 + 10.0 ** ((mean_R - R) / 400.0))
    return R + np.asarray(K, float) * (norm.cdf(z) - E)


class SebModel(RatingModel):
    """Seb's formula on the common interface.

    field: who forms the mean/SD of time and the mean rating ('all' finishers,
           as Seb did, or 'usports' only).
    rated: who gets a rating update ('all' as Seb did, or 'usports').
    """
    name = "seb"
    prob_scale = 400.0      # E in his formula is an Elo logistic on a 400-point scale

    def __init__(self, k_first: float = 800.0, k_after: float = 400.0, field: str = "all",
                 rated: str = "all", **kw):
        super().__init__(**kw)
        if field not in ("all", "usports") or rated not in ("all", "usports"):
            raise ValueError("field/rated must be 'all' or 'usports'")
        self.k_first, self.k_after, self.field, self.rated = k_first, k_after, field, rated
        if field == "usports" or rated == "usports":
            self.name = f"seb_{field}_{rated}"

    def _plan_update(self, race: Race) -> dict[str, float]:
        f = race.finishers(usports_only=(self.field == "usports"))
        f = f[f["time_s"].notna()]
        if len(f) < 3 or f["time_s"].std(ddof=1) <= 0:
            return {}
        ids = f["athlete_id"].tolist()
        R = np.array([self.rating_of(a) for a in ids])
        K = np.array([self.k_first if self.n_races.get(a, 0) == 0 else self.k_after for a in ids])
        new = seb_update(R, f["time_s"].to_numpy(), f["time_s"].mean(), f["time_s"].std(ddof=1),
                         R.mean(), K)
        keep = np.ones(len(ids), bool) if self.rated == "all" else (f["is_usports"].to_numpy() == 1)
        return {a: float(n - r) for a, n, r, k in zip(ids, new, R, keep) if k}
