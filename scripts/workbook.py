"""The ratings workbook, ratings/xc_ratings_<span>.xlsx, in the style of Seb Saville's 2021 sheet.

Built by scripts/build_ratings.py from the CSVs it has just written to ratings/, plus every U SPORTS championship
finisher (for the runner pages) and the athlete and profile ids, used only to group a runner's rows (by
`profile_id`, so linked club races show on the runner's profile) and to keep two runners with the same name apart;
no id is written to the workbook. Scores are round(rating x 100). Tabs:

  Welcome             what this is, how to read it, where the numbers come from
  Runner Lookup Men / pick a runner (any team they raced for, accents optional): season-by-season score, rank, team,
  Runner Lookup Women year of eligibility and club races, with a chart; below it, every championship they ran:
                      projected vs actual place among U SPORTS finishers, with a chart
  Compare Men /       pick up to 6 runners: scores and national ranks by season side by side, one line each
  Compare Women
  Team Roster         pick a team and a season: every rated runner on it that season with their score in every
                      season (top 7 charted), and a pick cell for any of them (season stats + championships)
  Team Lookup         pick a team and sex: top-5 / top-7 means and depth by season, with a line chart
  Championships       projections going into each conference final (top 50) and Nationals (top 100), with the
                      actual place among U SPORTS finishers
  Master List Men /   one row per runner: team, seasons rated, and the season-end score of every season in its own
  Master List Women   column (runner trends)
  Team Rankings       team x sex: top-5 mean score of every season in its own column (team trends)
  <season> M / F      one leaderboard per season and sex

Formulas use only IF, IFERROR, INDEX, MATCH, TRIM and RIGHT (no dynamic arrays, XLOOKUP, INDIRECT or NA()), so
the picks work in Excel, Google Sheets and Numbers. The file is written with fixed zip timestamps, so rebuilding
from the same tables gives the same bytes.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference, Series
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.data_source import StrRef
from openpyxl.chart.marker import Marker
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import ColorScaleRule, FormulaRule, Rule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.styles.differential import DifferentialStyle
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from models.ratings import score

SEASONS: list[int] = []        # the seasons in the data, set by build_workbook (every tab has one row or column each)
FIXED_TIME = dt.datetime(2000, 1, 1)     # zip entry and document timestamps, so the bytes repeat
# house style: navy headers, yellow picks, zebra rows, Okabe-Ito (colourblind-safe) series colours
NAVY = "1F3A5F"
HEAD = Font(bold=True, color="FFFFFF", size=10)
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
PICK_FILL = PatternFill("solid", fgColor="FFF2CC")
_EDGE = Side(style="thin", color="BF9000")
PICK_BORDER = Border(left=_EDGE, right=_EDGE, top=_EDGE, bottom=_EDGE)
ZEBRA = PatternFill("solid", fgColor="F3F6FA")
BEST_FILL = PatternFill("solid", fgColor="DCE9F7")
GOOD, GOOD_FILL = "1A7F37", PatternFill("solid", fgColor="E6F4EA")
BAD, BAD_FILL = "B42318", PatternFill("solid", fgColor="FDECEA")
SERIES = ["0072B2", "D55E00", "009E73", "CC79A7", "E69F00", "56B4E9", "7F7F7F"]
GREY = "8C8C8C"
TITLE = Font(bold=True, size=16, color=NAVY)
SECTION = Font(bold=True, size=12, color=NAVY)
BOLD = Font(bold=True)
SHOWING = Font(bold=True, color=NAVY)
NOTE = Font(italic=True, size=9, color="595959")
HEAT = ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="6BAED6")
FORMATS = {"pct_vs_median": "0.0"}     # no signed formats: Numbers shows +0;-0;0 negatives as "--7"
SEX_WORD = {"M": "Men", "F": "Women"}
NOT_FOUND = "not found: check the spelling or pick from the list"
COMPARE_SLOTS = 6          # runners on a Compare tab
CHAMP_SLOTS = 12           # championship rows per runner (the most any runner has is 10)
ROSTER_SLOTS = 40          # runners per team-season on Team Roster (the most is 39)
ROSTER_CHART = 7           # roster runners drawn on the Team Roster chart
EXAMPLE_PICK = "Daniel Maguire (UPEI)"   # the worked lookup example in the READMEs
EXAMPLE_TEAM = ("DALH Men", 2018)        # the Team Roster default pick


def welcome(first: int, last: int) -> list[tuple[str, Font | None]]:
    return [
        (f"U SPORTS cross-country ratings, {first}-{last}", TITLE),
        ("", None),
        ("In the spirit of Seb Saville's 2021 ratings sheet: look yourself up, compare with teammates and rivals, see "
         "how each championship was projected going in, and browse any team's roster in any season.", None),
        ("Ratings come from the v5 model (state-space log-time with a championship squad prior, settings "
         "models/params/v5.json), run on every race in date order. 2020 had no season. v3 is the tested main "
         "model; v5 is the published ratings model, and its real test is the next season, pre-registered before "
         "any of its races were run.", None),
        ("", None),
        ("Start here", SECTION),
        ("Yellow cells = type or pick here.", None),
        ("Yellow cells are picks: type a name or choose from the list, and the table and chart update. Runner names "
         "are in the Name (TEAM) format, e.g. Daniel Maguire (UPEI). Any team the runner raced for works, accents are "
         "optional, and a name alone works when only one runner has it. The 'Showing' line says who you got.", None),
        ("Runner Lookup Men / Women: one runner's score, national rank, team and year of eligibility by season, and "
         "below it every championship they ran: projected place, actual place, and how many places ahead (+) or "
         "behind (-) the projection they finished.", None),
        ("Compare Men / Women: pick up to 6 runners and see their scores and national ranks side by side, one line "
         "each.", None),
        ("Team Roster: pick a team (e.g. DALH Men) and a season (e.g. 2018) to see every rated runner on that team "
         "that season, their score in every season of their career (the top 7 are charted), and pick any of them for "
         "their season stats and championships.", None),
        ("Team Lookup: pick a team and sex for the top-5 / top-7 means and depth by season.", None),
        ("Championships: every projection in one list (filter by championship, team or name); Master List Men / "
         "Women: every rated runner with a score per season; Team Rankings: top-5 mean by season for every team; and "
         "one leaderboard per season and sex (e.g. '2019 M'). Every list has filter buttons on its header row.", None),
        ("", None),
        ("How to read it", SECTION),
        ("score: the model's rating as a whole number (rating x 100); higher is faster. One score point is about "
         "0.01% of race time and 100 points is about 1% (about 16 s over men's 8 km). The score is not centred on the "
         "median runner (pct vs median is). Scores compare across seasons.", None),
        ("equiv time: the rating shown as a time on a standard course (men 10 km to 2019, 8 km from 2021; women "
         "8 km), re-anchored each season; compare equivalent times within a season.", None),
        ("pct vs median: % faster (+) or slower (-) than that season's median rated runner of the same sex.", None),
        ("score low / high: a +-1 sd band. provisional: few timed races so far, so the score is less certain.", None),
        ("club races: races that season not run for a U SPORTS team (club, unattached, alumni), including a "
         "club-only record linked to the runner by an exact name match. Shown on the runner's profile; never part of "
         "the score.", None),
        ("year of eligibility: the U SPORTS eligibility year as printed in that season's results (blank when none "
         "was printed); formats vary by results provider (2, E2, FR ...); R = rookie.", None),
        ("Team top-5 / top-7 mean score: mean season-end score of the team's best 5 / 7 rated runners.", None),
        ("Championships: projected place = order of U SPORTS finishers predicted from races on earlier dates only; "
         "actual place = place among U SPORTS finishers (runners from clubs, colleges or NCAA schools are left out, "
         "so it can be better than the overall place in the official results; ties share a .5 place). The "
         "Championships tab lists the top 50 projected at conference finals and the top 100 at Nationals; the runner "
         "pages list every U SPORTS finisher. Canada West finals are in the data from 2019 on. 2011-23 is in-sample "
         "(the settings were fitted or chosen on it); 2024-26 is 'check (already seen)': what v5 would have "
         "predicted then, but those seasons were seen before v5 was finalised, so they are not an independent test.",
         None),
        ("", None),
        ("Source: the CSVs in ratings/, built by scripts/build_ratings.py. Race results come from public sources.",
         None),
        ("Corrections and questions: open an issue on the GitHub repo. Glossary: documentation/glossary.md.", None),
    ]


def header(ws, row: int, cols: list, col0: int = 1, height: float = 30) -> None:
    for j, c in enumerate(cols, col0):
        cell = ws.cell(row=row, column=j, value=c)
        cell.font, cell.fill = HEAD, HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = height


def write_table(ws, df: pd.DataFrame, row: int = 1, widths: dict | None = None, filters: bool = True,
                freeze: str | None = None) -> None:
    header(ws, row, [c.replace("_", " ") for c in df.columns])
    fmt = {j: FORMATS[c] for j, c in enumerate(df.columns, 1) if c in FORMATS}
    for i, rec in enumerate(df.itertuples(index=False), row + 1):
        for j, v in enumerate(rec, 1):
            if v is not None and not (isinstance(v, float) and pd.isna(v)) and v is not pd.NA:
                c = ws.cell(row=i, column=j, value=v.item() if hasattr(v, "item") else v)
                if j in fmt:
                    c.number_format = fmt[j]
    ws.freeze_panes = freeze or ws.cell(row=row + 1, column=1).coordinate
    if filters:
        ws.auto_filter.ref = f"A{row}:{get_column_letter(len(df.columns))}{row + len(df)}"
    for j, c in enumerate(df.columns, 1):
        ws.column_dimensions[get_column_letter(j)].width = (widths or {}).get(c, max(9, min(28, len(c) + 3)))


def hidden_table(wb, name: str, df: pd.DataFrame) -> int:
    ws = wb.create_sheet(name)
    write_table(ws, df, filters=False)
    ws.sheet_state = "hidden"
    return len(df)


def runner_profiles(season_end: pd.DataFrame, athletes: pd.DataFrame, prof: dict) -> pd.Series:
    """The profile id (display grouping, never shown) of every summary row, through the model's athlete id."""
    se = season_end[["season", "rank", "name", "team", "athlete_id"]].copy()
    se["rank"] = se["rank"].astype("Int64")
    key = se.drop_duplicates(["season", "rank", "name", "team"]).set_index(["season", "rank", "name", "team"]).athlete_id
    ids = pd.Series([key.get((s, r, n, tm)) for s, r, n, tm in
                     zip(athletes.season, athletes["rank"].astype("Int64"), athletes.name, athletes.team)], index=athletes.index)
    assert ids.notna().all(), "every summary row must match one season-end row"
    return ids.map(lambda a: prof.get(a, a))


