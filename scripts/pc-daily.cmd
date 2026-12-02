@echo off
rem Daily PC job: tasks that visit institution sites (boards, extraction, deferred pages).
rem Run by hand: scripts\pc-daily.cmd   Log: tmp\pc-daily.log
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
if not exist tmp mkdir tmp
echo ==== %date% %time% ==== >> tmp\pc-daily.log
.venv\Scripts\python -m collector.jobs.collect_boards >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.extract_notices >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.read_deferred >> tmp\pc-daily.log 2>&1
