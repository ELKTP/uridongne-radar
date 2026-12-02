@echo off
rem 본인 PC 에서 하루 한 번 도는 작업 (기관 누리집에 접속하는 것만 모음).
rem 손으로 실행: scripts\pc-daily.cmd   /   매일 자동 실행 등록은 CLAUDE.md 의 "명령" 참고.
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
if not exist tmp mkdir tmp
echo ==== %date% %time% ==== >> tmp\pc-daily.log
.venv\Scripts\python -m collector.jobs.collect_boards >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.extract_notices >> tmp\pc-daily.log 2>&1
.venv\Scripts\python -m collector.jobs.read_deferred >> tmp\pc-daily.log 2>&1