def runner_labels(athletes: pd.DataFrame, ids: pd.Series) -> pd.Series:
    """One label per runner profile: 'Name (last team)', with ' #2', ' #3' for runners who share it. The team is the
    most recent one the results name (a season with an unresolved team is skipped); 'team unknown' when none is."""
    a = athletes.assign(aid=ids).sort_values("season", kind="stable")
    last = a.groupby("aid").tail(1).set_index("aid")
    team = a.dropna(subset=["team"]).groupby("aid").team.last().reindex(last.index).fillna("team unknown")
    name = last["name"].fillna("[name missing]")
    base = name + " (" + team + ")"
    n = base.groupby(base).cumcount() + 1
    lab = base.where(n == 1, base + " #" + n.astype(str))
    return ids.map(lab)


def plain(s: str) -> str:
    """Accents dropped (Félix -> Felix), for the alias table."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def aliases(d: pd.DataFrame) -> pd.DataFrame:
    """Everything a visitor might type for a runner -> the runner's label: the label itself, 'Name (TEAM)' for every
    name and team the runner raced under, the name alone, and each of those without accents. An alias that would
    point at two runners is dropped (the label itself always wins). Matching in the sheet is case-insensitive."""
    labels = sorted(d.runner.unique())
    out = {lab.casefold(): (lab, lab) for lab in labels}
    seen: dict[str, set] = {}
    shown: dict[str, str] = {}
    for lab, name, team in sorted(set(zip(d.runner, d.name.fillna(""), d.team.fillna("")))):
        if not name:
            continue
        for a in {f"{name} ({team})" if team else name, name}:
            for v in (a, plain(a), plain(lab)):
                k = v.casefold()
                seen.setdefault(k, set()).add(lab)
                shown.setdefault(k, v)
    for k in sorted(seen):
        if k not in out and len(seen[k]) == 1:
            out[k] = (shown[k], next(iter(seen[k])))
    rows = sorted(out.values(), key=lambda t: (t[0].casefold(), t[0]))
    return pd.DataFrame(rows, columns=["typed", "runner"])


def master_list(athletes: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    d = athletes.assign(runner=labels)
    wide = d.pivot_table(index="runner", columns="season", values="score", aggfunc="first")
    wide = wide.reindex(columns=SEASONS)
    info = d.sort_values("season").groupby("runner").agg(team=("team", "last"), first_season=("season", "min"),
                                                         last_season=("season", "max"), seasons_rated=("season", "nunique"),
                                                         best_score=("score", "max"))
    out = info.join(wide).reset_index().sort_values(["best_score", "runner"], ascending=[False, True])
    out.columns = [str(c) for c in out.columns]
    return out


def team_trends(teams: pd.DataFrame) -> pd.DataFrame:
    t = teams.assign(team_sex=teams.team + " " + teams.sex.map(SEX_WORD))
    wide = t.pivot_table(index="team_sex", columns="season", values="top5_mean_score", aggfunc="first").reindex(columns=SEASONS)
    info = t.groupby("team_sex").agg(team=("team", "first"), sex=("sex", "first"), conference=("conference", "last"),
                                     seasons=("season", "nunique"))
    out = info.join(wide).reset_index().sort_values(["sex", "team"])
    out.columns = [str(c) for c in out.columns]
    return out


def runner_champs(sex: str, prechamp: pd.DataFrame, prof: dict, label_of: pd.Series) -> pd.DataFrame:
    """Every championship each runner finished as a U SPORTS runner (not only the top 50 / 100 projected):
    projected and actual place among U SPORTS finishers, places ahead of the projection, field size, overall place
    and score going in. Keyed 'label|k', k = 1, 2, ... in date order."""
    p = prechamp[prechamp.label.str.endswith(f" {sex}")].copy()
    p["runner"] = p.athlete_id.map(lambda a: label_of.get(prof.get(a, a)))
    assert p.runner.notna().all(), "every championship finisher must have a runner label"
    p["field"] = p.groupby("race_id").pred_place.transform("size")
    p = p.sort_values(["runner", "date", "race_id"], kind="stable")
    p["k"] = p.groupby("runner").cumcount() + 1
    assert p.k.max() <= CHAMP_SLOTS, p.k.max()
    num = lambda v: int(v) if float(v).is_integer() else float(v)       # noqa: E731  (ties: 33.5)
    return pd.DataFrame({
        "key": p.runner + "|" + p.k.astype(str),
        "championship": p.label.str[:-2],
        "projected_place": p.pred_place.astype(int),
        "actual_place": [num(v) for v in p.actual_place],
        "vs_projection": [num(v) for v in p.pred_place - p.actual_place],
        "usports_finishers": p.field.astype(int),
        "overall_place": [num(v) for v in p.overall_place],
        "score_going_in": pd.array([score(v) for v in p.rating], dtype="Int64"),
        "window": p.window,
    })


# ---- formula helpers (Excel, Google Sheets and Numbers) ---------------------------------------------------------

def rng(sheet: str, col: str, n: int) -> str:
    return f"'{sheet}'!${col}$2:${col}${n + 1}"


# A #N/A value (a gap in a line chart) without NA(): Numbers drops every imported formula that contains NA(),
# but a MATCH that finds nothing gives #N/A in Excel and Google Sheets and an error in Numbers.
NA_LOCAL = 'MATCH("(none)",$A$1:$A$2,0)'          # A1:A2 of every tab hold the title and a note, never "(none)"


def get(sheet: str, col: str, key_col: str, n: int, key: str, blank: str = '""') -> str:
    """INDEX/MATCH on a helper sheet (no '='). An empty source cell gives `blank`, not the 0 that INDEX returns for
    an empty cell. blank="NA" gives #N/A (a chart gap)."""
    m = f"MATCH({key},{rng(sheet, key_col, n)},0)"
    if blank == "NA":
        blank = NA_LOCAL
    return f"IFERROR(IF(INDEX({rng(sheet, col, n)},{m})=\"\",{blank},INDEX({rng(sheet, col, n)},{m})),{blank})"


