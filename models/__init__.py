"""The rating models, and `build(version)` to make them from their tuned settings in `models/params/`.

    v3   ssm (state-space log-time), with elo, seb and two baselines as the benchmarks it was tested against
    v4   ssm_v4: the same model, re-tuned on 2011-2023
    v5   ssm_v5: v4 plus the squad prior for championship debutants
"""
from __future__ import annotations

import json
from pathlib import Path

from .baseline import PercentileBaseline
from .elo import PairwiseElo
from .seb import SebModel
from .ssm import StateSpaceLogTime
from .ssm_squad import SquadSSM

PARAMS = Path(__file__).resolve().parent / "params"
VERSIONS = ("v3", "v4", "v5")
ELO_PRIORS = {"flat": (0.0, 0.0), "low": (-100.0, 0.0), "team": (0.0, 0.5), "team_low": (-100.0, 0.5)}


def make_model(family: str, p: dict):
    """One model from its family name and settings (state-space variances are given as multiples of noise)."""
    if family == "elo":
        off, tp = ELO_PRIORS[p["prior"]]
        return PairwiseElo(k0=p["k"] * p["k_ratio"], k_min=p["k"], k_tau=None if p["k_ratio"] == 1 else 3.0,
                           field_exp=p["field_exp"], debut_offset=off, team_prior=tp, carryover=p["carryover"])
    if family == "seb":
        kf, ka = (float(k) for k in p["K"].split("/"))
        return SebModel(k_first=kf, k_after=ka, field=p["field"], rated=p["field"], carryover=p["carryover"])
    if family in ("ssm", "ssm_squad"):
        n = p["noise"]
        kw = dict(noise=n, drift=p["drift_ratio"] * n, season_jump=p["season_ratio"] * n,
                  debut_sd=p["debut_ratio"] * n, huber=p["huber"])
        if family == "ssm":
            return StateSpaceLogTime(**kw)
        return SquadSSM(deb_w=p["deb_w"], sq_sd_mult=p["sq_sd_mult"], **kw)
    if family in ("baseline_mean", "baseline_last"):
        return PercentileBaseline(mode=family.split("_")[1])
    raise ValueError(f"unknown model family {family!r}")


def build(*versions: str) -> list:
    """Every model of the given versions (default: all), named as in their params file."""
    out = []
    for v in versions or VERSIONS:
        for name, spec in json.loads((PARAMS / f"{v}.json").read_text())["models"].items():
            m = make_model(spec["family"], spec["params"])
            m.name = name
            out.append(m)
    return out
