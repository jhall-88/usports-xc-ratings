# Ratings, 2010-2026

U SPORTS cross-country ratings from the **v5 model** (the state-space log-time model with a championship squad
prior; settings `models/params/v5.json`, documented in `documentation/v5.md`), in the spirit of Seb Saville's 2021
sheet: read a runner's or a team's season and how championships were projected going in. Built by
`scripts/build_ratings.py` from `data/`, usports-xc-data data-2026.1 (d0e0e04). **2010-2026** (2020 had no season).

**v3 is the tested main model; v5 is the published ratings model, and its real test is the next season.**

## Find a runner
1. Download `xc_ratings_2010_2026.xlsx` (GitHub can't preview it; open it in Excel, Numbers or Google Sheets on a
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

On a phone, open `athletes_men_2010_2026.csv` or `athletes_women_2010_2026.csv` on GitHub, which shows CSVs as a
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
| File | Rows | What |
|---|---|---|
| `athletes_men_2010_2026.csv` | 8016 | one row per rated U SPORTS man per season |
| `athletes_women_2010_2026.csv` | 7230 | same, women |
| `teams_2010_2026.csv` | 1411 | team x season x sex |
| `championships_2011_2026.csv` | 8151 | projections going into each conference final and Nationals |
| `xc_ratings_2010_2026.xlsx` | | the same tables as a workbook: runner lookups with each runner's championships, a runner compare, team rosters by season, team lookup, championships, master lists, team rankings, a leaderboard per season and sex |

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
  official results. This file lists the top 50 projected at conference finals and the top 100 at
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
| `ACAD` | Acadia University | AUS |
| `CAPE` | Cape Breton University | AUS |
| `DALH` | Dalhousie University | AUS |
| `MEM` | Memorial University | AUS |
| `MONC` | Université de Moncton | AUS |
| `STFX` | St. Francis Xavier University | AUS |
| `STMA` | Saint Mary's University | AUS |
| `STTH` | St. Thomas University | AUS |
| `UNB` | University of New Brunswick | AUS |
| `UPEI` | University of Prince Edward Island | AUS |
| `CARL` | Carleton University | RSEQ |
| `CONC` | Concordia University | RSEQ |
| `ETS` | École de technologie supérieure | RSEQ |
| `LAVA` | Université Laval | RSEQ |
| `MCGI` | McGill University | RSEQ |
| `SHER` | Université de Sherbrooke | RSEQ |
| `UdeM` | Université de Montréal | RSEQ |
| `UQAC` | Université du Québec à Chicoutimi | RSEQ |
| `UQAM` | UQAM Citadins | RSEQ |
| `UQAR` | Université du Québec à Rimouski | RSEQ |
| `UQO` | Université du Québec en Outaouais | RSEQ |
| `UQTR` | Université du Québec à Trois-Rivières | RSEQ |
| `ALGO` | Algoma University | OUA |
| `BROC` | Brock University | OUA |
| `GUEL` | University of Guelph | OUA |
| `LAKE` | Lakehead University | OUA |
| `LAUR` | Laurentian University | OUA |
| `MCMA` | McMaster University | OUA |
| `NIPI` | Nipissing University | OUA |
| `OTTA` | University of Ottawa | OUA |
| `QUEE` | Queen's University | OUA |
| `RMC` | Royal Military College | OUA |
| `RYER` | Toronto Metropolitan (Ryerson) | OUA |
| `TORO` | University of Toronto | OUA |
| `TREN` | Trent University | OUA |
| `WATE` | University of Waterloo | OUA |
| `WEST` | Western University | OUA |
| `WIND` | University of Windsor | OUA |
| `WLAU` | Wilfrid Laurier University | OUA |
| `YORK` | York University | OUA |
| `ALBE` | University of Alberta | CW |
| `CALG` | University of Calgary | CW |
| `LETH` | University of Lethbridge | CW |
| `MACE` | MacEwan University | CW |
| `MANI` | University of Manitoba | CW |
| `REGI` | University of Regina | CW |
| `SASK` | University of Saskatchewan | CW |
| `TRIN` | Trinity Western University | CW |
| `TRU` | Thompson Rivers University | CW |
| `UBC` | University of British Columbia | CW |
| `UBCO` | UBC Okanagan | CW |
| `VICT` | University of Victoria | CW |

## Fingerprints
- `athletes_men_2010_2026.csv` md5 `5bb5664d61289c2c03bb3cb798ecb7ef`
- `athletes_women_2010_2026.csv` md5 `7b6680fba856973ba35ee538f5577778`
- `teams_2010_2026.csv` md5 `8866e2c427e6fceb3641e911ba5567f8`
- `championships_2011_2026.csv` md5 `febe344d203ea5e481aeeb744743ddc5`
- `xc_ratings_2010_2026.xlsx` md5 `66a8bb3e7c38360c67b43711e655a339`