def by_sex(sex, make) -> str:
    """`make(s)` for a fixed sex ('M' / 'F'), or IF(<cell>="F", women, men) for a sex picked in a cell."""
    return make(sex) if sex in ("M", "F") else f'IF({sex}="F",{make("F")},{make("M")})'


def no_axis_delete(ch) -> None:
    ch.x_axis.delete = False
    ch.y_axis.delete = False


def style_chart(ch, invert: bool = False, dashed: tuple = (), legend: bool = False) -> None:
    """House style: straight lines (no smoothing), one colour per series
    (colourblind-safe), round markers so single seasons and gaps show, no axis titles (the heading above names the
    measure), light gridlines, labels below negative values, no frame. Chart data lives in hidden columns, so the
    chart plots hidden cells. `invert`: place charts (1 at the top) with the race labels kept at the bottom."""
    ch.title = None
    ch.varyColors = False
    ch.roundedCorners = False
    ch.visible_cells_only = False
    ch.graphical_properties = GraphicalProperties(ln=LineProperties(noFill=True))
    for i, s in enumerate(ch.series):
        col = GREY if i in dashed else SERIES[i % len(SERIES)]
        s.smooth = False
        s.graphicalProperties.line.solidFill = col
        s.graphicalProperties.line.width = 28575 if i not in dashed else 22225
        if i in dashed:
            s.graphicalProperties.line.prstDash = "dash"
        s.marker = Marker(symbol="circle", size=6 if i not in dashed else 5)
        s.marker.graphicalProperties = GraphicalProperties(solidFill=col, ln=LineProperties(solidFill=col))
    ch.x_axis.title = ch.y_axis.title = None
    ch.x_axis.axPos = "b"
    ch.y_axis.majorGridlines = ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill="E5E7EB", w=6350)))
    ch.y_axis.graphicalProperties = GraphicalProperties(ln=LineProperties(noFill=True))
    if invert:
        ch.y_axis.scaling.orientation = "maxMin"
        ch.x_axis.crosses = "max"
    else:
        ch.x_axis.tickLblPos = "low"
    if legend:
        ch.legend.position = "b"
    else:
        ch.legend = None
    no_axis_delete(ch)


