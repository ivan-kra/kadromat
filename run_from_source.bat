@echo off
rem Runs the program directly from the Python sources (for development).
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe src\Kadromat.py %*
