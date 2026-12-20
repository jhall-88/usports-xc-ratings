"""data/ matches the schema it was released with, and loads into races the models can use."""
from collections import Counter

import pandas as pd
import pytest

from models import schema
from models.common import DATA, load_dataset


def read(name):
    return pd.read_csv(DATA / name, dtype=str, keep_default_na=False)


@pytest.mark.parametrize("name,cols", [("races.csv", schema.RACES), ("meets.csv", schema.MEETS),
                                       ("athletes.csv", schema.ATHLETES), ("teams.csv", schema.TEAMS)])
def test_tables_have_the_schema_columns(name, cols):
    assert list(read(name).columns) == cols


def test_results_files_have_the_schema_columns_and_valid_keys():
    races = set(read("races.csv")["race_id"])
    athletes = set(read("athletes.csv")["athlete_id"])
    for f in sorted((DATA / "results").glob("results_*.csv")):
        r = pd.read_csv(f, dtype=str, keep_default_na=False)
        assert list(r.columns) == schema.RESULTS, f.name
        assert set(r["race_id"]) <= races, f.name
        assert set(r["athlete_id"]) - {""} <= athletes, f.name
        assert set(r["status"]) <= set(schema.STATUS), f.name
        assert (r["season"] == f.stem.split("_")[1]).all(), f.name


def test_ids_are_unique():
    for name, key in (("races.csv", "race_id"), ("meets.csv", "meet_id"), ("athletes.csv", "athlete_id"),
                      ("teams.csv", "team_code")):
        assert read(name)[key].is_unique, name


def test_data_version_is_recorded():
    assert (DATA / "DATA_VERSION").read_text().startswith("usports-xc-data data-")


def test_load_dataset_gives_ten_targets_a_season_from_2024():
    races = load_dataset(seasons=range(2024, 2027))
    targets = Counter(r.season for r in races if r.is_target)
    assert targets == {2024: 10, 2025: 10, 2026: 10}
    assert [r.date for r in races] == sorted(r.date for r in races)
