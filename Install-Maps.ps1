# Install-Maps.ps1
# Mods can't replace map files, so the Grand Empires maps have to be copied into the
# game's own mapstyles folder. The game's original map files are kept in
# <game>\mapstyles_original_backup and can be put back with -Restore
# ("Restore Original Maps.bat"). Run again after a Steam update or
# "Verify integrity of game files", and after each Grand Empires update.
param([switch]$Restore, [string]$GameDir)   # -GameDir: for testing only
$ErrorActionPreference = 'Stop'

# Find every Steam library folder, then the game inside one of them.
$roots = @()
$reg = Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue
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
if ($GameDir) { $game = $GameDir }
if (-not $game) { Write-Host 'Could not find Rise of Nations in any Steam library.'; exit 1 }

if (Get-Process -Name riseofnations -ErrorAction SilentlyContinue) {
    Write-Host 'Please close Rise of Nations first, then run this again.'; exit 1
}

$maps = Join-Path $game 'mapstyles'
$backup = Join-Path $game 'mapstyles_original_backup'

if ($Restore) {
    if (-not (Test-Path $backup)) { Write-Host 'The original maps are already in place.'; exit 0 }
    foreach ($f in Get-ChildItem $backup -Filter *.xml) {
        Copy-Item $f.FullName (Join-Path $maps $f.Name) -Force
        Write-Host "Restored $($f.Name)"
    }
    Remove-Item $backup -Recurse -Force
    Write-Host 'Done. The original maps are back.'
    exit 0
}

$src = Join-Path $PSScriptRoot 'mapstyles'
if (-not (Test-Path $src)) { Write-Host "No mapstyles folder next to this script ($src)."; exit 1 }
New-Item -ItemType Directory -Force $backup | Out-Null
foreach ($f in Get-ChildItem $src -Filter *.xml) {
    $dst = Join-Path $maps $f.Name
    $bak = Join-Path $backup $f.Name
    if ((Test-Path $dst) -and -not (Test-Path $bak)) { Copy-Item $dst $bak }   # keep the original once
    Copy-Item $f.FullName $dst -Force
    Write-Host "Installed $($f.Name)"
}
Write-Host ''
Write-Host 'Done. Grand Empires maps are installed:'
Write-Host '  Gold Rush, Thousand Islands, River Empires, Oil Sands, Warring States (shielded starts).'
Write-Host "Originals saved in: $backup"
Write-Host 'To undo, run "Restore Original Maps.bat".'
