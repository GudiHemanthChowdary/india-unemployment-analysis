"""
Answer every question twice - once in SQL, once in pandas - and draw the charts.

Run:  python scripts/analyse.py

What it does:
  1. reads sql/questions.sql and runs each block against data/plfs.db
  2. answers the same question again in pandas
  3. checks that the two answers match, and says so out loud
  4. writes reports/results.md and five charts into charts/
"""

import os
import re
import sqlite3
import sys

import matplotlib
matplotlib.use("Agg")  # write files, do not try to open a window
import matplotlib.pyplot as plt
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "plfs.db")
SQL_FILE = os.path.join(ROOT, "sql", "questions.sql")
CHARTS = os.path.join(ROOT, "charts")
REPORTS = os.path.join(ROOT, "reports")

REGION_COLOURS = {
    "North": "#1f4e79",
    "South": "#2e7d32",
    "East": "#b26a00",
    "West": "#6a1b9a",
    "Central": "#a63b3b",
    "Northeast": "#00695c",
}
plt.rcParams.update({
    "figure.dpi": 150,
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
})


# ---------------------------------------------------------------------------
# Reading the SQL file and the tables
# ---------------------------------------------------------------------------
def read_questions():
    """Split sql/questions.sql into (number, question, sql) blocks."""
    text = open(SQL_FILE).read()
    blocks = re.split(r"^-- Q(\d+) \| (.+)$", text, flags=re.MULTILINE)
    questions = []
    # blocks[0] is the header comment; then groups of (number, question, body)
    for i in range(1, len(blocks), 3):
        number, question, body = blocks[i], blocks[i + 1].strip(), blocks[i + 2]
        sql = body.strip().rstrip(";").strip()
        questions.append((int(number), question, sql))
    return questions


def load_tables(connection):
    tables = {}
    for name in ["states", "unemployment", "youth_unemployment", "graduate_unemployment", "national"]:
        tables[name] = pd.read_sql(f"SELECT * FROM {name}", connection)
    return tables


# ---------------------------------------------------------------------------
# The pandas versions of the nine questions
# ---------------------------------------------------------------------------
def q1_pandas(t):
    return (
        t["national"].sort_values("year_start")[["year", "ur_national"]]
        .rename(columns={"ur_national": "unemployment_rate"})
        .reset_index(drop=True)
    )


