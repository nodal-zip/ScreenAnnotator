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

# --- Terminal Encoding, TrueColor VT Mode & Safe Cursor Management ---
$esc = [char]27
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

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
public static class SaVtConsole {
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
        if (-not ("SaVtConsole" -as [type])) {
            Add-Type -TypeDefinition $vtCode -ErrorAction SilentlyContinue | Out-Null
        }
        [SaVtConsole]::Enable()
    } catch {}
}

# --- Reliable Geometric Unicode Glyphs (constructed from hex, zero mojibake) ---
$gBlock   = [char]0x2588
$gUpper   = [char]0x2580
$gLower   = [char]0x2584
$gHeavyH  = [char]0x2501
$gLightH  = [char]0x2500
$gVert    = [char]0x2502
$gTL      = [char]0x256D
$gTR      = [char]0x256E
$gBL      = [char]0x2570
$gBR      = [char]0x256F
$gOrb     = [char]0x25CF
$gCircle  = [char]0x25CB
$gDot     = [char]0x00B7
$gCheck   = [char]0x2713
$gCross   = [char]0x2715
$gDiamond = [char]0x25C6

# --- Minimal Dark TrueColor Palette ---
$cBorder  = @(63, 63, 70)     # #3F3F46
$cTrack   = @(82, 82, 91)     # #52525B
$cMuted   = @(161, 161, 170)  # #A1A1AA
$cFg      = @(244, 244, 245)  # #F4F4F5
$cIndigo  = @(99, 102, 241)   # #6366F1
$cCyan    = @(56, 189, 248)   # #38BDF8
$cIce     = @(224, 242, 254)  # #E0F2FE
$cEmerald = @(52, 211, 153)   # #34D399
$cAmber   = @(251, 191, 36)   # #FBBF24
$cRose    = @(251, 113, 133)  # #FB7185

function Get-Rgb {
    param($C)
    return "$esc[38;2;$($C[0]);$($C[1]);$($C[2])m"
}

function Get-LerpRgb {
    param($A, $B, [double]$T)
    if ($T -lt 0.0) { $T = 0.0 }
    if ($T -gt 1.0) { $T = 1.0 }
    $r = [int][Math]::Round($A[0] + ($B[0] - $A[0]) * $T)
    $g = [int][Math]::Round($A[1] + ($B[1] - $A[1]) * $T)
    $b = [int][Math]::Round($A[2] + ($B[2] - $A[2]) * $T)
    return @($r, $g, $b)
}

function Get-VisibleLength {
    param([string]$Text)
    if (-not $Text) { return 0 }
    $stripped = $Text -replace "$esc\[[0-9;?]*[ -/]*[@-~]", ""
    return $stripped.Length
}

function Get-TermWidth {
    try {
        $w = [Console]::WindowWidth
        if ($w -gt 20) { return $w }
    } catch {}
    return 96
}

function Build-HalfBlockLogo {
    # Crisp 3-row half-block bitmap for "SCREEN ANNOTATOR"
    $glyphs = @{
        "S" = @("0111", "1000", "0110", "0001", "0001", "1110")
        "C" = @("0111", "1000", "1000", "1000", "1000", "0111")
        "R" = @("1110", "1001", "1100", "1010", "1001", "1001")
        "E" = @("1111", "1000", "1110", "1000", "1000", "1111")
        "N" = @("1001", "1101", "1011", "1001", "1001", "1001")
        "A" = @("0110", "1001", "1111", "1001", "1001", "1001")
        "O" = @("0110", "1001", "1001", "1001", "1001", "0110")
        "T" = @("11111", "00100", "00100", "00100", "00100", "00100")
        " " = @("   ", "   ", "   ", "   ", "   ", "   ")
    }
    $word = "SCREEN ANNOTATOR"
    $out = @("", "", "")
    for ($idx = 0; $idx -lt $word.Length; $idx++) {
        $ch = [string]$word[$idx]
        $g = $glyphs[$ch]
        $gw = $g[0].Length
        for ($r = 0; $r -lt 3; $r++) {
            $seg = ""
            for ($c = 0; $c -lt $gw; $c++) {
                $topOn = ($g[2 * $r][$c] -eq '1')
                $botOn = ($g[2 * $r + 1][$c] -eq '1')
                if ($topOn -and $botOn) { $seg += $gBlock }
                elseif ($topOn) { $seg += $gUpper }
                elseif ($botOn) { $seg += $gLower }
                else { $seg += " " }
            }
            $needGap = ($idx -lt ($word.Length - 1)) -and ($ch -ne " ") -and ([string]$word[$idx + 1] -ne " ")
            if ($needGap) { $seg += " " }
            $out[$r] += $seg
        }
    }
    return $out
}

