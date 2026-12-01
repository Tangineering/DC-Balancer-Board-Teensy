@echo off
rem Laptop Pi emulator launcher (WQ-076). The desktop shortcut opens this file.
rem It runs PiEmulator.exe from this folder; without the executable it runs the
rem fallback script on the laptop's Python (3.8 or newer).
cd /d "%~dp0"
title Pi Emulator
if exist "%~dp0PiEmulator.exe" (
    "%~dp0PiEmulator.exe" %*
) else (
    py -3 "%~dp0fallback\pi_emulator\run_emulator.py" %*
)
echo.
pause
