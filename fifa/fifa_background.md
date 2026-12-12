# FIFA Dataset Description

The dataset is a list of all international FIFA tournament matches across both men and womens tournaments starting from 1872 through 2026. This includes both the 4 year FIFA World Cup games, as well as all qualifiers and friendlies. It is sourced from the [FIFA official international match archive](https://inside.fifa.com/data-centre/matches/men). Each row represents a single international soccer game, including it's final score and which team won. This dataset does not contain any account data nor personal information; it only contains the matches played and final outcomes.

Last Update Time: 2026 December 11

Dataset Link: https://huggingface.co/datasets/kzlecha/all_fifa_international_matches

## Dataset Credit

All data belongs to FIFA and is sourced from the [FIFA official international match archive](https://inside.fifa.com/data-centre/matches/men), which is subject to FIFA's [terms of use](https://inside.fifa.com/terms-of-service). This website and its data is publicly accessible, but not openly licensed. FIFA generally requires this for non-commercial use.

## How to Use

Data is a relatively straightforward CSV with a mix of numerical, boolean, and string columns. Three datasets are included - all international matches, as well as the same data split into separate CSVs by men and womens matches.

Size is ~66,000 rows.

### Columns

- `match_id`: an ID column with a unique value per match
- `gender`: string column that denotes if a mens or womens competition
- `date`: string column representing date in YYYY-MM-DD format
- `competition`: string column with name of the competition and match type (friendly, qualifier, final)
- `season`: string with name of competition
- `stage`: string with stage of a tournament (playoff, group, semi/final). null if friendly
- `team_a`: string name of team A
- `team_b`: string name of team B
- `team_a_code`: string 3 letter ID for team A
- `team_b_code`: string 3 letter ID for team B
- `team_a_id`: unique ID for tean A
- `team_b_id`: unique ID for tean A
- `team_a_score`: number of goals by team A
- `team_b_score`: number of goals by team B
- `has_penalties`: boolean representing if the game went to a shootout
- `team_a_penalty_score`: number of goals from penalty kicks by team A in shootout
- `team_b_penalty_score`: number of goals from penalty kicks by team B in shootout
- `winner_id`: ID of the winning team; will match "team_a_id" or "team_b_id" or be empty string for a tie
- `result_type`: represents if the match was a regulation win/tie, a penalty shoot-out, or won in extra time.
- `stadium`: string name of the stadium the match took place in.
- `is_international_a_match`: boolean representing if FIFA calls it an A match


This dataset is purely tabular and does not contain commentary or video data; therefore it can't be used for NLP and Computer Vision related tasks.

### Quirks

No changes to the data on FIFA's website was made. I added a couple sample approaches in `sample_clean_fifa.py`.

The `result_type` column is listed as a numerical but is functionally a boolean. `result_type = 1` represents regulation win or tie, `2` represents that the game went to a pentality shootout, and `3` represents that the match was won in overtime.
```python
(pl.col("result_type") == 2).alias("penalty_shoot_out")
```

These are the World Cup competition names. The qualifiers have different names and all friendlies have `Friendly` in the name.
```python
WORLD_CUP_COMPETITIONS = ["FIFA World Cup™", "FIFA Women's World Cup™"]
```

FIFA gives West Germany ("Germany FR") a different team ID than Germany.
```python
TEAM_ID_ALIASES = {
    "44023": "43948",  # men: Germany FR -> Germany
    "1888020": "1882879",  # women: Germany FR -> Germany
}
```

The 1950 men's World Cup ended with a final group stage instead of a single final match. The stage is named `Final Round` for 6 different games in that series. Uruguay won it with match ID `1190` (source: [Wikipedia](https://en.wikipedia.org/wiki/List_of_FIFA_World_Cup_finals)).
```python
TITLE_1950 = {
    "gender": "men",
    "match_id": 1190,
    "date": date(1950, 7, 16),
    "winner_id": 43930,
}
```

## How to Run

To collect the data, run:
```bash
python -m fifa.get_fifa_matches.py               # men + women
python -m fifa.get_fifa_matches.py --gender women --output data/fifa_women.csv  # separate by gender
```
