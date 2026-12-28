@echo off
rem CRD Issue 15d (#231) M1 Owner playtest: double-click launcher (local only).
rem Runs play.py with the repository's venv. No network, no installs. A fresh
rem published store is built each time in a temp folder; nothing outside it
rem is written. See README.md in this folder.
setlocal
title Afterworlds M1 Owner playtest
cd /d "%~dp0..\.."
set "PY=venv\Scripts\python.exe"

echo Afterworlds M1 Owner playtest
echo Repository: %CD%
echo.

if not exist "%PY%" (
  echo FAILED: %CD%\%PY% was not found.
  echo The project's Python environment ^(venv^) is not set up in this folder.
  echo See the root CLAUDE.md, "Stack and Local Gates", then try again.
  goto :end
)
if not exist "review-15d-m1\m1-owner-play\play.py" (
  echo FAILED: review-15d-m1\m1-owner-play\play.py was not found.
  goto :end
)

if exist "frontend\dist\index.html" (
  echo The built app was found: you can play in the browser at http://127.0.0.1:8015
) else (
  echo The built app ^(frontend\dist^) is missing: you can play in this window only.
  echo To play in the browser instead, close this window, run this once from
  echo %CD% :
  echo     npm --prefix frontend run build
  echo then double-click play-m1.cmd again.
)
echo.
echo A fresh published store is built first. This takes a few minutes.
echo Press Enter at a question to keep its default.
echo.

rem Always a fresh store: never an older one named by the environment.
set "CRD21_G1_STORE="
set "PYTHONUTF8=1"
"%PY%" "review-15d-m1\m1-owner-play\play.py"
set "RESULT=%ERRORLEVEL%"
echo.
if "%RESULT%"=="0" (
  echo RESULT: finished, no check failed. The counts are printed above.
) else (
  echo RESULT: FAILED ^(exit code %RESULT%^). Scroll up: each failed check is
  echo listed by name, or the error that stopped the playtest is shown.
  echo If the error mentions port 8015, close the other playtest window and
  echo try again.
)

:end
echo.
echo Press any key to close this window.
pause >nul
endlocal
