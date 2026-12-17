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

# --- Terminal Encoding, TrueColor VT100 Mode & Safe Cursor Management ---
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
public static class SaVtStudio {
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
        if (-not ("SaVtStudio" -as [type])) {
            Add-Type -TypeDefinition $vtCode -ErrorAction SilentlyContinue | Out-Null
        }
        [SaVtStudio]::Enable()
    } catch {}
}

# --- Reliable Geometric Unicode Glyphs (hex-constructed, zero mojibake) ---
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
$gSqOn    = [char]0x25AA
$gSqOff   = [char]0x25AB
$gCircle  = [char]0x25CB
$gDot     = [char]0x00B7
$gCheck   = [char]0x2713
$gCross   = [char]0x2715
$gDiamond = [char]0x25C6

# --- Luxury Editorial Palette (Obsidian / Titanium / Platinum + Champagne Gold) ---
$cBorder   = @(52, 56, 65)     # Card borders / quiet dividers
$cTrack    = @(74, 79, 89)     # Unfilled track / pending steps
$cGraphite = @(96, 102, 114)   # Wordmark base graphite
$cMuted    = @(148, 154, 165)  # Muted labels / metadata
$cPlatinum = @(226, 229, 235)  # Liquid Platinum
$cFg       = @(244, 244, 246)  # Crisp primary foreground
$cWhite    = @(255, 255, 255)  # Pure White specular core
$cGold     = @(230, 201, 143)  # Warm Champagne Gold micro-accent
$cEmerald  = @(74, 222, 128)   # Soft Emerald completed
$cAmber    = @(251, 191, 36)   # Amber warning
$cRose     = @(251, 113, 133)  # Soft Rose error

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
    return ($Text -replace "$esc\[[0-9;?]*[ -/]*[@-~]", "").Length
}

function Get-TermSize {
    $w = 96; $h = 28
    try {
        if ([Console]::WindowWidth -gt 20) { $w = [Console]::WindowWidth }
        if ([Console]::WindowHeight -gt 12) { $h = [Console]::WindowHeight }
    } catch {}
    return @{ W = $w; H = $h }
}

