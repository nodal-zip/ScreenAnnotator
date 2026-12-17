param(
    [switch]$PreviewOnly
)

$ErrorActionPreference = "Stop"

# --- Repository Configuration ---
$Repo = "nodal-zip/ScreenAnnotator"
$Branch = "main"

if ($env:SA_PREVIEW_ONLY -eq "1") {
    $PreviewOnly = $true
}

# --- Terminal Encoding, VT Mode & Safe Cursor Restoration ---
$esc = [char]27
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

# Enable ANSI Virtual Terminal Processing on legacy Windows PowerShell 5.1 consoles
$isInteractive = $false
try {
    $isInteractive = (-not [Console]::IsOutputRedirected) -and ($Host.UI -ne $null)
} catch {
    $isInteractive = $false
}

if ($isInteractive) {
    try {
        $vtType = @"
using System;
using System.Runtime.InteropServices;
public static class SaConsoleVt {
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr GetStdHandle(int nStdHandle);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool GetConsoleMode(IntPtr hConsoleHandle, out uint lpMode);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool SetConsoleMode(IntPtr hConsoleHandle, uint dwMode);
    public static void Enable() {
        IntPtr h = GetStdHandle(-11);
        uint mode;
        if (GetConsoleMode(h, out mode)) {
            SetConsoleMode(h, mode | 0x0004);
        }
    }
}
"@
        if (-not ("SaConsoleVt" -as [type])) {
            Add-Type -TypeDefinition $vtType -ErrorAction SilentlyContinue | Out-Null
        }
        [SaConsoleVt]::Enable()
    } catch {}
}

# Safe 7-bit ASCII constructors for Unicode box drawing & progress blocks (zero mojibake in PS 5.1)
$cBlock  = [char]0x2588
$cShade  = [char]0x2591
$cCheck  = [char]0x2714
$cCross  = [char]0x2718
$cTL     = [char]0x256D
$cTR     = [char]0x256E
$cBL     = [char]0x2570
$cBR     = [char]0x256F
$cH      = [char]0x2500
$cV      = [char]0x2502
$spinFrames = @(
    [char]0x280B, [char]0x2819, [char]0x2839, [char]0x2838,
    [char]0x283C, [char]0x2834, [char]0x2826, [char]0x2827,
    [char]0x2807, [char]0x280F
)

function Get-TermWidth {
    try {
        $w = [Console]::WindowWidth
        if ($w -gt 20) { return $w }
    } catch {}
    return 90
}

function Show-Banner {
    $wideLines = @(
        "  ____   ____ ____  _____ _____ _   _      _    _   _ _   _  ___ _____  _  _____ ___  ____  ",
        " / ___| / ___|  _ \| ____| ____| \ | |    / \  | \ | | \ | |/ _ \_   _|/ \|_   _/ _ \|  _ \ ",
        " \___ \| |   | |_) |  _| |  _| |  \| |   / _ \ |  \| |  \| | | | || | / _ \ | || | | | |_) |",
        "  ___) | |___|  _ <| |___| |___| |\  |  / ___ \| |\  | |\  | |_| || |/ ___ \| || |_| |  _ < ",
        " |____/ \____|_| \_\_____|_____|_| \_| /_/   \_\_| \_|_| \_|\___/ |_/_/   \_\_| \___/|_| \_\ "
    )
    $compactLines = @(
        "  [ SCREEN ANNOTATOR ]",
        "  Fast Windows Study Overlay"
    )

    $termW = Get-TermWidth
    $useWide = ($termW -ge 94)
    $lines = if ($useWide) { $wideLines } else { $compactLines }
    $maxLen = 0
    foreach ($l in $lines) {
        if ($l.Length -gt $maxLen) { $maxLen = $l.Length }
    }

    if ($isInteractive) {
        Clear-Host
        Write-Host ""
        # Moving horizontal shimmer wave across the banner (~20 frames, ~40ms/frame)
        $frames = 20
        for ($f = 0; $f -le $frames; $f++) {
            $wavePos = ($f / [double]$frames) * ($maxLen + 16) - 8
            Write-Host "$esc[2;1H" -NoNewline
            foreach ($line in $lines) {
                $sb = New-Object System.Text.StringBuilder
                for ($i = 0; $i -lt $line.Length; $i++) {
                    $ch = $line[$i]
                    if ($ch -eq ' ') {
                        [void]$sb.Append(' ')
                        continue
                    }
                    $dist = [Math]::Abs($i - $wavePos)
                    if ($dist -lt 2.2) {
                        $c = 231  # Crisp white shimmer crest
                    } elseif ($dist -lt 5.5) {
                        $c = 51   # Bright cyan
                    } elseif ($dist -lt 10.0) {
                        $c = 75   # Sky blue
                    } else {
                        # Base horizontal indigo -> slate-blue -> cyan gradient
                        $ratio = $i / [double][Math]::Max(1, $maxLen)
                        if ($ratio -lt 0.33) { $c = 69 }
                        elseif ($ratio -lt 0.66) { $c = 75 }
                        else { $c = 39 }
                    }
                    [void]$sb.Append("$esc[38;5;${c}m$ch")
                }
                [void]$sb.Append("$esc[0m")
                Write-Host $sb.ToString()
            }
            Start-Sleep -Milliseconds 40
        }
    } else {
        Write-Host ""
        foreach ($line in $lines) {
            Write-Host "$esc[38;5;75m$line$esc[0m"
        }
    }

    # Typewriter reveal for author & subtitle
    $subtitle = "  Built by Ritik Mishra   |   Windows Study Overlay"
    if ($isInteractive) {
        $prefix = "  "
        Write-Host ""
        Write-Host $prefix -NoNewline
        $trimmed = $subtitle.TrimStart()
        for ($i = 0; $i -lt $trimmed.Length; $i++) {
            $ch = $trimmed[$i]
            if ($i -ge 9 -and $i -lt 21) {
                Write-Host "$esc[1;38;5;231m$ch$esc[0m" -NoNewline
            } else {
                Write-Host "$esc[38;5;249m$ch$esc[0m" -NoNewline
            }
            if ($i % 2 -eq 0) { Start-Sleep -Milliseconds 14 }
        }
        Write-Host "  "
        Write-Host ""
    } else {
        Write-Host ""
        Write-Host "$esc[38;5;249m$subtitle$esc[0m"
        Write-Host ""
    }
}

