"""Score every model on every test window and write predictions/.

    predictions/<model>.csv            one row per championship: error, predicted and actual winner
    predictions/summary.csv            per model and window: MAE with intervals, gaps to v3, winners called
    predictions/debutants.csv          championship debutants against everyone else
    predictions/runners/<model>_<window>.csv   every runner's predicted and actual place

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
from models.common import DATA, load_dataset  # noqa: E402
from models.evaluate import WINDOWS, log_loss, score, summary, walk  # noqa: E402

OUT = ROOT / "predictions"
FILE_NAMES = {"ssm": "v3", "ssm_v4": "v4", "ssm_v5": "v5"}      # other models keep their own names


def place(x: float) -> str:
    """A place as printed: 3, or 3.5 for a tie."""
    return f"{x:g}"


def championship_table(preds: pd.DataFrame, metrics: pd.DataFrame, model: str) -> pd.DataFrame:
    """One row per championship for one model: its error, and who it picked to win against who did."""
    names = pd.read_csv(DATA / "athletes.csv", dtype=str, keep_default_na=False).set_index("athlete_id")["display_name"]
    p = preds[preds["model"] == model]
    rows = []
    for r in metrics[metrics["model"] == model].itertuples():
        g = p[p["race_id"] == r.race_id]
        fav = g.loc[g["pred_rank"].idxmin()]
        win = g.loc[g["actual_rank"].idxmin()]
        rows.append(dict(
            season=r.season, championship=f"{r.season} {r.conference if r.meet_type == 'conference' else 'Nationals'} "
                                          f"{'Men' if r.sex == 'M' else 'Women'}",
            window=r.window, runners=r.n, mae=round(r.mae_place, 3), spearman=round(r.spearman, 3),
            winner_correct=bool(r.winner_hit), podium_correct=bool(r.podium_exact),
            predicted_winner=names.get(fav["athlete_id"], fav["name_raw"]), predicted_winner_place=place(fav["actual_rank"]),
            actual_winner=names.get(win["athlete_id"], win["name_raw"]), actual_winner_predicted_place=int(win["pred_rank"])))
    return pd.DataFrame(rows).sort_values(["season", "championship"]).reset_index(drop=True)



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
    for old in OUT.glob("**/*.csv"):
        old.unlink()
    (OUT / "runners").mkdir(parents=True, exist_ok=True)
    for (model, w), g in preds.groupby(["model", "window"]):
        g[cols].to_csv(OUT / "runners" / f"{FILE_NAMES.get(model, model)}_{w}.csv", index=False)
    for model in preds["model"].unique():
        championship_table(preds, metrics, model).to_csv(OUT / f"{FILE_NAMES.get(model, model)}.csv", index=False)
    summ = pd.concat([summary(metrics, w) for w in WINDOWS], ignore_index=True)
    summ = summ.merge(log_loss(res["pairs"]), on=["window", "model"], how="left")
    summ.to_csv(OUT / "summary.csv", index=False, float_format="%.4f")
    debutants(preds).to_csv(OUT / "debutants.csv", index=False, float_format="%.4f")
    print(summ[["window", "model", "races", "mae", "ci_lo", "ci_hi", "gap_vs_ref", "winner_hits", "log_loss"]]
          .to_string(index=False, float_format="%.3f"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
