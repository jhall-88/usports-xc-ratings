# usports-xc-ratings

Ratings and race predictions for U SPORTS cross-country, 2010-2026. The data comes from a separate repo,
`usports-xc-data`; `data/` here is a copy of one tagged release of its `dataset/` folder.

## Run
- `.venv/bin/python -I scripts/evaluate.py` scores every model and writes `predictions/`.
- `.venv/bin/python -I scripts/build_ratings.py` writes `ratings/` from the v5 model.
- `.venv/bin/python -I -m pytest tests -q` runs the tests.

## Repo hygiene
- This repo holds the product only. Working notes (handoffs, plans, decision logs, scratch scripts, research)
  live in `../usports-xc-ratings-notes/` and are never committed here.
- Every file must pass the stranger test: someone reading, running or checking these models needs it.
- One current doc per topic. Update it; never add vN or dated copies. A new model version gets one page in
  `documentation/` and one params file in `models/params/`.
- Dead ends are deleted, not archived in the repo. A dropped idea gets one row in the writeup's
  "What was tried" table at most.
- No names, dates, chat quotes or "(decided on ...)" asides in docs or code. Write the rule and one line of why.
- Commit titles under 60 characters, no names or dates; detail goes in the body.
- The root holds only README, LICENSE, CLAUDE.md, pyproject.toml and the seven folders; README under 120 lines.
- `data/` is never edited by hand. To update it, copy a newer `usports-xc-data` release over it and update
  `data/DATA_VERSION`, then rerun `scripts/evaluate.py` and `scripts/build_ratings.py`.
- `predictions/` and `ratings/` change only by rerunning their scripts.
- Never fetch from the web in code.