def hide_cols(ws, first: int, last: int) -> None:
    for j in range(first, last + 1):
        ws.column_dimensions[get_column_letter(j)].hidden = True


def zebra(ws, r0: int, r1: int, c0: int, c1: int) -> None:
    for r in range(r0, r1 + 1):
        if (r - r0) % 2:
            for c in range(c0, c1 + 1):
                ws.cell(row=r, column=c).fill = ZEBRA


def section(ws, ref: str, text: str) -> None:
    ws[ref], ws[ref].font = text, SECTION


# ---- tabs -------------------------------------------------------------------------------------------------------

def pick_cell(ws, ref: str, value, list_formula: str, span: int = 1) -> None:
    """A yellow pick cell with a drop-down list, drawn as a band over `span` columns (not merged: Numbers stops
    updating formulas that read a merged pick; a long name overflows into the empty band cells). Error alerts stay
    off, so a typed name that is not in the list (another team, no accents) is accepted and resolved through the
    alias table."""
    ws[ref] = value
    c0 = ws[ref]
    for j in range(span):
        cell = ws.cell(row=c0.row, column=c0.column + j)
        cell.fill, cell.border = PICK_FILL, PICK_BORDER
    ws.row_dimensions[c0.row].height = 20
    dv = DataValidation(type="list", formula1=list_formula, allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(ref)


def resolve(pick: str, sex: str, n_alias: int) -> str:
    """Formula: the runner label for whatever was typed in `pick`, or a 'not found' hint."""
    return (f'=IF(TRIM({pick})="","",IFERROR(INDEX({rng(f"_alias_{sex}", "B", n_alias)},'
            f'MATCH(TRIM({pick}),{rng(f"_alias_{sex}", "A", n_alias)},0)),"{NOT_FOUND}"))')


def title_rows(ws, title: str, note: str) -> None:
    ws["A1"], ws["A1"].font = title, TITLE
    ws.row_dimensions[1].height = 24
    ws["A2"], ws["A2"].font = note, NOTE


def chart_block(ws, chart_col: int, head_row: int, rows: list[int], cat_col: str, val_cols: list[str],
                titles: list[str]) -> None:
    """Hidden chart data: categories and #N/A-gapped copies of visible cells (text or "" would plot as 0)."""
    header(ws, head_row, ["category"] + titles, col0=chart_col)
    for r in rows:
        ws.cell(row=r, column=chart_col, value=f'=IF(${cat_col}{r}="","",${cat_col}{r})')
        for j, c in enumerate(val_cols, 1):
            ws.cell(row=r, column=chart_col + j, value=f'=IF(${c}{r}="",{NA_LOCAL},${c}{r})')
    hide_cols(ws, chart_col, chart_col + len(val_cols))


def lookup_sheet(wb, title: str, source: str, n_rows: int, key_col: str, first_season_col: int, pick: str,
                 extra: list[tuple[str, str, int]], note: str, y_title: str, key: str = "$B$3",
                 resolved: str | None = None, chart_col: int = 22):
    """A lookup tab: a yellow pick cell (B3, list validation over the source's key column), one row per season with
    INDEX/MATCH formulas into the source sheet, and a line chart of the score column (data in hidden columns from
    `chart_col`). With `resolved` (a formula), B4 shows the runner the pick resolves to, and the formulas match on
    `key` (B4)."""
    ws = wb.create_sheet(title)
    title_rows(ws, title, note)
    ws["A3"], ws["A3"].font = "Pick:", BOLD
    pick_cell(ws, "B3", pick, f"={rng(source, key_col, n_rows)}", span=4)
    if resolved:
        ws["A4"], ws["A4"].font = "Showing:", NOTE
        ws["B4"], ws["B4"].font = resolved, SHOWING
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 12, 12
    header(ws, 5, ["season", y_title] + [e[0] for e in extra])
    rows = [6 + i for i in range(len(SEASONS))]
    for r, s in zip(rows, SEASONS):
        col = get_column_letter(first_season_col + SEASONS.index(s))
        ws.cell(row=r, column=1, value=s).alignment = Alignment(horizontal="center")
        ws.cell(row=r, column=2, value="=" + get(source, col, key_col, n_rows, key)).font = BOLD
        for j, (_, formula, _) in enumerate(extra, 3):
            c = ws.cell(row=r, column=j, value=formula.format(season=s, row=r))
            if extra[j - 3][0] == "club races":
                c.number_format = "0;-0;"
    for j, (_, _, w) in enumerate(extra, 3):
        ws.column_dimensions[get_column_letter(j)].width = w
    zebra(ws, rows[0], rows[-1], 1, 2 + len(extra))
    # best season: built-in top-1 rule (Excel, Google Sheets)
    ws.conditional_formatting.add(f"B{rows[0]}:B{rows[-1]}",
                                  Rule(type="top10", rank=1, dxf=DifferentialStyle(font=Font(bold=True, color=NAVY),
                                                                                    fill=BEST_FILL)))
    chart_block(ws, chart_col, 5, rows, "A", ["B"], [y_title])
    ch = LineChart()
    ch.height, ch.width = 9, 18
    ch.add_data(Reference(ws, min_col=chart_col + 1, min_row=5, max_row=rows[-1]), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=chart_col, min_row=rows[0], max_row=rows[-1]))
    style_chart(ch)
    ws.add_chart(ch, f"{get_column_letter(4 + len(extra))}5")
    return ws


