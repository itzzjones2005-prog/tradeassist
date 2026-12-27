@echo off
rem Records live spreads for 5 days (closed markets are skipped). Keep MT5 open and logged in.
cd /d "%~dp0.."
.venv\Scripts\python -m tradeassist.record_spreads --hours 120
pause
