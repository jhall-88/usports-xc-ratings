# The data

`data/` is a copy of one release of [usports-xc-data](https://github.com/jhall-88/usports-xc-data); the release is
named in [`data/DATA_VERSION`](../data/DATA_VERSION) and every column is described in
[`data/README.md`](../data/README.md). How the results were found, parsed, checked and linked to runners is in that
repo. This page covers only how the models use the data.

## What the models see

| File | One row per | Used for |
|---|---|---|
| `results/results_<season>.csv` | runner in a race | place, time, status, team, `athlete_id`, `is_usports` |
| `races.csv` | race (one sex at one meet) | date, season, sex, distance, `rated` |
| `meets.csv` | meet | `meet_type` (invitational, conference, nationals), conference |
| `athletes.csv` | runner | display names, and the profile that groups a runner's records in `ratings/` |
| `teams.csv` | U SPORTS team | team name and conference in `ratings/` |

2010–2019 and 2021–2026 are covered; there was no 2020 season.

## Rules

- **Who counts.** Only U SPORTS finishers (`is_usports = 1`, status `FIN`) are rated or scored. College, club, NCAA
  and high-school runners in open races are dropped before any model sees a race, so a guest never moves a U SPORTS
  rating. DNF, DNS, DQ and HC (hors concours) entries are dropped too.
- **Rated races.** A race with `rated = 0` (an intrasquad, a time trial, or fewer than five U SPORTS finishers) is
  kept for the record but never updates a rating and is never a target.
- **Targets.** The models are scored at the rated conference championships (AUS, CW, OUA, RSEQ) and U SPORTS
  Nationals, men and women: 10 races a season.
- **Places.** At each target the U SPORTS finishers are re-ranked 1..n among themselves, so a 12th overall behind
  two NCAA guests is 10th. Tied places share the average rank.
- **One runner, one id.** The models use `athlete_id`. The data repo links a runner's results across years, teams
  and name spellings; a link error splits or merges two careers, which is the main way bad data reaches a rating.

## Updating the data

Copy a newer `dataset/` release over `data/`, update `DATA_VERSION`, and rerun
`scripts/evaluate.py` and `scripts/build_ratings.py`. The release notes in [`data/CHANGES.md`](../data/CHANGES.md)
say how many result rows changed runner, which is how much a re-link can move the ratings.
