@echo off
rem Laptop Pi emulator: collect a plan's SD-card Run logs (WQ-079 plan-collect).
rem Asks for the card folder (Enter keeps D:\) and the plan folder (Enter keeps
rem the newest plan in runs\), then copies each step's RLnnnn.BLG into its run
rem folder and writes summary.txt / summary.csv. Nothing on the card is moved or
rem deleted.
setlocal
cd /d "%~dp0"
title Pi Emulator - collect logs

set "CARD=D:\"
set /p "CARD=SD card folder [D:\]: "
set "PLAN="
set /p "PLAN=Plan folder [Enter = the newest plan]: "

rem A quoted path ending in \ ("D:\") reaches the program as D:" (the \ escapes
rem the quote), so a trailing \ gets a . after it: "D:\." is the same folder.
if "%CARD:~-1%"=="\" set "CARD=%CARD%."
if not defined PLAN goto run
if "%PLAN:~-1%"=="\" set "PLAN=%PLAN%."

:run

set "EXE=%~dp0PiEmulator.exe"
echo.
if not exist "%EXE%" goto fallback
if defined PLAN goto exe_plan
"%EXE%" plan-collect --card "%CARD%"
goto done
:exe_plan
"%EXE%" plan-collect --card "%CARD%" --plan "%PLAN%"
goto done

:fallback
if defined PLAN goto fb_plan
py -3 "%~dp0fallback\pi_emulator\run_emulator.py" plan-collect --card "%CARD%"
goto done
:fb_plan
py -3 "%~dp0fallback\pi_emulator\run_emulator.py" plan-collect --card "%CARD%" --plan "%PLAN%"

:done
echo.
pause
