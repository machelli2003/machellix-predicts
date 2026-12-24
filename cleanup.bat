@echo off
rem Moves the old files into _old. Nothing is deleted.
cd /d "%~dp0"
if not exist "backend\main.py" (
  echo backend\main.py is missing, so nothing was moved.
  pause
  exit /b 1
)
if not exist "_old\frontend\src\components" mkdir "_old\frontend\src\components"
if exist ".env" if not exist "backend\.env" copy ".env" "backend\.env" >nul

for %%F in (
  .env .env.mongodb .hintrc authentication.py backtest_agent.py caching.py config.py database.py
  DEPLOYMENT.md docker-compose.yml Dockerfile download_bundesliga.py enhanced_apiserver_mongodb.py
  enhanced_apiserver.py enhanceddashboard.html ExternalDataScraper.py fastapi_server.py league_config.py
  Livedatascraper.py migrate_to_mongodb.py migration.log MONGODB_SETUP.md monitoring.py rate_limiter.py
  requirements.txt run.py SECURITY.md SETUP.md sync_season_data.py test_both_leagues.py test_prediction.py
  train_v3.py v3_pipeline.py cache data logs models scratch __pycache__
) do if exist "%%F" move "%%F" "_old\" >nul

for %%F in (
  .env .env.example .eslintrc.cjs README.md vite.config.ts.timestamp-1778368375953-8c9be84bb5434.mjs
) do if exist "frontend\%%F" move "frontend\%%F" "_old\frontend\" >nul

for %%F in (hooks pages services styles types) do if exist "frontend\src\%%F" move "frontend\src\%%F" "_old\frontend\src\" >nul

for %%F in (index.ts LiveData.tsx MatchSetup.tsx PredictionResults.tsx Standings.tsx TopBar.tsx) do if exist "frontend\src\components\%%F" move "frontend\src\components\%%F" "_old\frontend\src\components\" >nul

echo Done. The old files are in _old. Delete that folder once you are happy with the new version.
pause