function Render-LogoLine {
    param([string]$Line, [int]$RowIdx, [double]$WavePos, [int]$PadLeft)
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append((" " * $PadLeft))
    $len = [Math]::Max(1, $Line.Length)
    for ($i = 0; $i -lt $Line.Length; $i++) {
        $ch = $Line[$i]
        if ($ch -eq ' ') {
            [void]$sb.Append(' ')
            continue
        }
        $baseT = $i / [double]$len
        $rgb = Get-LerpRgb -A $cIndigo -B $cCyan -T $baseT
        if ($WavePos -ge -10.0) {
            # Diagonal specular beam: Indigo -> Cyan -> Ice-White -> Cyan -> Indigo
            $diagCoord = $i - ($RowIdx * 3.0)
            $dist = [Math]::Abs($diagCoord - $WavePos)
            if ($dist -lt 7.5) {
                $beamT = 1.0 - ($dist / 7.5)
                $beamT = $beamT * $beamT
                $rgb = Get-LerpRgb -A $rgb -B $cIce -T $beamT
            }
        }
        [void]$sb.Append((Get-Rgb $rgb))
        [void]$sb.Append($ch)
    }
    [void]$sb.Append("$esc[0m")
    return $sb.ToString()
}

function Format-CenteredPlain {
    param([string]$Rendered, [int]$AreaWidth)
    $vis = Get-VisibleLength $Rendered
    $left = [Math]::Max(0, [int][Math]::Floor(($AreaWidth - $vis) / 2.0))
    return (" " * $left) + $Rendered
}

