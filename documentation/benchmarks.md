# The benchmarks: Seb's formula, Elo and two baselines

Every version of the main model had to beat these, on the same races and the same metric.

## Seb Saville's formula

Code: [`models/seb.py`](../models/seb.py). This project started from Seb Saville's 2021 U SPORTS cross-country
ratings spreadsheet, and his formula is the benchmark that matters most. After each race, every runner's rating
moves by:

    new = R + K × (Φ(z) − E)
    z   = (mean time − runner's time) / SD of times          (over the race's field)
    E   = 1 / (1 + 10 ^ ((mean rating of the field − R) / 400))

Φ(z) is how well the runner ran against the field that day (0 to 1), E is how well they were expected to do. K is
800 for a runner's first race and smaller after.

Two versions were run:
- **Seb (U SPORTS field)**, the benchmark in every table: mean and SD over U SPORTS finishers only, K 800 then 600,
  re-tuned on 2011–19.
- **Seb's own rules** (all finishers, K 800 then 400): on 2021–23 it did worse than the tuned
  version by about 0.4 places, so the tuned version is the tougher benchmark.

An exact replica of his workbook, quirks included, matched 99.8% of his cached values to within one point. It needs
his workbook, which isn't redistributed here.

## Head-to-head Elo

Code: [`models/elo.py`](../models/elo.py). Each race is treated as a round-robin: every pair of U SPORTS finishers
is one game, won by whoever finished ahead. A runner's change is K × (wins − expected wins) / (n − 1), so a
150-runner Nationals moves a rating about as much as a 40-runner conference final. K starts at 1,800 and shrinks
toward 900 over a runner's first few races. Settings tuned on 2011–19 from a 960-setting grid.

## Baselines

Code: [`models/baseline.py`](../models/baseline.py). Rank runners by their place percentile in earlier races (0 =
won, 1 = last), either in their most recent race or averaged over all of them. A newcomer gets 0.5. These ignore who
was in the field, which is the weakness every rating model is meant to fix: 10th at Nationals isn't 10th at an
invitational. They finish 1.5 to 5 places behind every rating model.

## Results (MAE in places)

| Window | v3 | Seb (U SPORTS field) | Elo | last percentile | mean percentile |
|---|---|---|---|---|---|
| 2017–19 | 7.16 | 8.07 | 8.20 | 12.01 | 12.59 |
| 2021–23 | 7.08 | 7.43 | 7.56 | 9.41 | 10.81 |
| 2024–26 | 7.60 | 8.01 | 7.90 | 9.15 | 11.29 |
