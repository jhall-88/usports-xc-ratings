"""Write ratings/ from one walk-forward pass of the v5 model over data/.

    .venv/bin/python -I scripts/build_ratings.py

  athletes_{men,women}_<span>.csv   one row per rated U SPORTS athlete-season: ranks, team, conference, year of
                                    eligibility, score (round(rating x 100)) and its +-1 sd band, equivalent time,
                                    % vs the season's median, change vs the previous season, club races
  teams_<span>.csv                  team x season x sex: runners rated, top-5 / top-7 mean score, rank by top-5 mean
  championships_<span>.csv          each conference final and Nationals: projected place going in, score going in,
                                    actual place (top 50 at conference finals, top 100 at Nationals)
  xc_ratings_<span>.xlsx            the same as a workbook (scripts/workbook.py)
  README.md                         what the columns mean

Runners are grouped by `profile_id` (data/athletes.csv) for display only, so a linked club-only record adds its
races to the runner's profile; every score and rank comes from the athlete_id the model used.
"""
from __future__ import annotations

import hashlib
import io
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from models import build  # noqa: E402
from models.common import DATA, load_dataset  # noqa: E402
from models.ratings import prechamp_table, score, season_end_table, walk  # noqa: E402
from scripts.workbook import build_workbook  # noqa: E402

OUT = ROOT / "ratings"
TOP_CONF, TOP_NAT = 50, 100


def read(p: Path, **kw) -> pd.DataFrame:
    return pd.read_csv(p, dtype=str, keep_default_na=False, **kw)


def as_csv(df: pd.DataFrame) -> pd.DataFrame:
    """The table as its CSV text reads back (rounded values, blanks as missing): every published number is computed
    from the printed ratings."""
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)
    return pd.read_csv(buf, dtype={"athlete_id": str})


def results() -> pd.DataFrame:
    res = pd.concat([read(f, usecols=["race_id", "athlete_id", "year_of_eligibility", "is_usports"])
                     for f in sorted((DATA / "results").glob("results_*.csv"))], ignore_index=True)
    res["season"] = res.race_id.str[:4].astype(int)
    return res


def profiles() -> dict[str, str]:
    """athlete_id -> profile_id (display grouping only)."""
    a = read(DATA / "athletes.csv", usecols=["athlete_id", "profile_id"])
    return dict(zip(a.athlete_id, a.profile_id.where(a.profile_id != "", a.athlete_id)))


def club_races(res: pd.DataFrame, prof: dict[str, str]) -> dict:
    """(profile_id, season) -> races that season not run for a U SPORTS team, over every athlete_id of the profile."""
    r = res[res.is_usports != "1"].copy()
    r["profile"] = r.athlete_id.map(prof).fillna(r.athlete_id)
    return r.groupby(["profile", "season"]).race_id.nunique().to_dict()


def year_of_eligibility(res: pd.DataFrame) -> tuple[dict, dict]:
    """Year of eligibility as printed, per (athlete, race) and per (athlete, season) (the most printed value)."""
    r = res[(res.is_usports == "1") & (res.year_of_eligibility.str.strip() != "")]
    by_race = {(a, rid): y for a, rid, y in zip(r.athlete_id, r.race_id, r.year_of_eligibility.str.strip())}
    by_season = (r.groupby(["athlete_id", "season"]).year_of_eligibility
                 .agg(lambda s: s.str.strip().value_counts().index[0]).to_dict())
    return by_race, by_season


