# Machellix Predict

Match predictions for the Premier League, La Liga, Serie A, Bundesliga and Ligue 1.

## Run

Windows: double-click `run.bat`, then open http://localhost:5000

By hand:

    pip install -r backend/requirements.txt
    python backend/main.py

The first start downloads the latest results and trains the model, so give it a minute.

## Online

- Backend on Render: uses `render.yaml`. Set `MONGODB_URI` when asked.
- Frontend on Vercel: root directory `frontend`, with `VITE_API_URL` set to the Render address.

## Work on the frontend

    cd frontend
    npm install
    npm run dev      # http://localhost:3000, needs the backend running
    npm run build    # updates what http://localhost:5000 serves

## Files

    backend/
      main.py        API routes and the background worker
      model.py       ratings, predictions, in-play, season simulation, backtest
      analysis.py    writes the match preview from real numbers
      data.py        loads results and syncs football-data.co.uk
      live.py        ESPN scores, fixtures, tables and odds
      web.py         shared downloader with retries
      picks.py       saved predictions and how they turned out
      slips.py       three slips a day, five picks each
      config.py      settings and leagues
      teams.py       team names and shirt colours
      test_app.py    tests
      data/          one results file per league
    frontend/src/
      App.tsx, api.ts, index.css, components/

Settings go in `backend/.env` (see `.env.example`). To add a league, add an entry to `LEAGUES` in
`config.py`; restart, and it appears once its results have downloaded. Add new teams to `teams.py`.