function Show-CinematicIntro {
    param([int]$TermWidth)
    $useWide = ($TermWidth -ge 84)
    $logoLines = if ($useWide) { Build-HalfBlockLogo } else { @("  S C R E E N   A N N O T A T O R  ") }
    $logoWidth = $logoLines[0].Length
    $areaW = if ($useWide) { [Math]::Max($logoWidth + 4, [Math]::Min(92, $TermWidth)) } else { [Math]::Min(72, $TermWidth) }
    $padLeft = [Math]::Max(2, [int][Math]::Floor(($areaW - $logoWidth) / 2.0))

    $signature = "R  I  T  I  K     M  I  S  H  R  A"
    $sublineText = "Built by Ritik Mishra   $gDot   Windows Study Overlay   $gDot   v1.0"
    $cipherPool = @($gDot, $gCircle, $gDiamond, $gLightH, $gUpper)

    # Row layout: row 2..4 (wide) or row 2 (narrow), hairline row, signature row, subline row
    $logoStartRow = 2
    $hairRow = $logoStartRow + $logoLines.Count + 1
    $sigRow = $hairRow + 1
    $subRow = $sigRow + 1

    if (-not $isInteractive) {
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.AppendLine("")
        for ($r = 0; $r -lt $logoLines.Count; $r++) {
            [void]$sb.AppendLine((Render-LogoLine -Line $logoLines[$r] -RowIdx $r -WavePos -100.0 -PadLeft $padLeft))
        }
        [void]$sb.AppendLine("")
        $rule = ([string]$gLightH) * ([Math]::Min(54, $areaW - 4))
        [void]$sb.AppendLine((Format-CenteredPlain -Rendered ((Get-Rgb $cBorder) + $rule + "$esc[0m") -AreaWidth $areaW))
        [void]$sb.AppendLine((Format-CenteredPlain -Rendered ("$esc[1m" + (Get-Rgb $cIce) + $signature + "$esc[0m") -AreaWidth $areaW))
        [void]$sb.AppendLine((Format-CenteredPlain -Rendered ((Get-Rgb $cMuted) + $sublineText + "$esc[0m") -AreaWidth $areaW))
        [void]$sb.AppendLine("")
        [Console]::Write($sb.ToString())
        return ($subRow + 2)
    }

    # Clear once and reserve header area
    [Console]::Write("$esc[2J$esc[H$esc[?25l")
    $sw = [System.Diagnostics.Stopwatch]::StartNew()

    # Phase 1: Specular diagonal light wave across logo (~26 frames @ ~30ms)
    $waveFrames = 26
    for ($f = 0; $f -le $waveFrames; $f++) {
        $frameStart = $sw.ElapsedMilliseconds
        $wavePos = if ($f -eq $waveFrames) { -100.0 } else { -8.0 + ($f / [double]$waveFrames) * ($logoWidth + 20.0) }
        $sb = New-Object System.Text.StringBuilder
        for ($r = 0; $r -lt $logoLines.Count; $r++) {
            [void]$sb.Append("$esc[$($logoStartRow + $r);1H")
            [void]$sb.Append((Render-LogoLine -Line $logoLines[$r] -RowIdx $r -WavePos $wavePos -PadLeft $padLeft))
            [void]$sb.Append("$esc[K")
        }
        [Console]::Write($sb.ToString())
        $waitMs = 30 - ($sw.ElapsedMilliseconds - $frameStart)
        if ($waitMs -gt 2) { Start-Sleep -Milliseconds ([int]$waitMs) }
    }

    # Phase 2: Expanding center accent hairline (~10 frames @ ~28ms)
    $maxRuleW = [Math]::Min(54, $areaW - 6)
    $hairFrames = 10
    for ($f = 1; $f -le $hairFrames; $f++) {
        $frameStart = $sw.ElapsedMilliseconds
        $curW = [int][Math]::Max(2, [Math]::Round(($f / [double]$hairFrames) * $maxRuleW))
        $ruleSb = New-Object System.Text.StringBuilder
        for ($c = 0; $c -lt $curW; $c++) {
            $t = [Math]::Abs(($c / [double][Math]::Max(1, $curW - 1)) - 0.5) * 2.0
            $rgb = Get-LerpRgb -A $cCyan -B $cBorder -T $t
            [void]$ruleSb.Append((Get-Rgb $rgb))
            [void]$ruleSb.Append($gLightH)
        }
        [void]$ruleSb.Append("$esc[0m")
        $centeredRule = Format-CenteredPlain -Rendered $ruleSb.ToString() -AreaWidth $areaW
        [Console]::Write("$esc[$hairRow;1H$centeredRule$esc[K")
        $waitMs = 28 - ($sw.ElapsedMilliseconds - $frameStart)
        if ($waitMs -gt 2) { Start-Sleep -Milliseconds ([int]$waitMs) }
    }

    # Phase 3: Cipher-decode lock-in reveal for "R I T I K   M I S H R A" (~20 frames @ ~32ms)
    $sigFrames = 20
    for ($f = 0; $f -le $sigFrames; $f++) {
        $frameStart = $sw.ElapsedMilliseconds
        $lockedCount = [int][Math]::Floor(($f / [double]$sigFrames) * $signature.Length)
        $sigSb = New-Object System.Text.StringBuilder
        for ($i = 0; $i -lt $signature.Length; $i++) {
            $targetCh = $signature[$i]
            if ($targetCh -eq ' ') {
                [void]$sigSb.Append(' ')
                continue
            }
            if ($i -lt $lockedCount) {
                $t = $i / [double][Math]::Max(1, $signature.Length - 1)
                $rgb = Get-LerpRgb -A $cIce -B $cCyan -T ($t * 0.65)
                [void]$sigSb.Append("$esc[1m" + (Get-Rgb $rgb) + $targetCh + "$esc[0m")
            } elseif ($i -eq $lockedCount) {
                [void]$sigSb.Append("$esc[1m" + (Get-Rgb $cFg) + $targetCh + "$esc[0m")
            } else {
                $glyph = $cipherPool[($i + $f) % $cipherPool.Count]
                [void]$sigSb.Append((Get-Rgb $cTrack) + $glyph + "$esc[0m")
            }
        }
        $centeredSig = Format-CenteredPlain -Rendered $sigSb.ToString() -AreaWidth $areaW

        # Subtle settle of subline in final 6 frames
        $subT = [Math]::Max(0.0, [Math]::Min(1.0, ($f - ($sigFrames - 6)) / 6.0))
        $subRgb = Get-LerpRgb -A $cTrack -B $cMuted -T $subT
        $centeredSub = Format-CenteredPlain -Rendered ((Get-Rgb $subRgb) + $sublineText + "$esc[0m") -AreaWidth $areaW

        $sb = New-Object System.Text.StringBuilder
        [void]$sb.Append("$esc[$sigRow;1H$centeredSig$esc[K")
        [void]$sb.Append("$esc[$subRow;1H$centeredSub$esc[K")
        [Console]::Write($sb.ToString())
        $waitMs = 32 - ($sw.ElapsedMilliseconds - $frameStart)
        if ($waitMs -gt 2) { Start-Sleep -Milliseconds ([int]$waitMs) }
    }

    return ($subRow + 2)
}

