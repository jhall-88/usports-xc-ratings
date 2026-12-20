import datetime as dt
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from models.common import Race, group_by_date  # noqa: E402


def make_race(race_id, date, runners, sex="M", season=2019, meet_type="invitational"):
    """runners: list of (athlete, team, log offset); time = 1800 s x exp(offset), placed by time."""
    rows = [dict(race_id=race_id, place=i + 1, name_raw=a, team_code=t, time_s=1800.0 * math.exp(o),
                 status="FIN", is_usports=1, athlete_id=a)
            for i, (a, t, o) in enumerate(sorted(runners, key=lambda r: r[2]))]
    date = dt.date.fromisoformat(date) if isinstance(date, str) else date
    return Race(race_id=race_id, meet_id=race_id, season=season, date=date, sex=sex, meet_type=meet_type,
                results=pd.DataFrame(rows))


def feed(model, races, until=None):
    """Update `model` with every race before `until`, day by day."""
    for _, day in group_by_date([r for r in races if until is None or r.date < until]):
        if model.season != day[0].season:
            model.new_season(day[0].season)
        model.update_day(day)
