"""Behaviour every rating model must have, and the state-space maths."""
import datetime as dt

import numpy as np
import pytest

from conftest import feed, make_race
from models import build, make_model
from models.elo import PairwiseElo
from models.evaluate import walk
from models.seb import SebModel
from models.ssm import StateSpaceLogTime

OFFS = [-0.06, -0.04, -0.02, 0.0, 0.01, 0.02, 0.04, 0.06]
SSM = dict(noise=0.02, drift=0.02, season_jump=0.0, debut_sd=0.2)


def field(rid, date, season, offs=OFFS, scale=0.0, meet_type="invitational"):
    return make_race(rid, date, [(f"a{i}", "", o + scale) for i, o in enumerate(offs)], season=season,
                     meet_type=meet_type)


def season_races(seed=0):
    rng = np.random.default_rng(seed)
    return [field(f"r{k}", dt.date(2019, 9, 7) + dt.timedelta(days=7 * k), 2019,
                  [o + rng.normal(0, 0.01) for o in OFFS], meet_type="conference" if k == 5 else "invitational")
            for k in range(8)]


def test_every_published_model_builds():
    names = [m.name for m in build()]
    assert names == ["ssm", "elo", "seb", "baseline_mean", "baseline_last", "ssm_v4", "ssm_v5"]


@pytest.mark.parametrize("name", ["ssm", "elo", "seb", "baseline_mean", "ssm_v4", "ssm_v5"])
def test_future_races_do_not_change_predictions(name):
    races = season_races()
    base = walk([m for m in build() if m.name == name], races)["predictions"]
    later = [field(f"x{k}", dt.date(2019, 11, 1) + dt.timedelta(days=k), 2019, OFFS[::-1]) for k in range(3)]
    alt = walk([m for m in build() if m.name == name], races[:6] + later)["predictions"]
    cols = ["athlete_id", "pred_rank", "score"]
    assert base[cols].reset_index(drop=True).equals(alt[cols].reset_index(drop=True))


def test_predict_refuses_a_race_already_seen():
    m = StateSpaceLogTime(**SSM)
    m.new_season(2019)
    m.update(field("r1", "2019-10-01", 2019))
    with pytest.raises(RuntimeError):
        m.predict(field("r0", "2019-10-01", 2019))


def test_elo_winner_of_an_even_field_gains_half_k():
    m = PairwiseElo(k0=40, k_min=40, k_tau=None)
    m.new_season(2019)
    m.update(make_race("r", "2019-10-01", [("a", "", 0.0), ("b", "", 0.1), ("c", "", 0.2)]))
    assert m.ratings["a"] - 1000 == pytest.approx(20)
    assert sum(m.ratings.values()) == pytest.approx(3000)


def test_seb_uses_k800_for_a_first_race_then_k_after():
    m = SebModel(k_first=800, k_after=400)
    m.new_season(2019)
    race = make_race("r1", "2019-10-01", [("a", "", 0.0), ("b", "", 0.05), ("c", "", 0.1)])
    m.update(race)
    first = m.ratings["a"] - 1000
    m.update(make_race("r2", "2019-10-08", [("a", "", 0.0), ("b", "", 0.05), ("c", "", 0.1)]))
    assert first > 0 and 0 < m.ratings["a"] - 1000 - first < first


def test_distance_change_is_absorbed_by_the_race_effect():
    """Men went 10 km -> 8 km after 2019: the same field at 0.8x the time keeps the same ratings."""
    out = {}
    for scale in (0.0, np.log(0.8)):
        m = StateSpaceLogTime(**SSM, huber=2.0)
        m.new_season(2019)
        m.update(field("r10k", "2019-10-01", 2019))
        m.new_season(2021)
        m.update(field("r8k", "2021-10-01", 2021, scale=scale))
        out[scale] = np.array([m.rating_of(a) for a in sorted(m.ratings)])
    assert np.all(np.diff(out[0.0]) < 0)
    assert np.allclose(out[0.0], out[np.log(0.8)], atol=1e-8)


def test_order_is_scale_invariant_without_huber():
    races = [field(f"r{k}", dt.date(2019, 9, 1) + dt.timedelta(days=7 * k), 2019,
                   [o + 0.01 * ((i * k) % 3 - 1) for i, o in enumerate(OFFS)]) for k in range(4)]
    mus = []
    for n in (0.01, 0.03):
        m = make_model("ssm", dict(noise=n, drift_ratio=1.0, season_ratio=1.0, debut_ratio=8.0, huber=None))
        feed(m, races)
        m._ensure_fit()
        mus.append(np.array([m.mu[a] for a in sorted(m.mu)]))
    assert np.allclose(mus[0], mus[1], atol=1e-9)


def test_state_space_recovers_abilities():
    rng = np.random.default_rng(1)
    truth = rng.normal(0, 0.05, 40)
    races = []
    for k in range(10):
        course = rng.normal(0, 0.08)
        ids = rng.choice(40, 25, replace=False)
        races.append(make_race(f"r{k}", dt.date(2019, 9, 1) + dt.timedelta(days=7 * k),
                               [(f"a{i}", "", course + truth[i] + rng.normal(0, 0.01)) for i in ids]))
    m = StateSpaceLogTime(noise=0.01, drift=0.01, season_jump=0.0, debut_sd=0.2, huber=None)
    feed(m, races)
    m._ensure_fit()
    seen = sorted(m.mu)
    assert np.corrcoef([m.mu[a] for a in seen], [truth[int(a[1:])] for a in seen])[0, 1] > 0.98


def test_a_gap_widens_the_variance_but_keeps_the_mean():
    m = StateSpaceLogTime(noise=0.02, drift=0.02, season_jump=0.03, debut_sd=0.2, huber=None)
    feed(m, [field("r1", "2019-10-01", 2019), field("r2", "2019-11-01", 2019)])
    m._ensure_fit()
    post = m._post_var(["a0"])["a0"]
    days = (dt.date(2021, 11, 1) - dt.date(2019, 11, 1)).days
    assert m.prior_var("a0", dt.date(2021, 11, 1), 2021) == pytest.approx(post + 0.02 ** 2 * days / 365 + 2 * 0.03 ** 2)
    m._ctx = (dt.date(2019, 11, 8), 2019, "M")
    p_week = m.pair_prob_matrix(["a0", "a7"])[0, 1]
    m._ctx = (dt.date(2021, 11, 1), 2021, "M")
    assert 0.5 < m.pair_prob_matrix(["a0", "a7"])[0, 1] < p_week