function Build-RitikWordmark {
    # Crisp 4-row half-block bitmap for "RITIK MISHRA" (68 cols)
    $glyphs = @{
        "R" = @("11110", "10001", "10001", "11110", "10100", "10010", "10001", "10001")
        "I" = @("11111", "00100", "00100", "00100", "00100", "00100", "00100", "11111")
        "T" = @("11111", "00100", "00100", "00100", "00100", "00100", "00100", "00100")
        "K" = @("10001", "10010", "10100", "11000", "10100", "10010", "10001", "10001")
        "M" = @("10001", "11011", "10101", "10101", "10001", "10001", "10001", "10001")
        "S" = @("01111", "10000", "10000", "01110", "00001", "00001", "00001", "11110")
        "H" = @("10001", "10001", "10001", "11111", "10001", "10001", "10001", "10001")
        "A" = @("01110", "10001", "10001", "11111", "10001", "10001", "10001", "10001")
        " " = @("    ",  "    ",  "    ",  "    ",  "    ",  "    ",  "    ",  "    ")
    }
    $word = "RITIK MISHRA"
    $out = @("", "", "", "")
    for ($idx = 0; $idx -lt $word.Length; $idx++) {
        $ch = [string]$word[$idx]
        $g = $glyphs[$ch]
        $gw = $g[0].Length
        for ($r = 0; $r -lt 4; $r++) {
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

function Emit-RleWordmarkLine {
    param(
        [string]$Line,
        [int]$RowIdx,
        [int]$TotalRows,
        [double]$FadeT,
        [double]$WavePos,
        [int]$PadLeft
    )
    $sb = New-Object System.Text.StringBuilder
    if ($PadLeft -gt 0) { [void]$sb.Append((" " * $PadLeft)) }
    $len = [Math]::Max(1, $Line.Length)
    $lastKey = ""

    for ($i = 0; $i -lt $Line.Length; $i++) {
        $ch = $Line[$i]
        if ($ch -eq ' ') {
            [void]$sb.Append(' ')
            continue
        }
        $diagBase = (($i / [double]$len) * 0.72) + (($RowIdx / [double][Math]::Max(1, $TotalRows - 1)) * 0.28)
        $settled = Get-LerpRgb -A $cWhite -B $cPlatinum -T $diagBase
        $rgb = Get-LerpRgb -A $cGraphite -B $settled -T $FadeT

        if ($WavePos -ge -12.0) {
            $diagCoord = $i - ($RowIdx * 3.5)
            $delta = $diagCoord - $WavePos
            $dist = [Math]::Abs($delta)
            if ($delta -gt 0.0 -and $delta -lt 4.5) {
                # Delicate Champagne Gold leading edge
                $goldT = (1.0 - ($delta / 4.5)) * 0.85
                $rgb = Get-LerpRgb -A $rgb -B $cGold -T $goldT
            } elseif ($dist -lt 7.0) {
                $beamT = 1.0 - ($dist / 7.0)
                $beamT = $beamT * $beamT
                $rgb = Get-LerpRgb -A $rgb -B $cWhite -T $beamT
            }
        }

        $key = "$($rgb[0]);$($rgb[1]);$($rgb[2])"
        if ($key -ne $lastKey) {
            [void]$sb.Append("$esc[38;2;${key}m")
            $lastKey = $key
        }
        [void]$sb.Append($ch)
    }
    if ($lastKey -ne "") { [void]$sb.Append("$esc[0m") }
    return $sb.ToString()
}

function Build-Act1Frames {
    param([int]$TermW, [int]$TermH)
    $useWide = ($TermW -ge 78)
    $logo = if ($useWide) { Build-RitikWordmark } else { @("R I T I K   M I S H R A") }
    $logoW = $logo[0].Length
    $padLeft = [Math]::Max(2, [int][Math]::Floor(($TermW - $logoW) / 2.0))

    $totalBlockH = $logo.Count + 6
    $topRow = [Math]::Max(2, [int][Math]::Floor(($TermH - $totalBlockH) / 2.0))
    $hairRow = $topRow
    $logoStartRow = $topRow + 2
    $presentsRow = $logoStartRow + $logo.Count + 1
    $appRow = $presentsRow + 1

    $presentsText = "P  R  E  S  E  N  T  S"
    $appText = "S C R E E N   A N N O T A T O R   $gDot   v 1 . 0"
    $presPad = (" " * [Math]::Max(0, [int][Math]::Floor(($TermW - $presentsText.Length) / 2.0)))
    $appPad  = (" " * [Math]::Max(0, [int][Math]::Floor(($TermW - $appText.Length) / 2.0)))

    $maxRuleW = [Math]::Min(68, $TermW - 6)
    $frames = New-Object System.Collections.Generic.List[string]

    # Phase 1: Expanding hairline from center (12 frames)
    for ($f = 1; $f -le 12; $f++) {
        $curW = [int][Math]::Max(2, [Math]::Round(($f / 12.0) * $maxRuleW))
        $rulePad = (" " * [Math]::Max(0, [int][Math]::Floor(($TermW - $curW) / 2.0)))
        $rsb = New-Object System.Text.StringBuilder
        [void]$rsb.Append("$esc[$hairRow;1H$rulePad")
        $lastK = ""
        for ($c = 0; $c -lt $curW; $c++) {
            $edgeDist = [Math]::Abs(($c / [double][Math]::Max(1, $curW - 1)) - 0.5) * 2.0
            $rgb = Get-LerpRgb -A $cBorder -B $cGold -T ($edgeDist * $edgeDist)
            $k = "$($rgb[0]);$($rgb[1]);$($rgb[2])"
            if ($k -ne $lastK) { [void]$rsb.Append("$esc[38;2;${k}m"); $lastK = $k }
            [void]$rsb.Append($gLightH)
        }
        [void]$rsb.Append("$esc[0m$esc[K")
        $frames.Add($rsb.ToString())
    }

    # Phase 2: Wordmark unfold / graphite -> platinum fade-in (10 frames)
    for ($f = 1; $f -le 10; $f++) {
        $fadeT = $f / 10.0
        $sb = New-Object System.Text.StringBuilder
        for ($r = 0; $r -lt $logo.Count; $r++) {
            [void]$sb.Append("$esc[$($logoStartRow + $r);1H")
            [void]$sb.Append((Emit-RleWordmarkLine -Line $logo[$r] -RowIdx $r -TotalRows $logo.Count -FadeT $fadeT -WavePos -100.0 -PadLeft $padLeft))
            [void]$sb.Append("$esc[K")
        }
        $frames.Add($sb.ToString())
    }

    # Phase 3: Diagonal specular light sheen across wordmark (24 frames)
    for ($f = 0; $f -le 24; $f++) {
        $wavePos = if ($f -eq 24) { -100.0 } else { -8.0 + ($f / 24.0) * ($logoW + 22.0) }
        $sb = New-Object System.Text.StringBuilder
        for ($r = 0; $r -lt $logo.Count; $r++) {
            [void]$sb.Append("$esc[$($logoStartRow + $r);1H")
            [void]$sb.Append((Emit-RleWordmarkLine -Line $logo[$r] -RowIdx $r -TotalRows $logo.Count -FadeT 1.0 -WavePos $wavePos -PadLeft $padLeft))
            [void]$sb.Append("$esc[K")
        }
        $frames.Add($sb.ToString())
    }

    # Phase 4: Fade in PRESENTS + SCREEN ANNOTATOR · v1.0 (8 frames)
    for ($f = 1; $f -le 8; $f++) {
        $t = $f / 8.0
        $pRgb = Get-LerpRgb -A $cBorder -B $cGold -T $t
        $aRgb = Get-LerpRgb -A $cGraphite -B $cFg -T $t
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.Append("$esc[$presentsRow;1H$presPad$(Get-Rgb $pRgb)$presentsText$esc[0m$esc[K")
        [void]$sb.Append("$esc[$appRow;1H$appPad$esc[1m$(Get-Rgb $aRgb)$appText$esc[0m$esc[K")
        $frames.Add($sb.ToString())
    }

    return @{
        Frames    = $frames.ToArray()
        LogoLines = $logo
        TopRow    = $topRow
        AppRow    = $appRow
    }
}

function Format-CardLine {
    param([string]$InnerContent, [int]$InnerWidth, [int]$MarginLeft)
    $vis = Get-VisibleLength $InnerContent
    $pad = [Math]::Max(0, $InnerWidth - $vis)
    $bCol = Get-Rgb $cBorder
    return (" " * $MarginLeft) + $bCol + $gVert + "$esc[0m" + $InnerContent + (" " * $pad) + $bCol + $gVert + "$esc[0m"
}

function Format-ProgressBarInner {
    param([int]$InnerWidth, [double]$DisplayPct, [int]$FrameIdx)
    $barW = $InnerWidth - 11
    $pctClamped = [Math]::Max(0.0, [Math]::Min(100.0, $DisplayPct))
    $filledCols = [int][Math]::Round(($pctClamped / 100.0) * $barW)
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append("  ")
    $lastK = ""
    for ($b = 0; $b -lt $barW; $b++) {
        if ($b -lt $filledCols) {
            $t = $b / [double][Math]::Max(1, $filledCols - 1)
            if ($b -ge ($filledCols - 2) -and $filledCols -gt 2 -and $pctClamped -lt 100.0) {
                $rgb = $cGold
            } else {
                $rgb = Get-LerpRgb -A $cGraphite -B $cPlatinum -T $t
            }
            $k = "$($rgb[0]);$($rgb[1]);$($rgb[2])"
            if ($k -ne $lastK) { [void]$sb.Append("$esc[38;2;${k}m"); $lastK = $k }
            [void]$sb.Append($gHeavyH)
        } else {
            $k = "$($cTrack[0]);$($cTrack[1]);$($cTrack[2])"
            if ($k -ne $lastK) { [void]$sb.Append("$esc[38;2;${k}m"); $lastK = $k }
            [void]$sb.Append($gLightH)
        }
    }
    $pctText = ("{0,4}%" -f [int][Math]::Round($pctClamped))
    [void]$sb.Append("$esc[0m  " + (Get-Rgb $cGold) + $pctText + "$esc[0m  ")
    return $sb.ToString()
}

function Format-StepRowInner {
    param([object]$Step, [int]$InnerWidth, [int]$FrameIdx)
    $orbPattern = @(0, 1, 2, 1)
    $orbPos = $orbPattern[$FrameIdx % $orbPattern.Count]
    $status = $Step.State
    $label = $Step.Label
    $dur = $Step.Elapsed

    if ($status -eq "done") {
        $prefix = "  " + (Get-Rgb $cEmerald) + $gCheck + "$esc[0m   "
        $lblCol = Get-Rgb $cFg
        $rightStr = (Get-Rgb $cMuted) + ("{0,5:N1}s" -f $dur) + "$esc[0m"
    } elseif ($status -eq "active") {
        $orbSb = New-Object System.Text.StringBuilder
        [void]$orbSb.Append("  ")
        for ($o = 0; $o -lt 3; $o++) {
            if ($o -eq $orbPos) {
                [void]$orbSb.Append((Get-Rgb $cGold) + $gSqOn + "$esc[0m")
            } else {
                [void]$orbSb.Append((Get-Rgb $cTrack) + $gSqOff + "$esc[0m")
            }
        }
        [void]$orbSb.Append(" ")
        $prefix = $orbSb.ToString()
        $lblCol = "$esc[1m" + (Get-Rgb $cWhite)
        $rightStr = (Get-Rgb $cGold) + ("{0,5:N1}s" -f $dur) + "$esc[0m"
    } else {
        $prefix = "  " + (Get-Rgb $cTrack) + $gCircle + "$esc[0m   "
        $lblCol = Get-Rgb $cTrack
        $rightStr = (Get-Rgb $cTrack) + "  --  " + "$esc[0m"
    }

    $maxLbl = $InnerWidth - 18
    if ($label.Length -gt $maxLbl) { $label = $label.Substring(0, $maxLbl - 3) + "..." }
    $leftPart = $prefix + $lblCol + $label + "$esc[0m"
    $gapLen = [Math]::Max(1, $InnerWidth - (Get-VisibleLength $leftPart) - (Get-VisibleLength $rightStr) - 2)
    return $leftPart + (" " * $gapLen) + $rightStr + "  "
}

function Show-Act2StaticShell {
    param([int]$TermW, [int]$CardWidth, [int]$MarginLeft, [object[]]$Steps)
    $innerW = $CardWidth - 2
    $bCol = Get-Rgb $cBorder
    $topLine = (" " * $MarginLeft) + $bCol + $gTL + (([string]$gLightH) * $innerW) + $gTR + "$esc[0m"
    $midRule = (" " * $MarginLeft) + $bCol + $gVert + (([string]$gLightH) * $innerW) + $gVert + "$esc[0m"
    $botLine = (" " * $MarginLeft) + $bCol + $gBL + (([string]$gLightH) * $innerW) + $gBR + "$esc[0m"

    # Prominent Brand Header spanning exact card width (NO squished 80-char ASCII logo)
    $hdrLeft  = (Get-Rgb $cGold) + $gDiamond + "$esc[0m  $esc[1m" + (Get-Rgb $cWhite) + "S C R E E N   A N N O T A T O R" + "$esc[0m  " + (Get-Rgb $cMuted) + "v1.0" + "$esc[0m"
    $hdrRight = (Get-Rgb $cMuted) + "by " + "$esc[1m" + (Get-Rgb $cWhite) + "RITIK MISHRA" + "$esc[0m " + (Get-Rgb $cGold) + $gDot + "$esc[0m"
    $hdrGap = [Math]::Max(2, $CardWidth - (Get-VisibleLength $hdrLeft) - (Get-VisibleLength $hdrRight))
    $hdrLine = (" " * $MarginLeft) + $hdrLeft + (" " * $hdrGap) + $hdrRight

    $sb = New-Object System.Text.StringBuilder
    if ($isInteractive) {
        # Clean vertical wipe
        [void]$sb.Append("$esc[2J$esc[2;1H")
    } else {
        [void]$sb.AppendLine("")
    }
    [void]$sb.Append($hdrLine)
    if ($isInteractive) { [void]$sb.Append("$esc[K`n`n") } else { [void]$sb.AppendLine(""); [void]$sb.AppendLine("") }

    $cardTopRow = 4
    [void]$sb.Append($topLine)
    if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }

    for ($i = 0; $i -lt $Steps.Count; $i++) {
        $inner = Format-StepRowInner -Step $Steps[$i] -InnerWidth $innerW -FrameIdx 0
        [void]$sb.Append((Format-CardLine -InnerContent $inner -InnerWidth $innerW -MarginLeft $MarginLeft))
        if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }
    }

    [void]$sb.Append($midRule)
    if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }

    $barInner = Format-ProgressBarInner -InnerWidth $innerW -DisplayPct 0.0 -FrameIdx 0
    [void]$sb.Append((Format-CardLine -InnerContent $barInner -InnerWidth $innerW -MarginLeft $MarginLeft))
    if ($isInteractive) { [void]$sb.Append("$esc[K`n") } else { [void]$sb.AppendLine("") }

    [void]$sb.Append($botLine)
    if ($isInteractive) { [void]$sb.Append("$esc[K") } else { [void]$sb.AppendLine("") }

    [Console]::Write($sb.ToString())
    return @{
        FirstStepRow = $cardTopRow + 1
        BarRow       = $cardTopRow + 1 + $Steps.Count + 1
        CardTopRow   = $cardTopRow
    }
}

