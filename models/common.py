"""What every model shares: the race data, the loader, and the rating-model interface.

A model sees races strictly in date order, one calendar day at a time:

    for day, races in group_by_date(all_races):
        for race in races_to_score_today:
            preds = model.predict(race)     # uses only what was seen before `day`
        model.update_day(races)             # all races that day, simultaneously

`update_day` plans every race's update from the same pre-day state and only then applies them, so two races on
the same day can't leak into each other. A race with `rated = False` (intrasquad, time trial, fewer than five
U SPORTS finishers) never moves a rating and is never a prediction target.

`pair_prob_matrix(ids)` returns P[i, j] = P(i finishes ahead of j) for models that make a probability statement.
"""
from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
TARGET_MEET_TYPES = ("conference", "nationals")      # the races the models are scored on


@dataclass
class Race:
    race_id: str
    meet_id: str
    season: int
    date: dt.date
    sex: str
    meet_type: str = ""
    conference: str = ""
    results: pd.DataFrame = field(default_factory=pd.DataFrame)
    rated: bool = True          # False: kept for history, never used by models

    @property
    def is_target(self) -> bool:
        return self.rated and self.meet_type in TARGET_MEET_TYPES

    def finishers(self, usports_only: bool = True) -> pd.DataFrame:
        """Finishers in finishing order, with `finish_rank` 1..n among the subset.

        Order is by place, then time. Ties in place keep the same rank
        (method='min'), so a dead heat stays a dead heat.
        """
        r = self.results
        r = r[r["status"] == "FIN"]
        if usports_only:
            r = r[r["is_usports"] == 1]
        r = r.sort_values(["place", "time_s", "athlete_id"], na_position="last", kind="mergesort")
        r = r.drop_duplicates("athlete_id", keep="first").copy()
        key = r["place"].where(r["place"].notna(), r["time_s"])
        r["finish_rank"] = key.rank(method="min").astype(int) if len(r) else []
        return r.reset_index(drop=True)


def load_dataset(data: Path | str = DATA, seasons=None, include_status=("ok", "partial")) -> list[Race]:
    """Every race with results in `data/` (a copy of a usports-xc-data release), in date order."""
    data = Path(data)
    read = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)  # noqa: E731
    races = read(data / "races.csv")
    meets = read(data / "meets.csv")
    meet_info = meets.set_index("meet_id")[["meet_type", "conference"]].to_dict("index")
    files = sorted((data / "results").glob("results_*.csv"))
    if seasons is not None:
        files = [f for f in files if int(f.stem.split("_")[1]) in seasons]
    res = pd.concat([read(f) for f in files], ignore_index=True)
    res["place"] = pd.to_numeric(res["place"], errors="coerce")
    res["time_s"] = pd.to_numeric(res["time_s"], errors="coerce")
    res["is_usports"] = pd.to_numeric(res["is_usports"], errors="coerce").fillna(0).astype(int)
    res["status"] = res["status"].str.upper().replace("", "FIN")
    by_race = dict(tuple(res.groupby("race_id", sort=False)))
    out: list[Race] = []
    for row in races.itertuples(index=False):
        if include_status and row.parse_status not in include_status:
            continue
        if seasons is not None and int(row.season) not in seasons:
            continue
        r = by_race.get(row.race_id)
        if r is None:
            continue
        info = meet_info.get(row.meet_id, {})
        out.append(Race(race_id=row.race_id, meet_id=row.meet_id, season=int(row.season),
                        date=dt.date.fromisoformat(row.date), sex=row.sex,
                        meet_type=info.get("meet_type", row.race_type), conference=info.get("conference", ""),
                        results=r.reset_index(drop=True), rated=str(row.rated).strip() != "0"))
    out.sort(key=lambda r: (r.date, r.sex, r.race_id))
    return out


def group_by_date(races: list[Race]) -> list[tuple[dt.date, list[Race]]]:
    """Races grouped by calendar date, in date order."""
    days: dict[dt.date, list[Race]] = {}
    for r in sorted(races, key=lambda r: (r.date, r.sex, r.race_id)):
        days.setdefault(r.date, []).append(r)
    return sorted(days.items())