function Format-ProgressBar {
    param([int]$Percent)
    $width = 22
    $filled = [int][Math]::Round(($Percent / 100.0) * $width)
    if ($filled -lt 0) { $filled = 0 }
    if ($filled -gt $width) { $filled = $width }
    $empty = $width - $filled
    $barFilled = ([string]$cBlock) * $filled
    $barEmpty  = ([string]$cShade) * $empty
    return "$esc[38;5;39m$barFilled$esc[38;5;239m$barEmpty$esc[0m"
}

function Write-StepLine {
    param(
        [int]$Step,
        [int]$Total,
        [string]$Label,
        [int]$Percent,
        [string]$IconStr,
        [double]$ElapsedSec,
        [switch]$Final
    )
    $bar = Format-ProgressBar -Percent $Percent
    $pctStr = ("{0,3}%" -f $Percent)
    $timeStr = ("{0,4:N1}s" -f $ElapsedSec)
    $line = "  $IconStr $esc[38;5;245m[$Step/$Total]$esc[0m $esc[38;5;255m$($Label.PadRight(36))$esc[0m $bar $esc[38;5;250m$pctStr$esc[0m $esc[38;5;243m($timeStr)$esc[0m"
    if ($isInteractive) {
        if ($Final) {
            Write-Host "`r$line   "
        } else {
            Write-Host "`r$line   " -NoNewline
        }
    } elseif ($Final) {
        Write-Host $line
    }
}

function Invoke-TimedWait {
    param(
        [int]$Step,
        [int]$Total,
        [string]$Label,
        [int]$StartPct,
        [int]$EndPct,
        [scriptblock]$PollCondition
    )
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $frame = 0
    while (-not (& $PollCondition)) {
        $spin = $spinFrames[$frame % $spinFrames.Count]
        $pct = [int][Math]::Min($EndPct - 1, $StartPct + [Math]::Floor($sw.Elapsed.TotalSeconds * 4))
        Write-StepLine -Step $Step -Total $Total -Label $Label -Percent $pct -IconStr "$esc[38;5;45m$spin$esc[0m" -ElapsedSec $sw.Elapsed.TotalSeconds
        Start-Sleep -Milliseconds 70
        $frame++
    }
    $sw.Stop()
    Write-StepLine -Step $Step -Total $Total -Label $Label -Percent $EndPct -IconStr "$esc[38;5;82m$cCheck$esc[0m" -ElapsedSec $sw.Elapsed.TotalSeconds -Final
}

