"""Naive baselines that a rating model has to beat.

Both rank runners by their *place percentile* in earlier races, measured among
the U SPORTS finishers of each race: 0 = won, 1 = last.

- mode='last': percentile in the runner's most recent race.
- mode='mean': mean percentile over all races so far.

A runner with no earlier race gets percentile 0.5 (middle of the pack).
These ignore who was in the field, which is exactly the weakness the rating
models try to fix (finishing 10th at Nationals is not 10th at an invitational).
"""
from __future__ import annotations

import numpy as np

from .common import Race, RatingModel


class PercentileBaseline(RatingModel):
    def __init__(self, mode: str = "mean", unseen: float = 0.5, **kw):
        super().__init__(**kw)
        if mode not in ("mean", "last"):
            raise ValueError("mode must be 'mean' or 'last'")
        self.mode, self.unseen = mode, unseen
        self.name = f"baseline_{mode}_pct"
        self.history: dict[str, list[float]] = {}

    def _pct(self, a: str) -> float:
        h = self.history.get(a)
        if not h:
            return self.unseen
        return h[-1] if self.mode == "last" else float(np.mean(h))

    def scores(self, athlete_ids):
        return np.array([-self._pct(a) for a in athlete_ids], float)

    def _plan_update(self, race: Race) -> dict[str, float]:
        f = race.finishers(usports_only=True)
        n = len(f)
        if n < 2:
            return {}
        pct = (f["finish_rank"].to_numpy() - 1) / (n - 1)
        return dict(zip(f["athlete_id"], pct.astype(float)))

    def _apply(self, athlete, payload, race):
        self.history.setdefault(athlete, []).append(float(payload))
        # `ratings` holds the current percentile so snapshots list the athlete
        self.ratings[athlete] = self._pct(athlete)

    def new_season(self, year: int) -> None:
        # percentiles carry over unchanged; regression is not meaningful here
        self.n_races_season = {}
        if self.season is not None and year <= self.season:
            raise ValueError("seasons must increase")
        self.season = year
