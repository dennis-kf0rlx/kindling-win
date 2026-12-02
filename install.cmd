@echo off
rem Kindling - the one-command install.
rem
rem From a Command Prompt:
rem
rem   curl.exe -fsSL -o "%TEMP%\kindling-install.cmd" https://raw.githubusercontent.com/dennis-kf0rlx/kindling-win/main/install.cmd
rem   call "%TEMP%\kindling-install.cmd"
rem
rem What it does, in order: downloads this repository's archive from GitHub
rem over HTTPS, checks that the download really is an archive, unpacks it with
rem the tar.exe that comes with Windows, and puts it in
rem %LOCALAPPDATA%\Programs\kindling-win.
rem
rem It needs no administrator rights, asks no questions, writes nothing outside
rem your own profile, and starts nothing it downloaded. Read the rest of this
rem file: it is the whole installer.
rem
rem Optional arguments: install.cmd [folder] [branch]
rem   folder  where to put it (default %LOCALAPPDATA%\Programs\kindling-win)
rem   branch  which branch to fetch (default main)
setlocal EnableExtensions DisableDelayedExpansion

set "REF=main"
if not "%~2"=="" set "REF=%~2"
set "URL=https://github.com/dennis-kf0rlx/kindling-win/archive/refs/heads/%REF%.zip"
set "TARGET=%~1"
if "%TARGET%"=="" set "TARGET=%LOCALAPPDATA%\Programs\kindling-win"
set "STAGE=%TEMP%\kindling-win-stage-%RANDOM%%RANDOM%"
set "ZIP=%TEMP%\kindling-win-%RANDOM%%RANDOM%.zip"

echo.
echo   kindling-win installer
echo.

where curl.exe >nul 2>nul
if errorlevel 1 goto no_curl
where tar.exe >nul 2>nul
if errorlevel 1 goto no_tar

echo   Downloading %REF% from GitHub.
curl.exe -fsSL -o "%ZIP%" "%URL%"
if errorlevel 1 goto download_failed

rem A blocked page, a captive portal or a truncated transfer is not an archive,
rem and tar says so here rather than halfway through unpacking.
tar.exe -tf "%ZIP%" >nul 2>nul
if errorlevel 1 goto download_failed

echo   Unpacking.
mkdir "%STAGE%" >nul 2>nul
tar.exe -xf "%ZIP%" -C "%STAGE%"
if errorlevel 1 goto unpack_failed

set "SRC=%STAGE%\kindling-win-%REF%"
if not exist "%SRC%\app\main.py" goto unpack_failed

if exist "%TARGET%\app\main.py" (
  echo   Replacing the copy already in %TARGET%
  rmdir /s /q "%TARGET%"
)
mkdir "%TARGET%" >nul 2>nul
robocopy "%SRC%" "%TARGET%" /E /MOVE /NFL /NDL /NJH /NJS >nul
if errorlevel 8 goto copy_failed

rmdir /s /q "%STAGE%" >nul 2>nul
del /q "%ZIP%" >nul 2>nul

echo.
echo   Installed in %TARGET%
echo.
echo   Start it with:
echo     "%TARGET%\start-kindling.cmd"
echo.
endlocal & exit /b 0

:no_curl
echo   curl.exe was not found on this PC.
echo.
echo   curl.exe is part of Windows 10 (1803 and newer) and Windows 11. If it is
echo   missing, use the ZIP download instead: on GitHub click Code, then
echo   Download ZIP, and extract it where you want it.
goto failed

:no_tar
echo   tar.exe was not found on this PC.
echo.
echo   tar.exe is part of Windows 10 (1803 and newer) and Windows 11 and is what
echo   unpacks the download. Use the ZIP download instead: on GitHub click Code,
echo   then Download ZIP, and extract it where you want it.
goto failed

:download_failed
echo   The download from GitHub did not arrive, or it was not the archive.
echo.
echo   Check the connection and try again. A proxy or a firewall on this network
echo   can block github.com; in that case use the ZIP download: on GitHub click
echo   Code, then Download ZIP.
del /q "%ZIP%" >nul 2>nul
goto failed

:unpack_failed
echo   The archive downloaded but could not be unpacked.
echo.
echo   Delete this file and use the ZIP download instead: on GitHub click Code,
echo   then Download ZIP, and extract it where you want it.
rmdir /s /q "%STAGE%" >nul 2>nul
del /q "%ZIP%" >nul 2>nul
goto failed

:copy_failed
echo   The files could not be moved to %TARGET%
echo.
echo   Nothing is running from there; close any window that has that folder
echo   open and run this installer again.
rmdir /s /q "%STAGE%" >nul 2>nul
del /q "%ZIP%" >nul 2>nul
goto failed

:failed
echo.
pause
endlocal & exit /b 1