def athletes(se: pd.DataFrame, conf: dict, yos_season: dict, prof: dict, club: dict,
             seasons: list[int]) -> pd.DataFrame:
    d = se.sort_values(["season", "rank"])
    d["conference"] = d.team.map(conf).fillna("")
    d["rank"] = d["rank"].astype("Int64")
    d["conference_rank"] = d.groupby(["season", "conference"]).rating.rank(ascending=False, method="min").astype("Int64")
    d.loc[d.conference == "", "conference_rank"] = pd.NA
    d["year_of_eligibility"] = [yos_season.get((a, s), "") for a, s in zip(d.athlete_id, d.season)]
    d["score"] = d.rating.map(score).astype("Int64")
    prev_season = dict(zip(seasons[1:], seasons[:-1]))          # 2020 had no season: 2021 compares with 2019
    prev = d.set_index(["athlete_id", "season"]).score
    d["change_vs_prev_season"] = pd.array(
        [r - prev[(a, prev_season[s])] if (a, prev_season.get(s)) in prev.index else pd.NA
         for a, s, r in zip(d.athlete_id, d.season, d.score)], dtype="Int64")
    d["profile"] = d.athlete_id.map(prof).fillna(d.athlete_id)
    return pd.DataFrame({
        "season": d.season, "rank": d["rank"], "conference_rank": d.conference_rank, "name": d.name,
        "team": d.team, "conference": d.conference, "year_of_eligibility": d.year_of_eligibility,
        "races_season": d.races_season, "score": d.score,
        "score_low": (d.rating - d.rating_sd).map(score).astype("Int64"),
        "score_high": (d.rating + d.rating_sd).map(score).astype("Int64"),
        "equiv_time": d.equiv_time, "std_distance": d.std_distance, "pct_vs_median": d.pct_vs_median.round(2),
        "change_vs_prev_season": d.change_vs_prev_season, "provisional": d.provisional,
        "club_races_season": pd.array([club.get((p, s), 0) for p, s in zip(d.profile, d.season)], dtype="Int64"),
    })


