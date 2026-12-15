# Apply-4GB-Patch.ps1
# Lets Rise of Nations use 4 GB of memory instead of 2 GB (sets the
# "large address aware" flag in riseofnations.exe). Safe to run more than once.
# Keeps a backup: riseofnations.exe.pre4gb.bak (copy it back to undo).
# Run again after a Steam update or "Verify integrity of game files".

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
$exe = $libs | Select-Object -Unique |
    ForEach-Object { Join-Path $_ 'steamapps\common\Rise of Nations\riseofnations.exe' } |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $exe) { Write-Host 'Could not find Rise of Nations (riseofnations.exe) in any Steam library.'; exit 1 }

if (Get-Process -Name riseofnations -ErrorAction SilentlyContinue) {
    Write-Host 'Please close Rise of Nations first, then run this again.'; exit 1
}

$bytes = [IO.File]::ReadAllBytes($exe)
$pe = [BitConverter]::ToInt32($bytes, 0x3C)
if ([BitConverter]::ToUInt32($bytes, $pe) -ne 0x00004550) { Write-Host "Unexpected file format: $exe"; exit 1 }
$off = $pe + 22
$flags = [BitConverter]::ToUInt16($bytes, $off)
if ($flags -band 0x20) { Write-Host "Already patched for 4 GB: $exe"; exit 0 }

$backup = "$exe.pre4gb.bak"
if (-not (Test-Path $backup)) { Copy-Item $exe $backup }
$new = [BitConverter]::GetBytes([uint16]($flags -bor 0x20))
$bytes[$off] = $new[0]; $bytes[$off + 1] = $new[1]
[IO.File]::WriteAllBytes($exe, $bytes)
Write-Host "Done. Rise of Nations can now use 4 GB of memory."
Write-Host "Patched: $exe"
Write-Host "Backup:  $backup"
