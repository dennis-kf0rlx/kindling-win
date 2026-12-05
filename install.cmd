@echo off
rem Kindling - the one-command install.
rem
rem From a Command Prompt:
rem
rem   curl.exe -fsSL -o "%TEMP%\kindling-install.cmd" https://dennis-kf0rlx.github.io/kindling-win/install.cmd
rem   call "%TEMP%\kindling-install.cmd"
rem
rem What it does, in order: downloads this repository's archive from GitHub
rem over HTTPS, checks that the download really is an archive, unpacks it with
rem the tar.exe that comes with Windows, and puts it in
rem %LOCALAPPDATA%\Programs\kindling-win.
rem
rem It needs no administrator rights, asks no questions, and writes nothing
rem outside your own profile. It puts the shortcut in your Downloads folder,
rem starts the program it installed, and closes the terminal it ran in. Read the rest of this
rem file: it is the whole installer.
rem
rem This file is straight-line on purpose: no labels, no jumps, no multi-line
rem blocks. raw.githubusercontent.com hands out LF line endings, and cmd.exe
rem looks labels up by byte offset expecting CRLF, so labels go missing in
rem LF-only batch files. Plain sequential code behaves the same either way.
rem
rem Optional arguments: install.cmd [folder] [branch]
rem   folder  where to put it (default %LOCALAPPDATA%\Programs\kindling-win)
rem   branch  which branch to fetch (default main)
setlocal EnableExtensions DisableDelayedExpansion

set "REF=main"
if not "%~2"=="" set "REF=%~2"
set "TARGET=%~1"
if "%TARGET%"=="" set "TARGET=%LOCALAPPDATA%\Programs\kindling-win"
set "URL=https://github.com/dennis-kf0rlx/kindling-win/archive/refs/heads/%REF%.zip"
set "ZIP=%TEMP%\kindling-win-download.zip"
set "STAGE=%TEMP%\kindling-win-stage"
set "RC="

echo.
echo   kindling-win installer  (this copy: %~t0)
echo.

where curl.exe >nul 2>nul
if errorlevel 1 if not defined RC set "RC=no-curl"
where tar.exe >nul 2>nul
if errorlevel 1 if not defined RC set "RC=no-tar"

if not defined RC echo   Downloading %REF% from GitHub.
if not defined RC curl.exe -fsSL -o "%ZIP%" "%URL%"
if not defined RC if errorlevel 1 set "RC=download"

rem A blocked page, a captive portal or a truncated transfer is not an archive,
rem and tar says so here rather than halfway through unpacking.
if not defined RC tar.exe -tf "%ZIP%" >nul 2>nul
if not defined RC if errorlevel 1 set "RC=archive"

if not defined RC if exist "%STAGE%" rmdir /s /q "%STAGE%"
if not defined RC if not exist "%STAGE%" mkdir "%STAGE%"
if not defined RC if errorlevel 1 set "RC=unpack"
if not defined RC tar.exe -xf "%ZIP%" -C "%STAGE%"
if not defined RC if errorlevel 1 set "RC=unpack"

set "SRC=%STAGE%\kindling-win-%REF%"
if not defined RC if not exist "%SRC%\app\main.py" set "RC=unpack"

set "UPGRADE="
if not defined RC if exist "%TARGET%\app\main.py" set "UPGRADE=1"
if not defined RC if defined UPGRADE echo   Updating the copy already in %TARGET%
rem Only create the folder when it is missing: a half-deleted install from an
rem interrupted run still exists, and mkdir on an existing folder fails the
rem whole install with "a subdirectory or file already exists".
if not defined RC if not exist "%TARGET%" mkdir "%TARGET%"
if not defined RC if not exist "%TARGET%" set "RC=copy"
rem Copy over the top rather than replacing the folder: Windows locks the
rem directory of a running program, so deleting it fails with "being used by
rem another process" exactly when someone re-runs the installer to update.
if not defined RC robocopy "%SRC%" "%TARGET%" /E /NFL /NDL /NJH /NJS >nul
if not defined RC if errorlevel 8 set "RC=copy"

rmdir /s /q "%STAGE%" >nul 2>nul
del /q "%ZIP%" >nul 2>nul