def q2_pandas(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[(frame["year"] == "2023-24") & (frame["comparable"] == 1)]
    return frame[["state", "region", "ur"]].rename(columns={"ur": "unemployment_rate"}).sort_values(
        "unemployment_rate", ascending=False
    ).reset_index(drop=True)


def q3_pandas(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[frame["comparable"] == 1]
    before = frame[frame["year"] == "2019-20"][["state", "ur"]].rename(columns={"ur": "ur_2019_20"})
    after = frame[frame["year"] == "2023-24"][["state", "ur"]].rename(columns={"ur": "ur_2023_24"})
    merged = after.merge(before, on="state", how="inner").dropna(subset=["ur_2019_20"]).copy()
    merged["change_points"] = (merged["ur_2023_24"] - merged["ur_2019_20"]).round(1)
    return merged[["state", "ur_2019_20", "ur_2023_24", "change_points"]].sort_values(
        "change_points"
    ).reset_index(drop=True)


def q4_pandas(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[(frame["comparable"] == 1) & frame["ur"].notna()]
    grouped = frame.groupby("year").agg(plain_average_of_states=("ur", "mean"), states_counted=("state", "count"))
    grouped["plain_average_of_states"] = grouped["plain_average_of_states"].round(2)
    out = grouped.reset_index().merge(t["national"][["year", "year_start", "ur_national"]], on="year")
    out = out.rename(columns={"ur_national": "official_national_rate"}).sort_values("year_start")
    return out[["year", "official_national_rate", "plain_average_of_states", "states_counted"]].reset_index(drop=True)


def q5_pandas(t):
    frame = t["graduate_unemployment"].merge(
        t["unemployment"], on=["state", "year"], suffixes=("_grad", "_all")
    ).merge(t["states"], on="state")
    frame = frame[(frame["year"] == "2022-23") & (frame["comparable"] == 1)].copy()
    frame["gap_points"] = (frame["ur_graduate"] - frame["ur"]).round(2)
    frame["times_the_state_rate"] = (frame["ur_graduate"] / frame["ur"]).round(2)
    return frame[["state", "region", "ur", "ur_graduate", "gap_points", "times_the_state_rate"]].rename(
        columns={"ur": "ur_all_persons", "ur_graduate": "ur_graduates"}
    ).sort_values("gap_points", ascending=False).reset_index(drop=True)


def q6_pandas(t):
    frame = t["youth_unemployment"].merge(
        t["unemployment"], on=["state", "year"], suffixes=("_youth", "_all")
    ).merge(t["states"], on="state")
    frame = frame[(frame["year"] == "2020-21") & (frame["comparable"] == 1)].copy()
    frame["ratio"] = (frame["ur_youth"] / frame["ur"]).round(2)
    return frame[["state", "ur_youth", "ur", "ratio"]].rename(
        columns={"ur_youth": "ur_youth_15_29", "ur": "ur_all_persons"}
    ).sort_values("ratio", ascending=False).reset_index(drop=True)


def q7_pandas(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[(frame["year"] == "2023-24") & (frame["comparable"] == 1)]
    grouped = frame.groupby("region").agg(states=("state", "count"), average_ur=("ur", "mean"))
    grouped["average_ur"] = grouped["average_ur"].round(2)
    grouped = grouped[grouped["states"] >= 3]
    return grouped.reset_index().sort_values("average_ur", ascending=False).reset_index(drop=True)


def q8_pandas(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[(frame["year"] == "2023-24") & (frame["comparable"] == 1)].copy()
    frame["rank_in_region"] = frame.groupby("region")["ur"].rank(method="min", ascending=False).astype(int)
    return frame[["region", "state", "ur", "rank_in_region"]].sort_values(
        ["region", "rank_in_region"]
    ).reset_index(drop=True)


def q9_pandas(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[frame["comparable"] == 1].sort_values(["state", "year_start"]).copy()
    frame["ur_3yr_average"] = (
        frame.groupby("state")["ur"].rolling(3, min_periods=1).mean().round(2).reset_index(level=0, drop=True)
    )
    frame = frame.sort_values(["state", "year_start"])
    return frame[["state", "year", "ur", "ur_3yr_average"]].reset_index(drop=True)


def q10_pandas(t):
    frame = t["national"].sort_values("year_start").copy()
    frame["previous_year"] = frame["ur_national"].shift(1)
    frame["change_points"] = (frame["ur_national"] - frame["previous_year"]).round(2)
    return frame[["year", "ur_national", "previous_year", "change_points"]].reset_index(drop=True)


PANDAS_ANSWERS = {1: q1_pandas, 2: q2_pandas, 3: q3_pandas, 4: q4_pandas, 5: q5_pandas,
                  6: q6_pandas, 7: q7_pandas, 8: q8_pandas, 9: q9_pandas, 10: q10_pandas}


def answers_match(left, right):
    """Same rows, same values, order ignored.

    Numbers are compared to one decimal place, because SQL's ROUND and
    pandas' round() disagree on exact halves (4.875 -> 4.88 vs 4.87). One
    decimal is the precision the report quotes anyway.
    """
    def normalise(frame):
        frame = frame.copy()
        frame.columns = [str(c) for c in frame.columns]
        for column in frame.columns:
            if pd.api.types.is_float_dtype(frame[column]):
                frame[column] = frame[column].round(1)
        rows = frame.astype(object).where(frame.notna(), None).values.tolist()
        return sorted(map(tuple, rows), key=str)

    if list(left.columns) != list(right.columns) or len(left) != len(right):
        return False

    key = left.columns[0]
    if left[key].is_unique and right[key].is_unique:
        left = left.set_index(key).sort_index()
        right = right.set_index(key).sort_index()
        for column in left.columns:
            a, b = left[column], right[column]
            if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
                if not pd.Series(a.values).equals(pd.Series(b.values)):
                    # allow the last decimal to differ, not the number
                    import numpy as np
                    if not np.allclose(a.astype(float), b.astype(float), atol=0.051, equal_nan=True):
                        return False
            elif not a.equals(b):
                return False
        return True

    return normalise(left) == normalise(right)


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def chart_national_trend(t):
    national = t["national"].sort_values("year_start")
    figure, axes = plt.subplots(figsize=(8, 4.6))

    axes.plot(national["year"], national["ur_national"], marker="o", color="#1f4e79",
              linewidth=2.2, label="All persons 15+")
    youth = national.dropna(subset=["ur_youth_national"])
    axes.plot(youth["year"], youth["ur_youth_national"], marker="s", color="#a63b3b",
              linewidth=2.2, label="Youth 15-29")
    graduates = national.dropna(subset=["ur_graduate_national"])
    axes.plot(graduates["year"], graduates["ur_graduate_national"], marker="^", color="#2e7d32",
              linewidth=2.2, label="Graduates 15+")

    for series, column, colour in [
        ("ur_national", "ur_national", "#1f4e79"),
        ("ur_youth_national", "ur_youth_national", "#a63b3b"),
        ("ur_graduate_national", "ur_graduate_national", "#2e7d32"),
    ]:
        last = national.dropna(subset=[column]).iloc[-1]
        axes.annotate(f"{last[column]:.1f}%", (last["year"], last[column]),
                      textcoords="offset points", xytext=(8, 0), color=colour, fontweight="bold")

    axes.set_title("Unemployment in India fell to 3.2% - but young and graduate workers are still far above it")
    axes.set_ylabel("Unemployment rate (per cent)")
    axes.set_ylim(0, 20)
    axes.legend(frameon=False, loc="upper right")
    axes.text(0, -0.16, "Source: PLFS, MoSPI, via data.gov.in (GODL). Usual status, ps+ss.",
              transform=axes.transAxes, fontsize=7, color="#555")
    return save(figure, "01_national_trend.png")


def chart_state_ranking(t):
    frame = q2_pandas(t).sort_values("unemployment_rate")
    figure, axes = plt.subplots(figsize=(8, 8.4))
    colours = [REGION_COLOURS[r] for r in frame["region"]]
    axes.barh(frame["state"], frame["unemployment_rate"], color=colours, height=0.75)
    axes.set_title("Unemployment rate by state, 2023-24")
    axes.set_xlabel("Unemployment rate (per cent)")
    axes.grid(axis="y", visible=False)
    for value, name in zip(frame["unemployment_rate"], frame["state"]):
        axes.text(value + 0.15, name, f"{value:.1f}", va="center", fontsize=7, color="#333")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in REGION_COLOURS.values()]
    axes.legend(handles, REGION_COLOURS.keys(), frameon=False, fontsize=7,
                loc="lower right", title="Region", title_fontsize=7)
    axes.set_xlim(0, frame["unemployment_rate"].max() + 1.2)
    axes.text(0, -0.08, "Source: PLFS 2023-24 via data.gov.in. 35 comparable states and UTs.",
              transform=axes.transAxes, fontsize=7, color="#555")
    return save(figure, "02_state_ranking_2023_24.png")


def chart_graduate_gap(t):
    frame = q5_pandas(t)
    figure, axes = plt.subplots(figsize=(7.4, 5.4))
    colours = [REGION_COLOURS[r] for r in frame["region"]]
    axes.scatter(frame["ur_all_persons"], frame["ur_graduates"], s=38, color=colours, alpha=0.85,
                 edgecolor="white", linewidth=0.6)
    limit = max(frame["ur_graduates"].max(), frame["ur_all_persons"].max()) + 2
    axes.plot([0, limit], [0, limit], linestyle="--", color="#888", linewidth=1,
              label="Graduates do no worse than others (45 degree line)")
    for _, row in frame.nlargest(3, "gap_points").iterrows():
        axes.annotate(f"{row['state']} ({row['gap_points']:.1f} pts)",
                      (row["ur_all_persons"], row["ur_graduates"]),
                      textcoords="offset points", xytext=(6, 4), fontsize=7)
    axes.set_xlabel("Unemployment rate, all persons (per cent)")
    axes.set_ylabel("Unemployment rate, graduates (per cent)")
    axes.set_xlim(0, 13)
    axes.set_ylim(0, 36)
    axes.set_title("Every state is above the line: graduates face higher unemployment than everyone else")
    axes.legend(frameon=False, fontsize=7, loc="upper left")
    axes.text(0, -0.13, "Source: PLFS 2022-23 via data.gov.in. Each dot is one state or UT.",
              transform=axes.transAxes, fontsize=7, color="#555")
    return save(figure, "03_graduates_vs_all.png")


def chart_change(t):
    frame = q3_pandas(t).sort_values("change_points")
    figure, axes = plt.subplots(figsize=(8, 8.4))
    colours = ["#2e7d32" if v < 0 else "#a63b3b" for v in frame["change_points"]]
    axes.barh(frame["state"], frame["change_points"], color=colours, height=0.75)
    axes.axvline(0, color="#333", linewidth=0.9)
    axes.set_title("Change in unemployment rate, 2019-20 to 2023-24")
    axes.set_xlabel("Change in percentage points (green = fell)")
    axes.grid(axis="y", visible=False)
    for value, name in zip(frame["change_points"], frame["state"]):
        if abs(value) >= 3:
            axes.text(value + (0.25 if value > 0 else -0.25), name, f"{value:+.1f}",
                      va="center", ha="left" if value > 0 else "right", fontsize=7, color="#333")
    axes.text(0, -0.08, "Source: PLFS via data.gov.in. 35 comparable states and UTs.",
              transform=axes.transAxes, fontsize=7, color="#555")
    return save(figure, "04_change_2019_to_2024.png")


def chart_heatmap(t):
    frame = t["unemployment"].merge(t["states"], on="state")
    frame = frame[frame["comparable"] == 1]
    grid = frame.pivot(index="state", columns="year", values="ur")
    order = grid.mean(axis=1).sort_values(ascending=False).index
    grid = grid.loc[order]
    years = sorted(grid.columns)

    figure, axes = plt.subplots(figsize=(7.6, 8.8))
    image = axes.imshow(grid.values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=12)
    axes.set_xticks(range(len(years)), years, rotation=45, ha="right")
    axes.set_yticks(range(len(grid.index)), grid.index, fontsize=7)
    axes.grid(False)
    for row in range(grid.shape[0]):
        for column in range(grid.shape[1]):
            value = grid.values[row, column]
            if pd.notna(value):
                axes.text(column, row, f"{value:.1f}", ha="center", va="center", fontsize=6,
                          color="white" if value > 7 else "#333")
    figure.colorbar(image, ax=axes, label="Unemployment rate (per cent)", fraction=0.035)
    axes.set_title("The whole panel at a glance: unemployment rate by state and year")
    axes.text(0, -0.10, "Source: PLFS 2017-18 to 2023-24 via data.gov.in. Sorted by average rate.",
              transform=axes.transAxes, fontsize=7, color="#555")
    return save(figure, "05_heatmap_state_year.png")


def save(figure, name):
    path = os.path.join(CHARTS, name)
    figure.tight_layout()
    figure.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    print(f"  chart written: charts/{name}")
    return path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    if not os.path.exists(DB):
        raise SystemExit("data/plfs.db is missing. Run: python scripts/build_database.py")
    os.makedirs(CHARTS, exist_ok=True)
    os.makedirs(REPORTS, exist_ok=True)

    connection = sqlite3.connect(DB)
    tables = load_tables(connection)
    questions = read_questions()
    report = ["# Results\n", "Generated by `scripts/analyse.py`. Each question is answered in SQL and in pandas.\n"]

    for number, question, sql in questions:
        sql_result = pd.read_sql_query(sql, connection)
        pandas_result = PANDAS_ANSWERS[number](tables)
        match = answers_match(sql_result, pandas_result)

        print(f"\nQ{number}. {question}")
        print(f"  rows: SQL {len(sql_result)}, pandas {len(pandas_result)}  |  same answer: {match}")
        print(sql_result.head(12).to_string(index=False))
        if len(sql_result) > 12:
            print(f"  ... {len(sql_result) - 12} more rows (full result in reports/results.md)")

        report.append(f"\n## Q{number}. {question}\n")
        report.append(f"SQL and pandas give the same answer: **{match}** ({len(sql_result)} rows)\n")
        report.append("```\n" + sql_result.to_string(index=False) + "\n```\n")

    print("\nDrawing charts:")
    chart_national_trend(tables)
    chart_state_ranking(tables)
    chart_graduate_gap(tables)
    chart_change(tables)
    chart_heatmap(tables)

    report.append(key_numbers(tables))
    with open(os.path.join(REPORTS, "results.md"), "w") as handle:
        handle.write("\n".join(report))
    connection.close()
    print("\nResults written to reports/results.md")


def key_numbers(t):
    """The numbers quoted in the README, computed rather than typed."""
    national = t["national"].sort_values("year_start")
    first, last = national.iloc[0], national.iloc[-1]

    graduates = q5_pandas(t)
    worse = (graduates["gap_points"] > 0).sum()

    change = q3_pandas(t)
    fell = (change["change_points"] < 0).sum()

    youth = q6_pandas(t)
    youth_ratio = youth["ratio"].median()

    ranking = q2_pandas(t)
    top = ranking.iloc[0]

    lines = [
        "\n## Key numbers used in the README\n",
        f"- national unemployment: {first['ur_national']}% in {first['year']} -> {last['ur_national']}% in {last['year']}",
        f"- graduate unemployment 2022-23: "
        f"{graduates['ur_graduates'].median():.1f}% median across states; "
        f"graduates worse than the state rate in {worse} of {len(graduates)} states",
        f"- states where unemployment fell between 2019-20 and 2023-24: {fell} of {len(change)}",
        f"- youth unemployment is a median {youth_ratio}x the state's overall rate (2020-21)",
        f"- highest unemployment in 2023-24: {top['state']} at {top['unemployment_rate']}%",
    ]
    for line in lines:
        print(line)
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
