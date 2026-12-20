"""v5's squad prior: a championship debutant is predicted at their team's top-seven level."""
import datetime as dt
import json

import numpy as np
import pytest

from conftest import feed, make_race
from models import PARAMS, make_model

V5 = json.loads((PARAMS / "v5.json").read_text())["models"]["ssm_v5"]["params"]
TEAMS = {"FAST": -0.04, "SLOW": 0.0}            # FAST runners are about 4% quicker; 9 runners a team
CHAMP_DATE = dt.date(2019, 11, 1)


def history(seed=0):
    rng = np.random.default_rng(seed)
    races = []
    for season in (2018, 2019):
        for k in range(4):
            runners = [(f"{t}{i}", t, lvl + 0.004 * i + rng.normal(0, 0.008)) for t, lvl in TEAMS.items()
                       for i in range(9)]
            races.append(make_race(f"{season}-{k}", dt.date(season, 9, 10) + dt.timedelta(days=10 * k), runners,
                                   season=season, meet_type="conference" if k == 3 else "invitational"))
    return races


def champ(meet_type="conference"):
    runners = [(f"{t}{i}", t, lvl + 0.004 * i) for t, lvl in TEAMS.items() for i in range(9)]
    runners += [("newFAST", "FAST", -0.03), ("newSLOW", "SLOW", 0.01), ("newNOTEAM", "", 0.0)]
    return make_race("champ", CHAMP_DATE, runners, season=2019, meet_type=meet_type)


def ready(meet_type="conference", **kw):
    m = make_model("ssm_squad", dict(V5, **kw))
    feed(m, history(), CHAMP_DATE)
    race = champ(meet_type)
    p = m.predict(race).set_index("athlete_id")["pred_rank"]
    ids = race.finishers()["athlete_id"].tolist()
    return m, p, ids, m.pair_prob_matrix(ids)


def test_championship_debutants_start_at_their_squad_level():
    m, p, _, _ = ready()
    assert m.prior_source == {"newFAST": "squad", "newSLOW": "squad", "newNOTEAM": "generic"}
    assert p["newFAST"] < p["newSLOW"]
    assert p["newFAST"] < p["SLOW0"]                     # ahead of every SLOW runner
    assert p["newSLOW"] > p["FAST8"]


def test_invitational_debutants_keep_the_generic_prior():
    m, p, _, _ = ready("invitational")
    assert m.prior_source == {}
    new = sorted(p[["newFAST", "newNOTEAM", "newSLOW"]])
    assert new == list(range(new[0], new[0] + 3))           # all three tie at the generic prior


def test_weight_zero_is_the_plain_state_space_model():
    params = {k: v for k, v in V5.items() if k not in ("deb_w", "sq_sd_mult")}
    m0 = make_model("ssm", params)
    feed(m0, history(), CHAMP_DATE)
    _, p1, _, _ = ready(deb_w=0.0, sq_sd_mult=1.0)
    p0 = m0.predict(champ()).set_index("athlete_id")["pred_rank"]
    assert p0.sort_index().equals(p1.sort_index())


def test_narrower_sd_changes_probabilities_but_never_the_order():
    _, p_wide, ids, P_wide = ready(sq_sd_mult=1.0)
    m, p_narrow, _, P_narrow = ready()
    assert p_wide.sort_index().equals(p_narrow.sort_index())
    k = ids.index("newFAST")
    slow = [i for i, a in enumerate(ids) if a.startswith("SLOW")]
    assert (P_narrow[k, slow] > P_wide[k, slow]).all()
    assert m.squad_debut_sd("newFAST") == pytest.approx(V5["sq_sd_mult"] * m.debut_sd)
    assert m.squad_debut_sd("newNOTEAM") is None and m.squad_debut_sd("FAST0") is None
