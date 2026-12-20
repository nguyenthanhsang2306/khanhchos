param(
    [string]$Port = "",
    [int]$Baud = 115200,
    [string]$DataDir = "",
    [string]$OutDir = "",
    [switch]$AnalyzeOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($DataDir)) {
    $DataDir = Split-Path -Parent $PSScriptRoot
}
if ([string]::IsNullOrWhiteSpace($OutDir)) {
    $OutDir = Join-Path $DataDir "plots"
}

$PyScript = Join-Path $PSScriptRoot "analyze_experiments.py"
$MainHeader = "t_ms,raw_cm,med_cm,ema_cm,v_target_V,v_op1_V,v_op2_V,sw_alarm,hw_alarm,valid,mode"
$StepHeader = "t_ms,v_target_V,v_op1_V,v_op2_V"

function Parse-InvDouble {
    param([string]$Text)
    $outVal = 0.0
    if ([string]::IsNullOrWhiteSpace($Text)) {
        return $null
    }
    if ([double]::TryParse($Text.Trim(), [System.Globalization.NumberStyles]::Float, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$outVal)) {
        if (-not [double]::IsNaN($outVal) -and -not [double]::IsInfinity($outVal)) {
            return $outVal
        }
    }
    return $null
}

function Compute-SampleStats {
    param([double[]]$Values)
    $n = $Values.Count
    if ($n -eq 0) {
        return @{ Count = 0; Mean = 0.0; Std = 0.0; Min = 0.0; Max = 0.0 }
    }
    $sum = 0.0
    $minV = $Values[0]
    $maxV = $Values[0]
    foreach ($v in $Values) {
        $sum += $v
        if ($v -lt $minV) { $minV = $v }
        if ($v -gt $maxV) { $maxV = $v }
    }
    $meanV = $sum / $n
    $stdV = 0.0
    if ($n -gt 1) {
        $sqSum = 0.0
        foreach ($v in $Values) {
            $d = $v - $meanV
            $sqSum += ($d * $d)
        }
        $stdV = [math]::Sqrt($sqSum / ($n - 1))
    }
    return @{ Count = $n; Mean = $meanV; Std = $stdV; Min = $minV; Max = $maxV }
}

