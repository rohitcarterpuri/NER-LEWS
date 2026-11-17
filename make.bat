@echo off
REM Windows task runner (no GNU make needed). Usage:  .\make demo   (PowerShell)  or  make demo  (cmd)
setlocal
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if "%1"=="" goto help
goto %1

:help
echo Targets:
echo   setup     install Python (uv) + frontend (npm) dependencies         [internet]
echo   data      download + build all data (DEM, WorldCover, IMD, GLC, OSM)  [internet, ~15 min]
echo   train     train susceptibility model + plots (docs/results)
echo   backtest  calibrate trigger thresholds + Sikkim backtest
echo   build     build the frontend PWA (frontend/dist)
echo   seed      reset the SQLite DB and seed demo users/subscribers
echo   demo      run everything offline on http://localhost:8000
echo   demo-lan  same, but reachable from a phone on the same Wi-Fi
echo   test      run pytest
goto :eof

:setup
uv sync || goto :err
pushd frontend && call npm ci && popd
goto :eof

:data
pushd pipeline
..\%PY% -X utf8 fetch_sources.py || goto :errp
..\%PY% -X utf8 fetch_dem.py || goto :errp
..\%PY% -X utf8 osm_extract.py || goto :errp
..\%PY% -X utf8 build_rain.py || goto :errp
..\%PY% -X utf8 build_features.py || goto :errp
..\%PY% -X utf8 build_roads.py || goto :errp
..\%PY% -X utf8 build_basemap.py || goto :errp
..\%PY% -X utf8 fetch_openmeteo.py sikkim_hist
..\%PY% -X utf8 fetch_openmeteo.py ner_recent
..\%PY% -X utf8 fetch_openmeteo.py ner_forecast
popd
goto :eof

:train
%PY% -X utf8 ml\train_susceptibility.py || goto :err
goto :eof

:backtest
%PY% -X utf8 ml\backtest.py || goto :err
goto :eof

:build
pushd frontend && call npm run build && popd
goto :eof

:seed
%PY% -X utf8 -m backend.app.seed_cli || goto :err
goto :eof

:demo
if not exist frontend\dist\index.html call :build
set LEWS_TICK_S=60
echo.
echo   NER LEWS  -^>  project page http://localhost:8000  ·  live map http://localhost:8000/app/   (Ctrl+C to stop)
echo.
%PY% -X utf8 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
goto :eof

:demo-lan
REM Same as demo but reachable from a phone on the same Wi-Fi (Windows may ask for firewall permission once)
if not exist frontend\dist\index.html call :build
set LEWS_TICK_S=60
ipconfig | findstr /i "IPv4"
%PY% -X utf8 -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
goto :eof

:test
%PY% -X utf8 -m pytest -q tests
goto :eof

:errp
popd
:err
echo FAILED
exit /b 1