function Invoke-DirtyStep {
    param(
        [hashtable]$Layout,
        [int]$CardWidth,
        [int]$MarginLeft,
        [object[]]$Steps,
        [int]$StepIdx,
        [double]$FromPct,
        [double]$ToPct,
        [scriptblock]$PollDone,
        [int]$MinDurationMs = 260
    )
    $innerW = $CardWidth - 2
    $Steps[$StepIdx].State = "active"
    $stepSw = [System.Diagnostics.Stopwatch]::StartNew()
    $dispPct = $FromPct
    $frame = 0
    $stepRow = $Layout.FirstStepRow + $StepIdx
    $barRow  = $Layout.BarRow

    if (-not $isInteractive) {
        while (-not (& $PollDone)) { Start-Sleep -Milliseconds 50 }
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
            $dispPct = $dispPct + ($ToPct - $dispPct) * 0.45
            if ([Math]::Abs($ToPct - $dispPct) -lt 0.6) {
                $dispPct = $ToPct
                $Steps[$StepIdx].State = "done"
                $sb = New-Object System.Text.StringBuilder
                $sInner = Format-StepRowInner -Step $Steps[$StepIdx] -InnerWidth $innerW -FrameIdx $frame
                $bInner = Format-ProgressBarInner -InnerWidth $innerW -DisplayPct $dispPct -FrameIdx $frame
                [void]$sb.Append("$esc[$stepRow;1H" + (Format-CardLine -InnerContent $sInner -InnerWidth $innerW -MarginLeft $MarginLeft))
                [void]$sb.Append("$esc[$barRow;1H"  + (Format-CardLine -InnerContent $bInner -InnerWidth $innerW -MarginLeft $MarginLeft))
                [Console]::Write($sb.ToString())
                break
            }
        } else {
            $target = $ToPct - 2.0
            $dispPct = $dispPct + ($target - $dispPct) * 0.09
        }

        # Dirty-region update: ONLY active step row + progress bar row
        $sb = New-Object System.Text.StringBuilder
        $sInner = Format-StepRowInner -Step $Steps[$StepIdx] -InnerWidth $innerW -FrameIdx $frame
        $bInner = Format-ProgressBarInner -InnerWidth $innerW -DisplayPct $dispPct -FrameIdx $frame
        [void]$sb.Append("$esc[$stepRow;1H" + (Format-CardLine -InnerContent $sInner -InnerWidth $innerW -MarginLeft $MarginLeft))
        [void]$sb.Append("$esc[$barRow;1H"  + (Format-CardLine -InnerContent $bInner -InnerWidth $innerW -MarginLeft $MarginLeft))
        [Console]::Write($sb.ToString())

        $frame++
        $sleepMs = 26 - ($stepSw.ElapsedMilliseconds - $frameStart)
        if ($sleepMs -gt 2) { Start-Sleep -Milliseconds ([int]$sleepMs) }
    }
    $stepSw.Stop()
    return $ToPct
}

