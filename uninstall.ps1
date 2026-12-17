$ErrorActionPreference = "Stop"

$esc = [char]27
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$isInteractive = $false
try {
    $isInteractive = (-not [Console]::IsOutputRedirected) -and ($Host.UI -ne $null)
} catch {
    $isInteractive = $false
}

if ($isInteractive) {
    try {
        $vtCode = @"
using System;
using System.Runtime.InteropServices;
public static class SaVtUninstall {
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr GetStdHandle(int nStdHandle);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool GetConsoleMode(IntPtr hConsoleHandle, out uint lpMode);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool SetConsoleMode(IntPtr hConsoleHandle, uint dwMode);
    public static void Enable() {
        IntPtr h = GetStdHandle(-11);
        uint m;
        if (GetConsoleMode(h, out m)) {
            SetConsoleMode(h, m | 0x0004);
        }
    }
}
"@
        if (-not ("SaVtUninstall" -as [type])) {
            Add-Type -TypeDefinition $vtCode -ErrorAction SilentlyContinue | Out-Null
        }
        [SaVtUninstall]::Enable()
    } catch {}
}

$gLightH  = [char]0x2500
$gVert    = [char]0x2502
$gTL      = [char]0x256D
$gTR      = [char]0x256E
$gBL      = [char]0x2570
$gBR      = [char]0x256F
$gCheck   = [char]0x2713
$gDot     = [char]0x00B7
$gDiamond = [char]0x25C6

$cBorder  = @(52, 56, 65)     # Card border
$cMuted   = @(148, 154, 165)  # Muted labels
$cFg      = @(244, 244, 246)  # Primary foreground
$cWhite   = @(255, 255, 255)  # Pure White
$cGold    = @(230, 201, 143)  # Champagne Gold
$cEmerald = @(74, 222, 128)   # Soft Emerald

function Get-Rgb {
    param($C)
    return "$esc[38;2;$($C[0]);$($C[1]);$($C[2])m"
}

function Get-VisibleLength {
    param([string]$Text)
    if (-not $Text) { return 0 }
    return ($Text -replace "$esc\[[0-9;?]*[ -/]*[@-~]", "").Length
}

function Write-BoxLine {
    param([string]$Inner, [int]$InnerW)
    $vis = Get-VisibleLength $Inner
    $pad = [Math]::Max(0, $InnerW - $vis)
    $bCol = Get-Rgb $cBorder
    Write-Host ("  " + $bCol + $gVert + "$esc[0m" + $Inner + (" " * $pad) + $bCol + $gVert + "$esc[0m")
}

$innerW = 58
$bCol = Get-Rgb $cBorder

Write-Host ""
Write-Host ("  " + $bCol + $gTL + (([string]$gLightH) * $innerW) + $gTR + "$esc[0m")
Write-BoxLine -Inner ("  " + (Get-Rgb $cGold) + $gDiamond + "$esc[0m  $esc[1m" + (Get-Rgb $cWhite) + "ScreenAnnotator Uninstaller" + "$esc[0m") -InnerW $innerW
Write-Host ("  " + $bCol + $gVert + (([string]$gLightH) * $innerW) + $gVert + "$esc[0m")

# 1. Stop running ScreenAnnotator processes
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
Write-BoxLine -Inner ("  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m  " + (Get-Rgb $cFg) + "Stopped running instances ($stoppedCount)" + "$esc[0m") -InnerW $innerW

# 2. Remove Startup shortcut
$startupDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
$lnkPath = Join-Path $startupDir "ScreenAnnotator.lnk"
if (Test-Path $lnkPath) {
    Remove-Item -Path $lnkPath -Force -ErrorAction SilentlyContinue
    Write-BoxLine -Inner ("  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m  " + (Get-Rgb $cFg) + "Removed Windows Startup shortcut" + "$esc[0m") -InnerW $innerW
} else {
    Write-BoxLine -Inner ("  " + (Get-Rgb $cMuted) + $gDot + "$esc[0m  " + (Get-Rgb $cMuted) + "Windows Startup shortcut not present" + "$esc[0m") -InnerW $innerW
}

Write-Host ("  " + $bCol + $gBL + (([string]$gLightH) * $innerW) + $gBR + "$esc[0m")

# 3. Prompt before deleting %LOCALAPPDATA%\ScreenAnnotator (keep Captures by default)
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
            Write-Host ("  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m  " + (Get-Rgb $cFg) + "Removed $AppDir completely$esc[0m")
        } else {
            Get-ChildItem -Path $AppDir -Force | Where-Object { $_.Name -ne "Captures" } | ForEach-Object {
                Remove-Item -Path $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
            }
            Write-Host ("  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m  " + (Get-Rgb $cFg) + "Removed app files (kept $capturesDir)$esc[0m")
        }
    } else {
        Write-Host ("  " + (Get-Rgb $cMuted) + $gDot + "$esc[0m  " + (Get-Rgb $cMuted) + "Kept $AppDir$esc[0m")
    }
}

Write-Host ""
Write-Host ("  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m  " + (Get-Rgb $cFg) + "ScreenAnnotator uninstalled  " + (Get-Rgb $cBorder) + "|  " + "$esc[1m" + (Get-Rgb $cWhite) + "Ritik Mishra$esc[0m")
Write-Host ""