def champ_block(ws, top: int, key: str, sex, n_champ: dict, chart_at: str, chart_col: int) -> None:
    """Every championship of the runner in `key`: projected vs actual place among U SPORTS finishers, green when they
    finished ahead of the projection and red when behind, and a chart (place 1 at the top; data in hidden columns
    from `chart_col`)."""
    section(ws, f"A{top}", "Championships: projected vs actual place")
    ws.cell(row=top + 1, column=1, value="Places among U SPORTS finishers (club, college and NCAA runners left out). "
            "vs projection: + (green) = finished ahead of the projection, - (red) = behind.").font = NOTE
    cols = [("championship", "B"), ("projected place", "C"), ("actual place", "D"), ("vs projection", "E"),
            ("U SPORTS finishers", "F"), ("overall place", "G"), ("score going in", "H"), ("window", "I")]
    h = top + 2
    header(ws, h, [c[0] for c in cols])
    rows = [h + k for k in range(1, CHAMP_SLOTS + 1)]
    for k, r in enumerate(rows, 1):
        kk = f'{key}&"|{k}"'
        for j, (_, col) in enumerate(cols, 1):
            v = by_sex(sex, lambda s: get(f"_champ_{s}", col, "A", n_champ[s], kk))
            if col == "E":          # signed text ("+4", "-7", "0"): the +0;-0;0 format shows "--7" in Numbers
                v = f'IF({v}="","",IF({v}>0,"+"&{v},{v}&""))'
            c = ws.cell(row=r, column=j, value="=" + v)
            if col == "E":
                c.font = BOLD
                c.alignment = Alignment(horizontal="right")
    zebra(ws, rows[0], rows[-1], 1, len(cols))
    d = f"D{rows[0]}:D{rows[-1]}"
    ws.conditional_formatting.add(d, FormulaRule(formula=[f'LEFT(D{rows[0]},1)="+"'],
                                                 font=Font(bold=True, color=GOOD), fill=GOOD_FILL))
    ws.conditional_formatting.add(d, FormulaRule(formula=[f'LEFT(D{rows[0]},1)="-"'],
                                                 font=Font(bold=True, color=BAD), fill=BAD_FILL))
    ws.column_dimensions["H"].width = max(ws.column_dimensions["H"].width or 0, 18)
    chart_block(ws, chart_col, h, rows, "A", ["B", "C"], ["projected", "actual"])
    ch = LineChart()
    ch.height, ch.width = 8, 18
    ch.add_data(Reference(ws, min_col=chart_col + 1, max_col=chart_col + 2, min_row=h, max_row=rows[-1]),
                titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=chart_col, min_row=rows[0], max_row=rows[-1]))
    style_chart(ch, invert=True, dashed=(0,), legend=True)
    ws.add_chart(ch, chart_at)