class RatingModel(ABC):
    name: str = "base"

    prob_scale: float | None = None     # logistic scale of P(i ahead of j) on score difference

    def __init__(self, initial_rating: float = 1000.0, provisional_races: int = 2,
                 carryover: float = 1.0, regress_to: str = "mean",
                 debut_offset: float = 0.0, team_prior: float = 0.0, team_window_days: int = 400):
        if not 0.0 <= carryover <= 1.0:
            raise ValueError("carryover must be in [0, 1]")
        if regress_to not in ("mean", "initial"):
            raise ValueError("regress_to must be 'mean' or 'initial'")
        self.initial_rating = float(initial_rating)
        self.provisional_races = int(provisional_races)
        self.carryover = float(carryover)
        self.regress_to = regress_to
        self.debut_offset = float(debut_offset)
        self.team_prior = float(team_prior)
        self.team_window_days = int(team_window_days)
        self.debut_prior: dict[str, float] = {}     # athlete -> first rating (fixed at first sight)
        self.team_of: dict[str, str] = {}          # athlete -> latest U SPORTS team code
        self.sex_of: dict[str, str] = {}           # athlete -> sex of the races they ran
        self.ratings: dict[str, float] = {}
        self.n_races: dict[str, int] = {}          # career rated races
        self.n_races_season: dict[str, int] = {}   # rated races this season
        self.last_date: dict[str, dt.date] = {}
        self.season: int | None = None
        self._last_update_date: dt.date | None = None

    # ------------------------------------------------------------------ API
    def predict(self, race: Race) -> pd.DataFrame:
        """Expected order of the race's U SPORTS finishers, before the update.

        Returns one row per entrant: athlete_id, score (higher = expected to
        finish ahead), pred_rank (1 = expected winner), n_races, provisional.
        Ties in score are broken by athlete_id so output is deterministic.
        """
        self._guard_no_leakage(race.date)
        self._set_debut_priors([race])
        ent = race.finishers(usports_only=True)
        ids = ent["athlete_id"].tolist()
        out = pd.DataFrame({"athlete_id": ids, "score": self.scores(ids)})
        out["n_races"] = [self.n_races.get(a, 0) for a in ids]
        out["provisional"] = out["n_races"] < self.provisional_races
        order = out.sort_values(["score", "athlete_id"], ascending=[False, True], kind="mergesort")
        out.loc[order.index, "pred_rank"] = np.arange(1, len(out) + 1)
        out["pred_rank"] = out["pred_rank"].astype(int)
        return out

    def scores(self, athlete_ids: Iterable[str]) -> np.ndarray:
        """Score used to order athletes. Default: the rating (unseen -> initial)."""
        return np.array([self.rating_of(a) for a in athlete_ids], float)

    def update(self, race: Race) -> None:
        self.update_day([race])

    def update_day(self, races: list[Race]) -> None:
        if not races:
            return
        dates = {r.date for r in races}
        if len(dates) != 1:
            raise ValueError("update_day takes races from a single date")
        day = dates.pop()
        if self._last_update_date is not None and day <= self._last_update_date:
            raise ValueError(f"races must arrive in date order ({day} after {self._last_update_date})")
        # races flagged rated=0 (intrasquads, time trials, < 5 U SPORTS finishers) never move a rating
        self._set_debut_priors([r for r in races if getattr(r, "rated", True)])
        plans = [(r, self._plan_update(r)) for r in races if getattr(r, "rated", True)]   # all from the same state
        for race, plan in plans:
            for athlete, payload in plan.items():
                self._apply(athlete, payload, race)
                self.n_races[athlete] = self.n_races.get(athlete, 0) + 1
                self.n_races_season[athlete] = self.n_races_season.get(athlete, 0) + 1
                self.last_date[athlete] = race.date
                self.sex_of[athlete] = race.sex
            res = race.results
            if "team_code" in res.columns:
                u = res[(res["is_usports"] == 1) & (res["team_code"].astype(str) != "")]
                for a, t in zip(u["athlete_id"], u["team_code"].astype(str)):
                    if a in plan:
                        self.team_of[a] = t
        self._last_update_date = day

    def new_season(self, year: int) -> None:
        """Start a new season: regress ratings toward the mean by (1 - carryover)."""
        if self.season is not None and year <= self.season:
            raise ValueError("seasons must increase")
        if self.season is not None and self.ratings and self.carryover < 1.0:
            target = (np.mean(list(self.ratings.values())) if self.regress_to == "mean"
                      else self.initial_rating)
            for a, r in self.ratings.items():
                self.ratings[a] = target + self.carryover * (r - target)
            self._regress_extra(target)
        self.n_races_season = {}
        self.season = year

    def ratings_snapshot(self) -> pd.DataFrame:
        ids = sorted(self.ratings)
        df = pd.DataFrame({
            "athlete_id": ids,
            "rating": [self.ratings[a] for a in ids],
            "score": self.scores(ids) if ids else [],
            "n_races": [self.n_races.get(a, 0) for a in ids],
            "n_races_season": [self.n_races_season.get(a, 0) for a in ids],
            "last_date": [self.last_date.get(a) for a in ids],
        })
        df["provisional"] = df["n_races"] < self.provisional_races
        return df.sort_values(["score", "athlete_id"], ascending=[False, True]).reset_index(drop=True)

    # ------------------------------------------------------- for subclasses
    @abstractmethod
    def _plan_update(self, race: Race) -> dict[str, Any]:
        """Return {athlete_id: payload} computed from the current state only.

        Must not mutate the model. The default `_apply` treats payload as a
        rating change (delta).
        """

    def _apply(self, athlete: str, payload: Any, race: Race) -> None:
        self.ratings[athlete] = self.ratings.get(athlete, self.initial_rating) + float(payload)

    def _regress_extra(self, target: float) -> None:
        """Hook for models with extra per-athlete state to regress (e.g. uncertainty)."""

    def rating_of(self, athlete: str) -> float:
        r = self.ratings.get(athlete)
        if r is not None:
            return r
        return self.debut_prior.get(athlete, self.initial_rating + self.debut_offset)

    def _set_debut_priors(self, races: list[Race]) -> None:
        """Fix the first rating of athletes seen for the first time (pre-day state)."""
        if self.team_prior == 0.0:
            return          # flat start (initial + offset) needs no bookkeeping
        new = []
        for race in races:
            res = race.results
            if "team_code" not in res.columns:
                continue
            f = res[(res["status"] == "FIN") & (res["is_usports"] == 1)]
            for a, t in zip(f["athlete_id"], f["team_code"].astype(str)):
                if a not in self.ratings and a not in self.debut_prior:
                    new.append((a, t, race.date, race.sex))
        if not new:
            return
        day = new[0][2]
        active = [a for a, d in self.last_date.items()
                  if a in self.ratings and (day - d).days <= self.team_window_days]
        pool: dict[str, list[float]] = {}
        team: dict[tuple[str, str], list[float]] = {}
        for a in active:
            sex = self.sex_of.get(a, "")
            pool.setdefault(sex, []).append(self.ratings[a])
            t = self.team_of.get(a)
            if t:
                team.setdefault((sex, t), []).append(self.ratings[a])
        base = self.initial_rating + self.debut_offset
        for a, t, _, sex in new:
            if a in self.debut_prior:
                continue
            tm = team.get((sex, t))
            if t and tm and len(tm) >= 2 and pool.get(sex):
                self.debut_prior[a] = base + self.team_prior * (float(np.mean(tm)) - float(np.mean(pool[sex])))
            else:
                self.debut_prior[a] = base

    def pair_prob_matrix(self, athlete_ids) -> np.ndarray | None:
        """P[i, j] = P(athlete i finishes ahead of j); None if the model has no probability."""
        if self.prob_scale is None:
            return None
        s = self.scores(list(athlete_ids))
        return 1.0 / (1.0 + 10.0 ** (-(s[:, None] - s[None, :]) / self.prob_scale))

    def _guard_no_leakage(self, day: dt.date) -> None:
        if self._last_update_date is not None and day <= self._last_update_date:
            raise RuntimeError(
                f"predict() for {day} after the model already saw races on {self._last_update_date}")