if defined RC echo.
if "%RC%"=="no-curl" echo   curl.exe was not found on this PC. It ships with Windows 10
if "%RC%"=="no-curl" echo   (1803 and newer) and Windows 11.
if "%RC%"=="no-tar" echo   tar.exe was not found on this PC. It ships with Windows 10
if "%RC%"=="no-tar" echo   (1803 and newer) and Windows 11, and it unpacks the download.
if "%RC%"=="download" echo   The download from GitHub did not arrive.
if "%RC%"=="download" echo   Check the connection and try again. A proxy or a firewall on
if "%RC%"=="download" echo   this network can block github.com.
if "%RC%"=="archive" echo   The download was not an archive: something on the network
if "%RC%"=="archive" echo   rewrote it. No files were changed.
if "%RC%"=="unpack" echo   The archive could not be unpacked. No files were changed.
if "%RC%"=="copy" echo   The files could not be copied to %TARGET%
if "%RC%"=="copy" echo   Close any window that has that folder open and run this again.

rem The shortcut points straight at pythonw.exe when there is one, so a
rem double-click never flashes a console window; start-kindling.cmd stays as
rem the fallback because it can install Python when it is missing.
set "PYW="
for %%D in (
  "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
  "%ProgramFiles%\Python313\pythonw.exe"
  "%ProgramFiles%\Python312\pythonw.exe"
  "%ProgramFiles%\Python311\pythonw.exe"
) do if not defined PYW if exist "%%~D" set "PYW=%%~D"
if not defined PYW where pythonw.exe >nul 2>nul
if not defined PYW if not errorlevel 1 for /f "delims=" %%P in ('where pythonw.exe') do if not defined PYW set "PYW=%%P"

set "SHORTCUT="
if not defined RC if defined PYW powershell -NoProfile -Command "$d=Join-Path $env:USERPROFILE 'Downloads';if(-not(Test-Path $d)){New-Item -ItemType Directory -Path $d|Out-Null};$p=Join-Path $d 'Kindling.lnk';$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);$s.TargetPath='%PYW%';$s.Arguments='app\main.py';$s.WorkingDirectory='%TARGET%';$s.IconLocation='%TARGET%\kindling.ico';$s.Description='Kindling - OPNsense USB installer';$s.Save()"
if not defined RC if defined PYW if errorlevel 1 set "SHORTCUT=1"
if not defined RC if not defined PYW powershell -NoProfile -Command "$d=Join-Path $env:USERPROFILE 'Downloads';if(-not(Test-Path $d)){New-Item -ItemType Directory -Path $d|Out-Null};$p=Join-Path $d 'Kindling.lnk';$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p);$s.TargetPath='%TARGET%\start-kindling.cmd';$s.WorkingDirectory='%TARGET%';$s.IconLocation='%TARGET%\kindling.ico';$s.Description='Kindling - OPNsense USB installer';$s.Save()"
if not defined RC if not defined PYW if errorlevel 1 set "SHORTCUT=1"

if defined RC echo.
if defined RC echo   Nothing was installed. The other way works without curl:
if defined RC echo   on GitHub click Code, then Download ZIP, and extract that.
if defined RC pause
if defined RC set "EXITCODE=1"
if not defined RC set "EXITCODE=0"

if not defined RC echo.
if not defined RC echo   Installed in %TARGET%
if not defined RC if defined SHORTCUT echo   The shortcut could not be made, but the program is there.
if not defined RC if defined UPGRADE echo   Close and reopen Kindling to use the new version.
if not defined RC if not defined SHORTCUT echo   A "Kindling" shortcut with the flame icon is in your Downloads folder.
if not defined RC echo.
if not defined RC echo   Starting Kindling now.
if not defined RC if defined PYW start "" /D "%TARGET%" "%PYW%" "app\main.py"
if not defined RC if not defined PYW start "" /D "%TARGET%" "%TARGET%\start-kindling.cmd"
rem Close the terminal this ran in, but only the shell that called us: cmd,
rem powershell or pwsh. A double-clicked console closes itself on exit, and
rem explorer.exe is never touched.
if not defined RC powershell -NoProfile -Command "$a=(Get-CimInstance Win32_Process -Filter ('ProcessId='+$PID)).ParentProcessId;$b=(Get-CimInstance Win32_Process -Filter ('ProcessId='+$a)).ParentProcessId;$n=(Get-Process -Id $b -ErrorAction SilentlyContinue).ProcessName;if($n -in 'cmd','powershell','pwsh'){Stop-Process -Id $b -Force}"

endlocal & exit /b %EXITCODE%
