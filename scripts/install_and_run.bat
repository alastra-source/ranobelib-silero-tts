@echo off
cd /d "%~dp0.."
py -3.11 manager\silero_manager.py
if errorlevel 1 python manager\silero_manager.py
pause