function Backup-ExistingFile {
    param(
        [string]$DataRoot,
        [string]$TargetPath,
        [string]$BackupStamp = ""
    )
    if (-not (Test-Path $TargetPath)) {
        return $true
    }
    try {
        $fullRoot = [System.IO.Path]::GetFullPath($DataRoot).TrimEnd('\', '/')
        $fullTarget = [System.IO.Path]::GetFullPath($TargetPath)
        if ($fullTarget.StartsWith($fullRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            $relPath = $fullTarget.Substring($fullRoot.Length).TrimStart('\', '/')
        } else {
            $relPath = Split-Path -Leaf $fullTarget
        }
        $stamp = if ([string]::IsNullOrWhiteSpace($BackupStamp)) { Get-Date -Format "yyyyMMdd_HHmmss_fff" } else { $BackupStamp }
        $backupDest = Join-Path (Join-Path (Join-Path $fullRoot "backup_csv") $stamp) $relPath
        $backupParent = Split-Path -Parent $backupDest
        if (-not [string]::IsNullOrWhiteSpace($backupParent) -and -not (Test-Path $backupParent)) {
            New-Item -ItemType Directory -Path $backupParent -Force | Out-Null
        }
        Copy-Item -Path $fullTarget -Destination $backupDest -Force
        if (-not (Test-Path $backupDest)) {
            throw "Khong thay file backup sau khi copy."
        }
        Write-Host ("  [Backup] Da sao luu file cu -> {0}" -f $backupDest) -ForegroundColor DarkGray
        return $true
    } catch {
        Write-Host ("LOI BACKUP: Khong sao luu duoc {0} ({1}). Huy ghi de de bao ve du lieu cu!" -f $TargetPath, $_.Exception.Message) -ForegroundColor Red
        return $false
    }
}

function Save-LinesAtomic {
    param(
        [string]$TargetPath,
        [System.Collections.Generic.List[string]]$Lines
    )
    $parent = Split-Path -Parent $TargetPath
    if (-not [string]::IsNullOrWhiteSpace($parent) -and -not (Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $tmpPath = $TargetPath + ".tmp"
    Set-Content -Path $tmpPath -Value $Lines -Encoding ASCII
    if (-not (Test-Path $tmpPath)) {
        throw "Khong ghi duoc file tam $tmpPath"
    }
    $written = @(Get-Content -Path $tmpPath -Encoding ASCII)
    if ($written.Count -ne $Lines.Count) {
        Remove-Item -Path $tmpPath -Force -ErrorAction SilentlyContinue
        throw ("So dong file tam khong khop ({0} vs {1})." -f $written.Count, $Lines.Count)
    }
    if (Test-Path $TargetPath) {
        [System.IO.File]::Replace($tmpPath, $TargetPath, [NullString]::Value)
    } else {
        Move-Item -Path $tmpPath -Destination $TargetPath -Force
    }
}

function Test-MainCsvRow {
    param(
        [string]$Line,
        [long]$PrevTimestamp = -1
    )
    if ([string]::IsNullOrWhiteSpace($Line)) {
        return $null
    }
    $cols = $Line.Split(',')
    if ($cols.Count -ne 11) {
        return $null
    }
    $ts = 0L
    if (-not [long]::TryParse($cols[0].Trim(), [ref]$ts) -or $ts -lt 0L) {
        return $null
    }
    if ($PrevTimestamp -ge 0L -and $ts -le $PrevTimestamp) {
        return $null
    }
    $nums = New-Object double[] 6
    for ($i = 1; $i -le 6; $i++) {
        $v = Parse-InvDouble $cols[$i]
        if ($null -eq $v) {
            return $null
        }
        $nums[$i - 1] = [double]$v
    }
    for ($i = 7; $i -le 9; $i++) {
        $flag = $cols[$i].Trim()
        if ($flag -ne "0" -and $flag -ne "1") {
            return $null
        }
    }
    $modeStr = $cols[10].Trim()
    if ($modeStr -ne "SW" -and $modeStr -ne "HW_OPAMP") {
        return $null
    }
    return @{
        Timestamp = $ts
        RawCm     = $nums[0]
        MedCm     = $cols[2].Trim()
        Op1V      = $cols[5].Trim()
        Op2V      = $cols[6].Trim()
        SwFlag    = $cols[7].Trim()
        HwFlag    = $cols[8].Trim()
        ValidFlag = $cols[9].Trim()
        Mode      = $modeStr
    }
}

function Test-StepCsvRow {
    param([string]$Line)
    if ([string]::IsNullOrWhiteSpace($Line)) {
        return $false
    }
    $cols = $Line.Split(',')
    if ($cols.Count -ne 4) {
        return $false
    }
    if ($cols[0].Trim() -notmatch '^-?\d+$') {
        return $false
    }
    for ($i = 1; $i -le 3; $i++) {
        if ($null -eq (Parse-InvDouble $cols[$i])) {
            return $false
        }
    }
    return $true
}

function Select-ComPort {
    param([string]$RequestedPort)
    if (-not [string]::IsNullOrWhiteSpace($RequestedPort)) {
        return $RequestedPort.Trim().ToUpperInvariant()
    }

    $ports = @([System.IO.Ports.SerialPort]::GetPortNames() | Sort-Object -Unique)
    if ($ports.Count -eq 0) {
        throw "Khong tim thay cong COM nao! Hay cam cap USB Arduino UNO R3 va thu lai."
    }

    Write-Host ""
    Write-Host ("Cong COM phat hien: " + ($ports -join ", ")) -ForegroundColor Cyan

    $defaultPort = $ports[0]
    if ($ports -contains "COM17") {
        $defaultPort = "COM17"
    }

    $userChoice = (Read-Host "Nhan Enter de dung [$defaultPort] hoac nhap ten cong (vd COM5)").Trim()
    if ([string]::IsNullOrWhiteSpace($userChoice)) {
        return $defaultPort
    }
    return $userChoice.ToUpperInvariant()
}

function Close-UnoPort {
    param($SerialObj)
    if ($null -eq $SerialObj) {
        return
    }
    try {
        if ($SerialObj.IsOpen) {
            $SerialObj.Close()
        }
    } catch {
    }
    try {
        $SerialObj.Dispose()
    } catch {
    }
}

function Open-UnoPort {
    param(
        [string]$PortName,
        [int]$BaudRate
    )
    $sp = New-Object System.IO.Ports.SerialPort
    $sp.PortName = $PortName
    $sp.BaudRate = $BaudRate
    $sp.Parity = [System.IO.Ports.Parity]::None
    $sp.DataBits = 8
    $sp.StopBits = [System.IO.Ports.StopBits]::One
    $sp.Handshake = [System.IO.Ports.Handshake]::None
    $sp.DtrEnable = $true
    $sp.RtsEnable = $false
    $sp.NewLine = "`n"
    $sp.ReadTimeout = 1000
    $sp.WriteTimeout = 1000
    $sp.Encoding = [System.Text.Encoding]::ASCII

    try {
        $sp.Open()
    } catch [System.UnauthorizedAccessException] {
        Close-UnoPort $sp
        throw "Khong mo duoc $PortName (Access Denied). Hay DONG ca Serial Monitor va Serial Plotter trong Arduino IDE truoc!"
    } catch {
        Close-UnoPort $sp
        throw ("Loi mo cong ${PortName}: " + $_.Exception.Message)
    }

    try {
        Write-Host "Dang ket noi $PortName va cho UNO R3 khoi dong (2.5 giay)..." -ForegroundColor Yellow
        Start-Sleep -Milliseconds 2500
        $sp.DiscardInBuffer()
        $sp.Write("c")

        $deadline = (Get-Date).AddSeconds(5)
        $handshakeOk = $false
        while ((Get-Date) -lt $deadline) {
            try {
                $line = $sp.ReadLine().Trim()
                if ([string]::IsNullOrWhiteSpace($line)) {
                    continue
                }
                $cols = $line -split ','
                if ($cols.Count -eq 11 -and ($cols[0].Trim() -match '^\d+$')) {
                    $handshakeOk = $true
                    break
                }
            } catch [System.TimeoutException] {
                $sp.Write("c")
            }
        }

        if (-not $handshakeOk) {
            throw "Khong nhan duoc dong CSV 11 cot tu $PortName. Kiem tra da nap uno_hcsr04_op07.ino dung baud $BaudRate chua."
        }

        Write-Host "Ket noi thanh cong! UNO R3 dang o che do CSV ($PortName, $BaudRate baud)." -ForegroundColor Green
        return $sp
    } catch {
        Close-UnoPort $sp
        throw
    }
}

function Reset-UnoFilters {
    param($SerialObj)
    $SerialObj.DiscardInBuffer()
    $SerialObj.Write("r")
    $deadline = (Get-Date).AddMilliseconds(1500)
    $prevTimeout = $SerialObj.ReadTimeout
    try {
        $SerialObj.ReadTimeout = 200
        while ((Get-Date) -lt $deadline) {
            try {
                $line = $SerialObj.ReadLine().Trim()
                if ($line -match '# RESET_OK') {
                    return $true
                }
            } catch [System.TimeoutException] {
            }
        }
    } finally {
        $SerialObj.ReadTimeout = $prevTimeout
    }
    return $false
}

function Wait-LivePreview {
    param(
        $SerialObj,
        [string]$PromptLabel,
        [bool]$AllowModeToggle = $false
    )

    Write-Host ""
    Write-Host ("  " + $PromptLabel) -ForegroundColor White

    $canLive = $false
    try {
        if (-not [Console]::IsInputRedirected) {
            [void][Console]::KeyAvailable
            $canLive = $true
        }
    } catch {
        $canLive = $false
    }

    if (-not $canLive) {
        while ($true) {
            $hint = if ($AllowModeToggle) { "Nhap [g]=Bat dau do, [m]=Doi SW/HW, [s]=Bo qua" } else { "Nhap [g]=Bat dau do, [s]=Bo qua" }
            $ans = (Read-Host "  $hint").Trim().ToLowerInvariant()
            if ($ans -eq "g") { return "START" }
            if ($ans -eq "s") { return "SKIP" }
            if ($AllowModeToggle -and $ans -eq "m") {
                $SerialObj.Write("m")
                Start-Sleep -Milliseconds 150
                Write-Host "  -> Da gui lenh 'm' doi SW <-> HW_OPAMP." -ForegroundColor Yellow
            }
        }
    }

    $hintLive = if ($AllowModeToggle) {
        "  Dieu khien: [SPACE]=Bat dau do | [M]=Doi SW/HW | [S]=Bo qua (khong nhan Enter)"
    } else {
        "  Dieu khien: [SPACE]=Bat dau do | [S]=Bo qua (khong nhan Enter)"
    }
    Write-Host $hintLive -ForegroundColor DarkCyan

    while ([Console]::KeyAvailable) {
        [void][Console]::ReadKey($true)
    }

    $prevTimeout = $SerialObj.ReadTimeout
    $SerialObj.DiscardInBuffer()
    try {
        $SerialObj.ReadTimeout = 150
        while ($true) {
            try {
                $line = $SerialObj.ReadLine().Trim()
                $parsed = Test-MainCsvRow -Line $line
                if ($null -ne $parsed) {
                    $kcText = if ($parsed.ValidFlag -eq "1") { ("{0:F2} cm" -f $parsed.RawCm) } else { "MAT_ECHO" }
                    $msg = ("`r  [LIVE] KC={0,-9} | Med={1,6} | OP1={2,5}V | OP2={3,5}V | SW={4} HW={5} [{6}]   " -f `
                        $kcText, $parsed.MedCm, $parsed.Op1V, $parsed.Op2V, $parsed.SwFlag, $parsed.HwFlag, $parsed.Mode)
                    Write-Host -NoNewline $msg -ForegroundColor Cyan
                }
            } catch [System.TimeoutException] {
            }

            while ([Console]::KeyAvailable) {
                $k = [Console]::ReadKey($true)
                if ($k.Key -eq [ConsoleKey]::Spacebar) {
                    Write-Host ""
                    return "START"
                }
                if ($k.KeyChar -eq 's' -or $k.KeyChar -eq 'S') {
                    Write-Host ""
                    return "SKIP"
                }
                if ($AllowModeToggle -and ($k.KeyChar -eq 'm' -or $k.KeyChar -eq 'M')) {
                    $SerialObj.Write("m")
                    Write-Host ""
                    Write-Host "  -> Da gui lenh 'm' doi SW <-> HW_OPAMP." -ForegroundColor Yellow
                }
            }
        }
    } finally {
        $SerialObj.ReadTimeout = $prevTimeout
    }
}

function Capture-MainCsv {
    param(
        $SerialObj,
        [int]$TargetCount,
        [int]$WarmupCount,
        [string]$TargetPath,
        [bool]$ShowMotionGuide = $false,
        [string]$DataRoot = "",
        [string]$ScenarioKind = "generic",
        [double]$ExpectedCm = -1.0
    )

    if (-not (Reset-UnoFilters -SerialObj $SerialObj)) {
        Write-Host "LOI: Khong nhan duoc # RESET_OK tu UNO sau khi gui 'r'. Giu nguyen file cu." -ForegroundColor Red
        return "FAIL"
    }

    $prevTs = -1L
    $warmSeen = 0
    $warmDeadline = (Get-Date).AddSeconds(8)
    if ($WarmupCount -gt 0) {
        Write-Host ("  Dang reset & on dinh bo loc ($WarmupCount mau warm-up)...") -ForegroundColor DarkGray
        while ($warmSeen -lt $WarmupCount -and (Get-Date) -lt $warmDeadline) {
            try {
                $wLine = $SerialObj.ReadLine().Trim()
                $wParsed = Test-MainCsvRow -Line $wLine -PrevTimestamp $prevTs
                if ($null -ne $wParsed) {
                    $prevTs = $wParsed.Timestamp
                    $warmSeen++
                }
            } catch [System.TimeoutException] {
            }
        }
        if ($warmSeen -lt $WarmupCount) {
            Write-Host ("LOI: Chi nhan duoc {0}/{1} mau warm-up hop le. Giu nguyen file cu." -f $warmSeen, $WarmupCount) -ForegroundColor Red
            return "FAIL"
        }
    }

    $captured = New-Object System.Collections.Generic.List[string]
    $timeoutSec = [math]::Max(20, [int]($TargetCount * 0.35))
    $startTime = Get-Date
    $deadline = $startTime.AddSeconds($timeoutSec)
    $lastCue = -1

    while ($captured.Count -lt $TargetCount -and (Get-Date) -lt $deadline) {
        if ($ShowMotionGuide) {
            $elapsed = ((Get-Date) - $startTime).TotalSeconds
            $cue = 0
            if ($elapsed -ge 15.0) { $cue = 4 }
            elseif ($elapsed -ge 11.0) { $cue = 3 }
            elseif ($elapsed -ge 5.0) { $cue = 2 }
            elseif ($elapsed -ge 3.0) { $cue = 1 }
            if ($cue -ne $lastCue) {
                $lastCue = $cue
                switch ($cue) {
                    0 { Write-Host "  [0-3s]   Giu sach yen o 35-40 cm..." -ForegroundColor Cyan }
                    1 { Write-Host "  [3-5s]   Vay nhanh ngon tay ngang cam bien (tao 1 gai nhieu)!" -ForegroundColor Yellow }
                    2 { Write-Host "  [5-11s]  Truot cham ve 20 cm -> DUNG YEN 2-3s sat bien 19.5-20.5 cm!" -ForegroundColor Magenta }
                    3 { Write-Host "  [11-15s] Tien vao giu yen o 10-12 cm (2-3s)..." -ForegroundColor Cyan }
                    4 { Write-Host "  [15-18s] Keo cham ra lai 35 cm..." -ForegroundColor Cyan }
                }
            }
        }

        try {
            $line = $SerialObj.ReadLine().Trim()
            $parsed = Test-MainCsvRow -Line $line -PrevTimestamp $prevTs
            if ($null -ne $parsed) {
                $prevTs = $parsed.Timestamp
                [void]$captured.Add($line)
                if (-not $ShowMotionGuide) {
                    $kcDisp = if ($parsed.ValidFlag -eq "1") { ("{0:F2} cm" -f $parsed.RawCm) } else { "MAT_ECHO" }
                    Write-Host -NoNewline ("`r  Dang thu {0}/{1} | KC={2,-9}   " -f $captured.Count, $TargetCount, $kcDisp) -ForegroundColor DarkGray
                }
            }
        } catch [System.TimeoutException] {
        }
    }

    if (-not $ShowMotionGuide) {
        Write-Host ""
    }

    if ($captured.Count -lt $TargetCount) {
        Write-Host ("LOI: Chi thu duoc {0}/{1} mau truoc khi het gio. Giu nguyen file cu (khong ghi de)." -f $captured.Count, $TargetCount) -ForegroundColor Red
        return "FAIL"
    }

    $validVals = New-Object System.Collections.Generic.List[double]
    $validCount = 0
    $gt50Count = 0
    $curGt50Run = 0
    $maxGt50Run = 0
    $in19_21Count = 0
    $le20Count = 0

    foreach ($item in $captured) {
        $c = $item -split ','
        $vFlag = Parse-InvDouble $c[9]
        $rVal = Parse-InvDouble $c[1]
        if ($null -ne $vFlag -and $vFlag -ge 0.5 -and $null -ne $rVal -and $rVal -gt 0.0) {
            $validCount++
            [void]$validVals.Add([double]$rVal)
            if ($rVal -gt 50.0) {
                $gt50Count++
                $curGt50Run++
                if ($curGt50Run -gt $maxGt50Run) {
                    $maxGt50Run = $curGt50Run
                }
            } else {
                $curGt50Run = 0
            }
            if ($rVal -ge 19.0 -and $rVal -le 21.0) {
                $in19_21Count++
            }
            if ($rVal -le 20.0) {
                $le20Count++
            }
        } else {
            $curGt50Run = 0
        }
    }

    $stats = Compute-SampleStats -Values $validVals.ToArray()
    $validPct = (100.0 * $validCount) / $captured.Count
    $inv = [System.Globalization.CultureInfo]::InvariantCulture

    if ($stats.Count -gt 0) {
        $summaryStr = [string]::Format(
            $inv,
            "  Thong ke nhanh: Valid={0}/{1} ({2:F1}%) | Mean={3:F2} cm | Std={4:F2} cm | Range=[{5:F2}..{6:F2}] | >50cm={7} (maxRun={8})",
            $validCount, $captured.Count, $validPct, $stats.Mean, $stats.Std, $stats.Min, $stats.Max, $gt50Count, $maxGt50Run
        )
    } else {
        $summaryStr = [string]::Format(
            $inv,
            "  Thong ke nhanh: Valid=0/{0} (0.0%)",
            $captured.Count
        )
    }
    Write-Host $summaryStr -ForegroundColor Cyan

    $redReasons = New-Object System.Collections.Generic.List[string]
    $yellowReasons = New-Object System.Collections.Generic.List[string]

    if ($ScenarioKind -eq "calib") {
        if ($validPct -lt 90.0) {
            [void]$redReasons.Add([string]::Format($inv, "Valid chi dat {0:F1}% (<90%)", $validPct))
        }
        if ($stats.Count -eq 0) {
            [void]$redReasons.Add("Khong co mau hop le nao")
        } else {
            if ($stats.Std -gt 0.8) {
                [void]$redReasons.Add([string]::Format($inv, "Std={0:F2} cm (>0.80 cm)", $stats.Std))
            }
            $span = $stats.Max - $stats.Min
            if ($span -gt 5.0) {
                [void]$redReasons.Add([string]::Format($inv, "Khoang bien thien={0:F2} cm (>5.00 cm)", $span))
            }
            if ($ExpectedCm -gt 0.0) {
                $absBias = [math]::Abs($stats.Mean - $ExpectedCm)
                if ($absBias -gt 2.0) {
                    [void]$redReasons.Add([string]::Format($inv, "Lech moc chuan |Bias|={0:F2} cm (>2.00 cm)", $absBias))
                } elseif ($absBias -gt 1.0) {
                    [void]$yellowReasons.Add([string]::Format($inv, "Lech moc chuan |Bias|={0:F2} cm (>1.00 cm)", $absBias))
                }
                if ($ExpectedCm -lt 45.0 -and $gt50Count -gt 0) {
                    [void]$redReasons.Add("Co $gt50Count mau nhay > 50 cm (dinh tuong/phan xa nen)")
                }
            }
        }
    } elseif ($ScenarioKind -eq "motion") {
        $gt50Pct = if ($validCount -gt 0) { (100.0 * $gt50Count) / $validCount } else { 100.0 }
        if ($validPct -lt 90.0) {
            [void]$redReasons.Add([string]::Format($inv, "Valid chi dat {0:F1}% (<90%)", $validPct))
        }
        if ($gt50Pct -gt 25.0) {
            [void]$redReasons.Add([string]::Format($inv, "Co {0:F1}% mau > 50 cm (>25%)", $gt50Pct))
        }
        if ($maxGt50Run -ge 10) {
            [void]$redReasons.Add("Ket lien tiep $maxGt50Run mau > 50 cm (>=10 mau)")
        }
        if ($le20Count -lt 10) {
            [void]$redReasons.Add("Chi co $le20Count mau <= 20 cm (<10 mau)")
        }
        if ($redReasons.Count -eq 0 -and $in19_21Count -eq 0) {
            [void]$yellowReasons.Add("Chua co mau nao dung quanh vung bien 19-21 cm")
        }
    } elseif ($ScenarioKind -eq "surface") {
        if ($stats.Count -gt 1 -and $stats.Std -gt 1.5) {
            [void]$yellowReasons.Add([string]::Format($inv, "Std={0:F2} cm (>1.50 cm) - ghi nhan phan tan lon", $stats.Std))
        }
    }

    foreach ($yr in $yellowReasons) {
        Write-Host ("  [CANH BAO VANG] " + $yr) -ForegroundColor Yellow
    }

    if ($redReasons.Count -gt 0) {
        foreach ($rr in $redReasons) {
            Write-Host ("  [CANH BAO DO]   " + $rr) -ForegroundColor Red
        }
        $choice = (Read-Host "  Du lieu co canh bao do! [r]=Thu lai ngay (khuyen dung), [y]=Van luu, [n]=Huy giu file cu").Trim().ToLowerInvariant()
        if ([string]::IsNullOrWhiteSpace($choice) -or $choice -eq "r") {
            return "RETRY"
        }
        if ($choice -ne "y") {
            Write-Host "  -> Da huy luu, giu nguyen file cu." -ForegroundColor DarkYellow
            return "SKIP"
        }
    }

    $bkRoot = if (-not [string]::IsNullOrWhiteSpace($DataRoot)) { $DataRoot } else { Split-Path -Parent $TargetPath }
    if (-not (Backup-ExistingFile -DataRoot $bkRoot -TargetPath $TargetPath)) {
        return "FAIL"
    }

    $outLines = New-Object System.Collections.Generic.List[string]
    [void]$outLines.Add($MainHeader)
    foreach ($item in $captured) {
        [void]$outLines.Add($item)
    }
    Save-LinesAtomic -TargetPath $TargetPath -Lines $outLines

    $lastParts = $captured[$captured.Count - 1] -split ','
    Write-Host ("  -> Da luu {0} ({1} mau) | Mau cuoi: KC={2} cm, OP1={3}V, OP2={4}V, mode={5}" -f `
        $TargetPath, $captured.Count, $lastParts[1].Trim(), $lastParts[5].Trim(), $lastParts[6].Trim(), $lastParts[10].Trim()) -ForegroundColor Green
    return "SAVED"
}

function Capture-StepCsv {
    param(
        $SerialObj,
        [string]$TargetPath,
        [string]$DataRoot = "",
        [string]$BackupStamp = ""
    )

    $SerialObj.DiscardInBuffer()
    $SerialObj.Write("s")
    Write-Host "Da gui lenh 's', dang do 66 mau dap ung buoc RC (~1.5 giay)..." -ForegroundColor Cyan

    $inBlock = $false
    $stepRows = New-Object System.Collections.Generic.List[string]
    $deadline = (Get-Date).AddSeconds(8)

    while ((Get-Date) -lt $deadline) {
        try {
            $line = $SerialObj.ReadLine().Trim()
            if ([string]::IsNullOrWhiteSpace($line)) {
                continue
            }
            if ($line -match '# STEP_START') {
                $inBlock = $true
                $stepRows.Clear()
                continue
            }
            if ($line -match '# STEP_END') {
                break
            }
            if ($inBlock) {
                if (Test-StepCsvRow -Line $line) {
                    [void]$stepRows.Add($line)
                }
            }
        } catch [System.TimeoutException] {
        }
    }

    if ($stepRows.Count -ne 66) {
        Write-Host ("LOI: Chi nhan duoc {0}/66 mau STEP (-50..600 ms). Giu nguyen file cu (khong ghi de)." -f $stepRows.Count) -ForegroundColor Red
        return $false
    }

    $expectedT = -50
    foreach ($sr in $stepRows) {
        $tVal = [int](($sr -split ',')[0].Trim())
        if ($tVal -ne $expectedT) {
            Write-Host ("LOI: Moc thoi gian STEP bi lech (ky vong $expectedT ms, nhan $tVal ms). Giu nguyen file cu.") -ForegroundColor Red
            return $false
        }
        $expectedT += 10
    }

    $bkRoot = if (-not [string]::IsNullOrWhiteSpace($DataRoot)) { $DataRoot } else { Split-Path -Parent $TargetPath }
    if (-not (Backup-ExistingFile -DataRoot $bkRoot -TargetPath $TargetPath -BackupStamp $BackupStamp)) {
        return $false
    }

    $outLines = New-Object System.Collections.Generic.List[string]
    [void]$outLines.Add($StepHeader)
    foreach ($item in $stepRows) {
        [void]$outLines.Add($item)
    }
    Save-LinesAtomic -TargetPath $TargetPath -Lines $outLines
    Write-Host ("  -> Da luu du 66 mau STEP vao: {0}" -f $TargetPath) -ForegroundColor Green
    return $true
}

function Run-CalibrationScenario {
    param($SerialObj, [string]$DataRoot)
    Write-Host ""
    Write-Host "=== KICH BAN 1: HIEU CHUAN TINH HC-SR04 (data_calib) ===" -ForegroundColor Cyan
    Write-Host "Dat quyen sach/bia cung vuong goc (0 deg), dung co dinh, khong cam tay luc do."
    $calibDir = Join-Path $DataRoot "data_calib"
    $dists = @(5, 10, 15, 20, 25, 30, 40, 50)

    foreach ($d in $dists) {
        while ($true) {
            $action = Wait-LivePreview -SerialObj $SerialObj -PromptLabel "Moc [${d} cm] -> Thu 40 mau" -AllowModeToggle $false
            if ($action -eq "SKIP") {
                Write-Host "  -> Bo qua moc ${d} cm (giu file cu neu co)." -ForegroundColor DarkGray
                break
            }
            $outFile = Join-Path $calibDir "${d}cm.csv"
            $res = Capture-MainCsv -SerialObj $SerialObj -TargetCount 40 -WarmupCount 10 -TargetPath $outFile -ShowMotionGuide $false -DataRoot $DataRoot -ScenarioKind "calib" -ExpectedCm ([double]$d)
            if ($res -eq "RETRY") {
                continue
            }
            if ($res -eq "FAIL") {
                $retry = (Read-Host "  Thu lai moc ${d} cm? (y/n)").Trim().ToLowerInvariant()
                if ($retry -eq "y") {
                    continue
                }
            }
            break
        }
    }
}

function Run-SurfaceScenario {
    param($SerialObj, [string]$DataRoot)
    Write-Host ""
    Write-Host "=== KICH BAN 2: VAT LIEU & GOC NGHIENG TAI 20 CM (data_surface) ===" -ForegroundColor Cyan
    Write-Host "Giu tam vat can o dung khoang cach 20 cm."
    $surfDir = Join-Path $DataRoot "data_surface"
    $conds = @(
        @{ Name = "bia_0deg";   Desc = "Bia cung / quyen sach dat thang 0 deg tai 20 cm" },
        @{ Name = "sach_15deg"; Desc = "Quyen sach nghieng ~15 deg tai 20 cm" },
        @{ Name = "sach_30deg"; Desc = "Quyen sach nghieng ~30 deg tai 20 cm" },
        @{ Name = "sach_45deg"; Desc = "Quyen sach nghieng ~45 deg tai 20 cm" },
        @{ Name = "vai_0deg";   Desc = "Ao vai / khan gap dat thang 0 deg tai 20 cm" },
        @{ Name = "mut_0deg";   Desc = "Mut xop / goi mem dat thang 0 deg tai 20 cm (neu co)" }
    )

    foreach ($c in $conds) {
        while ($true) {
            $label = "Dieu kien [{0}] ({1}) -> Thu 40 mau" -f $c.Name, $c.Desc
            $action = Wait-LivePreview -SerialObj $SerialObj -PromptLabel $label -AllowModeToggle $false
            if ($action -eq "SKIP") {
                Write-Host ("  -> Bo qua {0} (giu file cu neu co)." -f $c.Name) -ForegroundColor DarkGray
                break
            }
            $outFile = Join-Path $surfDir ($c.Name + ".csv")
            $res = Capture-MainCsv -SerialObj $SerialObj -TargetCount 40 -WarmupCount 10 -TargetPath $outFile -ShowMotionGuide $false -DataRoot $DataRoot -ScenarioKind "surface" -ExpectedCm 20.0
            if ($res -eq "RETRY") {
                continue
            }
            if ($res -eq "FAIL") {
                $retry = (Read-Host ("  Thu lai {0}? (y/n)" -f $c.Name)).Trim().ToLowerInvariant()
                if ($retry -eq "y") {
                    continue
                }
            }
            break
        }
    }
}

function Run-MotionScenario {
    param($SerialObj, [string]$DataRoot)
    Write-Host ""
    Write-Host "=== KICH BAN 3: CHUYEN DONG LOC SO & DOI CHUNG SW vs HW (motion.csv) ===" -ForegroundColor Cyan
    Write-Host "Se thu 180 mau (~18 giay sau 1s warm-up). Dat sach to/hop dung thang o 35-40 cm."

    while ($true) {
        $action = Wait-LivePreview -SerialObj $SerialObj -PromptLabel "Chuan bi do [motion.csv] (180 mau)" -AllowModeToggle $true
        if ($action -eq "SKIP") {
            Write-Host "  -> Bo qua motion.csv." -ForegroundColor DarkGray
            return
        }
        $motionFile = Join-Path $DataRoot "motion.csv"
        $res = Capture-MainCsv -SerialObj $SerialObj -TargetCount 180 -WarmupCount 10 -TargetPath $motionFile -ShowMotionGuide $true -DataRoot $DataRoot -ScenarioKind "motion" -ExpectedCm -1.0
        if ($res -eq "RETRY") {
            continue
        }
        if ($res -eq "FAIL") {
            $retry = (Read-Host "  Thu lai motion.csv? (y/n)").Trim().ToLowerInvariant()
            if ($retry -eq "y") {
                continue
            }
        }
        break
    }
}

function Run-StepBufferedScenario {
    param($SerialObj, [string]$DataRoot)
    Write-Host ""
    Write-Host "=== KICH BAN 4A: DAP UNG BUOC RC CO BUFFER OP07 #1 (step_buffered.csv) ===" -ForegroundColor Cyan
    $ans = (Read-Host "  Nhan Enter de chay lenh 's' (hoac 's' de bo qua)").Trim().ToLowerInvariant()
    if ($ans -eq "s") {
        return
    }
    $stepFile = Join-Path $DataRoot "step_buffered.csv"
    $ok = Capture-StepCsv -SerialObj $SerialObj -TargetPath $stepFile -DataRoot $DataRoot
    if (-not $ok) {
        $retry = (Read-Host "  Thu lai Kich ban 4A? (y/n)").Trim().ToLowerInvariant()
        if ($retry -eq "y") {
            [void](Capture-StepCsv -SerialObj $SerialObj -TargetPath $stepFile -DataRoot $DataRoot)
        }
    }
}

function Run-StepNoBufferScenario {
    param(
        [string]$PortName,
        [int]$BaudRate,
        [string]$DataRoot,
        $CurrentSerialObj
    )
    Write-Host ""
    Write-Host "=== KICH BAN 4B: DOI CHUNG KHONG BUFFER (step_nobuffer.csv) ===" -ForegroundColor Cyan
    Write-Host "Dang dong cong COM tam thoi de ban doi day an toan..." -ForegroundColor Yellow
    Close-UnoPort $CurrentSerialObj

    Write-Host "HAY LAM DUNG THU TU AN TOAN:" -ForegroundColor Red
    Write-Host "  1. Ngat pin 2S -> Rut cap USB UNO."
    Write-Host "  2. NHO TAM CA 2 IC OP07CP (hoac rut han day chan 3 IN+ cua ca 2 IC VA tach chan 6 OUT #1 khoi R3) de co lap hoan toan khoi V_filt/V_ref."
    Write-Host "  3. Noi V_filt -> cau chia R3+R4 vao A2 (them R7+R8 song song xuong GND => tai R_L = 10 kOhm; neu chi co 6 tro => R_L = 20 kOhm)."
    Write-Host "  4. CHI cam lai cap USB UNO (KHONG bat pin 2S)."
    $ready = (Read-Host "  Xong buoc doi day -> Nhan Enter de mo lai COM va do (hoac 'q' de huy)").Trim().ToLowerInvariant()

    if ($ready -eq "q") {
        $touched = (Read-Host "  Ban da thao/doi day tren breadboard chua? (y/n, mac dinh n)").Trim().ToLowerInvariant()
        if ($touched -eq "y") {
            Write-Host ""
            Write-Host "HAY TRA LAI DAY MACH BAN DAU TRUOC KHI MO LAI COM:" -ForegroundColor Yellow
            Write-Host "  1. Rut cap USB UNO -> Thao day noi tat V_filt/R7/R8 -> Cam lai 2 IC OP07CP dung chieu (hoac noi lai ca 2 day chan 3 IN+) & noi lai OUT #1 vao R3."
            Write-Host "  2. Cam USB UNO -> Bat pin 2S -> Nhan Enter de ket noi lai."
        } else {
            Write-Host "  Dam bao cap USB UNO dang cam (va pin 2S dang bat neu can do tiep)." -ForegroundColor DarkGray
        }
        [void](Read-Host "  Nhan Enter khi da san sang mo lai COM")
        return (Open-UnoPort -PortName $PortName -BaudRate $BaudRate)
    }

    $rLoadVal = 10
    while ($true) {
        $loadAns = (Read-Host "  Ban dang mac tai R_L = [10] kOhm (co R7+R8) hay [20] kOhm (chi R3+R4)? (nhap 10, 20, hoac Enter=10)").Trim()
        if ([string]::IsNullOrWhiteSpace($loadAns) -or $loadAns -eq "10") {
            $rLoadVal = 10
            break
        }
        if ($loadAns -eq "20") {
            $rLoadVal = 20
            break
        }
        Write-Host "  Gia tri khong hop le! Chi nhap dung '10', '20' hoac Enter." -ForegroundColor Yellow
    }

    $spNoBuf = $null
    $savedOk = $false
    $sharedStamp = Get-Date -Format "yyyyMMdd_HHmmss_fff"
    try {
        $spNoBuf = Open-UnoPort -PortName $PortName -BaudRate $BaudRate
        $stepNbFile = Join-Path $DataRoot "step_nobuffer.csv"
        $metaPath = Join-Path $DataRoot "step_nobuffer_meta.json"
        if (Test-Path $metaPath) {
            if (-not (Backup-ExistingFile -DataRoot $DataRoot -TargetPath $metaPath -BackupStamp $sharedStamp)) {
                throw "Khong sao luu duoc metadata 4B cu."
            }
        }
        $savedOk = Capture-StepCsv -SerialObj $spNoBuf -TargetPath $stepNbFile -DataRoot $DataRoot -BackupStamp $sharedStamp
        if (-not $savedOk) {
            $retry = (Read-Host "  Thu lai lenh 's'? (y/n)").Trim().ToLowerInvariant()
            if ($retry -eq "y") {
                $savedOk = Capture-StepCsv -SerialObj $spNoBuf -TargetPath $stepNbFile -DataRoot $DataRoot -BackupStamp $sharedStamp
            }
        }
        if ($savedOk) {
            $metaLines = New-Object System.Collections.Generic.List[string]
            [void]$metaLines.Add((@{ r_load_kohm = $rLoadVal } | ConvertTo-Json -Compress))
            Save-LinesAtomic -TargetPath $metaPath -Lines $metaLines
            Write-Host ("  -> Da luu metadata tai R_L = {0} kOhm vao {1}" -f $rLoadVal, $metaPath) -ForegroundColor Green
        }
    } finally {
        Close-UnoPort $spNoBuf
        Write-Host ""
        Write-Host "HAY TRA LAI DAY MACH BAN DAU:" -ForegroundColor Yellow
        Write-Host "  1. Rut cap USB UNO -> Thao day noi tat V_filt/R7/R8 -> Cam lai 2 IC OP07CP dung chieu (hoac noi lai ca 2 day chan 3 IN+) & noi lai OUT #1 vao R3."
        Write-Host "  2. Cam USB UNO -> Bat pin 2S -> Nhan Enter de ket noi lai."
        [void](Read-Host "  Nhan Enter sau khi da cam lai xong")
    }

    return (Open-UnoPort -PortName $PortName -BaudRate $BaudRate)
}

function Invoke-AnalysisPipeline {
    param(
        [string]$DataRoot,
        [string]$TargetOutDir
    )

    if (-not (Test-Path $PyScript)) {
        throw "Khong tim thay script Python: $PyScript"
    }
    if (-not (Test-Path $TargetOutDir)) {
        New-Item -ItemType Directory -Path $TargetOutDir -Force | Out-Null
    }

    Write-Host ""
    Write-Host "=========================================================" -ForegroundColor Cyan
    Write-Host "DANG CHAY PYTHON PHAN TICH & VE BIEU DO PNG..." -ForegroundColor Cyan
    Write-Host "=========================================================" -ForegroundColor Cyan

    $kalmanR = 0.09
    $calibDir = Join-Path $DataRoot "data_calib"
    $surfDir = Join-Path $DataRoot "data_surface"
    $motionFile = Join-Path $DataRoot "motion.csv"
    $stepBufFile = Join-Path $DataRoot "step_buffered.csv"
    $stepNbFile = Join-Path $DataRoot "step_nobuffer.csv"
    $stepMetaFile = Join-Path $DataRoot "step_nobuffer_meta.json"
    $calibSummaryFile = Join-Path $TargetOutDir "calib_summary.json"

    if ((Test-Path $calibDir) -and (@(Get-ChildItem -Path $calibDir -Filter "*.csv" -ErrorAction SilentlyContinue).Count -ge 2)) {
        & python -B $PyScript calib --dir $calibDir --out $TargetOutDir
        if ($LASTEXITCODE -ne 0) {
            throw "Lenh Python 'calib' that bai voi ma loi $LASTEXITCODE."
        }
        if (Test-Path $calibSummaryFile) {
            try {
                $summaryObj = Get-Content -Path $calibSummaryFile -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($null -ne $summaryObj.kalman_r_rec) {
                    $parsedR = [double]$summaryObj.kalman_r_rec
                    if ($parsedR -gt 0.0 -and -not [double]::IsNaN($parsedR) -and -not [double]::IsInfinity($parsedR)) {
                        $kalmanR = $parsedR
                        Write-Host ("-> Doc tu calib_summary.json: ap dung --kalman-r = {0}" -f $kalmanR.ToString([System.Globalization.CultureInfo]::InvariantCulture)) -ForegroundColor Green
                    }
                }
            } catch {
                Write-Host ("[Canh bao] Khong doc duoc calib_summary.json ({0}), dung mac dinh R=0.09" -f $_.Exception.Message) -ForegroundColor Yellow
            }
        }
    } else {
        Write-Host "[Bo qua calib] Chua co du >= 2 file trong $calibDir" -ForegroundColor DarkYellow
    }

    if ((Test-Path $surfDir) -and (@(Get-ChildItem -Path $surfDir -Filter "*.csv" -ErrorAction SilentlyContinue).Count -ge 1)) {
        & python -B $PyScript surface --dir $surfDir --true-cm 20 --out $TargetOutDir
        if ($LASTEXITCODE -ne 0) {
            throw "Lenh Python 'surface' that bai voi ma loi $LASTEXITCODE."
        }
    } else {
        Write-Host "[Bo qua surface] Chua co file CSV trong $surfDir" -ForegroundColor DarkYellow
    }

    if (Test-Path $motionFile) {
        $rArg = $kalmanR.ToString([System.Globalization.CultureInfo]::InvariantCulture)
        & python -B $PyScript filters --input $motionFile --kalman-r $rArg --kalman-qa 400 --track-max-cm 50 --out $TargetOutDir
        if ($LASTEXITCODE -ne 0) {
            throw "Lenh Python 'filters' that bai voi ma loi $LASTEXITCODE."
        }
    } else {
        Write-Host "[Bo qua filters] Chua co file $motionFile" -ForegroundColor DarkYellow
    }

    if (Test-Path $stepBufFile) {
        if (Test-Path $stepNbFile) {
            $rLoad = 10.0
            $metaValid = $false
            if (Test-Path $stepMetaFile) {
                try {
                    $metaObj = Get-Content -Path $stepMetaFile -Raw -Encoding UTF8 | ConvertFrom-Json
                    if ($null -ne $metaObj.r_load_kohm -and ([double]$metaObj.r_load_kohm) -in @(10.0, 20.0)) {
                        $rLoad = [double]$metaObj.r_load_kohm
                        $metaValid = $true
                    }
                } catch {
                    Write-Host ("[Canh bao] Loi doc {0} ({1})." -f $stepMetaFile, $_.Exception.Message) -ForegroundColor Yellow
                }
            }
            if (-not $metaValid) {
                Write-Host "[Canh bao] Khong co step_nobuffer_meta.json hop le -> tam dung mac dinh --r-load-kohm 10 (neu do tai 20k hay chay tay voi --r-load-kohm 20)." -ForegroundColor Yellow
            }
            $rLoadArg = $rLoad.ToString([System.Globalization.CultureInfo]::InvariantCulture)
            & python -B $PyScript step --input $stepBufFile --no-buffer $stepNbFile --r-load-kohm $rLoadArg --out $TargetOutDir
        } else {
            & python -B $PyScript step --input $stepBufFile --out $TargetOutDir
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Lenh Python 'step' that bai voi ma loi $LASTEXITCODE."
        }
    } else {
        Write-Host "[Bo qua step] Chua co file $stepBufFile" -ForegroundColor DarkYellow
    }

    Write-Host ""
    Write-Host "=== DANH SACH BIEU DO PNG DA TAO TRONG: $TargetOutDir ===" -ForegroundColor Green
    $pngs = @(Get-ChildItem -Path $TargetOutDir -Filter "*.png" -ErrorAction SilentlyContinue | Sort-Object Name)
    if ($pngs.Count -eq 0) {
        Write-Host "Chua co file PNG nao duoc tao." -ForegroundColor Yellow
    } else {
        foreach ($png in $pngs) {
            Write-Host ("  - {0} ({1} bytes)" -f $png.FullName, $png.Length)
        }
    }
}

# --- CHUONG TRINH CHINH ---
if ($AnalyzeOnly) {
    Invoke-AnalysisPipeline -DataRoot $DataDir -TargetOutDir $OutDir
    exit 0
}

$selectedPort = Select-ComPort -RequestedPort $Port
$serialConn = $null

try {
    $serialConn = Open-UnoPort -PortName $selectedPort -BaudRate $Baud

    while ($true) {
        Write-Host ""
        Write-Host "================ MENU THU DU LIEU TU DONG ================" -ForegroundColor Cyan
        Write-Host "Thu muc luu CSV: $DataDir | Thu muc PNG: $OutDir"
        Write-Host "  [0] CHAY TRON BO (Kich ban 1 -> 2 -> 3 -> 4A + Tu ve bieu do)"
        Write-Host "  [1] Kich ban 1: Hieu chuan tinh (data_calib/*.csv)"
        Write-Host "  [2] Kich ban 2: Vat lieu & goc nghieng o 20 cm (data_surface/*.csv)"
        Write-Host "  [3] Kich ban 3: Chuyen dong loc so & SW vs HW (motion.csv)"
        Write-Host "  [4] Kich ban 4A: Dap ung buoc RC co Buffer (step_buffered.csv)"
        Write-Host "  [5] Kich ban 4B: Doi chung KHONG Buffer (step_nobuffer.csv)"
        Write-Host "  [6] Chay Python phan tich & ve tat ca bieu do PNG ngay bay gio"
        Write-Host "  [q] Thoat"
        Write-Host "=========================================================="
        $menuChoice = (Read-Host "Chon muc (vd 0)").Trim().ToLowerInvariant()

        switch ($menuChoice) {
            "0" {
                Run-CalibrationScenario -SerialObj $serialConn -DataRoot $DataDir
                Run-SurfaceScenario -SerialObj $serialConn -DataRoot $DataDir
                Run-MotionScenario -SerialObj $serialConn -DataRoot $DataDir
                Run-StepBufferedScenario -SerialObj $serialConn -DataRoot $DataDir
                $do4b = (Read-Host "Co muon do them Kich ban 4B (khong Buffer) luon khong? (y/n)").Trim().ToLowerInvariant()
                if ($do4b -eq "y") {
                    $serialConn = Run-StepNoBufferScenario -PortName $selectedPort -BaudRate $Baud -DataRoot $DataDir -CurrentSerialObj $serialConn
                }
                Invoke-AnalysisPipeline -DataRoot $DataDir -TargetOutDir $OutDir
            }
            "1" { Run-CalibrationScenario -SerialObj $serialConn -DataRoot $DataDir }
            "2" { Run-SurfaceScenario -SerialObj $serialConn -DataRoot $DataDir }
            "3" { Run-MotionScenario -SerialObj $serialConn -DataRoot $DataDir }
            "4" { Run-StepBufferedScenario -SerialObj $serialConn -DataRoot $DataDir }
            "5" { $serialConn = Run-StepNoBufferScenario -PortName $selectedPort -BaudRate $Baud -DataRoot $DataDir -CurrentSerialObj $serialConn }
            "6" { Invoke-AnalysisPipeline -DataRoot $DataDir -TargetOutDir $OutDir }
            "q" { break }
            default { Write-Host "Lua chon khong hop le, thu lai." -ForegroundColor Yellow }
        }
        if ($menuChoice -eq "q") {
            break
        }
    }
} finally {
    Close-UnoPort $serialConn
    Write-Host "Da dong cong COM an toan." -ForegroundColor DarkGray
}