function Invoke-PreviewStep {
    param([int]$Step, [int]$Total, [string]$Label, [int]$StartPct, [int]$EndPct)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $ticks = 5
    for ($t = 0; $t -lt $ticks; $t++) {
        $spin = $spinFrames[$t % $spinFrames.Count]
        $pct = [int]($StartPct + (($EndPct - $StartPct) * ($t / [double]$ticks)))
        Write-StepLine -Step $Step -Total $Total -Label $Label -Percent $pct -IconStr "$esc[38;5;45m$spin$esc[0m" -ElapsedSec $sw.Elapsed.TotalSeconds
        if ($isInteractive) { Start-Sleep -Milliseconds 65 }
    }
    $sw.Stop()
    Write-StepLine -Step $Step -Total $Total -Label $Label -Percent $EndPct -IconStr "$esc[38;5;82m$cCheck$esc[0m" -ElapsedSec $sw.Elapsed.TotalSeconds -Final
}

function Find-RealPython {
    $candidates = New-Object System.Collections.Generic.List[string]
    try {
        $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and ($cmd.Source -notlike "*\WindowsApps\*")) {
            $candidates.Add($cmd.Source)
        }
    } catch {}
    $stdRoots = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "C:\Program Files\Python312\python.exe",
        "C:\Program Files\Python311\python.exe"
    )
    foreach ($p in $stdRoots) {
        if (Test-Path $p) { $candidates.Add($p) }
    }
    foreach ($c in $candidates) {
        try {
            $ver = & $c -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')" 2>$null
            if ($ver) {
                $parts = $ver.Trim().Split('.')
                if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10) {
                    return $c
                }
            }
        } catch {}
    }
    return $null
}

function Show-CompletionCard {
    param([string]$AppDir, [switch]$IsPreview)
    $innerW = 58
    $top = "$cTL" + (([string]$cH) * $innerW) + "$cTR"
    $bot = "$cBL" + (([string]$cH) * $innerW) + "$cBR"
    $rows = @(
        @{ k = "Status";      v = $(if ($IsPreview) { "Preview Complete (No files modified)" } else { "Installed & Running Silently" }) },
        @{ k = "Install Dir"; v = $AppDir },
        @{ k = "Shortcut";    v = "Ctrl+Shift+A  (Esc to close)" },
        @{ k = "Auto-Start";  v = "Enabled on Windows Boot" },
        @{ k = "Mode";        v = "System Tray Background App" },
        @{ k = "Update Tip";  v = "Re-run the same command anytime to update" }
    )

    Write-Host ""
    Write-Host "  $esc[38;5;75m$top$esc[0m"
    foreach ($r in $rows) {
        $label = $r.k.PadRight(12)
        $val = $r.v
        $maxVal = $innerW - 17
        if ($val.Length -gt $maxVal) {
            $val = "..." + $val.Substring($val.Length - ($maxVal - 3))
        }
        $padLen = [Math]::Max(0, $innerW - (16 + $val.Length))
        $pad = " " * $padLen
        Write-Host "  $esc[38;5;75m$cV$esc[0m $esc[38;5;249m$label$esc[0m$esc[38;5;243m:$esc[0m $esc[38;5;255m$val$esc[0m$pad $esc[38;5;75m$cV$esc[0m"
    }
    Write-Host "  $esc[38;5;75m$bot$esc[0m"
    Write-Host ""
    Write-Host "  $esc[38;5;82m$cCheck$esc[0m $esc[38;5;255mEnjoy ScreenAnnotator | Built by Ritik Mishra$esc[0m"
    Write-Host ""
}

