# Kindling - the one-command install (PowerShell).
#
# From a Command Prompt or a PowerShell window, run the one-command line
# documented in README.md: it fetches this file over HTTPS and runs it in
# memory, so no script is ever written to disk.
#
# What it does, in order: downloads this repository's archive from GitHub
# over HTTPS, checks that the download really is an archive, unpacks it with
# the tar.exe that comes with Windows, and puts it in
# %LOCALAPPDATA%\Programs\kindling-win.
#
# It needs no administrator rights, asks no questions, and writes nothing
# outside your own profile. It puts the shortcut in your Downloads folder,
# starts the program it installed, and ends with exit code 0 so the terminal
# closes itself (a failed install pauses, so the reason stays readable). Read
# the rest of this file: it is the whole installer.
#
# The ZIP download on GitHub ends with the same folder and runs install.cmd
# from there; that copy takes the [folder] [branch] arguments, this one does
# not (an in-memory run has no command line to read them from).

$Ref = 'main'
$Target = Join-Path $env:LOCALAPPDATA 'Programs\kindling-win'
$Url = "https://github.com/dennis-kf0rlx/kindling-win/archive/refs/heads/$Ref.zip"
$Zip = Join-Path $env:TEMP 'kindling-win-download.zip'
$Stage = Join-Path $env:TEMP 'kindling-win-stage'
$RC = $null

Write-Host ''
Write-Host "  kindling-win installer  ($Ref from GitHub)"
Write-Host ''

if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) { $RC = 'no-curl' }
if (-not $RC -and -not (Get-Command tar.exe -ErrorAction SilentlyContinue)) { $RC = 'no-tar' }

if (-not $RC) {
    Write-Host "  Downloading $Ref from GitHub."
    curl.exe -fsSL -o $Zip $Url
    if ($LASTEXITCODE -ne 0) { $RC = 'download' }
}

# A blocked page, a captive portal or a truncated transfer is not an archive,
# and tar says so here rather than halfway through unpacking.
if (-not $RC) {
    $null = tar.exe -tf $Zip
    if ($LASTEXITCODE -ne 0) { $RC = 'archive' }
}

if (-not $RC) {
    if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
    New-Item -ItemType Directory -Path $Stage | Out-Null
    tar.exe -xf $Zip -C $Stage
    if ($LASTEXITCODE -ne 0) { $RC = 'unpack' }
}

$Src = Join-Path $Stage "kindling-win-$Ref"
if (-not $RC -and -not (Test-Path (Join-Path $Src 'app\main.py'))) { $RC = 'unpack' }

$Upgrade = $false
if (-not $RC) {
    if (Test-Path (Join-Path $Target 'app\main.py')) {
        $Upgrade = $true
        Write-Host "  Updating the copy already in $Target"
    }
    # Only create the folder when it is missing: a half-deleted install from
    # an interrupted run still exists. Copy over the top rather than replacing
    # the folder: Windows locks the directory of a running program, so deleting
    # it fails with "being used by another process" exactly when someone
    # re-runs the installer to update.
    if (-not (Test-Path $Target)) { New-Item -ItemType Directory -Path $Target | Out-Null }
    if (-not (Test-Path $Target)) { $RC = 'copy' }
    # robocopy's exit codes 0-7 are success (1 means files were copied); only
    # 8 and up are errors. The automatic success-status variable must not gate
    # this: it is False for any nonzero native exit, which failed every real
    # update on the VM. $null = and not a pipe, so $LASTEXITCODE stays
    # robocopy's own.
    if (-not $RC -and -not (Get-Command robocopy -ErrorAction SilentlyContinue)) { $RC = 'copy' }
    if (-not $RC) {
        $null = robocopy $Src $Target /E /NFL /NDL /NJH /NJS
        if ($LASTEXITCODE -ge 8) { $RC = 'copy' }
    }
}

Remove-Item $Stage -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $Zip -Force -ErrorAction SilentlyContinue

