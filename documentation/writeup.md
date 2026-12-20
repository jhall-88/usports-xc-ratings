# Writeup: rating U SPORTS cross-country runners

## The question

Which way of rating runners best predicts where they'll finish at the championships that matter: the four
conference finals (AUS, CW, OUA, RSEQ) and U SPORTS Nationals?

It started with Seb Saville's 2021 ratings spreadsheet, which rated every U SPORTS runner with a z-score formula of
his own. I wanted to know whether a model that uses race times more fully could do better, and to test that
properly: on seasons the model had never seen, with the rules for winning written down first.

## The data

Results for 2010–2026 (no 2020 season) came from meet sites, results services, PDFs and old scans: about 1,000
races and 100,000 result rows, with one id per runner across years, teams and spellings. Collecting and cleaning it
was most of the work, and it lives in its own repo, [usports-xc-data](https://github.com/jhall-88/usports-xc-data).
[data.md](data.md) explains what this repo uses from it.

## How models were judged

Every model walks forward through the races in date order. Before each championship it predicts the finishing order
of the U SPORTS runners from earlier races only, then learns from the result. The score is the mean absolute error
in places (MAE): if a runner was predicted 10th and finished 14th, that's 4 places. Errors are averaged within each
race and then over races, so a 40-runner conference final counts as much as a 200-runner Nationals. A random order
would miss by about a third of the field; a perfect one by zero.

Comparisons between models are paired by race, with a 95% bootstrap interval over races. A gap counts only if the
interval excludes zero.

The seasons were split before any model was built:

| Seasons | Role |
|---|---|
| 2010 | burn-in: ratings start here, nothing is scored |
| 2011–16 | tuning for the first models |
| 2017–19 | validation: used to pick between candidates |
| 2021–23 | first test, pre-registered, run once; then tuning data for v4 and v5 |
| 2024–26 | second test, pre-registered, run once |

## The models

1. **Baselines.** Rank runners by their average place percentile. They miss by 9 to 13 places.
2. **Seb's formula and Elo** ([benchmarks.md](benchmarks.md)). Both use the finishing order (Elo) or a z-score within
   the race (Seb). Re-tuned on 2011–19, they miss by about 7.5 to 8 places.
3. **v2, a log-time model.** Model the time itself: log(time) = course effect − ability + noise. Using times instead
   of places lets one race tell you how far apart runners are, not just their order, and the course effect absorbs
   distance, terrain and weather. It beat both benchmarks by about a place on 2017–19.
4. **v3, the state-space model** ([v3.md](v3.md)). The same equation, but ability drifts as a random walk between
   races, newcomers start at a typical debut level, bad days are down-weighted, and the whole history is solved
   jointly before each prediction. It was a little better than v2 on 2017–19 (−0.17 places) and, more importantly,
   its win probabilities were honest where v2's were far too confident.
5. **v4** ([v4.md](v4.md)). Several additions were tried on 2010–19 (a slower-on-return adjustment after long gaps,
   extra uncertainty for returners, separate noise for men and women). None passed. v4 became v3 re-tuned on
   2011–23.
6. **v5** ([v5.md](v5.md)). The 2024–26 test showed v4's worst-predicted runners were championship debutants,
   predicted as typical newcomers when they had just been picked for their school's top seven. v5 starts them at
   their squad's level.

## Results

| Window | v3 | v4 | v5 | Elo | Seb | Role of the window |
|---|---|---|---|---|---|---|
| 2017–19 | 7.16 | 7.13 | 7.07 | 8.20 | 8.07 | validation (v3 picked here) |
| 2021–23 | 7.08 | 6.99 | 7.03 | 7.56 | 7.43 | v3's first test; tuning for v4 and v5 |
| 2024–26 | 7.60 | 7.55 | 7.46 | 7.90 | 8.01 | v3 and v4's test; a check for v5 |

MAE in places, on the current data; [appendix_results.md](appendix_results.md) has the intervals and more metrics.

- **v3 beat Elo and Seb on both test windows**, by 0.3 to 0.5 places, with every gap clear of zero. It called the
  winner in 20 of the 30 races in 2024–26, against 17 for Elo and 15 for Seb.
- **More tuning data didn't help.** v4 tied v3 on 2024–26 (−0.05, interval −0.10 to +0.01).
- **The squad prior halved the error for championship debutants on 2024–26** (29.5 to 14.7 places), but it didn't
  help on 2021–23, and only about 25 runners a window are debutants.
- **v5 is the published ratings model.** Its 7.46 on 2024–26 is a check, not a test, because it was built after
  that test. Its real test is the next season, with the settings frozen beforehand.

Most of the remaining error is at Nationals (about 13 places against 6 at conference finals): bigger fields, and
runners from different conferences who have rarely raced each other.

## What was tried and dropped

| Idea | What happened |
|---|---|
| Seb's formula with his own settings | Re-tuning it (U SPORTS field, second-race K 600) made it a stronger benchmark |
| Elo with a team-based debut prior | Tuning picked the flat prior |
| v2 log-time with a decay-weighted noise estimate | Fixed v2's overconfidence but tied v3 on order; v3 did both |
| v3 as a one-pass Kalman filter | Replaced by the exact joint solve, which re-estimates course effects as data comes in |
| A slower-on-return shift after a long gap | Tuning picked zero |
| Extra uncertainty for returners | Tuning picked zero |
| Separate race-day noise for men and women | Tuning picked equal noise |
| A shift for runners whose first race of the season is the championship | Pointed the right way, too few runners to keep |
| Squad prior SD set from the squad's spread | Worse calibrated than a fixed narrower SD at every setting |

## How the testing was kept honest

Each test window was set aside before modelling started. Before each test, the models, settings, data, targets,
metric and decision rules were written down and committed ([preregistration/](preregistration/)), the test ran once,
and the verdicts were read off the rules as written. Validation windows were used to choose between models; test
windows never were, until after their test, when they became tuning data for the next version. Every number in this
repo can be reproduced with `scripts/evaluate.py`.

## Limits

- Races are treated as independent in the intervals. Men's and women's races at one meet, and races in one season,
  share runners and history, so the intervals are probably a little too narrow.
- About ten championships a season makes for small tests: a real gain of 0.1 places would often show as a tie.
- The models see only results. Injuries, training and who chose to sit out are invisible to them.
- A link error in the data (two runners merged, or one split) feeds straight into a rating.
