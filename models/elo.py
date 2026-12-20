"""Head-to-head (pairwise) Elo for cross-country races.

Each race is treated as a round-robin: every pair of U SPORTS finishers is one
game, won by whoever finished ahead (a dead heat is a draw). For runner i in a
field of n:

    S_i = sum_j [i beat j] + 0.5 [tie]          actual "wins" (0..n-1)
    E_i = sum_j 1 / (1 + 10 ** ((R_j - R_i) / scale))   expected wins
    delta_i = K_i * (S_i - E_i) / (n - 1)

Dividing by (n - 1) turns the sum into an average per opponent, so one
100-runner race moves a rating about as much as one 10-runner race instead of
ten times as much. K is then the largest possible change in one race.

Field-size normalisation (`field_exp`, gamma): the divisor is generalised to
(n - 1)^gamma * ref^(1 - gamma) with ref = 49 (a 50-runner race), so K keeps the
same meaning at n = 50 for every gamma:

    delta_i = K_i * (S_i - E_i) / (n - 1) * ((n - 1) / 49) ** (1 - gamma)

gamma = 1 is the per-opponent average above (big and small races move ratings
equally), gamma = 0 is classic multi-player Elo (each pair counts fully, so a
150-runner Nationals moves ratings ~3x more than a 50-runner race), and
gamma = 0.5 is in between.

K can shrink with experience:  K_i = k_min + (k0 - k_min) * exp(-n_i / k_tau),
where n_i is the runner's number of rated races so far (k_tau=None: K = k0).

Only `is_usports == 1` finishers are paired; everyone else is removed first,
so a guest or NCAA runner never moves a U SPORTS rating. DNFs are not rated.
"""
from __future__ import annotations

import math

import numpy as np

from .common import Race, RatingModel


class PairwiseElo(RatingModel):
    name = "elo_pairwise"

    def __init__(self, k0: float = 250.0, k_min: float = 100.0, k_tau: float | None = 3.0,
                 scale: float = 400.0, field_exp: float = 1.0, field_ref: int = 49, **kw):
        super().__init__(**kw)
        self.k0, self.k_min, self.k_tau, self.scale = k0, k_min, k_tau, scale
        self.field_exp, self.field_ref = float(field_exp), int(field_ref)
        self.prob_scale = scale

    def k_for(self, n_races: int) -> float:
        if self.k_tau is None:
            return self.k0
        return self.k_min + (self.k0 - self.k_min) * math.exp(-n_races / self.k_tau)

    def _plan_update(self, race: Race) -> dict[str, float]:
        f = race.finishers(usports_only=True)
        n = len(f)
        if n < 2:
            return {}
        ids = f["athlete_id"].tolist()
        R = np.array([self.rating_of(a) for a in ids])
        rank = f["finish_rank"].to_numpy()
        # S[i, j] = 1 if i ahead of j, 0.5 tie, 0 behind (diagonal ignored)
        S = (rank[:, None] < rank[None, :]).astype(float) + 0.5 * (rank[:, None] == rank[None, :])
        E = 1.0 / (1.0 + 10.0 ** ((R[None, :] - R[:, None]) / self.scale))
        np.fill_diagonal(S, 0.0)
        np.fill_diagonal(E, 0.0)
        avg = (S.sum(1) - E.sum(1)) / (n - 1) * ((n - 1) / self.field_ref) ** (1.0 - self.field_exp)
        K = np.array([self.k_for(self.n_races.get(a, 0)) for a in ids])
        return {a: float(k * d) for a, k, d in zip(ids, K, avg)}

    def win_probability(self, a: str, b: str) -> float:
        """P(a finishes ahead of b) under the Elo logistic."""
        return 1.0 / (1.0 + 10.0 ** ((self.rating_of(b) - self.rating_of(a)) / self.scale))
