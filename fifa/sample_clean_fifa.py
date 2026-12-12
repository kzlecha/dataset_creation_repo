"""
A couple sample transformations for FIFA data to handle data quirks
"""

from datetime import date

import polars as pl

# World Cup competition names in fifa_matches.csv (qualifiers have different names)
WORLD_CUP_COMPETITIONS = ["FIFA World Cup™", "FIFA Women's World Cup™"]

# FIFA gives West Germany ("Germany FR") a different team ID than Germany, but
# credits its titles to Germany, so treat them as the same team.
TEAM_ID_ALIASES = {
    "44023": "43948",  # men: Germany FR -> Germany
    "1888020": "1882879",  # women: Germany FR -> Germany
}

# The 1950 men's World Cup ended with a final group stage instead of a single
# final match, so it never appears with stage == "Final". Uruguay won it.
EXTRA_TITLES = [("men", "43930", date(1950, 7, 16))]


def _world_cup_titles(df: pl.LazyFrame) -> pl.LazyFrame:
    """
    One row per World Cup title: (gender, team_id, date, wc_titles), where
    wc_titles is the team's running total including that title.
    """
    finals = df.filter(
        pl.col("competition").is_in(WORLD_CUP_COMPETITIONS)
        & (pl.col("stage") == "Final")
    ).select("gender", pl.col("winner_id").alias("team_id"), "date")
    extra = pl.LazyFrame(
        EXTRA_TITLES,
        schema={"gender": pl.String, "team_id": pl.String, "date": pl.Date},
        orient="row",
    )
    return (
        pl.concat([finals, extra])
        .sort("date")
        .with_columns(
            pl.col("date").cum_count().over("gender", "team_id").alias("wc_titles")
        )
    )


def _add_titles_before_match(
    df: pl.LazyFrame, titles: pl.LazyFrame, side: str
) -> pl.LazyFrame:
    """
    Add team_{side}_wc_titles: World Cups the team had won *before* this match.
    For each match, join_asof finds the team's most recent title strictly
    earlier than the match date (so a final doesn't count its own result).
    """
    team_id, col = f"team_{side}_id", f"team_{side}_wc_titles"
    return (
        df.join_asof(
            titles.rename({"team_id": team_id, "wc_titles": col}),
            on="date",
            by=["gender", team_id],
            strategy="backward",
            allow_exact_matches=False,
            check_sortedness=False,  # both frames are sorted by date before this
        ).with_columns(pl.col(col).fill_null(0))  # no earlier title -> 0
    )


def clean_fifa_data(filepath: str) -> pl.DataFrame:
    """
    Minor data corrections for
    """
    id_cols = ["team_a_id", "team_b_id", "winner_id"]
    df = (
        pl.scan_csv(filepath, schema_overrides={c: pl.String for c in id_cols})
        .with_columns(
            pl.col("date").str.to_date(),
            # handle when one team has two ID aliases
            pl.col(id_cols).replace(TEAM_ID_ALIASES),
        )
        .sort("date")
    )

    # calculate world cup finals
    titles = _world_cup_titles(df)
    df = _add_titles_before_match(df, titles, "a")
    df = _add_titles_before_match(df, titles, "b")

    return df.collect()


if __name__ == "__main__":
    filename = "data/fifa_matches_all.csv"
    df = clean_fifa_data(filename)
    print(df.head())
