$ErrorActionPreference = "Stop"
$esc = [char]27
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$cCheck = [char]0x2714

Write-Host ""
Write-Host "  $esc[38;5;75mScreenAnnotator Uninstaller$esc[0m"
Write-Host "  $esc[38;5;245m--------------------------$esc[0m"

# 1. Stop only running ScreenAnnotator processes
$stoppedCount = 0
try {
    $procs = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        if ($p.CommandLine -and ($p.CommandLine -like "*ScreenAnnotator*main.pyw*")) {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            $stoppedCount++
        }
    }
    if ($stoppedCount -gt 0) {
        Start-Sleep -Milliseconds 350
    }
} catch {}
Write-Host "  $esc[38;5;82m$cCheck$esc[0m Stopped running background instances ($stoppedCount)"

# 2. Remove Startup shortcut
$startupDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
$lnkPath = Join-Path $startupDir "ScreenAnnotator.lnk"
if (Test-Path $lnkPath) {
    Remove-Item -Path $lnkPath -Force -ErrorAction SilentlyContinue
    Write-Host "  $esc[38;5;82m$cCheck$esc[0m Removed Windows Startup shortcut"
} else {
    Write-Host "  $esc[38;5;245m-$esc[0m Windows Startup shortcut not present"
}

# 3. Prompt before deleting %LOCALAPPDATA%\ScreenAnnotator (preserving Captures by default)
$AppDir = Join-Path $env:LOCALAPPDATA "ScreenAnnotator"
if (Test-Path $AppDir) {
    Write-Host ""
    $ans = Read-Host "  Delete installed files in '$AppDir'? [y/N]"
    if ($ans -match '^(y|yes)$') {
        $capturesDir = Join-Path $AppDir "Captures"
        $hasCaptures = (Test-Path $capturesDir) -and ((Get-ChildItem -Path $capturesDir -File -ErrorAction SilentlyContinue | Measure-Object).Count -gt 0)
        $wipeAll = $false
        if ($hasCaptures) {
            $ansCap = Read-Host "  Also permanently delete your saved screenshots in Captures/? [y/N]"
            if ($ansCap -match '^(y|yes)$') {
                $wipeAll = $true
            }
        } else {
            $wipeAll = $true
        }

        if ($wipeAll) {
            Remove-Item -Path $AppDir -Recurse -Force -ErrorAction SilentlyContinue
            Write-Host "  $esc[38;5;82m$cCheck$esc[0m Removed $AppDir completely"
        } else {
            Get-ChildItem -Path $AppDir -Force | Where-Object { $_.Name -ne "Captures" } | ForEach-Object {
                Remove-Item -Path $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
            }
            Write-Host "  $esc[38;5;82m$cCheck$esc[0m Removed app files (kept $capturesDir)"
        }
    } else {
        Write-Host "  $esc[38;5;245m-$esc[0m Kept $AppDir"
    }
}

Write-Host ""
Write-Host "  $esc[38;5;82m$cCheck$esc[0m ScreenAnnotator uninstalled. | Built by Ritik Mishra"
Write-Host ""
