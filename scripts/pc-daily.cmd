@echo off
rem Daily PC job: tasks that visit institution sites (boards, extraction, deferred pages).
rem Run by hand: scripts\pc-daily.cmd   Log: tmp\pc-daily.log
rem The task scheduler starts it several times a day (09:30, 13:30, 19:30). Once a daytime run finishes,
rem the later starts that day do nothing (tmp\pc-daily.done holds the date).
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
rem Write log lines at once, so a run cut off by sleep or shutdown still leaves its log.
set PYTHONUNBUFFERED=1
if not exist tmp mkdir tmp
set last=
if exist tmp\pc-daily.done set /p last=<tmp\pc-daily.done
if "%last%"=="%date%" (
  echo ==== %date% %time% already done today ==== >> tmp\pc-daily.log
  exit /b 0
)
for /f "tokens=1 delims=:" %%h in ("%time: =0%") do set /a hh=1%%h-100
echo ==== %date% %time% ==== >> tmp\pc-daily.log
rem Right after boot the network may not be up yet: wait up to 3 minutes.
set /a tries=0
:wait
.venv\Scripts\python -c "import socket;socket.create_connection(('api.github.com',443),5)" >nul 2>&1 && goto go
set /a tries+=1
if %tries% geq 18 goto go
ping -n 11 127.0.0.1 >nul
goto wait
:go
.venv\Scripts\python -m collector.jobs.collect_boards >> tmp\pc-daily.log 2>&1
rem Public APIs that the GitHub run (overseas servers) could not reach: fetch again from here.
.venv\Scripts\python -m collector.jobs.collect_apis --stale-hours 20 >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.promote_places >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.merge_spots >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.extract_notices >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.read_deferred >> tmp\pc-daily.log 2>&1
echo ==== done %time% ==== >> tmp\pc-daily.log
rem Boards are not opened at night (23-7), so only a daytime run counts as done for the day.
if %hh% geq 7 if %hh% lss 23 >tmp\pc-daily.done echo %date%