function Format-CardLine {
    param([string]$InnerContent, [int]$InnerWidth, [int]$MarginLeft)
    $vis = Get-VisibleLength $InnerContent
    $pad = [Math]::Max(0, $InnerWidth - $vis)
    $bCol = Get-Rgb $cBorder
    return (" " * $MarginLeft) + $bCol + $gVert + "$esc[0m" + $InnerContent + (" " * $pad) + $bCol + $gVert + "$esc[0m"
}

function Render-ProgressCard {
    param(
        [int]$StartRow,
        [int]$CardWidth,
        [int]$MarginLeft,
        [object[]]$Steps,
        [int]$ActiveIdx,
        [double]$DisplayPct,
        [int]$FrameIdx
    )
    $innerW = $CardWidth - 2
    $bCol = Get-Rgb $cBorder
    $topLine = (" " * $MarginLeft) + $bCol + $gTL + (([string]$gLightH) * $innerW) + $gTR + "$esc[0m"
    $midRule = (" " * $MarginLeft) + $bCol + $gVert + (([string]$gLightH) * $innerW) + $gVert + "$esc[0m"
    $botLine = (" " * $MarginLeft) + $bCol + $gBL + (([string]$gLightH) * $innerW) + $gBR + "$esc[0m"

    $sb = New-Object System.Text.StringBuilder
    $row = $StartRow

    if ($isInteractive) { [void]$sb.Append("$esc[$row;1H") }
    [void]$sb.Append($topLine)
    if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }
    $row++

    # 5 step rows
    $orbPattern = @(0, 1, 2, 1)
    $orbPos = $orbPattern[$FrameIdx % $orbPattern.Count]

    for ($i = 0; $i -lt $Steps.Count; $i++) {
        $st = $Steps[$i]
        $status = $st.State
        $label = $st.Label
        $dur = $st.Elapsed

        if ($status -eq "done") {
            $prefix = "  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m   "
            $lblCol = Get-Rgb $cFg
            $rightStr = (Get-Rgb $cMuted) + ("{0,5:N1}s" -f $dur) + "$esc[0m"
        } elseif ($status -eq "active") {
            # Traveling pulse orb: ·●· (exact 6-col prefix alignment with ✓ and ○)
            $orbSb = New-Object System.Text.StringBuilder
            [void]$orbSb.Append("  ")
            for ($o = 0; $o -lt 3; $o++) {
                if ($o -eq $orbPos) {
                    [void]$orbSb.Append((Get-Rgb $cCyan) + $gOrb + "$esc[0m")
                } else {
                    [void]$orbSb.Append((Get-Rgb $cIndigo) + $gDot + "$esc[0m")
                }
            }
            [void]$orbSb.Append(" ")
            $prefix = $orbSb.ToString()
            $lblCol = "$esc[1m" + (Get-Rgb $cFg)
            $rightStr = (Get-Rgb $cCyan) + ("{0,5:N1}s" -f $dur) + "$esc[0m"
        } else {
            $prefix = "  " + (Get-Rgb $cTrack) + $gCircle + "$esc[0m   "
            $lblCol = Get-Rgb $cTrack
            $rightStr = (Get-Rgb $cTrack) + "  --  " + "$esc[0m"
        }

        $maxLbl = $innerW - 18
        if ($label.Length -gt $maxLbl) { $label = $label.Substring(0, $maxLbl - 3) + "..." }
        $leftPart = $prefix + $lblCol + $label + "$esc[0m"
        $gapLen = [Math]::Max(1, $innerW - (Get-VisibleLength $leftPart) - (Get-VisibleLength $rightStr) - 2)
        $inner = $leftPart + (" " * $gapLen) + $rightStr + "  "

        if ($isInteractive) { [void]$sb.Append("$esc[$row;1H") }
        [void]$sb.Append((Format-CardLine -InnerContent $inner -InnerWidth $innerW -MarginLeft $MarginLeft))
        if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }
        $row++
    }

    # Separator
    if ($isInteractive) { [void]$sb.Append("$esc[$row;1H") }
    [void]$sb.Append($midRule)
    if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }
    $row++

    # Thin gradient progress bar (━ filled, ─ track) + right-aligned percentage
    $barW = $innerW - 11
    $pctClamped = [Math]::Max(0.0, [Math]::Min(100.0, $DisplayPct))
    $filledCols = [int][Math]::Round(($pctClamped / 100.0) * $barW)
    $glintPos = if ($pctClamped -lt 100.0 -and $filledCols -gt 2) { ($FrameIdx % [Math]::Max(1, $filledCols)) } else { -1 }

    $barSb = New-Object System.Text.StringBuilder
    [void]$barSb.Append("  ")
    for ($b = 0; $b -lt $barW; $b++) {
        if ($b -lt $filledCols) {
            $t = $b / [double][Math]::Max(1, $barW - 1)
            $rgb = Get-LerpRgb -A $cIndigo -B $cCyan -T $t
            if ($glintPos -ge 0 -and [Math]::Abs($b - $glintPos) -le 1) {
                $rgb = Get-LerpRgb -A $rgb -B $cIce -T (1.0 - [Math]::Abs($b - $glintPos) * 0.5)
            }
            [void]$barSb.Append((Get-Rgb $rgb) + $gHeavyH)
        } else {
            [void]$barSb.Append((Get-Rgb $cTrack) + $gLightH)
        }
    }
    $pctText = ("{0,4}%" -f [int][Math]::Round($pctClamped))
    [void]$barSb.Append("$esc[0m  " + (Get-Rgb $cIce) + $pctText + "$esc[0m  ")

    if ($isInteractive) { [void]$sb.Append("$esc[$row;1H") }
    [void]$sb.Append((Format-CardLine -InnerContent $barSb.ToString() -InnerWidth $innerW -MarginLeft $MarginLeft))
    if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }
    $row++

    if ($isInteractive) { [void]$sb.Append("$esc[$row;1H") }
    [void]$sb.Append($botLine)
    if ($isInteractive) { [void]$sb.Append("$esc[K") } else { [void]$sb.AppendLine("") }

    [Console]::Write($sb.ToString())
}