# --- Main Installer Flow ---
$AppDir = Join-Path $env:LOCALAPPDATA "ScreenAnnotator"
$TempRoot = Join-Path $env:TEMP ("ScreenAnnotator_dl_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))

try {
    if ($isInteractive) {
        Write-Host "$esc[?25l" -NoNewline
    }

    Show-Banner

    if ($PreviewOnly) {
        Invoke-PreviewStep -Step 1 -Total 5 -Label "Checking Python runtime"          -StartPct 0  -EndPct 20
        Invoke-PreviewStep -Step 2 -Total 5 -Label "Downloading ScreenAnnotator"      -StartPct 20 -EndPct 45
        Invoke-PreviewStep -Step 3 -Total 5 -Label "Syncing files cleanly"            -StartPct 45 -EndPct 65
        Invoke-PreviewStep -Step 4 -Total 5 -Label "Setting up isolated environment"  -StartPct 65 -EndPct 90
        Invoke-PreviewStep -Step 5 -Total 5 -Label "Configuring Auto-Start & launch"  -StartPct 90 -EndPct 100
        Show-CompletionCard -AppDir $AppDir -IsPreview
        exit 0
    }

    # [1/5] Check Python runtime (install via winget if missing)
    $sw1 = [System.Diagnostics.Stopwatch]::StartNew()
    Write-StepLine -Step 1 -Total 5 -Label "Checking Python runtime" -Percent 5 -IconStr "$esc[38;5;45m$($spinFrames[0])$esc[0m" -ElapsedSec 0.0
    $pyExe = Find-RealPython
    if (-not $pyExe) {
        $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
        if (-not $winget) {
            throw "Python 3.10+ not found and winget is unavailable. Install Python 3.12 from python.org and re-run."
        }
        $wgLog = Join-Path $env:TEMP "sa_winget_py.log"
        $wgProc = Start-Process -FilePath $winget.Source `
            -ArgumentList "install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements" `
            -PassThru -NoNewWindow -RedirectStandardOutput $wgLog -RedirectStandardError ($wgLog + ".err")
        Invoke-TimedWait -Step 1 -Total 5 -Label "Installing Python 3.12 (winget)" -StartPct 5 -EndPct 20 -PollCondition { $wgProc.HasExited }
        if ($wgProc.ExitCode -ne 0) {
            throw "winget Python install failed (exit $($wgProc.ExitCode))."
        }
        $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $env:PATH = "$machinePath;$userPath"
        $pyExe = Find-RealPython
        if (-not $pyExe) {
            throw "Python 3.12 was installed but python.exe could not be located. Please restart terminal and re-run."
        }
    } else {
        $sw1.Stop()
        Write-StepLine -Step 1 -Total 5 -Label "Checking Python runtime" -Percent 20 -IconStr "$esc[38;5;82m$cCheck$esc[0m" -ElapsedSec $sw1.Elapsed.TotalSeconds -Final
    }

    # [2/5] Download repository archive from GitHub
    New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
    $zipUrl = "https://github.com/$Repo/archive/refs/heads/$Branch.zip"
    $zipPath = Join-Path $TempRoot "repo.zip"
    $wc = New-Object System.Net.WebClient
    $wc.Headers.Add("User-Agent", "ScreenAnnotator-Installer/1.0")
    $dlTask = $wc.DownloadFileTaskAsync($zipUrl, $zipPath)
    Invoke-TimedWait -Step 2 -Total 5 -Label "Downloading ScreenAnnotator" -StartPct 20 -EndPct 45 -PollCondition { $dlTask.IsCompleted }
    if ($dlTask.IsFaulted) {
        throw "Download failed from ${zipUrl}: $($dlTask.Exception.InnerException.Message)"
    }
    $wc.Dispose()

    $extractDir = Join-Path $TempRoot "extracted"
    Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
    $repoRoot = Get-ChildItem -Path $extractDir -Directory | Select-Object -First 1
    if (-not $repoRoot -or -not (Test-Path (Join-Path $repoRoot.FullName "main.pyw"))) {
        throw "Downloaded archive does not contain main.pyw."
    }

    # [3/5] Sync files cleanly to %LOCALAPPDATA%\ScreenAnnotator (preserve user config, Captures, custom favicons)
    $sw3 = [System.Diagnostics.Stopwatch]::StartNew()
    Write-StepLine -Step 3 -Total 5 -Label "Syncing files cleanly" -Percent 50 -IconStr "$esc[38;5;45m$($spinFrames[0])$esc[0m" -ElapsedSec 0.0

    # Stop only ScreenAnnotator instances (match main.pyw command line)
    try {
        $procs = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue
        foreach ($p in $procs) {
            if ($p.CommandLine -and ($p.CommandLine -like "*ScreenAnnotator*main.pyw*")) {
                Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
            }
        }
        Start-Sleep -Milliseconds 350
    } catch {}

    New-Item -ItemType Directory -Path $AppDir, (Join-Path $AppDir "favicons"), (Join-Path $AppDir "Captures") -Force | Out-Null

    $runtimeFiles = @("main.pyw", "overlay.py", "tools.py", "shapes.py", "toolbar.py", "storage.py", "setup_autostart.py", "requirements.txt")
    foreach ($rf in $runtimeFiles) {
        $srcFile = Join-Path $repoRoot.FullName $rf
        if (Test-Path $srcFile) {
            Copy-Item -Path $srcFile -Destination (Join-Path $AppDir $rf) -Force
        }
    }

    # Only seed config.json on fresh install (preserve existing user config)
    $targetCfg = Join-Path $AppDir "config.json"
    $srcCfg = Join-Path $repoRoot.FullName "config.json"
    if (-not (Test-Path $targetCfg) -and (Test-Path $srcCfg)) {
        Copy-Item -Path $srcCfg -Destination $targetCfg -Force
    }

    # Copy default favicons without touching existing custom_* icons
    $srcFavDir = Join-Path $repoRoot.FullName "favicons"
    if (Test-Path $srcFavDir) {
        Get-ChildItem -Path $srcFavDir -File | ForEach-Object {
            Copy-Item -Path $_.FullName -Destination (Join-Path $AppDir ("favicons\" + $_.Name)) -Force
        }
    }
    $sw3.Stop()
    Write-StepLine -Step 3 -Total 5 -Label "Syncing files cleanly" -Percent 65 -IconStr "$esc[38;5;82m$cCheck$esc[0m" -ElapsedSec $sw3.Elapsed.TotalSeconds -Final

    # [4/5] Create isolated .venv & install requirements.txt
    $venvDir = Join-Path $AppDir ".venv"
    $venvPy = Join-Path $venvDir "Scripts\python.exe"
    $venvPyW = Join-Path $venvDir "Scripts\pythonw.exe"
    $pipOut = Join-Path $TempRoot "pip_out.log"
    $pipErr = Join-Path $TempRoot "pip_err.log"

    if (-not (Test-Path $venvPy)) {
        $venvProc = Start-Process -FilePath $pyExe -ArgumentList "-m venv `"$venvDir`"" -PassThru -NoNewWindow -RedirectStandardOutput $pipOut -RedirectStandardError $pipErr
        Invoke-TimedWait -Step 4 -Total 5 -Label "Creating isolated venv" -StartPct 65 -EndPct 73 -PollCondition { $venvProc.HasExited }
        if ($venvProc.ExitCode -ne 0) {
            throw "Failed to create virtual environment."
        }
    }

    $pipUpProc = Start-Process -FilePath $venvPy -ArgumentList "-m pip install --upgrade pip --quiet" -PassThru -NoNewWindow -RedirectStandardOutput $pipOut -RedirectStandardError $pipErr
    Invoke-TimedWait -Step 4 -Total 5 -Label "Upgrading pip (.venv)" -StartPct 73 -EndPct 78 -PollCondition { $pipUpProc.HasExited }

    $reqPath = Join-Path $AppDir "requirements.txt"
    $pipProc = Start-Process -FilePath $venvPy -ArgumentList "-m pip install -r `"$reqPath`" --quiet" -PassThru -NoNewWindow -RedirectStandardOutput $pipOut -RedirectStandardError $pipErr
    Invoke-TimedWait -Step 4 -Total 5 -Label "Installing dependencies (.venv)" -StartPct 78 -EndPct 90 -PollCondition { $pipProc.HasExited }
    if ($pipProc.ExitCode -ne 0) {
        Write-Host ""
        Write-Host "  $esc[38;5;196m$cCross Dependency install failed. Error details:$esc[0m"
        if (Test-Path $pipErr) {
            Get-Content $pipErr -Tail 15 | ForEach-Object { Write-Host "    $_" }
        }
        throw "pip install failed with exit code $($pipProc.ExitCode)."
    }

    # [5/5] Configure Auto-Start (.lnk -> .venv\Scripts\pythonw.exe) & Launch silently
    $sw5 = [System.Diagnostics.Stopwatch]::StartNew()
    Write-StepLine -Step 5 -Total 5 -Label "Configuring Auto-Start & launching" -Percent 92 -IconStr "$esc[38;5;45m$($spinFrames[0])$esc[0m" -ElapsedSec 0.0
    & $venvPy (Join-Path $AppDir "setup_autostart.py") | Out-Null
    if (-not (Test-Path $venvPyW)) {
        throw "Expected pythonw.exe at $venvPyW was not found."
    }
    Start-Process -FilePath $venvPyW -ArgumentList "`"$(Join-Path $AppDir 'main.pyw')`"" -WorkingDirectory $AppDir
    $sw5.Stop()
    Write-StepLine -Step 5 -Total 5 -Label "Configuring Auto-Start & launching" -Percent 100 -IconStr "$esc[38;5;82m$cCheck$esc[0m" -ElapsedSec $sw5.Elapsed.TotalSeconds -Final

    Show-CompletionCard -AppDir $AppDir
}
catch {
    Write-Host ""
    Write-Host "  $esc[38;5;196m$cCross Installation failed: $($_.Exception.Message)$esc[0m"
    exit 1
}
finally {
    if ($isInteractive) {
        Write-Host "$esc[?25h" -NoNewline
    }
    if (Test-Path $TempRoot) {
        Remove-Item -Path $TempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
