# Crash-Report.ps1
# Collects what's needed to diagnose a Rise of Nations crash (Windows crash records,
# the game's exception_log.txt, enabled mods, 4 GB patch status) into
# RoN-crash-report.txt on the Desktop and opens it. Reads only; changes nothing.
param([string]$OutFile, [switch]$NoOpen)   # for testing
$ErrorActionPreference = 'SilentlyContinue'
$out = New-Object System.Collections.Generic.List[string]
function Say($s) { $out.Add([string]$s) }

$roots = @()
$reg = Get-ItemProperty 'HKCU:\Software\Valve\Steam'
if ($reg -and $reg.SteamPath) { $roots += ($reg.SteamPath -replace '/', '\') }
$roots += 'C:\Program Files (x86)\Steam', 'C:\Program Files\Steam'
$libs = @()
foreach ($r in ($roots | Select-Object -Unique)) {
    $libs += $r
    $vdf = Join-Path $r 'steamapps\libraryfolders.vdf'
    if (Test-Path $vdf) {
        foreach ($m in (Select-String -Path $vdf -Pattern '"path"\s+"([^"]+)"')) {
            $libs += ($m.Matches[0].Groups[1].Value -replace '\\\\', '\')
        }
    }
}
$game = $libs | Select-Object -Unique |
    ForEach-Object { Join-Path $_ 'steamapps\common\Rise of Nations' } |
    Where-Object { Test-Path (Join-Path $_ 'riseofnations.exe') } | Select-Object -First 1

Say "RISE OF NATIONS CRASH REPORT  $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
if (-not $game) { Say 'Game folder: NOT FOUND' } else {
    $exe = Join-Path $game 'riseofnations.exe'
    $fs = [IO.File]::OpenRead($exe); $hdr = New-Object byte[] 4096; [void]$fs.Read($hdr, 0, 4096); $fs.Close()
    $pe = [BitConverter]::ToInt32($hdr, 0x3C)
    $laa = ([BitConverter]::ToUInt16($hdr, $pe + 22) -band 0x20) -ne 0
    Say "Game folder: $game"
    Say ("4GB patch: " + $(if ($laa) { 'YES' } else { 'NO  <-- run "Apply 4GB Patch.bat"' }))
    Say ("Grand Empires maps installed: " + $(if (Test-Path (Join-Path $game 'mapstyles_original_backup')) { 'yes' } else { 'no' }))
}
$ram = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
if ($ram) { Say ("RAM: {0:N0} GB" -f ($ram / 1GB)) }

Say ''
Say '--- Enabled mods (mod-status.txt) ---'
$ms = if ($game) { Join-Path $game 'mods\mod-status.txt' }
if ($ms -and (Test-Path $ms)) {
    $txt = [IO.File]::ReadAllText($ms, [Text.Encoding]::Unicode)
    foreach ($l in ($txt -split "`r?`n")) {
        if ($l -match '^\s*\d+\s+"(.*)"\s+(\d+)\s+(\w+)\s+(\w+)' -and $Matches[3] -eq 'Yes') {
            Say ("{0}  (priority {1}, {2})" -f $Matches[1], $Matches[2], $(if ($Matches[4] -eq 'Yes') { 'local copy' } else { 'Workshop copy' }))
        }
    }
} else { Say '(no mod-status.txt)' }

Say ''
Say '--- Windows crash records for riseofnations.exe (last 14 days, newest first) ---'
$ev = Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Id = 1000; StartTime = (Get-Date).AddDays(-14) } |
    Where-Object { $_.Message -match 'riseofnations' } | Select-Object -First 6
if (-not $ev) { Say '(none found)' }
foreach ($e in $ev) {
    $p = $e.Properties
    Say ("{0}  module={1}  code={2}  offset={3}" -f $e.TimeCreated.ToString('yyyy-MM-dd HH:mm'), $p[3].Value, $p[6].Value, $p[7].Value)
}

Say ''
Say '--- Game crash logs ---'
$docs = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'My Games\Rise of Nations'
$places = @()
if ($game) { $places += $game, (Join-Path $game 'Logs') }
$places += $docs, (Join-Path $env:LOCALAPPDATA 'CrashDumps'), $env:TEMP
$found = foreach ($pl in $places) {
    if (Test-Path $pl) { Get-ChildItem -Path $pl -File | Where-Object { $_.Name -like 'exception_log*.txt' -or $_.Name -like '*.dmp' } }
}
if ($docs -and (Test-Path $docs)) {
    $found += Get-ChildItem -Path $docs -File -Recurse -Depth 1 | Where-Object { $_.Name -like 'exception_log*.txt' -or $_.Name -like '*.dmp' }
}
$found = $found | Sort-Object FullName -Unique | Sort-Object LastWriteTime -Descending
if (-not $found) { Say '(no exception_log.txt or .dmp files found)' }
foreach ($f in ($found | Select-Object -First 5)) { Say ("{0}  {1}" -f $f.LastWriteTime.ToString('yyyy-MM-dd HH:mm'), $f.FullName) }
$log = $found | Where-Object { $_.Name -like 'exception_log*.txt' } | Select-Object -First 1
if ($log) {
    Say ''
    Say "--- Start of $($log.Name) ---"
    Get-Content $log.FullName -TotalCount 45 | ForEach-Object { Say $_ }
}

$desk = [Environment]::GetFolderPath('Desktop')
$file = if ($OutFile) { $OutFile } else { Join-Path $desk 'RoN-crash-report.txt' }
$out | Set-Content -Path $file -Encoding UTF8
Write-Host "Saved: $file"
if (-not $NoOpen) { Start-Process notepad.exe $file }