function Invoke-StepAnimation {
    param(
        [int]$StartRow,
        [int]$CardWidth,
        [int]$MarginLeft,
        [object[]]$Steps,
        [int]$StepIdx,
        [double]$FromPct,
        [double]$ToPct,
        [scriptblock]$PollDone,
        [int]$MinDurationMs = 280
    )
    $Steps[$StepIdx].State = "active"
    $stepSw = [System.Diagnostics.Stopwatch]::StartNew()
    $dispPct = $FromPct
    $frame = 0

    if (-not $isInteractive) {
        while (-not (& $PollDone)) {
            Start-Sleep -Milliseconds 60
        }
        $stepSw.Stop()
        $Steps[$StepIdx].State = "done"
        $Steps[$StepIdx].Elapsed = $stepSw.Elapsed.TotalSeconds
        return $ToPct
    }

    while ($true) {
        $frameStart = $stepSw.ElapsedMilliseconds
        $isDone = (& $PollDone) -and ($stepSw.ElapsedMilliseconds -ge $MinDurationMs)
        $Steps[$StepIdx].Elapsed = $stepSw.Elapsed.TotalSeconds

        if ($isDone) {
            # Ease displayPct smoothly to ToPct before locking step
            $dispPct = $dispPct + ($ToPct - $dispPct) * 0.45
            if ([Math]::Abs($ToPct - $dispPct) -lt 0.6) {
                $dispPct = $ToPct
                $Steps[$StepIdx].State = "done"
                Render-ProgressCard -StartRow $StartRow -CardWidth $CardWidth -MarginLeft $MarginLeft -Steps $Steps -ActiveIdx $StepIdx -DisplayPct $dispPct -FrameIdx $frame
                break
            }
        } else {
            # Smooth asymptotic approach to ToPct - 2 while task runs
            $target = $ToPct - 2.0
            $dispPct = $dispPct + ($target - $dispPct) * 0.08
        }

        Render-ProgressCard -StartRow $StartRow -CardWidth $CardWidth -MarginLeft $MarginLeft -Steps $Steps -ActiveIdx $StepIdx -DisplayPct $dispPct -FrameIdx $frame
        $frame++
        $sleepMs = 30 - ($stepSw.ElapsedMilliseconds - $frameStart)
        if ($sleepMs -gt 2) { Start-Sleep -Milliseconds ([int]$sleepMs) }
    }
    $stepSw.Stop()
    return $ToPct
}