def compare_sheet(wb, sex: str, picks: list[str], n_ml: int, n_alias: int, n_run: int) -> None:
    title = f"Compare {SEX_WORD[sex]}"
    ws = wb.create_sheet(title)
    title_rows(ws, title, "Type or pick up to 6 runners in the yellow cells (Name (TEAM); any team they raced for, "
                          "accents optional). Clear a cell to drop a runner.")
    header(ws, 3, ["", "pick", None, None, "showing", None, None], height=20)
    for i in range(COMPARE_SLOTS):
        r = 4 + i
        ws.cell(row=r, column=1, value=f"runner {i + 1}").font = Font(bold=True, color=SERIES[i])
        pick_cell(ws, f"B{r}", picks[i] if i < len(picks) else None, f"={rng(f'Master List {SEX_WORD[sex]}', 'A', n_ml)}",
                  span=3)
        ws.cell(row=r, column=5, value=resolve(f"B{r}", sex, n_alias)).font = SHOWING
    ws.column_dimensions["A"].width = 10
    for j in range(2, 2 + COMPARE_SLOTS):
        ws.column_dimensions[get_column_letter(j)].width = 18
    name = lambda i: f'IF($E${4 + i}="","runner {i + 1}",$E${4 + i})'   # noqa: E731
    for top, what, col in ((12, "Score by season", "G"), (30, "National rank by season", "B")):
        section(ws, f"A{top - 1}", what)
        header(ws, top, ["season"])
        for i in range(COMPARE_SLOTS):
            c = ws.cell(row=top, column=2 + i, value=f"={name(i)}")
            c.font, c.fill = HEAD, HEAD_FILL
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for k, s in enumerate(SEASONS, 1):
            ws.cell(row=top + k, column=1, value=s).alignment = Alignment(horizontal="center")
            for i in range(COMPARE_SLOTS):
                key = f'$E${4 + i}&"|{s}"'
                ws.cell(row=top + k, column=2 + i, value="=" + get(f"_runner_{sex}", col, "A", n_run, key))
        zebra(ws, top + 1, top + len(SEASONS), 1, 1 + COMPARE_SLOTS)
    ws.conditional_formatting.add(f"B13:{get_column_letter(1 + COMPARE_SLOTS)}{12 + len(SEASONS)}", HEAT)
    # hidden chart data from AD: categories + #N/A-gapped scores, series names from the showing cells
    cc = 30
    rows = list(range(13, 13 + len(SEASONS)))
    chart_block(ws, cc, 12, rows, "A", [get_column_letter(2 + i) for i in range(COMPARE_SLOTS)],
                [None] * COMPARE_SLOTS)
    for i in range(COMPARE_SLOTS):
        ws.cell(row=12, column=cc + 1 + i, value=f"={name(i)}")
    ch = LineChart()
    ch.height, ch.width = 11, 22
    ch.add_data(Reference(ws, min_col=cc + 1, max_col=cc + COMPARE_SLOTS, min_row=12, max_row=rows[-1]),
                titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=cc, min_row=rows[0], max_row=rows[-1]))
    style_chart(ch, legend=True)
    ws.add_chart(ch, "I3")


def roster_sheet(wb, n_teams: int, n_roster: int, n_run: dict, n_champ: dict, panel_pick: str) -> None:
    ws = wb.create_sheet("Team Roster")
    title_rows(ws, "Team Roster", "Pick a team ('<team> Men' or '<team> Women') and a season: every rated runner on "
                                  "that team that season, best first, with their score in every season of their "
                                  "career (darker = higher). The top 7 are charted below.")
    ws["A3"], ws["A3"].font = "Team:", BOLD
    pick_cell(ws, "B3", EXAMPLE_TEAM[0], f"={rng('Team Rankings', 'A', n_teams)}", span=3)
    ws["A4"], ws["A4"].font = "Season:", BOLD
    pick_cell(ws, "B4", EXAMPLE_TEAM[1], '"' + ",".join(str(s) for s in SEASONS) + '"')
    ws["B4"].alignment = Alignment(horizontal="center")
    top = 6
    c0 = 5 + len(SEASONS) + 2                                       # hidden chart data (and the sex flag) from here
    flag = f"{get_column_letter(c0)}3"
    ws[flag] = '=IF(RIGHT(TRIM(B3),5)="Women","F","M")'             # sex of the picked team, used by the formulas
    sex = f"${get_column_letter(c0)}$3"
    header(ws, top, ["runner", "score that season", "national rank", "year of eligibility"] + SEASONS)
    ws.column_dimensions["A"].width = 30
    for c, w in (("B", 11), ("C", 10), ("D", 11)):
        ws.column_dimensions[c].width = w
    for j in range(len(SEASONS)):
        ws.column_dimensions[get_column_letter(5 + j)].width = 7
    rows = [top + k for k in range(1, ROSTER_SLOTS + 1)]
    for k, r in enumerate(rows, 1):
        ws.cell(row=r, column=1, value="=" + get("_roster", "B", "A", n_roster, f'TRIM($B$3)&"|"&$B$4&"|{k}"'))
        here = f'$A{r}&"|"&$B$4'
        for j, col in ((2, "G"), (3, "B"), (4, "D")):
            c = ws.cell(row=r, column=j, value="=" + by_sex(sex, lambda s: get(f"_runner_{s}", col, "A", n_run[s], here)))
            if j == 2:
                c.font = BOLD
        for j, s in enumerate(SEASONS):
            key = f'$A{r}&"|{s}"'
            ws.cell(row=r, column=5 + j, value="=" + by_sex(sex, lambda x: get(f"_runner_{x}", "G", "A", n_run[x], key)))
    zebra(ws, rows[0], rows[-1], 1, 4 + len(SEASONS))
    last = get_column_letter(4 + len(SEASONS))
    ws.conditional_formatting.add(f"E{rows[0]}:{last}{rows[-1]}", HEAT)
    ws.conditional_formatting.add(f"E{top}:{last}{top}", FormulaRule(formula=[f"E${top}=$B$4"],
                                                                      font=Font(bold=True, color=NAVY), fill=BEST_FILL))
    # chart: the top 7, from hidden #N/A-gapped copies
    header(ws, top, ["runner"] + SEASONS, col0=c0)
    for r in rows[:ROSTER_CHART]:
        ws.cell(row=r, column=c0, value=f'=IF($A{r}="","",$A{r})')
        for j in range(len(SEASONS)):
            src = f"{get_column_letter(5 + j)}{r}"
            ws.cell(row=r, column=c0 + 1 + j, value=f'=IF({src}="",{NA_LOCAL},{src})')
    hide_cols(ws, c0, c0 + len(SEASONS))
    ch = LineChart()
    ch.height, ch.width = 10, 24
    for r in rows[:ROSTER_CHART]:
        s = Series(Reference(ws, min_col=c0 + 1, max_col=c0 + len(SEASONS), min_row=r))
        s.tx = SeriesLabel(strRef=StrRef(f"'Team Roster'!${get_column_letter(c0)}${r}"))
        ch.series.append(s)
    ch.set_categories(Reference(ws, min_col=c0 + 1, max_col=c0 + len(SEASONS), min_row=top))
    style_chart(ch, legend=True)
    chart_row = rows[-1] + 2
    section(ws, f"A{chart_row}", "Score by season, top 7 of the roster")
    ws.add_chart(ch, f"A{chart_row + 1}")
    # runner panel
    p = chart_row + 23
    section(ws, f"A{p}", "Pick a runner from this roster:")
    pick_cell(ws, f"B{p}", panel_pick, f"=$A${rows[0]}:$A${rows[-1]}", span=3)
    h = p + 2
    header(ws, h, ["season", "score", "national rank", "team", "year of eligibility", "equiv time", "club races"])
    prow = [h + i for i in range(1, len(SEASONS) + 1)]
    for r, s in zip(prow, SEASONS):
        ws.cell(row=r, column=1, value=s).alignment = Alignment(horizontal="center")
        key = f'$B${p}&"|{s}"'
        for j, col in ((2, "G"), (3, "B"), (4, "C"), (5, "D"), (6, "E"), (7, "F")):
            c = ws.cell(row=r, column=j, value="=" + by_sex(sex, lambda x: get(f"_runner_{x}", col, "A", n_run[x], key)))
            if j == 7:
                c.number_format = "0;-0;"
            if j == 2:
                c.font = BOLD
    zebra(ws, prow[0], prow[-1], 1, 7)
    champ_block(ws, prow[-1] + 2, f"$B${p}", sex, n_champ, f"K{prow[-1] + 4}", chart_col=c0 + len(SEASONS) + 2)


