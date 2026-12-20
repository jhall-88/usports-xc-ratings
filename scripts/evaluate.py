"""Score every model on every test window and write predictions/.

    python scripts/evaluate.py

One walk from 2010 to 2026. 2017-19 is v3's validation window, 2021-23 its first test and
the tuning window for v4 and v5, 2024-26 the test of all three.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from models import build  # noqa: E402
from models.common import load_dataset  # noqa: E402
from models.evaluate import WINDOWS, log_loss, score, summary, walk  # noqa: E402

OUT = ROOT / "predictions"


def debutants(preds: pd.DataFrame) -> pd.DataFrame:
    """MAE for championship debutants (no earlier race in the model) against everyone else, per model and window."""
    p = preds.assign(group=lambda d: d["n_races"].eq(0).map({True: "debutant", False: "returning"}))
    g = p.groupby(["window", "model", "group"])
    return g.agg(rows=("abs_err", "size"), races=("race_id", "nunique"), mae=("abs_err", "mean")).reset_index()


def main() -> int:
    races = load_dataset()
    res = walk(build(), races)
    preds, metrics = res["predictions"], score(res["predictions"])
    OUT.mkdir(exist_ok=True)
    cols = ["model", "window", "race_id", "date", "sex", "meet_type", "athlete_id", "name_raw", "team_code",
            "pred_rank", "actual_rank", "abs_err", "rating", "n_races", "provisional"]
    for (model, w), g in preds.groupby(["model", "window"]):
        g[cols].to_csv(OUT / f"{model}_{w}.csv", index=False)
    metrics.to_csv(OUT / "per_race.csv", index=False)
    summ = pd.concat([summary(metrics, w) for w in WINDOWS], ignore_index=True)
    summ = summ.merge(log_loss(res["pairs"]), on=["window", "model"], how="left")
    summ.to_csv(OUT / "summary.csv", index=False, float_format="%.4f")
    debutants(preds).to_csv(OUT / "debutants.csv", index=False, float_format="%.4f")
    print(summ[["window", "model", "races", "mae", "ci_lo", "ci_hi", "gap_vs_ref", "winner_hits", "log_loss"]]
          .to_string(index=False, float_format="%.3f"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
