# Appendix: results by window

Every number here is in [`predictions/summary.csv`](../predictions/summary.csv), written by `scripts/evaluate.py`,
on the data release in `data/`. MAE is in places; intervals are 95%, bootstrapped over races (4,000 resamples,
seed 20261128). The gap is the model's MAE minus v3's on the same races (negative = better than v3); "better in"
counts the races where the model beat v3. Log loss is the mean pairwise log loss of the win probabilities (lower
is better; the baselines make no probability statement).

## 2017–19 (26 races, 2,424 runners)

Validation: v3 was chosen here; v4 and v5 were tuned on these seasons

| Model | MAE [95% CI] | Gap to v3 [95% CI] | Better / worse in | Conference / Nationals | Winners | Exact podiums | Spearman | Log loss |
|---|---|---|---|---|---|---|---|---|
| v5 | 7.07 [5.73, 8.49] | -0.10 [-0.20, -0.01] | 14 / 5 | 5.25 / 13.13 | 12 | 5 | 0.93 | 0.259 |
| v4 | 7.13 [5.80, 8.56] | -0.03 [-0.08, +0.01] | 13 / 4 | 5.32 / 13.18 | 12 | 5 | 0.93 | 0.262 |
| v3 | 7.16 [5.84, 8.57] |  |  | 5.37 / 13.12 | 14 | 5 | 0.93 | 0.263 |
| Seb (U SPORTS field) | 8.07 [6.42, 9.82] | +0.91 [+0.48, +1.35] | 6 / 19 | 5.86 / 15.43 | 9 | 4 | 0.91 | 0.369 |
| Elo | 8.20 [6.54, 9.99] | +1.04 [+0.58, +1.56] | 6 / 20 | 6.03 / 15.43 | 11 | 7 | 0.91 | 0.302 |
| last percentile | 12.01 [9.44, 14.70] | +4.85 [+3.46, +6.31] | 1 / 25 | 8.81 / 22.66 | 4 | 1 | 0.81 |  |
| mean percentile | 12.59 [9.70, 15.69] | +5.43 [+3.76, +7.19] | 0 / 26 | 8.64 / 25.78 | 6 | 1 | 0.82 |  |

## 2021–23 (30 races, 2,654 runners)

v3's first test; then tuning data for v4 and v5

| Model | MAE [95% CI] | Gap to v3 [95% CI] | Better / worse in | Conference / Nationals | Winners | Exact podiums | Spearman | Log loss |
|---|---|---|---|---|---|---|---|---|
| v4 | 6.99 [5.87, 8.18] | -0.08 [-0.16, -0.02] | 17 / 8 | 5.57 / 12.68 | 18 | 10 | 0.92 | 0.264 |
| v5 | 7.03 [5.91, 8.23] | -0.05 [-0.13, +0.03] | 15 / 11 | 5.62 / 12.68 | 18 | 10 | 0.92 | 0.264 |
| v3 | 7.08 [5.96, 8.24] |  |  | 5.69 / 12.63 | 18 | 10 | 0.92 | 0.268 |
| Seb (U SPORTS field) | 7.43 [6.17, 8.76] | +0.35 [+0.11, +0.61] | 11 / 18 | 5.80 / 13.97 | 13 | 4 | 0.92 | 0.356 |
| Elo | 7.56 [6.36, 8.77] | +0.48 [+0.25, +0.71] | 7 / 22 | 6.11 / 13.35 | 16 | 6 | 0.91 | 0.285 |
| last percentile | 9.41 [7.98, 10.93] | +2.33 [+1.87, +2.86] | 0 / 30 | 7.69 / 16.31 | 10 | 1 | 0.87 |  |
| mean percentile | 10.81 [8.92, 12.88] | +3.74 [+2.87, +4.72] | 0 / 30 | 8.29 / 20.90 | 8 | 4 | 0.84 |  |

## 2024–26 (30 races, 2,806 runners)

The test of v3 and v4; a check for v5, which was built after it

| Model | MAE [95% CI] | Gap to v3 [95% CI] | Better / worse in | Conference / Nationals | Winners | Exact podiums | Spearman | Log loss |
|---|---|---|---|---|---|---|---|---|
| v5 | 7.46 [6.28, 8.76] | -0.14 [-0.24, -0.03] | 17 / 5 | 6.04 / 13.12 | 20 | 6 | 0.92 | 0.263 |
| v4 | 7.55 [6.35, 8.86] | -0.05 [-0.10, +0.01] | 15 / 6 | 6.10 / 13.34 | 20 | 6 | 0.92 | 0.265 |
| v3 | 7.60 [6.38, 8.93] |  |  | 6.13 / 13.46 | 20 | 6 | 0.92 | 0.268 |
| Elo | 7.90 [6.57, 9.34] | +0.31 [+0.04, +0.61] | 11 / 19 | 6.25 / 14.50 | 17 | 3 | 0.91 | 0.280 |
| Seb (U SPORTS field) | 8.01 [6.60, 9.58] | +0.41 [+0.08, +0.77] | 11 / 18 | 6.17 / 15.36 | 15 | 4 | 0.91 | 0.367 |
| last percentile | 9.15 [7.49, 10.94] | +1.55 [+0.91, +2.29] | 3 / 27 | 7.02 / 17.68 | 6 | 6 | 0.89 |  |
| mean percentile | 11.29 [9.27, 13.49] | +3.70 [+2.60, +4.94] | 0 / 30 | 8.46 / 22.63 | 5 | 2 | 0.84 |  |

## Championship debutants

Runners with no earlier race in the data, at the championships. MAE in places.

| Window | Runners | v3 | v4 | v5 |
|---|---|---|---|---|
| 2017–19 | 28 | 22.1 | 21.6 | 16.5 |
| 2021–23 | 33 | 22.1 | 19.1 | 20.0 |
| 2024–26 | 24 | 28.8 | 29.5 | 14.7 |

## As the tests were run

The two tests ran on the data as it was then. Corrections since (mostly runner links) move the test numbers by
0.06 places at most and change no verdict: on 2021–23 v3 scored 7.11, Elo 7.62 and Seb 7.46; on 2024–26 Elo scored
7.91. The pre-registrations quote the as-run numbers.