def deterministic(path: Path) -> None:
    """Rewrite the xlsx zip with fixed entry timestamps (and fixed core-property dates), so the bytes repeat."""
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in sorted(zin.infolist(), key=lambda i: i.filename):
            data = zin.read(info.filename)
            if info.filename == "docProps/core.xml":          # openpyxl stamps the save time here
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>" + FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode(), data)
            zi = zipfile.ZipInfo(info.filename, date_time=FIXED_TIME.timetuple()[:6])
            zi.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(zi, data)
    tmp.replace(path)


def compare_defaults(sex: str, ml: pd.DataFrame, d: pd.DataFrame) -> list[str]:
    """The worked example (men), then the best-ever runner and the national #1 of the latest seasons, distinct."""
    picks = [EXAMPLE_PICK] if sex == "M" and (ml.runner == EXAMPLE_PICK).any() else []
    for lab in [ml.runner.iloc[0]] + [d[(d.season == s) & (d["rank"] == 1)].runner.iloc[0]
                                      for s in sorted(d.season.unique(), reverse=True)]:
        if lab not in picks:
            picks.append(lab)
        if len(picks) == 3:
            break
    return picks




def build_workbook(out: Path, span: str, ch_span: str, seasons: list[int], season_end: dict[str, pd.DataFrame],
                   prechamp: pd.DataFrame, prof: dict, club: dict) -> Path:
    """Write xc_ratings_<span>.xlsx to `out`, from the CSVs already there. `season_end` (by sex) and `prechamp` are
    the model tables with their athlete ids; `prof` maps athlete -> profile, `club` (profile, season) -> club races."""
    SEASONS[:] = seasons
    read = lambda name, **kw: pd.read_csv(out / name, **kw)  # noqa: E731
    txt = dict(dtype={"year_of_eligibility": str}, keep_default_na=False, na_values=[""])
    men, women = read(f"athletes_men_{span}.csv", **txt), read(f"athletes_women_{span}.csv", **txt)
    teams = read(f"teams_{span}.csv")
    champs = read(f"championships_{ch_span}.csv", **txt)
    wb = Workbook()
    ws = wb.active
    ws.title = "Welcome"
    for i, (text, font) in enumerate(welcome(seasons[0], seasons[-1]), 1):
        c = ws.cell(row=i, column=1, value=text)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if font:
            c.font = font
    ws.column_dimensions["A"].width = 120

    lists = {}
    for sex, d in (("M", men), ("F", women)):
        pid = runner_profiles(season_end[sex], d, prof)
        lab = runner_labels(d, pid)
        d["runner"] = lab
        d["_profile"] = pid
        ml = master_list(d, lab)
        lists[sex] = (ml, d)
        s = wb.create_sheet(f"Master List {SEX_WORD[sex]}")
        write_table(s, ml, widths={"runner": 34, "team": 9})
    tt = team_trends(teams)
    write_table(wb.create_sheet("Team Rankings"), tt, widths={"team_sex": 16})

    # hidden helpers: per runner-season facts, aliases, championships; per team-season rosters
    n_run, n_alias, n_champ = {}, {}, {}
    for sex in ("M", "F"):
        ml, d = lists[sex]
        long = d[["runner", "season", "rank", "team", "year_of_eligibility", "equiv_time", "club_races_season",
                  "score"]].copy()
        # seasons with club races only (no score) still show on the runner's profile
        lab_of = d.drop_duplicates("_profile").set_index("_profile").runner
        have = set(zip(d._profile, d.season))
        extra = [dict(runner=lab_of[p], season=se, club_races_season=n) for (p, se), n in sorted(club.items())
                 if p in lab_of.index and (p, se) not in have and se in SEASONS]
        long = pd.concat([long, pd.DataFrame(extra, columns=long.columns)], ignore_index=True)
        long = long.sort_values(["runner", "season"], kind="stable")
        long["key"] = long.runner + "|" + long.season.astype(int).astype(str)
        for c in ("rank", "club_races_season", "score"):
            long[c] = long[c].astype("Int64")
        n_run[sex] = hidden_table(wb, f"_runner_{sex}", long[["key", "rank", "team", "year_of_eligibility", "equiv_time",
                                                               "club_races_season", "score"]])
        n_alias[sex] = hidden_table(wb, f"_alias_{sex}", aliases(d))
        n_champ[sex] = hidden_table(wb, f"_champ_{sex}", runner_champs(sex, prechamp, prof, lab_of))
    ros = pd.concat([lists[s][1].assign(sexw=SEX_WORD[s]) for s in ("M", "F")], ignore_index=True)
    ros = ros.dropna(subset=["team"])                    # an unresolved team has no roster
    ros = ros.sort_values(["team", "sexw", "season", "score", "runner"], ascending=[True, True, True, False, True],
                          kind="stable")
    ros["k"] = ros.groupby(["team", "sexw", "season"]).cumcount() + 1
    assert ros.k.max() <= ROSTER_SLOTS, ros.k.max()
    ros["key"] = ros.team + " " + ros.sexw + "|" + ros.season.astype(str) + "|" + ros.k.astype(str)
    n_roster = hidden_table(wb, "_roster", ros[["key", "runner"]])

    # runner lookups (with each runner's championships)
    for sex in ("M", "F"):
        ml, d = lists[sex]
        src = f"Master List {SEX_WORD[sex]}"
        first = list(ml.columns).index(str(SEASONS[0])) + 1
        look = lambda c: "=" + get(f"_runner_{sex}", c, "A", n_run[sex], '$B$4&"|{season}"')  # noqa: E731
        ws = lookup_sheet(wb, f"Runner Lookup {SEX_WORD[sex]}", src, len(ml), "A", first,
                          EXAMPLE_PICK if sex == "M" and (ml.runner == EXAMPLE_PICK).any() else ml.runner.iloc[0],
                          [("national rank", look("B"), 13), ("team", look("C"), 9),
                           ("year of eligibility", look("D"), 12), ("equiv time", look("E"), 11),
                           ("club races", look("F"), 11)],
                          "Type or pick a runner in B3: Name (TEAM), any team they raced for; accents optional; "
                          "same-name runners carry #2.", "score", key="$B$4",
                          resolved=resolve("B3", sex, n_alias[sex]))
        champ_block(ws, 6 + len(SEASONS) + 2, "$B$4", sex, n_champ, f"K{6 + len(SEASONS) + 4}", chart_col=26)
    for sex in ("M", "F"):
        ml, d = lists[sex]
        compare_sheet(wb, sex, compare_defaults(sex, ml, d), len(ml), n_alias[sex], n_run[sex])
    t0, s0 = EXAMPLE_TEAM
    panel = ros[ros.key == f"{t0}|{s0}|1"].runner.iloc[0]
    roster_sheet(wb, len(tt), n_roster, n_run, n_champ, panel)

    first = list(tt.columns).index(str(SEASONS[0])) + 1
    tl = teams.assign(key=teams.team + " " + teams.sex.map(SEX_WORD) + "|" + teams.season.astype(str))
    n = hidden_table(wb, "_team", tl[["key", "top7_mean_score", "runners_rated", "rank_top5"]])
    tlook = lambda c: "=" + get("_team", c, "A", n, '$B$3&"|{season}"')  # noqa: E731
    lookup_sheet(wb, "Team Lookup", "Team Rankings", len(tt), "A", first, tt.team_sex.iloc[0],
                 [("top-7 mean", tlook("B"), 11), ("runners rated", tlook("C"), 13), ("rank (top-5)", tlook("D"), 12)],
                 "Top-5 mean score of the team picked in B3, by season ('<team> Men' or '<team> Women').",
                 "top-5 mean score")

    write_table(wb.create_sheet("Championships"), champs, widths={"championship": 26, "race_id": 40, "name": 24})
    board_cols = ["rank", "conference_rank", "name", "team", "conference", "year_of_eligibility", "races_season",
                  "score", "score_low", "score_high", "equiv_time", "pct_vs_median", "change_vs_prev_season",
                  "provisional", "club_races_season"]
    for season in SEASONS:
        for sex, d in (("M", men), ("F", women)):
            g = d[d.season == season][board_cols]
            if len(g):
                write_table(wb.create_sheet(f"{season} {sex}"), g, widths={"name": 24}, freeze="D2")
    # tab order: the picks first, then the lists, then the leaderboards; hidden helpers last
    front = ["Welcome", "Runner Lookup Men", "Runner Lookup Women", "Compare Men", "Compare Women", "Team Roster",
             "Team Lookup", "Championships", "Master List Men", "Master List Women", "Team Rankings"]
    hidden = [w for w in wb.worksheets if w.sheet_state == "hidden"]
    rest = [w for w in wb.worksheets if w.title not in front and w.sheet_state != "hidden"]
    wb._sheets = [wb[t] for t in front] + rest + hidden
    wb.active = 0
    wb.properties.creator = "scripts/build_ratings.py"
    wb.properties.created = wb.properties.modified = FIXED_TIME
    wb.calculation.fullCalcOnLoad = True                  # lookup formulas are computed when the file opens
    path = out / f"xc_ratings_{span}.xlsx"
    wb.save(path)
    deterministic(path)
    return path