def teams(men: pd.DataFrame, women: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sex, d in (("M", men), ("F", women)):
        for (season, team), g in d.groupby(["season", "team"]):
            r = g.score.astype(float).sort_values(ascending=False)
            rows.append(dict(season=season, sex=sex, team=team, conference=g.conference.iloc[0],
                             runners_rated=len(r), top5_mean_score=score(r.head(5).mean() / 100) if len(r) >= 5 else pd.NA,
                             top7_mean_score=score(r.head(7).mean() / 100) if len(r) >= 7 else pd.NA,
                             best_score=int(r.iloc[0])))
    t = pd.DataFrame(rows)
    for c in ("top5_mean_score", "top7_mean_score", "best_score"):
        t[c] = t[c].astype("Int64")
    t["rank_top5"] = t.groupby(["season", "sex"]).top5_mean_score.rank(ascending=False, method="min").astype("Int64")
    return t.sort_values(["season", "sex", "rank_top5", "team"], na_position="last")


def championships(pc: pd.DataFrame, yos_race: dict) -> pd.DataFrame:
    p = pc.assign(season=pc.date.str[:4].astype(int))
    nat = p.label.str.contains(" NAT ", regex=False)
    p = p[(nat & (p.pred_place <= TOP_NAT)) | (~nat & (p.pred_place <= TOP_CONF))]
    p = p.sort_values(["date", "race_id", "pred_place"])
    return pd.DataFrame({
        "season": p.season, "championship": p.label, "race_id": p.race_id, "date": p.date,
        "projected_place": p.pred_place, "name": p.name, "team": p.team,
        "year_of_eligibility": [yos_race.get((a, r), "") for a, r in zip(p.athlete_id, p.race_id)],
        "score_going_in": pd.array([score(v) for v in p.rating], dtype="Int64"), "prior_races": p.prior_finishes,
        "window": p.window,
        "actual_place": ["" if pd.isna(v) else (str(int(v)) if float(v).is_integer() else str(v)) for v in p.actual_place],
    })


README = """# Ratings, {first}-{last}

U SPORTS cross-country ratings from the **v5 model** (the state-space log-time model with a championship squad
prior; settings `models/params/v5.json`, documented in `documentation/v5.md`), in the spirit of Seb Saville's 2021
sheet: read a runner's or a team's season and how championships were projected going in. Built by
`scripts/build_ratings.py` from `data/`, {data_version}. **{first}-{last}** (2020 had no season).

**v3 is the tested main model; v5 is the published ratings model, and its real test is the next season.**

## Find a runner
1. Download `{xlsx}` (GitHub can't preview it; open it in Excel, Numbers or Google Sheets on a
   computer).
2. Go to the **Runner Lookup Men** or **Runner Lookup Women** tab.
3. In the yellow cell (B3), type or pick the runner. The list uses the **Name (TEAM)** format with the team of
   their most recent season, e.g. `Daniel Maguire (UPEI)` (two runners with the same label are told apart by
   ` #2`), but any team the runner raced for works, accents are optional, and the name alone works when only one
   runner has it. The "Showing" line says who you got.
4. The table and chart show the season-end score, national rank, team, year of eligibility and equivalent time for
   every season. Below them: every championship the runner finished, with projected and actual place among U
   SPORTS finishers and how many places ahead (+) or behind (-) the projection.

More tabs: **Compare Men / Women** (up to 6 runners side by side, one line each), **Team Roster** (pick a team and a
season, e.g. `DALH Men` and `2018`: everyone on that team that season with their scores over their whole careers,
and a pick cell for any of them), **Team Lookup**, **Championships**, the master lists and one leaderboard per
season and sex. Every list has filter buttons. The picks use only INDEX/MATCH-style formulas, so they work in Excel,
Google Sheets and Numbers.

On a phone, open `athletes_men_{span}.csv` or `athletes_women_{span}.csv` on GitHub, which shows CSVs as a
searchable table, and search for the name. Team codes are listed below; every column is explained in "Reading the
numbers" and in `documentation/glossary.md`.

## The model and how it was validated
- **What v5 is.** A state-space model of each runner's log race time (lower time = higher score), refitted on every
  race in date order, with one addition for championships: a runner whose first ever race is a conference final or
  Nationals starts at the strength of their team's top 7 runners that season (the squad prior), with a narrower
  uncertainty than a generic newcomer. Its settings were fitted or chosen on 2010-2023 only.
- **How the method was tested.** Every model was built and tuned without seeing the seasons it was then tested on,
  and each test was pre-registered before it ran, once (`documentation/preregistration/`). On 2021-23 (30
  championship races) the state-space model (v3) beat Elo and Seb's formula; on 2024-26 (30 races, 2,806 runners)
  it did again: average miss 7.60 places vs 7.91 (Elo) and 8.01 (Seb). In that 2024-26 test the squad prior, run as
  a side model, cut the error for championship debutants from 29.5 to 14.7 places (based on 24 runners, so
  promising, not proven) and was ahead of v3 overall (7.46), but that was not a pre-registered hypothesis, so it led
  to v5 rather than a verdict. v3 stays the tested main model.
- **What is not yet shown.** v5 was finalised after 2024-26 had been seen, so its numbers there (7.46) are a check
  on already-seen data, not a test. Its real test is the next season, pre-registered before any of its races: v5
  against v3, Elo and Seb at the conference championships and Nationals. The full story is in
  `documentation/writeup.md`.

## Files
{files}

## Reading the numbers
Short definitions of every term, with examples: `documentation/glossary.md`.
- `score`: the model's rating as a whole number (rating x 100); higher is faster. One score point is about 0.01% of
  race time and 100 points is about 1% (about 16 s over men's 8 km); the score is not centred on the median runner
  (use `pct_vs_median` for that), so a negative score only means slower than the model's zero point. Compare
  scores across seasons; `score_low` / `score_high` is a +-1 sd band.
- `equiv_time`: the rating shown as a time on a standard course (men 10 km to 2019, 8 km from 2021; women 8 km),
  with the season's median runner at 34:00 / 26:50 / 32:30. Display only, re-anchored each season, so compare
  equivalent times within a season.
- `pct_vs_median`: % faster (+) or slower (-) than that season's median rated runner of the same sex.
- `rank` / `conference_rank`: by season-end score among rated U SPORTS athletes that season.
- `year_of_eligibility`: the U SPORTS year of eligibility as printed in the results that season (blank when no
  result printed one). Formats vary by results provider (e.g. `2`, `E2`, `FR`); a printed `R` means rookie
  (year 1), not redshirt.
- `change_vs_prev_season`: score change from the previous season's end (2021 compares with 2019).
- `club_races_season`: races that season run not for a U SPORTS team (club, unattached, alumni), including races
  under a club-only record linked to this runner by an exact name match (display only; they never enter the score).
- `provisional`: few timed races so far; the score is less certain.
- Teams: `top5_mean_score` / `top7_mean_score` are the mean season-end scores of a team's best 5 / 7 rated
  runners, `best_score` the best one; `rank_top5` ranks teams by `top5_mean_score` within season and sex.
- Championships: `projected_place` is the order of U SPORTS finishers predicted from races on earlier dates only
  (`score_going_in` is the score from those races); `actual_place` is the place among U SPORTS finishers (club,
  college and NCAA runners left out; ties share a .5 place), so it can be better than the overall place in the
  official results. This file lists the top {top_conf} projected at conference finals and the top {top_nat} at
  Nationals; the workbook's runner pages list every U SPORTS finisher. Canada West finals are in the data from 2019
  on. The `window` column says what each projection is: `in-sample` (2011-23: v5's settings were fitted or chosen
  on these seasons) or `check (already seen)` (2024-26: what v5 would have predicted then, race by race; those
  seasons were used for the final test of earlier models before v5 was finalised, so they are not an independent
  test of v5).

## Corrections
These ratings rely on the running community for missing results and corrections. If you can help (a roster, a
results file we are missing, or a correction to your own results), please use the correction form in
[usports-xc-data](https://github.com/jhall-88/usports-xc-data/issues/new/choose), which also takes requests to have
a name removed. Issues are public, so please don't post personal information beyond race results.

## Team codes
Code, school and conference of every team in these files (`data/teams.csv`). The conference is the one the data assigns
the team. A blank team means the school could not be resolved for that row.

| Code | School | Conference |
|---|---|---|
{team_rows}

## Fingerprints
{md5s}
"""

CONF_ORDER = ("AUS", "RSEQ", "OUA", "CW")


def team_rows(tm: pd.DataFrame, used: set) -> str:
    tm = tm[tm.team_code.isin(used)]
    tm = tm.assign(o=tm.conference.map({c: i for i, c in enumerate(CONF_ORDER)}).fillna(len(CONF_ORDER)),
                   k=tm.team_code.str.casefold()).sort_values(["o", "k"])
    return "\n".join(f"| `{r.team_code}` | {r.team} | {r.conference} |" for r in tm.itertuples())


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def main() -> None:
    t0 = time.time()
    races = load_dataset()
    seasons = sorted({r.season for r in races})
    first, last = seasons[0], seasons[-1]
    span, ch_span = f"{first}_{last}", f"{first + 1}_{last}"      # the first season is burn-in: no championships
    print(f"{len(races)} races, {sum(r.rated for r in races)} rated, seasons {first}-{last}", flush=True)
    (model,) = build("v5")
    ends, preds = walk(races, model)
    se = season_end_table(ends, races)
    se_m, se_f = as_csv(se[se["sex"] == "M"]), as_csv(se[se["sex"] == "F"])
    pc = as_csv(prechamp_table(preds, first_season=first + 1))

    tm = read(DATA / "teams.csv")
    conf = dict(zip(tm.team_code, tm.conference))
    res = results()
    yos_race, yos_season = year_of_eligibility(res)
    prof = profiles()
    club = club_races(res, prof)
    men = athletes(se_m, conf, yos_season, prof, club, seasons)
    women = athletes(se_f, conf, yos_season, prof, club, seasons)
    files = {f"athletes_men_{span}.csv": (men, "one row per rated U SPORTS man per season"),
             f"athletes_women_{span}.csv": (women, "same, women"),
             f"teams_{span}.csv": (teams(men, women), "team x season x sex"),
             f"championships_{ch_span}.csv": (championships(pc, yos_race),
                                              "projections going into each conference final and Nationals")}
    OUT.mkdir(exist_ok=True)
    for name, (df, _) in files.items():
        df.to_csv(OUT / name, index=False)
    xl = build_workbook(OUT, span, ch_span, seasons, {"M": se_m, "F": se_f}, pc, prof, club)
    ftab = "| File | Rows | What |\n|---|---|---|\n" + "\n".join(
        f"| `{n}` | {len(df)} | {what} |" for n, (df, what) in files.items()) + \
        f"\n| `{xl.name}` | | the same tables as a workbook: runner lookups with each runner's championships, a " \
        "runner compare, team rosters by season, team lookup, championships, master lists, team rankings, a " \
        "leaderboard per season and sex |"
    md5s = "\n".join(f"- `{n}` md5 `{md5(OUT / n)}`" for n in [*files, xl.name])
    (OUT / "README.md").write_text(README.format(
        first=first, last=last, span=span, xlsx=xl.name, files=ftab, md5s=md5s, top_conf=TOP_CONF, top_nat=TOP_NAT,
        team_rows=team_rows(tm, set(men.team) | set(women.team)), data_version=(DATA / "DATA_VERSION").read_text().strip()))
    for n, (df, _) in files.items():
        print(f"wrote ratings/{n}: {len(df)} rows")
    print(f"wrote ratings/{xl.name}, ratings/README.md in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
