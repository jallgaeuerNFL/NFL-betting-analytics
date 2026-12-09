import numpy as np
import pandas as pd

def _first_existing(df, names):
    return next((c for c in names if c in df.columns), None)

def build_team_game_features(pbp: pd.DataFrame) -> pd.DataFrame:
    """Aggregate team-game efficiency. Filters to offensive scrimmage plays."""
    required = {"game_id", "posteam", "epa"}
    missing = required - set(pbp.columns)
    if missing:
        raise ValueError(f"PBP data missing columns: {sorted(missing)}")
    d = pbp.copy()
    d = d[d["posteam"].notna() & d["epa"].notna()].copy()

    play_col = _first_existing(d, ["play_type"])
    if play_col:
        d = d[d[play_col].isin(["pass", "run"])].copy()

    d["epa"] = pd.to_numeric(d["epa"], errors="coerce")
    d = d.dropna(subset=["epa"])
    if "success" not in d.columns:
        d["success"] = np.nan

    agg = d.groupby(["game_id", "posteam"], dropna=False).agg(
        offensive_plays=("epa", "size"),
        epa_per_play=("epa", "mean"),
        success_rate=("success", "mean"),
    ).reset_index().rename(columns={"posteam": "team"})

    # Neutral pace proxy: seconds between snap clocks on neutral early/mid game plays.
    if {"game_seconds_remaining", "qtr", "down"}.issubset(d.columns):
        d = d.sort_values(["game_id", "posteam", "game_seconds_remaining"], ascending=[True, True, False])
        d["seconds_between"] = -d.groupby(["game_id", "posteam"])["game_seconds_remaining"].diff()
        neutral = d[(d["qtr"] <= 3) & (d["down"].isin([1, 2]))]
        pace = neutral.groupby(["game_id", "posteam"])["seconds_between"].median().rename("median_seconds_between_plays").reset_index()
        agg = agg.merge(pace, left_on=["game_id", "team"], right_on=["game_id", "posteam"], how="left").drop(columns=["posteam"], errors="ignore")
    return agg

def add_lagged_team_features(team_games: pd.DataFrame, schedules: pd.DataFrame, window=5):
    """Join team game stats to schedule and produce pregame rolling form."""
    sch = schedules.copy()
    if "game_id" not in sch.columns:
        raise ValueError("Schedules need game_id.")
    rows = []
    for _, g in sch.iterrows():
        for side in ["home", "away"]:
            team = g.get(f"{side}_team")
            score = g.get(f"{side}_score")
            opp_side = "away" if side == "home" else "home"
            opp = g.get(f"{opp_side}_team")
            rows.append({
                "game_id": g["game_id"], "team": team, "opponent": opp,
                "side": side, "score": score,
                "game_date": g.get("gameday", g.get("game_date"))
            })
    long = pd.DataFrame(rows)
    long["game_date"] = pd.to_datetime(long["game_date"], errors="coerce")
    long = long.merge(team_games, on=["game_id", "team"], how="left")
    long = long.sort_values(["game_date", "game_id"]).reset_index(drop=True)

    metric_cols = [c for c in ["epa_per_play", "success_rate", "offensive_plays", "median_seconds_between_plays"] if c in long.columns]
    for c in metric_cols:
        long[f"pregame_{c}"] = np.nan

    # Date-group processing prevents one game result from leaking into another game played the same day.
    histories = {}
    for date, idxs in long.groupby("game_date", sort=True).groups.items():
        updates = []
        for idx in idxs:
            row = long.loc[idx]
            team = row["team"]
            hist = histories.get(team, [])
            for c in metric_cols:
                vals = [x.get(c) for x in hist[-window:] if pd.notna(x.get(c))]
                long.loc[idx, f"pregame_{c}"] = float(np.mean(vals)) if vals else np.nan
            updates.append((team, {c: row.get(c) for c in metric_cols}))
        for team, record in updates:
            histories.setdefault(team, []).append(record)
    return long

def player_projection_table(player_stats: pd.DataFrame, window=8):
    """Lagged player usage/stat projections; adapts to available nflverse column names."""
    d = player_stats.copy()
    id_col = next((c for c in ["player_id", "gsis_id", "player_name"] if c in d.columns), None)
    date_col = next((c for c in ["game_date", "gameday"] if c in d.columns), None)
    if not id_col:
        raise ValueError("Player stats need player_id, gsis_id, or player_name.")
    if date_col:
        d["game_date"] = pd.to_datetime(d[date_col], errors="coerce")
    elif {"season", "week"}.issubset(d.columns):
        # Weekly player stats often omit a date; season/week still gives a valid chronological order.
        d["game_date"] = pd.to_datetime(
            d["season"].astype(str) + "-01-01", errors="coerce"
        ) + pd.to_timedelta(pd.to_numeric(d["week"], errors="coerce").fillna(0) * 7, unit="D")
    else:
        raise ValueError("Player stats need game_date/gameday or season and week.")
    d = d.sort_values(["game_date", id_col]).reset_index(drop=True)

    aliases = {
        "passing_yards": ["passing_yards", "pass_yds"],
        "passing_tds": ["passing_tds", "pass_td"],
        "pass_attempts": ["attempts", "passing_attempts", "pass_att"],
        "completions": ["completions", "complete_pass"],
        "interceptions": ["interceptions", "interceptions_thrown", "pass_int"],
        "rushing_yards": ["rushing_yards", "rush_yds"],
        "rushing_attempts": ["carries", "rushing_attempts", "rush_att"],
        "rushing_tds": ["rushing_tds", "rush_td"],
        "receptions": ["receptions", "rec"],
        "receiving_yards": ["receiving_yards", "rec_yds"],
        "receiving_tds": ["receiving_tds", "rec_td"],
        "targets": ["targets", "target"]
    }
    actual = {}
    for canonical, choices in aliases.items():
        col = next((c for c in choices if c in d.columns), None)
        if col:
            actual[canonical] = col
            d[canonical] = pd.to_numeric(d[col], errors="coerce")

    name_col = next((c for c in ["player_display_name", "player_name", "name"] if c in d.columns), id_col)
    team_col = next((c for c in ["recent_team", "team", "posteam"] if c in d.columns), None)
    records = []
    for player, grp in d.groupby(id_col, dropna=True):
        grp = grp.sort_values("game_date")
        last = grp.iloc[-1]
        rec = {"player_id": player, "player_name": last.get(name_col, str(player)),
               "team": last.get(team_col, "") if team_col else "",
               "last_game_date": last["game_date"], "games_in_sample": len(grp)}
        for stat in actual:
            vals = grp[stat].dropna().tail(window)
            rec[f"{stat}_projection"] = float(vals.mean()) if len(vals) else np.nan
            rec[f"{stat}_std"] = float(vals.std(ddof=1)) if len(vals) > 1 else np.nan
        records.append(rec)
    return pd.DataFrame(records)