function Show-CompletionCard {
    param(
        [int]$StartRow,
        [int]$CardWidth,
        [int]$MarginLeft,
        [string]$AppDir,
        [switch]$IsPreview
    )
    $innerW = $CardWidth - 2
    $bCol = Get-Rgb $cBorder
    $topLine = (" " * $MarginLeft) + $bCol + $gTL + (([string]$gLightH) * $innerW) + $gTR + "$esc[0m"
    $midRule = (" " * $MarginLeft) + $bCol + $gVert + (([string]$gLightH) * $innerW) + $gVert + "$esc[0m"
    $botLine = (" " * $MarginLeft) + $bCol + $gBL + (([string]$gLightH) * $innerW) + $gBR + "$esc[0m"

    $statusVal = if ($IsPreview) { "Preview Complete (No files modified)" } else { "Ready in background" }
    $rows = @(
        @{ k = "Status";     v = $statusVal; col = $cEmerald },
        @{ k = "Path";       v = $AppDir;    col = $cFg },
        @{ k = "Shortcut";   v = "Ctrl + Shift + A"; col = $cCyan },
        @{ k = "Auto-Start"; v = "Enabled on Windows boot"; col = $cFg },
        @{ k = "Update";     v = "Re-run the same command anytime"; col = $cMuted }
    )

    $sb = New-Object System.Text.StringBuilder
    $r = $StartRow
    # Clear old card area smoothly in interactive mode
    if ($isInteractive) {
        for ($clr = 0; $clr -lt 11; $clr++) {
            [void]$sb.Append("$esc[$($StartRow + $clr);1H$esc[K")
        }
        [void]$sb.Append("$esc[$r;1H")
    }
    [void]$sb.Append($topLine)
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
    $r++

    $hdr = "  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m  " + "$esc[1m" + (Get-Rgb $cFg) + "ScreenAnnotator Installed" + "$esc[0m"
    if ($IsPreview) {
        $hdr = "  " + (Get-Rgb $cCyan) + $gDiamond + "$esc[0m  " + "$esc[1m" + (Get-Rgb $cFg) + "ScreenAnnotator Preview" + "$esc[0m"
    }
    if ($isInteractive) { [void]$sb.Append("$esc[$r;1H") }
    [void]$sb.Append((Format-CardLine -InnerContent $hdr -InnerWidth $innerW -MarginLeft $MarginLeft))
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
    $r++

    if ($isInteractive) { [void]$sb.Append("$esc[$r;1H") }
    [void]$sb.Append($midRule)
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
    $r++

    foreach ($item in $rows) {
        $kStr = $item.k.PadRight(11)
        $vStr = $item.v
        $maxV = $innerW - 18
        if ($vStr.Length -gt $maxV) {
            $vStr = "..." + $vStr.Substring($vStr.Length - ($maxV - 3))
        }
        $content = "  " + (Get-Rgb $cMuted) + $kStr + "$esc[0m  " + (Get-Rgb $item.col) + $vStr + "$esc[0m"
        if ($isInteractive) { [void]$sb.Append("$esc[$r;1H") }
        [void]$sb.Append((Format-CardLine -InnerContent $content -InnerWidth $innerW -MarginLeft $MarginLeft))
        if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
        $r++
    }

    if ($isInteractive) { [void]$sb.Append("$esc[$r;1H") }
    [void]$sb.Append($midRule)
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
    $r++

    $footerText = "  " + (Get-Rgb $cIce) + "ScreenAnnotator" + "$esc[0m  " + (Get-Rgb $cBorder) + "|" + "$esc[0m  " + (Get-Rgb $cMuted) + "Crafted by " + "$esc[0m" + "$esc[1m" + (Get-Rgb $cCyan) + "Ritik Mishra" + "$esc[0m"
    if ($isInteractive) { [void]$sb.Append("$esc[$r;1H") }
    [void]$sb.Append((Format-CardLine -InnerContent $footerText -InnerWidth $innerW -MarginLeft $MarginLeft))
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
    $r++

    if ($isInteractive) { [void]$sb.Append("$esc[$r;1H") }
    [void]$sb.Append($botLine)
    [void]$sb.Append("`n`n")
    [Console]::Write($sb.ToString())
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

# --- Main Installer Execution ---
$AppDir = Join-Path $env:LOCALAPPDATA "ScreenAnnotator"
$TempRoot = Join-Path $env:TEMP ("ScreenAnnotator_dl_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))

try {
    $termW = Get-TermWidth
    $cardW = if ($termW -ge 84) { 70 } else { [Math]::Max(48, $termW - 4) }
    $marginL = if ($termW -ge 84) { [Math]::Max(2, [int][Math]::Floor(([Math]::Min(92, $termW) - $cardW) / 2.0)) } else { 2 }

    $cardStartRow = Show-CinematicIntro -TermWidth $termW

    $steps = @(
        [PSCustomObject]@{ Label = "Check Python 3.12 runtime";          State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Download ScreenAnnotator archive";   State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Sync files to LocalAppData";         State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Create .venv & install packages";    State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Configure Auto-Start & launch";      State = "pending"; Elapsed = 0.0 }
    )

    if ($PreviewOnly) {
        $pct = 0.0
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 0 -FromPct $pct -ToPct 20.0 -MinDurationMs 360 -PollDone { $true }
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 1 -FromPct $pct -ToPct 42.0 -MinDurationMs 420 -PollDone { $true }
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 2 -FromPct $pct -ToPct 64.0 -MinDurationMs 340 -PollDone { $true }
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 3 -FromPct $pct -ToPct 88.0 -MinDurationMs 480 -PollDone { $true }
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 4 -FromPct $pct -ToPct 100.0 -MinDurationMs 340 -PollDone { $true }
        Show-CompletionCard -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -AppDir $AppDir -IsPreview
        exit 0
    }

    $pct = 0.0

    # [1/5] Check Python 3.12 runtime (auto-install via winget if missing)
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
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 0 -FromPct $pct -ToPct 20.0 -PollDone { $wgProc.HasExited }
        if ($wgProc.ExitCode -ne 0) {
            throw "winget Python install failed (exit $($wgProc.ExitCode))."
        }
        $machinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
        $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
        $env:PATH = "$machinePath;$userPath"
        $pyExe = Find-RealPython
        if (-not $pyExe) {
            throw "Python 3.12 was installed but python.exe could not be located. Restart terminal and re-run."
        }
    } else {
        $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 0 -FromPct $pct -ToPct 20.0 -MinDurationMs 220 -PollDone { $true }
    }

    # [2/5] Download ScreenAnnotator archive (async WebClient)
    New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
    $zipUrl = "https://github.com/$Repo/archive/refs/heads/$Branch.zip"
    $zipPath = Join-Path $TempRoot "repo.zip"
    $wc = New-Object System.Net.WebClient
    $wc.Headers.Add("User-Agent", "ScreenAnnotator-Installer/1.0")
    $dlTask = $wc.DownloadFileTaskAsync($zipUrl, $zipPath)
    $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 1 -FromPct $pct -ToPct 42.0 -PollDone { $dlTask.IsCompleted }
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

    # [3/5] Sync files safely to %LOCALAPPDATA%\ScreenAnnotator
    $syncJob = Start-Job -ScriptBlock {
        param($srcRoot, $targetDir)
        try {
            $procs = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" -ErrorAction SilentlyContinue
            foreach ($p in $procs) {
                if ($p.CommandLine -and ($p.CommandLine -like "*ScreenAnnotator*main.pyw*")) {
                    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
                }
            }
            Start-Sleep -Milliseconds 300
        } catch {}

        New-Item -ItemType Directory -Path $targetDir, (Join-Path $targetDir "favicons"), (Join-Path $targetDir "Captures") -Force | Out-Null
        $runtimeFiles = @("main.pyw", "overlay.py", "tools.py", "shapes.py", "toolbar.py", "storage.py", "setup_autostart.py", "requirements.txt")
        foreach ($rf in $runtimeFiles) {
            $s = Join-Path $srcRoot $rf
            if (Test-Path $s) {
                Copy-Item -Path $s -Destination (Join-Path $targetDir $rf) -Force
            }
        }
        $targetCfg = Join-Path $targetDir "config.json"
        $srcCfg = Join-Path $srcRoot "config.json"
        if (-not (Test-Path $targetCfg) -and (Test-Path $srcCfg)) {
            Copy-Item -Path $srcCfg -Destination $targetCfg -Force
        }
        $srcFavDir = Join-Path $srcRoot "favicons"
        if (Test-Path $srcFavDir) {
            Get-ChildItem -Path $srcFavDir -File | ForEach-Object {
                Copy-Item -Path $_.FullName -Destination (Join-Path $targetDir ("favicons\" + $_.Name)) -Force
            }
        }
    } -ArgumentList $repoRoot.FullName, $AppDir

    $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 2 -FromPct $pct -ToPct 64.0 -PollDone { $syncJob.State -ne "Running" }
    Receive-Job $syncJob -ErrorAction Stop | Out-Null
    Remove-Job $syncJob -Force -ErrorAction SilentlyContinue

    # [4/5] Create isolated .venv & install dependencies asynchronously
    $venvDir = Join-Path $AppDir ".venv"
    $venvPy = Join-Path $venvDir "Scripts\python.exe"
    $venvPyW = Join-Path $venvDir "Scripts\pythonw.exe"
    $pipOut = Join-Path $TempRoot "pip_out.log"
    $pipErr = Join-Path $TempRoot "pip_err.log"
    $reqPath = Join-Path $AppDir "requirements.txt"

    $pipJob = Start-Job -ScriptBlock {
        param($sysPy, $vDir, $vPy, $rPath, $pOut, $pErr)
        if (-not (Test-Path $vPy)) {
            $vp = Start-Process -FilePath $sysPy -ArgumentList "-m venv `"$vDir`"" -PassThru -NoNewWindow -Wait -RedirectStandardOutput $pOut -RedirectStandardError $pErr
            if ($vp.ExitCode -ne 0) { throw "Failed to create virtual environment." }
        }
        $p1 = Start-Process -FilePath $vPy -ArgumentList "-m pip install --upgrade pip --quiet" -PassThru -NoNewWindow -Wait -RedirectStandardOutput $pOut -RedirectStandardError $pErr
        if ($p1.ExitCode -ne 0) { throw "pip upgrade failed (exit $($p1.ExitCode))." }
        $p2 = Start-Process -FilePath $vPy -ArgumentList "-m pip install -r `"$rPath`" --quiet" -PassThru -NoNewWindow -Wait -RedirectStandardOutput $pOut -RedirectStandardError $pErr
        if ($p2.ExitCode -ne 0) { throw "pip install failed (exit $($p2.ExitCode))." }
    } -ArgumentList $pyExe, $venvDir, $venvPy, $reqPath, $pipOut, $pipErr

    $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 3 -FromPct $pct -ToPct 88.0 -PollDone { $pipJob.State -ne "Running" }
    try {
        Receive-Job $pipJob -ErrorAction Stop | Out-Null
    } catch {
        Write-Host ""
        Write-Host "  $(Get-Rgb $cRose)$gCross Dependency install failed:$esc[0m"
        if (Test-Path $pipErr) {
            Get-Content $pipErr -Tail 15 | ForEach-Object { Write-Host "    $_" }
        }
        throw
    } finally {
        Remove-Job $pipJob -Force -ErrorAction SilentlyContinue
    }

    # [5/5] Configure Windows Auto-Start & launch silently in System Tray
    $launchProc = Start-Process -FilePath $venvPy -ArgumentList "`"$(Join-Path $AppDir 'setup_autostart.py')`"" -PassThru -NoNewWindow
    $pct = Invoke-StepAnimation -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 4 -FromPct $pct -ToPct 100.0 -MinDurationMs 260 -PollDone { $launchProc.HasExited }
    if ($launchProc.ExitCode -ne 0) {
        throw "setup_autostart.py failed (exit $($launchProc.ExitCode))."
    }
    if (-not (Test-Path $venvPyW)) {
        throw "Expected pythonw.exe at $venvPyW was not found."
    }
    Start-Process -FilePath $venvPyW -ArgumentList "`"$(Join-Path $AppDir 'main.pyw')`"" -WorkingDirectory $AppDir

    Show-CompletionCard -StartRow $cardStartRow -CardWidth $cardW -MarginLeft $marginL -AppDir $AppDir
}
catch {
    Write-Host ""
    Write-Host "  $(Get-Rgb $cRose)$gCross Installation failed: $($_.Exception.Message)$esc[0m"
    Write-Host ""
    exit 1
}
finally {
    if ($isInteractive) {
        [Console]::Write("$esc[0m$esc[?25h")
    } else {
        Write-Host "$esc[0m" -NoNewline
    }
    if (Test-Path $TempRoot) {
        Remove-Item -Path $TempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
