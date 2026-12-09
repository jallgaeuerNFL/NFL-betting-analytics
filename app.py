from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
import streamlit as st
from features import build_team_game_features, add_lagged_team_features, player_projection_table
from model import implied_probability, expected_profit_per_unit

st.set_page_config(page_title="NFL Analytics V2", page_icon="🏈", layout="wide")
st.title("🏈 NFL Betting Analytics — V2")
st.caption("Cloud research dashboard · No automated wagering")

DATA = Path("data")
DB = DATA / "paper_trades.sqlite"
DATA.mkdir(exist_ok=True)

def init_db():
    with sqlite3.connect(DB) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS paper_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT, logged_at TEXT DEFAULT CURRENT_TIMESTAMP,
        event TEXT, market TEXT, selection TEXT, odds REAL, model_probability REAL,
        stake_units REAL, result TEXT, notes TEXT)""")
init_db()

def over_probability(line, mean, std):
    if pd.isna(mean) or pd.isna(std) or std <= 0:
        return np.nan
    # Continuity correction for integer-valued player stats.
    from math import erf, sqrt
    z = (line + 0.5 - mean) / std
    cdf = 0.5 * (1 + erf(z / sqrt(2)))
    return 1 - cdf

tabs = st.tabs(["Overview", "Team efficiency", "Player props", "Odds & EV", "Paper trading", "Setup"])
with tabs[0]:
    st.subheader("Data readiness")
    for f in ["schedules.csv", "pbp.csv", "player_stats.csv"]:
        st.write(("✅ " if (DATA/f).exists() else "⬜ ") + f)
    st.info("Upload or download historical data before interpreting projections. No live odds are connected in this build.")
    st.markdown("""
    **V2 features:** EPA/play, success rate, pace proxy, rolling team form, and rolling player-stat projections.

    **Still needed before betting use:** injury/availability integration, matchup adjustments, player role/snap trends, probability calibration, historical odds snapshots, and walk-forward validation.
    """)

with tabs[1]:
    st.subheader("Advanced team efficiency")
    if (DATA/"pbp.csv").exists() and (DATA/"schedules.csv").exists():
        if st.button("Build team efficiency features"):
            with st.spinner("Aggregating play-by-play..."):
                pbp = pd.read_csv(DATA/"pbp.csv", low_memory=False)
                sch = pd.read_csv(DATA/"schedules.csv", low_memory=False)
                tg = build_team_game_features(pbp)
                lagged = add_lagged_team_features(tg, sch)
                lagged.to_csv(DATA/"team_pregame_features.csv", index=False)
            st.success(f"Saved {len(lagged):,} team-game rows.")
        if (DATA/"team_pregame_features.csv").exists():
            df = pd.read_csv(DATA/"team_pregame_features.csv")
            st.dataframe(df.tail(40), use_container_width=True)
            st.download_button("Download team features", df.to_csv(index=False), "team_pregame_features.csv", "text/csv")
    else:
        st.warning("Download schedules and play-by-play first using the setup instructions.")

with tabs[2]:
    st.subheader("Player projections")
    st.caption("Rolling per-game averages and variability from historical player logs. These are projections, not validated prop probabilities.")
    if (DATA/"player_stats.csv").exists():
        try:
            stats = pd.read_csv(DATA/"player_stats.csv", low_memory=False)
            proj = player_projection_table(stats)
            st.dataframe(proj, use_container_width=True)
            st.download_button("Download player projections", proj.to_csv(index=False), "player_projections.csv", "text/csv")
            st.markdown("#### Estimate an over probability")
            numeric = [c for c in proj.columns if c.endswith("_projection")]
            if numeric:
                chosen = st.selectbox("Stat", numeric)
                players = proj.dropna(subset=[chosen])
                if not players.empty:
                    names = players["player_name"].astype(str).tolist()
                    ix = st.selectbox("Player", range(len(names)), format_func=lambda i: names[i])
                    line = st.number_input("Prop line", min_value=0.0, value=50.5, step=0.5)
                    r = players.iloc[ix]
                    std_col = chosen.replace("_projection", "_std")
                    p = over_probability(line, r[chosen], r.get(std_col, np.nan))
                    st.metric("Illustrative over probability", "Not available" if pd.isna(p) else f"{p:.1%}")
                    st.caption("Normal-distribution approximation from historical variability; not calibrated and not a betting signal.")
        except Exception as e:
            st.error(f"Could not create player projections: {e}")
    else:
        st.warning("Player stats file not found. Run the data downloader.")

with tabs[3]:
    st.subheader("Odds and expected value")
    st.write("Upload a CSV with `market`, `selection`, `american_odds`, and `model_probability`.")
    template = "market,selection,american_odds,model_probability\\nplayer_prop,Example WR receiving yards OVER,-110,0.54\\n"
    st.download_button("Download CSV template", template, "odds_template.csv", "text/csv")
    f = st.file_uploader("Upload odds/probabilities CSV", type="csv")
    if f:
        try:
            df = pd.read_csv(f)
            df["implied_probability"] = df["american_odds"].apply(implied_probability)
            df["expected_profit_per_unit"] = df.apply(lambda r: expected_profit_per_unit(r["model_probability"], r["american_odds"]), axis=1)
            st.dataframe(df, use_container_width=True)
            st.download_button("Download EV report", df.to_csv(index=False), "ev_report.csv", "text/csv")
        except Exception as e:
            st.error(str(e))

with tabs[4]:
    st.subheader("Paper trading only")
    with st.form("paper"):
        event = st.text_input("Game / player")
        market = st.selectbox("Market", ["moneyline","spread","total","passing_yards","rushing_yards","receiving_yards","receptions","touchdown","other"])
        selection = st.text_input("Selection")
        odds = st.number_input("American odds", value=-110, step=5)
        p = st.number_input("Model probability", min_value=0.0, max_value=1.0, value=0.5, step=0.01)
        stake = st.number_input("Stake (units)", min_value=0.0, value=1.0, step=0.25)
        notes = st.text_input("Notes")
        if st.form_submit_button("Log paper bet"):
            with sqlite3.connect(DB) as con:
                con.execute("INSERT INTO paper_trades(event,market,selection,odds,model_probability,stake_units,notes) VALUES(?,?,?,?,?,?,?)",
                            (event,market,selection,odds,p,stake,notes))
            st.success("Saved.")
    with sqlite3.connect(DB) as con:
        log = pd.read_sql_query("SELECT * FROM paper_trades ORDER BY id DESC", con)
    st.dataframe(log, use_container_width=True)
    if not log.empty:
        st.download_button("Export paper log", log.to_csv(index=False), "paper_trades.csv", "text/csv")

with tabs[5]:
    st.subheader("Cloud installation")
    st.code("pip install -r requirements.txt\\npython scripts/download_data.py --start 2018 --end 2025\\nstreamlit run app.py --server.address 0.0.0.0", language="bash")
    st.markdown("""
    Upload this project to GitHub, open it in Codespaces, run the commands above, and open forwarded port 8501.
    To publish, connect the repository at https://share.streamlit.io/ and set the app entrypoint to `app.py`.
    """)
