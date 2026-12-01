@echo off
rem Kindling - the Windows front end.
rem This file only starts Python. It downloads nothing, installs nothing and
rem asks for no special permissions. See docs\DEFENDER.md.
setlocal
set "HERE=%~dp0"

where py >nul 2>nul
if %errorlevel%==0 goto with_py
where python >nul 2>nul
if %errorlevel%==0 goto with_python
goto no_python

:with_py
py -3 "%HERE%app\main.py" %*
goto done

:with_python
python "%HERE%app\main.py" %*
goto done

:no_python
echo.
echo   Python 3.10 or newer is needed, and was not found.
echo.
echo   1. Go to https://www.python.org/downloads/windows/
echo   2. Download the latest Python 3 for Windows and run it.
echo   3. On the first screen, tick "Add python.exe to PATH".
echo   4. Run this file again.
echo.
pause

:done
if errorlevel 1 pause
endlocal
