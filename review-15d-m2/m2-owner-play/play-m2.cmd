@echo off
rem CRD Issue 15d (#231) M2 Owner route: double-click launcher (local only).
rem Runs play.py with the repository's venv. No network, no installs. A fresh
rem published store is built each time in a temp folder; nothing outside it
rem is written. See README.md in this folder. Not the M1 playtest (port 8015):
rem this one serves on port 8025 and plays the story "M2 Ford".
setlocal
title Afterworlds M2 Owner route (port 8025)
cd /d "%~dp0..\.."
set "PY=venv\Scripts\python.exe"

echo Afterworlds M2 Owner route
echo Repository: %CD%
echo.

if not exist "%PY%" (
  echo FAILED: %CD%\%PY% was not found.
  echo The project's Python environment ^(venv^) is not set up in this folder.
  echo See the root CLAUDE.md, "Stack and Local Gates", then try again.
  goto :end
)
if not exist "review-15d-m2\m2-owner-play\play.py" (
  echo FAILED: review-15d-m2\m2-owner-play\play.py was not found.
  goto :end
)

if exist "frontend\dist\index.html" (
  echo The built app was found: you can play in the browser at http://127.0.0.1:8025
) else (
  echo The built app ^(frontend\dist^) is missing: you can play in this window only.
  echo To play in the browser, close this window, run once from %CD% :
  echo     npm --prefix frontend run build
  echo then double-click play-m2.cmd again.
)
echo.
echo A fresh published store is built first. This takes a few minutes.
echo Every question starts with the window to act in: [THIS WINDOW] or [BROWSER].
echo Press Enter at a question to keep its default.
echo.

rem Always a fresh store: never an older one named by the environment.
set "M2_OWNER_STORE="
set "PYTHONUTF8=1"
rem Arguments pass through, e.g. play-m2.cmd --party vale
"%PY%" "review-15d-m2\m2-owner-play\play.py" %*
set "RESULT=%ERRORLEVEL%"
echo.
if "%RESULT%"=="0" (
  echo RESULT: finished, no check failed. Blocked steps are listed above by name.
) else (
  echo RESULT: FAILED ^(exit code %RESULT%^). Scroll up: each failed check is
  echo listed by name, or the error that stopped the route is shown.
  echo If the error mentions port 8025, close the other M2 window and try again.
)

:end
echo.
echo Press any key to close this window.
pause >nul
endlocal
