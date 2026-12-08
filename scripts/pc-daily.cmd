@echo off
rem Daily PC job: tasks that visit institution sites (boards, extraction, deferred pages).
rem Run by hand: scripts\pc-daily.cmd   Log: tmp\pc-daily.log
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
if not exist tmp mkdir tmp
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
.venv\Scripts\python -m collector.jobs.promote_places >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.merge_spots >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.extract_notices >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.read_deferred >> tmp\pc-daily.log 2>&1
echo ==== done %time% ==== >> tmp\pc-daily.log