function Show-CompletionCard {
    param(
        [int]$CardTopRow,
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
    $hdrTitle  = if ($IsPreview) { "Preview Complete" } else { "ScreenAnnotator is live" }
    $rows = @(
        @{ k = "Status";       v = $statusVal;                   col = $cEmerald },
        @{ k = "Install Path"; v = $AppDir;                      col = $cFg },
        @{ k = "Shortcut";     v = "Ctrl + Shift + A";           col = $cGold },
        @{ k = "Auto-Start";   v = "Enabled on Windows boot";    col = $cFg },
        @{ k = "Update";       v = "Re-run same command anytime"; col = $cMuted }
    )

    $sb = New-Object System.Text.StringBuilder
    if ($isInteractive) {
        for ($clr = 0; $clr -lt 11; $clr++) {
            [void]$sb.Append("$esc[$($CardTopRow + $clr);1H$esc[K")
        }
        [void]$sb.Append("$esc[$CardTopRow;1H")
    } else {
        [void]$sb.AppendLine("")
    }

    [void]$sb.Append($topLine)
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }

    $hdr = "  " + (Get-Rgb $cGold) + $gDiamond + "$esc[0m  $esc[1m" + (Get-Rgb $cWhite) + $hdrTitle + "$esc[0m"
    [void]$sb.Append((Format-CardLine -InnerContent $hdr -InnerWidth $innerW -MarginLeft $MarginLeft))
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }

    [void]$sb.Append($midRule)
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }

    foreach ($item in $rows) {
        $kStr = $item.k.PadRight(13)
        $vStr = $item.v
        $maxV = $innerW - 19
        if ($vStr.Length -gt $maxV) {
            $vStr = "..." + $vStr.Substring($vStr.Length - ($maxV - 3))
        }
        $content = "  " + (Get-Rgb $cMuted) + $kStr + "$esc[0m  " + (Get-Rgb $item.col) + $vStr + "$esc[0m"
        [void]$sb.Append((Format-CardLine -InnerContent $content -InnerWidth $innerW -MarginLeft $MarginLeft))
        if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }
    }

    [void]$sb.Append($midRule)
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }

    $footer = "  " + (Get-Rgb $cMuted) + "Crafted by  " + "$esc[0m$esc[1m" + (Get-Rgb $cWhite) + "R I T I K   M I S H R A" + "$esc[0m  " + (Get-Rgb $cGold) + $gDot + "$esc[0m"
    [void]$sb.Append((Format-CardLine -InnerContent $footer -InnerWidth $innerW -MarginLeft $MarginLeft))
    if ($isInteractive) { [void]$sb.Append("`n") } else { [void]$sb.AppendLine("") }

    [void]$sb.Append($botLine)
    [void]$sb.Append("`n`n")
    [Console]::Write($sb.ToString())
}

