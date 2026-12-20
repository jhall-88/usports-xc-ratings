# U SPORTS cross-country ratings

This project is inspired by Seb Saville's U SPORTS cross-country ratings: the
[spreadsheet](https://docs.google.com/spreadsheets/d/15xfJxmEfFMB7qdScZY14Jh5Qp_e4iKQF/edit) he built and shared in
2021, written up by Canadian Running in
[Laval student creates data-driven U SPORTS ranking](https://runningmagazine.ca/u-sports/laval-student-creates-data-driven-u-sports-ranking/).
His formula is the starting point and the benchmark: every model here had to beat it.

What's here: ratings for every U SPORTS cross-country runner and team from 2010 to 2026, and a test of which
rating method best predicts where runners finish at the conference championships and Nationals.

I'm an MBAN student, an assistant coach with the Dalhousie Tigers, and a former Dal and Western runner. This is
where my statistics and modelling coursework met a problem I care about.

## Find yourself

Download [`ratings/xc_ratings_2010_2026.xlsx`](ratings/xc_ratings_2010_2026.xlsx) and open it in Excel, Numbers or
Google Sheets. On **Runner Lookup Men** or **Runner Lookup Women**, type your name in the yellow cell (`Name (TEAM)`,
e.g. `Daniel Maguire (UPEI)`; your name alone works if no one shares it). You'll see your score, rank and
equivalent time each season, and every championship you ran: where the model projected you and where you finished.
The other tabs compare runners, list team rosters and rankings, and have a leaderboard per season.

On a phone, open [`ratings/athletes_men_2010_2026.csv`](ratings/athletes_men_2010_2026.csv) or
[`athletes_women_2010_2026.csv`](ratings/athletes_women_2010_2026.csv) on GitHub and search for your name. Every
column is explained in the [glossary](documentation/glossary.md).

## Key findings

MAE is the mean absolute error in places at the 10 championship races of each season.

| Model | 2021–23 test | 2024–26 test |
|---|---|---|
| **v3**, state-space log-time model | **7.08** | **7.60** |
| v4, v3 re-tuned on more seasons | | 7.55 |
| v5, v4 + squad prior (published ratings) | | 7.46 (a check, not a test) |
| Elo | 7.56 | 7.90 |
| Seb's formula (U SPORTS field) | 7.43 | 8.01 |

1. **v3 beat Elo and Seb's formula on both test windows**, by 0.3 to 0.5 places, each gap clear of zero. The margins
   are modest.
2. **It called the winner in 20 of 30 championships in 2024–26**, against 17 for Elo and 15 for Seb.
3. **More tuning data didn't help:** v4 tied v3 (−0.05 places, interval −0.10 to +0.01).
4. **The squad prior halved the error for runners whose first race was a championship** (29.5 to 14.7 places in
   2024–26), but on only 24 runners, and it didn't help on 2021–23.
5. **v5 is the published model; its real test is the next season.** It was built after the 2024–26 test, so its
   score there is a check on data already seen.

The full story is in the [writeup](documentation/writeup.md).

## How it works

Every model walks through the races in date order and predicts each championship from earlier races only. v3 models
each race time as a course effect minus the runner's ability plus noise, with ability drifting between races
([v3.md](documentation/v3.md)). Each test window was set aside before modelling began, pre-registered, and run once
([preregistration/](documentation/preregistration/)).

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -I scripts/evaluate.py         # every model on every window -> predictions/ (about 3 min)
.venv/bin/python -I scripts/build_ratings.py    # v5 ratings -> ratings/
.venv/bin/python -I -m pytest tests -q
```

## Repository structure

```
data/             a release of usports-xc-data: results, races, meets, athletes, teams
models/           baseline, seb, elo, ssm (v3, v4), ssm_squad (v5), the walk-forward evaluation, params/
scripts/          evaluate.py, build_ratings.py
predictions/      one table per model (v3.csv, v5.csv, elo.csv ...): every championship, its error and the
                  predicted vs actual winner; summary.csv; runners/ has every runner's predicted and actual place
ratings/          the published v5 ratings: runner and team CSVs and the workbook
documentation/    writeup, data, one page per model, benchmarks, results appendix, pre-registrations, glossary
tests/
```

## Data

The race results were collected, cleaned and linked to runners in a separate repo,
[usports-xc-data](https://github.com/jhall-88/usports-xc-data), which also takes corrections and removal requests.
The results themselves belong to the meets and results services that published them.

## Licence

[PolyForm Noncommercial 1.0.0](LICENSE): free to use, share and change for any non-commercial purpose. Commercial use,
including sports betting on university athletes, isn't allowed.