# The shortcut points straight at pythonw.exe when there is one, so a
# double-click never flashes a console window. start-kindling.cmd stays for
# the shortcut and the ZIP flow, where there is no terminal to ask in; the
# one-command line offers the Python install in its own session instead.
function Find-PYW {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\pythonw.exe')
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\pythonw.exe')
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\pythonw.exe')
        (Join-Path $env:ProgramFiles 'Python313\pythonw.exe')
        (Join-Path $env:ProgramFiles 'Python312\pythonw.exe')
        (Join-Path $env:ProgramFiles 'Python311\pythonw.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    $found = where.exe pythonw.exe 2>$null
    if ($LASTEXITCODE -eq 0 -and $found) { return ($found | Select-Object -First 1) }
    return $null
}

$PYW = Find-PYW

$ShortcutMade = $true
if (-not $RC) {
    try {
        $Downloads = Join-Path $env:USERPROFILE 'Downloads'
        if (-not (Test-Path $Downloads)) { New-Item -ItemType Directory -Path $Downloads | Out-Null }
        $Lnk = Join-Path $Downloads 'Kindling.lnk'
        $Shell = New-Object -ComObject WScript.Shell
        $Sc = $Shell.CreateShortcut($Lnk)
        if ($PYW) {
            $Sc.TargetPath = $PYW
            $Sc.Arguments = 'app\main.py'
        } else {
            $Sc.TargetPath = Join-Path $Target 'start-kindling.cmd'
            # clear, never inherit: CreateShortcut on an existing .lnk keeps
            # whatever arguments an older version wrote, and a stale
            # "app\main.py" reaches the launcher as a second script argument
            $Sc.Arguments = ''
        }
        $Sc.WorkingDirectory = $Target
        $Sc.IconLocation = (Join-Path $Target 'kindling.ico')
        $Sc.Description = 'Kindling - OPNsense USB installer'
        $Sc.Save()
    } catch {
        $ShortcutMade = $false
    }
}

if ($RC) {
    Write-Host ''
    if ($RC -eq 'no-curl') {
        Write-Host '  curl.exe was not found on this PC. It ships with Windows 10'
        Write-Host '  (1803 and newer) and Windows 11.'
    } elseif ($RC -eq 'no-tar') {
        Write-Host '  tar.exe was not found on this PC. It ships with Windows 10'
        Write-Host '  (1803 and newer) and Windows 11, and it unpacks the download.'
    } elseif ($RC -eq 'download') {
        Write-Host '  The download from GitHub did not arrive.'
        Write-Host '  Check the connection and try again. A proxy or a firewall on'
        Write-Host '  this network can block github.com.'
    } elseif ($RC -eq 'archive') {
        Write-Host '  The download was not an archive: something on the network'
        Write-Host '  rewrote it. No files were changed.'
    } elseif ($RC -eq 'unpack') {
        Write-Host '  The archive could not be unpacked. No files were changed.'
    } elseif ($RC -eq 'copy') {
        Write-Host "  The files could not be copied to $Target"
        Write-Host '  Close any window that has that folder open and run this again.'
    }
    Write-Host ''
    Write-Host '  Nothing was installed. The other way works without curl:'
    Write-Host '  on GitHub click Code, then Download ZIP, and extract that.'
    Read-Host '  Press Enter to close this window'
    exit 1
}

Write-Host ''
Write-Host "  Installed in $Target"
if (-not $ShortcutMade) { Write-Host '  The shortcut could not be made, but the program is there.' }
if ($Upgrade) { Write-Host '  Close and reopen Kindling to use the new version.' }
if ($ShortcutMade) { Write-Host '  A "Kindling" shortcut with the flame icon is in your Downloads folder.' }

# Python missing? Offer the install right here, in this session: a batch
# launcher would need a terminal of its own, and the person already has
# one. start-kindling.cmd stays for the shortcut and the ZIP flow, where
# there is no terminal to ask in.
if (-not $PYW) {
    Write-Host ''
    Write-Host '  Kindling needs Python 3.10 or newer and this PC has none.'
    $answer = Read-Host '  Install the latest Python now with winget? [y/N]'
    if ($answer -notin 'y', 'Y') {
        Write-Host ''
        Write-Host '  Kindling itself is installed; Python is not.'
        Write-Host '  Python 3.10+ is available from https://www.python.org/downloads/windows/'
        Write-Host '  (tick "Add python.exe to PATH"), then start Kindling from its shortcut.'
        exit 0
    }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        foreach ($pkg in 'Python.Python.3.13', 'Python.Python.3.12') {
            winget install --id $pkg -e --accept-package-agreements --accept-source-agreements
            $PYW = Find-PYW
            if ($PYW) { break }
        }
    }
    if (-not $PYW) {
        Write-Host ''
        Write-Host '  Python could not be installed from here. Get it from'
        Write-Host '  https://www.python.org/downloads/windows/ (tick "Add python.exe'
        Write-Host '  to PATH"), then run this installer again.'
        Read-Host '  Press Enter to close this window'
        exit 1
    }
}

Write-Host ''
Write-Host '  Starting Kindling now.'
$proc = Start-Process -FilePath $PYW -ArgumentList 'app\main.py' -WorkingDirectory $Target -PassThru
# Let the Kindling window exist before the session ends: a terminal that
# dies before the window maps leaves the focus to whatever was next in
# order, and Kindling lands behind it. Poll for the process's window
# handle, then give it a beat to settle.
for ($i = 0; $i -lt 100; $i++) {
    if ($proc.MainWindowHandle -ne 0) { break }
    Start-Sleep -Milliseconds 100
    $fresh = Get-Process -Id $proc.Id -ErrorAction SilentlyContinue
    if (-not $fresh) { break }
    $proc = $fresh
}
Start-Sleep -Seconds 1
# Unload the terminal this ran in once the hand-off is made: a live terminal
# around the new window keeps it behind, and closing the session after the
# hand-off lets the focus land on the window that maps next -- Kindling.
# A failed install pauses and exits 1 so the reason stays readable.
exit 0