function Invoke-RunspaceTask {
    param([scriptblock]$Script, [object[]]$ArgumentList = @())
    $rs = [runspacefactory]::CreateRunspace()
    $rs.Open()
    $ps = [powershell]::Create()
    $ps.Runspace = $rs
    [void]$ps.AddScript($Script)
    foreach ($arg in $ArgumentList) {
        [void]$ps.AddArgument($arg)
    }
    $handle = $ps.BeginInvoke()
    return @{ Runspace = $rs; PowerShell = $ps; Handle = $handle }
}

function Complete-RunspaceTask {
    param($TaskObj)
    try {
        [void]$TaskObj.PowerShell.EndInvoke($TaskObj.Handle)
    } finally {
        $TaskObj.PowerShell.Dispose()
        $TaskObj.Runspace.Close()
        $TaskObj.Runspace.Dispose()
    }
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
    $ts = Get-TermSize
    $termW = $ts.W
    $termH = $ts.H
    $cardW = if ($termW -ge 78) { 70 } else { [Math]::Max(48, $termW - 4) }
    $marginL = if ($termW -ge 78) { [Math]::Max(2, [int][Math]::Floor(($termW - $cardW) / 2.0)) } else { 2 }
    if ($isInteractive -and $termW -ge 78) {
        $marginL = [Math]::Max(2, [int][Math]::Floor(([Math]::Min(92, $termW) - $cardW) / 2.0))
    }

    # --- ACT 1: Precompute & Play Signature Studio Intro ---
    $preSw = [System.Diagnostics.Stopwatch]::StartNew()
    $act1 = Build-Act1Frames -TermW $termW -TermH $termH
    $preSw.Stop()

    $frames = $act1.Frames
    $totalBytes = 0
    foreach ($fr in $frames) { $totalBytes += $fr.Length }
    $avgBytes = if ($frames.Count -gt 0) { [int][Math]::Round($totalBytes / $frames.Count) } else { 0 }

    $playSw = [System.Diagnostics.Stopwatch]::StartNew()
    if ($isInteractive) {
        [Console]::Write("$esc[2J$esc[H$esc[?25l")
        for ($i = 0; $i -lt $frames.Count; $i++) {
            $t0 = $playSw.ElapsedMilliseconds
            [Console]::Write($frames[$i])
            $wait = 24 - ($playSw.ElapsedMilliseconds - $t0)
            if ($wait -gt 2) { Start-Sleep -Milliseconds ([int]$wait) }
        }
        Start-Sleep -Milliseconds 650
    } else {
        # Non-interactive: emit final settled Act 1 frame cleanly
        $logo = $act1.LogoLines
        $logoW = $logo[0].Length
        $pL = [Math]::Max(2, [int][Math]::Floor(($termW - $logoW) / 2.0))
        $sbOut = New-Object System.Text.StringBuilder
        [void]$sbOut.AppendLine("")
        for ($r = 0; $r -lt $logo.Count; $r++) {
            [void]$sbOut.AppendLine((Emit-RleWordmarkLine -Line $logo[$r] -RowIdx $r -TotalRows $logo.Count -FadeT 1.0 -WavePos -100.0 -PadLeft $pL))
        }
        [void]$sbOut.AppendLine("")
        [void]$sbOut.AppendLine((" " * 20) + "P  R  E  S  E  N  T  S")
        [void]$sbOut.AppendLine((" " * 14) + "S C R E E N   A N N O T A T O R   $gDot   v 1 . 0")
        [Console]::Write($sbOut.ToString())
    }
    $playSw.Stop()

    # --- ACT 2: Clean Installer Workspace ---
    $steps = @(
        [PSCustomObject]@{ Label = "Check Python 3.12 runtime";          State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Download ScreenAnnotator archive";   State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Sync files to LocalAppData";         State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Create .venv & install packages";    State = "pending"; Elapsed = 0.0 },
        [PSCustomObject]@{ Label = "Configure Auto-Start & launch";      State = "pending"; Elapsed = 0.0 }
    )

    $layout = Show-Act2StaticShell -TermW $termW -CardWidth $cardW -MarginLeft $marginL -Steps $steps

    if ($PreviewOnly) {
        $pct = 0.0
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 0 -FromPct $pct -ToPct 20.0 -MinDurationMs 280 -PollDone { $true }
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 1 -FromPct $pct -ToPct 42.0 -MinDurationMs 340 -PollDone { $true }
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 2 -FromPct $pct -ToPct 64.0 -MinDurationMs 280 -PollDone { $true }
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 3 -FromPct $pct -ToPct 88.0 -MinDurationMs 380 -PollDone { $true }
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 4 -FromPct $pct -ToPct 100.0 -MinDurationMs 280 -PollDone { $true }
        Show-CompletionCard -CardTopRow $layout.CardTopRow -CardWidth $cardW -MarginLeft $marginL -AppDir $AppDir -IsPreview
        if ($env:SA_BENCHMARK -eq "1") {
            Write-Host "BENCHMARK: frames=$($frames.Count) precompute_ms=$($preSw.ElapsedMilliseconds) avg_bytes=$avgBytes playback_ms=$($playSw.ElapsedMilliseconds)"
        }
        exit 0
    }

    $pct = 0.0

    # [1/5] Check Python 3.12 runtime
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
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 0 -FromPct $pct -ToPct 20.0 -PollDone { $wgProc.HasExited }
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
        $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 0 -FromPct $pct -ToPct 20.0 -MinDurationMs 220 -PollDone { $true }
    }

    # [2/5] Download ScreenAnnotator archive (async WebClient)
    New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
    $zipUrl = "https://github.com/$Repo/archive/refs/heads/$Branch.zip"
    $zipPath = Join-Path $TempRoot "repo.zip"
    $wc = New-Object System.Net.WebClient
    $wc.Headers.Add("User-Agent", "ScreenAnnotator-Installer/1.0")
    $dlTask = $wc.DownloadFileTaskAsync($zipUrl, $zipPath)
    $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 1 -FromPct $pct -ToPct 42.0 -PollDone { $dlTask.IsCompleted }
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

    # [3/5] Sync files safely via in-process Runspace
    $syncTask = Invoke-RunspaceTask -ArgumentList @($repoRoot.FullName, $AppDir) -Script {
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
    }
    $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 2 -FromPct $pct -ToPct 64.0 -PollDone { $syncTask.Handle.IsCompleted }
    Complete-RunspaceTask $syncTask

    # [4/5] Create isolated .venv & install dependencies via in-process Runspace
    $venvDir = Join-Path $AppDir ".venv"
    $venvPy = Join-Path $venvDir "Scripts\python.exe"
    $venvPyW = Join-Path $venvDir "Scripts\pythonw.exe"
    $pipOut = Join-Path $TempRoot "pip_out.log"
    $pipErr = Join-Path $TempRoot "pip_err.log"
    $reqPath = Join-Path $AppDir "requirements.txt"

    $pipTask = Invoke-RunspaceTask -ArgumentList @($pyExe, $venvDir, $venvPy, $reqPath, $pipOut, $pipErr) -Script {
        param($sysPy, $vDir, $vPy, $rPath, $pOut, $pErr)
        if (-not (Test-Path $vPy)) {
            $vp = Start-Process -FilePath $sysPy -ArgumentList "-m venv `"$vDir`"" -PassThru -NoNewWindow -Wait -RedirectStandardOutput $pOut -RedirectStandardError $pErr
            if ($vp.ExitCode -ne 0) { throw "Failed to create virtual environment." }
        }
        $p1 = Start-Process -FilePath $vPy -ArgumentList "-m pip install --upgrade pip --quiet" -PassThru -NoNewWindow -Wait -RedirectStandardOutput $pOut -RedirectStandardError $pErr
        if ($p1.ExitCode -ne 0) { throw "pip upgrade failed (exit $($p1.ExitCode))." }
        $p2 = Start-Process -FilePath $vPy -ArgumentList "-m pip install -r `"$rPath`" --quiet" -PassThru -NoNewWindow -Wait -RedirectStandardOutput $pOut -RedirectStandardError $pErr
        if ($p2.ExitCode -ne 0) { throw "pip install failed (exit $($p2.ExitCode))." }
    }
    $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 3 -FromPct $pct -ToPct 88.0 -PollDone { $pipTask.Handle.IsCompleted }
    try {
        Complete-RunspaceTask $pipTask
    } catch {
        Write-Host ""
        Write-Host "  $(Get-Rgb $cRose)$gCross Dependency install failed:$esc[0m"
        if (Test-Path $pipErr) {
            Get-Content $pipErr -Tail 15 | ForEach-Object { Write-Host "    $_" }
        }
        throw
    }

    # [5/5] Configure Windows Auto-Start & launch silently in System Tray
    $launchProc = Start-Process -FilePath $venvPy -ArgumentList "`"$(Join-Path $AppDir 'setup_autostart.py')`"" -PassThru -NoNewWindow
    $pct = Invoke-DirtyStep -Layout $layout -CardWidth $cardW -MarginLeft $marginL -Steps $steps -StepIdx 4 -FromPct $pct -ToPct 100.0 -MinDurationMs 240 -PollDone { $launchProc.HasExited }
    if ($launchProc.ExitCode -ne 0) {
        throw "setup_autostart.py failed (exit $($launchProc.ExitCode))."
    }
    if (-not (Test-Path $venvPyW)) {
        throw "Expected pythonw.exe at $venvPyW was not found."
    }
    Start-Process -FilePath $venvPyW -ArgumentList "`"$(Join-Path $AppDir 'main.pyw')`"" -WorkingDirectory $AppDir

    Show-CompletionCard -CardTopRow $layout.CardTopRow -CardWidth $cardW -MarginLeft $marginL -AppDir $AppDir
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
