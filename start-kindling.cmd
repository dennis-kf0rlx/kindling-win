@echo off
rem Kindling - the Windows front end.
rem This file starts Python. If no usable Python is present it offers to install
rem the latest one with winget - only if you answer y. It changes nothing else.
rem See docs\DEFENDER.md.
setlocal EnableExtensions
set "HERE=%~dp0"
set "APP=%HERE%app\main.py"
set "PY="

call :detect
if defined PY goto run

:offer
echo.
echo   A usable Python 3.10 or newer (with tkinter) was not found on this PC.
echo.
set "ANSWER="
set /p "ANSWER=   Install the latest Python now? [y/N] "
if /i not "%ANSWER%"=="y" goto cancelled

echo.
echo   Installing Python with winget. This is the only thing kindling installs.
winget install -e --id Python.Python.3.13 --silent --accept-package-agreements --accept-source-agreements
if errorlevel 1 winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
call :detect
if not defined PY goto installed
goto run

:installed
echo.
echo   Kindling still cannot start Python. Two likely reasons:
echo.
echo     - it was just installed and this window has not picked it up yet:
echo       close this window and run start-kindling.cmd again;
echo     - winget is missing or could not install it: get Python from
echo       https://www.python.org/downloads/windows/ and tick
echo       "Add python.exe to PATH".
echo.
echo   This window closes in 10 seconds.
timeout /t 10 /nobreak >nul
endlocal & exit /b 0

:cancelled
echo.
echo   Nothing was installed and nothing was changed.
echo   Python 3.10+ is available from https://www.python.org/downloads/windows/
echo   (tick "Add python.exe to PATH" on the first screen).
echo.
echo   This window closes in 10 seconds.
timeout /t 10 /nobreak >nul
endlocal & exit /b 0

:run
rem Run the window with pythonw, so Windows does not leave a console window
rem behind it. If only python.exe is there, fall back to it (with the console).
set "PYW=%PY:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW="
if defined PYW (
  start "" "%PYW%" "%APP%" %*
  endlocal & exit /b 0
)
"%PY%" "%APP%" %*
set "RC=%errorlevel%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%

rem ---------------------------------------------------------------------------
rem find a real interpreter: not the Microsoft Store alias, and it must have
rem tkinter, which is what draws the window.
rem ---------------------------------------------------------------------------
:detect
set "PY="
for %%D in (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  "%ProgramFiles%\Python313\python.exe"
  "%ProgramFiles%\Python312\python.exe"
  "%ProgramFiles%\Python311\python.exe"
) do if not defined PY if exist "%%~D" call :try "%%~D"
if not defined PY call :try_py
if not defined PY call :try_path
goto :eof

:try
"%~1" -c "import sys,tkinter;raise SystemExit(0 if sys.version_info>=(3,10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=%~1"
goto :eof

:try_py
where py >nul 2>nul || goto :eof
for /f "usebackq delims=" %%P in (`py -3 -c "import sys;print(sys.executable)" 2^>nul`) do call :try "%%P"
goto :eof

:try_path
where python >nul 2>nul || goto :eof
for /f "usebackq delims=" %%P in (`python -c "import sys;print(sys.executable)" 2^>nul`) do call :try "%%P"
goto :eof
