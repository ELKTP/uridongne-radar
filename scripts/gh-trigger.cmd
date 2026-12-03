@echo off
rem Wake a GitHub Actions workflow from this PC (GitHub cron is unreliable for this repo).
rem Usage: scripts\gh-trigger.cmd collect-apis.yml
cd /d "%~dp0.."
if not exist tmp mkdir tmp
gh workflow run %1 --repo ELKTP/uridongne-radar >> tmp\gh-trigger.log 2>&1
echo %date% %time% %1 exit=%errorlevel% >> tmp\gh-trigger.log
