# Glossary

| Term | What it means |
|---|---|
| **score** | The model's rating as a whole number (ability × 100). Bigger is faster. 100 points is about 1% of race time (about 16 s over men's 8 km). Zero is just the model's reference level, so a negative score only means slower than that point. Scores can be compared across seasons. |
| **score band** (`score_low`, `score_high`) | The score minus and plus one standard deviation of the model's uncertainty. Wide means the model isn't sure yet (few races, or a long gap). |
| **equivalent time** | The score shown as a time on a standard course (men 10 km to 2019, 8 km from 2021; women 8 km), with that season's median rated runner set to 34:00 (men 10 km), 26:50 (men 8 km) or 32:30 (women). It's re-anchored each season, so compare it within a season. |
| **% vs median** | How much faster (+) or slower (−) than that season's median rated runner of the same sex, in % of race time. |
| **projected place** | The order of U SPORTS finishers the model predicted from races before the championship date only. `actual_place` is the place among U SPORTS finishers (ties share a .5 place). |
| **provisional** | Fewer than two earlier U SPORTS finishes, so the score is less certain. |
| **year of eligibility** | As printed in that season's results (blank if none). Formats vary (`2`, `E2`, `FR`); a printed R means rookie. |
| **team top-5 / top-7 mean** | The mean season-end score of a team's best 5 (or 7) runners. Teams are ranked by the top-5 mean. |
| **club races** | Races not run for a U SPORTS team (club, unattached). Shown on a runner's profile; never counted in the score. |
| **window** | In `ratings/`: `in-sample` for 2011–23 (the published model's settings were fitted on these seasons) and `check (already seen)` for 2024–26. |
| **MAE (places)** | Mean absolute error in places: how far off the predicted order was, per runner, averaged within a race and then over races. |
| **paired gap** | One model's MAE minus another's on the same races. The 95% interval comes from resampling races. If it excludes zero, the difference is called clear. |
| **walk-forward** | Each race is predicted only from races before its date; the model then learns from it and moves on. |
| **debutant** | A runner with no earlier race in the data. |
| **squad prior** | v5's rule for a debutant at a championship: start them at the strength of their team's top seven that season. |
| **v3, v4, v5** | Versions of the main model. v3 is the tested model, v4 is v3 re-tuned on more seasons (a tie), v5 adds the squad prior and is the published ratings model. |
| **Elo, Seb's formula** | The two benchmarks: head-to-head Elo, and Seb Saville's 2021 z-score formula with a U SPORTS-only field. |
| **pre-registered** | The test's hypotheses and decision rules were written and committed before it ran. |
