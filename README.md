# NFL Betting Analytics V2 — iPhone/iPad cloud edition

This is a browser-hosted research and paper-trading app. No local Python installation is needed when run in GitHub Codespaces / Streamlit Community Cloud. It does not place bets.

## Included in V2
- nflreadpy download scripts for schedules, play-by-play, and player game logs.
- Team-game EPA/play, success rate, and neutral-situation seconds-per-play features.
- Lagged team features (prior games only; same-date games are grouped before updating histories).
- Player rolling projections for passing, rushing, and receiving stats.
- Approximate over/under probabilities using historical player-game variability.
- Market EV calculator and paper-trading log.

## Important limitations
This is an educational baseline. It does not yet account comprehensively for injuries, weather, offensive line, defensive matchup, player role changes, coaching, or market movement. Player projections use rolling averages and are not validated betting edges. Avoid real-money use.

## Run in GitHub Codespaces
1. Create a GitHub repository and upload these files/folders.
2. Open the repository in Codespaces (GitHub website -> Code -> Codespaces -> Create codespace on main).
3. In the terminal run:
   `pip install -r requirements.txt`
4. Download data:
   `python scripts/download_data.py --start 2018 --end 2025`
5. Run:
   `streamlit run app.py --server.address 0.0.0.0`
6. In Codespaces, open the forwarded port 8501 in the browser.

## Deploy
Connect the repository at https://share.streamlit.io/ and choose `app.py` as the main file. Streamlit Community Cloud redeploys when the GitHub repository is updated. For a persistent production database, use managed storage; local SQLite on ephemeral hosting may not be durable.

## Data loader
Uses documented nflreadpy loaders. Large play-by-play downloads can take a while. See https://nflreadpy.nflverse.com/ for data functions and current schema.
