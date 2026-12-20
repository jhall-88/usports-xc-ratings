"""v5: the state-space model plus the squad prior for championship debutants.

A runner with no result at all who turns up at a championship (conference or Nationals) has been picked for
their school's championship squad, usually its top seven. So instead of the generic newcomer prior, v5 predicts
them at their squad's level:

    S = mean ability of the K = 7 fastest same-sex runners of the runner's team seen this season before the race

with at least 3 such runners needed (otherwise the generic prior is kept). `deb_w` weighs S (1 = at the squad's
average). Their prior SD is also narrowed to `sq_sd_mult` x debut_sd, because a squad-prior debutant is much
better pinned down than an unknown newcomer; this changes probabilities only, never the predicted order.

Everything else, including the fit, is the v3/v4 state-space model. Debuts at invitationals keep the generic
prior: squads there are 10 to 20 deep and include walk-ons, so the team says little.

The debutant's team is the team on their own entry in the race being predicted; nothing else about that race is
used.
"""
from __future__ import annotations

import numpy as np

from .common import TARGET_MEET_TYPES, Race
from .ssm import StateSpaceLogTime

SQUAD_K = 7          # the championship squad: a team's 7 fastest runners
SQUAD_MIN = 3        # fewer active runners than this: generic prior


class SquadSSM(StateSpaceLogTime):
    """StateSpaceLogTime + the championship squad prior and its narrower SD."""
    name = "ssm_v5"

    def __init__(self, deb_w: float = 1.0, sq_sd_mult: float = 1.0, squad_k: int = SQUAD_K,
                 squad_min: int = SQUAD_MIN, **kw):
        super().__init__(**kw)
        if sq_sd_mult <= 0:
            raise ValueError("sq_sd_mult must be > 0")
        self.deb_w, self.sq_sd_mult = float(deb_w), float(sq_sd_mult)
        self.squad_k, self.squad_min = int(squad_k), int(squad_min)
        self._race_ctx: tuple[bool, dict[str, str]] | None = None   # (is championship, athlete -> entry team)
        self._squads: dict[str, float | None] | None = None
        self.prior_source: dict[str, str] = {}      # for the race being predicted: debutant -> 'squad' | 'generic'

    def update_day(self, races):
        self._race_ctx, self._squads, self.prior_source = None, None, {}
        super().update_day(races)

    def predict(self, race: Race):
        is_champ = race.meet_type in TARGET_MEET_TYPES
        team: dict[str, str] = {}
        if is_champ and "team_code" in race.results.columns:
            u = race.results[race.results["is_usports"] == 1]
            team = {a: str(t) for a, t in zip(u["athlete_id"], u["team_code"]) if str(t).strip()}
        self._race_ctx, self._squads, self.prior_source = (is_champ, team), None, {}
        return super().predict(race)

    def squad_strengths(self) -> dict[str, float | None]:
        """team -> S, from runners seen this season before the race date (same sex)."""
        if self._squads is not None:
            return self._squads
        self._ensure_fit()
        date, season, sex = self._context()
        by_team: dict[str, list[float]] = {}
        for a, s in self.season_of.items():
            if s != season or a not in self.mu or self.last_date.get(a) is None or self.last_date[a] >= date:
                continue
            if sex is not None and self.sex_of.get(a) != sex:
                continue
            t = self.team_of.get(a)
            if t:
                by_team.setdefault(t, []).append(self.mu[a])
        self._squads = {t: (float(np.mean(sorted(v)[:self.squad_k])) if len(v) >= self.squad_min else None)
                        for t, v in by_team.items()}
        return self._squads

    def squad_prior(self, athlete: str) -> float | None:
        if self._race_ctx is None:
            return None
        t = self._race_ctx[1].get(athlete)
        return None if not t else self.squad_strengths().get(t)

    def _mean(self, athlete: str) -> float:
        mu = super()._mean(athlete)
        ctx = self._race_ctx
        if ctx is None or not ctx[0] or athlete in self.mu:
            return mu
        S = self.squad_prior(athlete)                    # a true debutant at a championship
        self.prior_source[athlete] = "generic" if S is None else "squad"
        return mu if (S is None or not self.deb_w) else mu + self.deb_w * S

    def squad_debut_sd(self, athlete: str) -> float | None:
        """The narrowed prior SD of a squad-prior championship debutant; None for anyone else."""
        if (not self.deb_w or self.sq_sd_mult == 1.0 or athlete in self.mu or self._race_ctx is None
                or not self._race_ctx[0] or self.squad_prior(athlete) is None):
            return None
        return self.sq_sd_mult * self.debut_sd

    def prior_var(self, athlete, date, season, post=None) -> float:
        sd = self.squad_debut_sd(athlete) if athlete not in self.mu else None
        if sd is not None:
            return sd ** 2
        return super().prior_var(athlete, date, season, post)
