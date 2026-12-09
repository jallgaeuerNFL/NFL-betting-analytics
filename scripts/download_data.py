import argparse
from pathlib import Path
import pandas as pd
import nflreadpy as nfl

def to_pandas(obj):
    return obj.to_pandas() if hasattr(obj, "to_pandas") else pd.DataFrame(obj)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, default=2018)
    parser.add_argument("--end", type=int, default=2025)
    args = parser.parse_args()
    seasons = list(range(args.start, args.end + 1))
    Path("data").mkdir(exist_ok=True)

    print("Downloading schedules...")
    schedules = to_pandas(nfl.load_schedules(seasons))
    schedules.to_csv("data/schedules.csv", index=False)

    print("Downloading play-by-play (large download)...")
    pbp = to_pandas(nfl.load_pbp(seasons))
    pbp.to_csv("data/pbp.csv", index=False)

    print("Downloading player game stats...")
    players = to_pandas(nfl.load_player_stats(seasons))
    players.to_csv("data/player_stats.csv", index=False)

    print("Saved schedules.csv, pbp.csv, player_stats.csv in data/")
    print("Inspect player_stats.csv headers if your nflreadpy version uses different field names.")

if __name__ == "__main__":
    main()
