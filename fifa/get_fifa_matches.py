"""
Download the international match archive from FIFA's data centre
(https://inside.fifa.com/data-centre/matches/men and .../women).
"""

import argparse
import logging
import time
from pathlib import Path

import polars as pl
import requests

logger = logging.getLogger()

BASE_URL = "https://inside.fifa.com/api/data-centre/matches"
GENDERS = {"men": 1, "women": 2}
MAX_COUNT = 1000        # server-side cap on matches per request
REQUEST_DELAY = 0.5     # seconds between requests, to be polite to the server


def _get(session: requests.Session, path: str = "", **params):
    resp = session.get(BASE_URL + path, params=params, timeout=120)
    resp.raise_for_status()
    time.sleep(REQUEST_DELAY)
    return resp.json()


def _text(localized: list[dict] | None) -> str | None:
    """Fields like teamAName are lists of {locale, description}; take the first."""
    return localized[0]["description"] if localized else None


def _flatten(match: dict, gender: str) -> dict:
    return {
        "match_id": match["idMatchIfes"],  # idMatch is blank for most older matches
        "gender": gender,
        "date": match["matchDate"],
        "competition": _text(match["competitionName"]),
        "season": _text(match["seasonName"]),
        "stage": _text(match["stageName"]),
        "team_a": _text(match["teamAName"]),
        "team_b": _text(match["teamBName"]),
        "team_a_code": match["teamACountryCode"],
        "team_b_code": match["teamBCountryCode"],
        "team_a_id": match["teamAId"],
        "team_b_id": match["teamBId"],
        "team_a_score": match["teamAScore"],
        "team_b_score": match["teamBScore"],
        "has_penalties": match["hasPenalties"],
        "team_a_penalty_score": match["teamAPenaltyScore"],
        "team_b_penalty_score": match["teamBPenaltyScore"],
        "winner_id": match["winner"],
        "result_type": match["resultType"],
        "stadium": _text(match["stadiumName"]),
        "is_international_a_match": match["isAMatch"],
    }


def _team_ids(matches) -> set[str]:
    return {t for match in matches for t in (match["teamAId"], match["teamBId"]) if t}


def _fetch_by_team(
    session: requests.Session, filters: dict, year: int,
    matches: dict[str, dict], known_teams: set[str],
) -> None:
    """
    The API has no pagination, so one query returns at most MAX_COUNT matches
    and asc + desc covers at most 2 * MAX_COUNT per year.

    For busier years, query each team separately. Starts from every team seen
    and keeps querying newly discovered teams until none turn up. Adds in place.

    No years have ever had >2k matches so this was only added for robustness
    """
    queried: set[str] = set()
    while pending := (known_teams | _team_ids(matches.values())) - queried:
        for team_id in sorted(pending):
            for direction in ("asc", "desc"):
                found = _get(
                    session, **filters, teamId=team_id, year=year, language="en",
                    count=MAX_COUNT, sortBy="date", sortDirection=direction,
                )
                for m in found:
                    matches[m["idMatchIfes"]] = m
                if len(found) < MAX_COUNT:  # got everything, no need for desc
                    break
            queried.add(team_id)


def _log_year(gender: str, year: int, found: int, expected: int) -> None:
    """
    Log progress every 10 years (not aggregated) but always report shortfall
    """
    missing = expected - found
    if missing:
        logger.warning(
            "%s %d: %d/%d <- MISSING %d", gender, year, found, expected, missing
        )
    elif year % 10 == 0:
        logger.info("%s %d: %d/%d", gender, year, found, expected)


def _fetch_by_year(
    session: requests.Session, gender: str, years: dict, filters: dict
)->tuple[dict, dict]:
    """Fetch all matches for a specific gender by year"""
    by_year: dict[int, dict[str, dict]] = {}  # year -> raw matches by idMatchIfes
    short: dict[int, int] = {}  # year -> expected count, for incomplete years

    for year in sorted(years):
        expected = _get(session, "/aggregated", **filters, year=year)["totalMatches"]

        raw: dict[str, dict] = {}
        directions = ["asc"] if expected <= MAX_COUNT else ["asc", "desc"]
        for direction in directions:
            matches = _get(
                session, **filters, year=year, language="en",
                count=MAX_COUNT, sortBy="date", sortDirection=direction,
            )
            for match in matches:
                raw[match["idMatchIfes"]] = match
        by_year[year] = raw

        if len(raw) < expected:
            short[year] = expected
        else:
            _log_year(gender, year, len(raw), expected)

    return by_year, short


def fetch_gender(session: requests.Session, gender: str) -> list[dict]:
    """Fetch all matches for a specific gender"""
    filters = {"gender": GENDERS[gender], "includeNonAMatches": "true"}

    # fetch matches by year
    years = _get(session, "/years", **filters)
    by_year, short = _fetch_by_year(session, gender, years, filters)

    # Years the date queries couldn't cover are re-fetched per team, isolated
    # groups and/or regional tournamensts are still found.
    if short:
        known_teams = _team_ids(m for raw in by_year.values() for m in raw.values())
        for year, expected in short.items():
            logger.info(
                "%s %d: %d/%d after date queries, fetching per team",
                gender, year, len(by_year[year]), expected,
            )
            _fetch_by_team(session, filters, year, by_year[year], known_teams)
            _log_year(gender, year, len(by_year[year]), expected)

    rows: dict[str, dict] = {}
    for raw in by_year.values():
        for match_id, m in raw.items():
            rows[match_id] = _flatten(m, gender)
    return list(rows.values())


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--gender", choices=["men", "women", "all"], default="all")
    parser.add_argument(
        "--output", type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "fifa" / "fifa_matches_all.csv",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    genders = list(GENDERS) if args.gender == "all" else [args.gender]
    rows = []
    with requests.Session() as session:
        session.headers["User-Agent"] = "Mozilla/5.0"
        for gender in genders:
            rows.extend(fetch_gender(session, gender))

    args.output.parent.mkdir(parents=True, exist_ok=True)

    # infer types: early matches have null stage/stadium names
    df = pl.LazyFrame(rows, infer_schema_length=None).sort("gender", "date")
    df.sink_csv(args.output)
    logger.info(f"wrote matches for {args.gender} to {args.output}")


if __name__ == "__main__":
    main()
