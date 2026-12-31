<#
.SYNOPSIS
    KhanhChos Xiaozhi AI Desktop Robot (ESP32-S3-CAM N16R8) - Unified CLI Entrypoint.

.DESCRIPTION
    Lệnh điều phối duy nhất trên Windows PowerShell 5.1 (hoạt động tốt cả khi đường dẫn chứa khoảng trắng):
      .\run.ps1 doctor     Kiểm tra công cụ, hash file gốc, pin validator, AI cục bộ
      .\run.ps1 demo       Khởi chạy máy chủ mô phỏng localhost + mở trình duyệt (offline-ready)
      .\run.ps1 test       Chạy toàn bộ unit test, parity C++/Node, WebSocket soak & Playwright E2E
      .\run.ps1 build      Biên dịch tuần tự sketch Arduino ESP32-S3 & kiểm tra overlay ESP-IDF
      .\run.ps1 model      Sinh sơ đồ chân, CAD tham số, kiểm tra va chạm 3D & dưỡng giấy 1:1
      .\run.ps1 checklist  Tổng hợp cổng an toàn trước khi hàn & in vỏ + phiếu kiểm tra từng bước
      .\run.ps1 help       Hiển thị hướng dẫn sử dụng

.EXAMPLE
    .\run.ps1 demo
    .\run.ps1 demo -Port 8765 -NoBrowser
    .\run.ps1 test -SkipBrowser
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("help", "doctor", "demo", "test", "build", "model", "checklist")]
    [string]$Command = "help",

    [int]$Port = 8765,
    [string]$BindHost = "127.0.0.1",
    [switch]$NoBrowser,
    [switch]$SkipBrowser,
    [switch]$CheckOnly,
    [switch]$ArduinoOnly,
    [switch]$ExportStl,
    [switch]$Help
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Root)) {
    $Root = (Get-Location).Path
}

if ($Help -or $Command -eq "help") {
    Write-Host @"

KhanhChos Xiaozhi AI Desktop Robot - Unified Runner
Workspace: $Root

Cach dung:
  .\run.ps1 doctor                 Kiem tra moi truong, hash goc, pinmap, AI cuc bo
  .\run.ps1 demo [-Port 8765] [-BindHost 127.0.0.1] [-NoBrowser]
                                   Mo giao dien mo phong robot (dung -BindHost 0.0.0.0 de ESP32 LAN truy cap /api/ota)
  .\run.ps1 test [-SkipBrowser]    Chay C++ parity, Python/Node tests, WS 100-turn & Playwright E2E
  .\run.ps1 build [-CheckOnly] [-ArduinoOnly]
                                   Bien dich tuan tu sketch Arduino S3 & build/kiem tra ESP-IDF overlay
  .\run.ps1 model [-ExportStl]     Kiem tra giao cat 3D, sinh anh/SVG/duong giay 1:1 (khoa STL neu chua do)
  .\run.ps1 checklist              Hien thi cong an toan han/in & quy trinh kiem thu tung khoi

"@
    exit 0
}

function Find-PythonExe {
    $cmd = Get-Command "python" -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $py = Get-Command "py" -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    throw "Khong tim thay Python tren PATH."
}

$PythonExe = Find-PythonExe

function Ensure-OfflineAssets {
    $memesManifest = Join-Path $Root "sim\assets\memes_manifest.json"
    $presetsJson   = Join-Path $Root "sim\assets\teddyy_v3_presets.json"
    $samplesMan    = Join-Path $Root "services\samples\samples_manifest.json"
    $hwSvg         = Join-Path $Root "hardware\generated\wiring_diagram.svg"
    $cadScene      = Join-Path $Root "mechanical\exports\scene_3d.json"

    if (-not (Test-Path -LiteralPath $memesManifest) -or -not (Test-Path -LiteralPath $presetsJson)) {
        Write-Host "[setup] Dang giai ma 02c meme_assets.h & trich xuat preset 02b..." -ForegroundColor Cyan
        $assetBridge = Join-Path $Root "services\asset_bridge.py"
        & $PythonExe "$assetBridge"
        if ($LASTEXITCODE -ne 0) { throw "services/asset_bridge.py that bai (exit $LASTEXITCODE)." }
    }
    if (-not (Test-Path -LiteralPath $samplesMan)) {
        Write-Host "[setup] Dang tao audio & anh tinh mau offline..." -ForegroundColor Cyan
        $audioFix = Join-Path $Root "services\audio_fixtures.py"
        & $PythonExe "$audioFix"
        if ($LASTEXITCODE -ne 0) { throw "services/audio_fixtures.py that bai (exit $LASTEXITCODE)." }
    }
    if (-not (Test-Path -LiteralPath $hwSvg)) {
        Write-Host "[setup] Dang sinh header & so do khoi phan cung..." -ForegroundColor Cyan
        $hwGen = Join-Path $Root "hardware\generate_artifacts.py"
        & $PythonExe "$hwGen"
        if ($LASTEXITCODE -ne 0) { throw "hardware/generate_artifacts.py that bai (exit $LASTEXITCODE)." }
    }
    if (-not (Test-Path -LiteralPath $cadScene)) {
        Write-Host "[setup] Dang chay CAD engine & kiem tra giao cat..." -ForegroundColor Cyan
        $cadPy = Join-Path $Root "mechanical\cad_engine.py"
        & $PythonExe "$cadPy"
        if ($LASTEXITCODE -ne 0) { throw "mechanical/cad_engine.py that bai (exit $LASTEXITCODE)." }
    }
}

switch ($Command) {
    "doctor" {
        Write-Host "=== KHANHCHOS DOCTOR ===" -ForegroundColor Cyan
        Write-Host "Workspace: $Root"
        Write-Host "Python:    $PythonExe ($(& $PythonExe --version 2>&1))"

        $nodeCmd = Get-Command "node" -ErrorAction SilentlyContinue
        Write-Host "Node.js:   $(if ($nodeCmd) { "$($nodeCmd.Source) ($(& $nodeCmd.Source --version))" } else { 'NOT_FOUND' })"

        $gppCmd = Get-Command "g++" -ErrorAction SilentlyContinue
        Write-Host "MinGW g++: $(if ($gppCmd) { $gppCmd.Source } else { 'NOT_FOUND' })"

        $acliPath = Join-Path $env:LOCALAPPDATA "Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
        $acliFound = (Get-Command "arduino-cli" -ErrorAction SilentlyContinue)
        if ($acliFound) { $acliPath = $acliFound.Source }
        Write-Host "Arduino CLI: $(if (Test-Path -LiteralPath $acliPath) { $acliPath } else { 'NOT_FOUND' })"

        $idfCmd = Get-Command "idf.py" -ErrorAction SilentlyContinue
        Write-Host "ESP-IDF idf.py: $(if ($idfCmd) { $idfCmd.Source } else { 'NOT_INSTALLED (can ESP-IDF >= 6.0.1 de build full Xiaozhi ELF)' })"

        $osCad = Get-Command "openscad" -ErrorAction SilentlyContinue
        Write-Host "OpenSCAD: $(if ($osCad) { $osCad.Source } else { 'NOT_INSTALLED (dung cad_engine.py + preview PNG/SVG)' })"

        $codexCmd = Get-Command "codex.cmd" -ErrorAction SilentlyContinue
        Write-Host "Codex CLI: $(if ($codexCmd) { $codexCmd.Source } else { 'NOT_FOUND' })"

        Write-Host "`n--- Baseline Sketch & Asset SHA256 ---" -ForegroundColor Cyan
        $expectedHashes = @{
            "tests\arduino\01_board_info\01_board_info.ino"         = "06C58918B3E97F7E8C71C4FA4B4CDCE5F252A2563BB10482D45F6D59E18292DF"
            "tests\arduino\02_st7789_test\02_st7789_test.ino"       = "15B5C047CD5637CF1257965D5C794122C6B30451C3DA2A1F8C131EB95EED861E"
            "tests\arduino\02b_st7789_faces\02b_st7789_faces.ino"   = "CF70C50630579AB8E4362494642546F77078471DF8349F4022BCCC4373F85C69"
            "tests\arduino\02c_teddyy_meme\02c_teddyy_meme.ino"     = "BDECA72B6EEABC70AECCECCD67298E22AA2AF2449E1C741430D0575171953F44"
            "tests\arduino\02c_teddyy_meme\meme_assets.h"           = "F09A10567E152AC38F435A31CC9154A0B33D7325234ADDDD03BE484C5760FDC4"
        }
        $hashMismatch = $false
        foreach ($rel in ($expectedHashes.Keys | Sort-Object)) {
            $fp = Join-Path $Root $rel
            if (-not (Test-Path -LiteralPath $fp)) {
                Write-Host "[FAIL] Missing baseline file: $rel" -ForegroundColor Red
                $hashMismatch = $true
                continue
            }
            $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $fp).Hash
            if ($actual -eq $expectedHashes[$rel]) {
                Write-Host "[OK]   $rel ($($actual.Substring(0,12))...)" -ForegroundColor Green
            } else {
                Write-Host "[FAIL] Hash mismatch: $rel (got $actual)" -ForegroundColor Red
                $hashMismatch = $true
            }
        }

        Write-Host "`n--- Hardware Pin Validator ---" -ForegroundColor Cyan
        $pinVal = Join-Path $Root "hardware\pin_validator.py"
        & $PythonExe "$pinVal" --all-profiles
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        Write-Host "`n--- Local AI Capability Probe ---" -ForegroundColor Cyan
        $probeCode = 'import sys, json; sys.path.insert(0, sys.argv[1]); from services.ai_adapter import probe_local_ai; print(json.dumps(probe_local_ai(), indent=2, ensure_ascii=False))'
        & $PythonExe -c "$probeCode" "$Root"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        if ($hashMismatch) {
            Write-Host "`n[DOCTOR FAILED] Baseline hash mismatch!" -ForegroundColor Red
            exit 1
        }
        Write-Host "`n[DOCTOR OK]" -ForegroundColor Green
        exit 0
    }

    "model" {
        Write-Host "=== KHANHCHOS MODEL & HARDWARE ARTIFACTS ===" -ForegroundColor Cyan
        $hwGen = Join-Path $Root "hardware\generate_artifacts.py"
        & $PythonExe "$hwGen"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        $cadPy = Join-Path $Root "mechanical\cad_engine.py"
        if ($ExportStl) {
            & $PythonExe "$cadPy" --export-stl
            exit $LASTEXITCODE
        } else {
            & $PythonExe "$cadPy"
            exit $LASTEXITCODE
        }
    }

    "build" {
        Write-Host "=== KHANHCHOS FIRMWARE BUILD ===" -ForegroundColor Cyan
        $buildPy = Join-Path $Root "firmware\build_firmware.py"
        if ($CheckOnly) {
            & $PythonExe "$buildPy" --check-only
        } elseif ($ArduinoOnly) {
            & $PythonExe "$buildPy" --arduino-only
        } else {
            & $PythonExe "$buildPy"
        }
        exit $LASTEXITCODE
    }

    "test" {
        Write-Host "=== KHANHCHOS FULL QA SUITE ===" -ForegroundColor Cyan
        Ensure-OfflineAssets
        $runAll = Join-Path $Root "tests\run_all.py"
        if ($SkipBrowser) {
            & $PythonExe "$runAll" --skip-browser
        } else {
            & $PythonExe "$runAll"
        }
        exit $LASTEXITCODE
    }

    "checklist" {
        Write-Host "=== KHANHCHOS PRE-SOLDER & PRE-PRINT CHECKLIST ===" -ForegroundColor Cyan
        $pinVal = Join-Path $Root "hardware\pin_validator.py"
        $pinJson = (& $PythonExe "$pinVal" --profile pcb_v1695_locked --json | ConvertFrom-Json)
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $stlCheckCode = "import sys, json; sys.path.insert(0, sys.argv[1]); from mechanical import cad_engine; d = cad_engine.load_dimensions(); u = cad_engine.collect_unmeasured_fields(d); ok = bool(d.get('all_measured_verified')) and bool(d.get('stl_release_allowed')) and (len(u) == 0); print(json.dumps({'stl_unlocked': ok, 'unmeasured_count': len(u)}))"
        $stlGate = (& $PythonExe -c "$stlCheckCode" "$Root" | ConvertFrom-Json)
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

        Write-Host ("Cong han chinh thuc (pcb_v1695_locked): {0}" -f $(if ($pinJson.can_export_formal_solder_diagram) { "MO" } else { "KHOA (can xac minh them)" })) -ForegroundColor Yellow
        Write-Host ("Cong nap ngoai vi moi (Audio/Cam):      {0}" -f $(if ($pinJson.can_emit_peripheral_flash_cmd) { "MO" } else { "KHOA (chi cho phep ST7789 + Bare Board)" })) -ForegroundColor Yellow
        Write-Host ("Cong xuat STL in 3D:                     {0}" -f $(if ($stlGate.stl_unlocked) { "MO" } else { "KHOA (con $($stlGate.unmeasured_count) thong so chua CALIPER_VERIFIED)" })) -ForegroundColor Yellow
        Write-Host "Nguon dien Rev A:                        CHI DUNG USB-UART (CH343P); pin 16340 & mach 5V 2A DANG KHOA AN TOAN (GAP-01)" -ForegroundColor Red

        Write-Host "`nTai lieu chi tiet trong repo:"
        @(
            "hardware\bringup_checklist.md",
            "hardware\generated\wiring_table.md",
            "hardware\generated\wiring_diagram.svg",
            "hardware\bom.md",
            "hardware\power_budget.md",
            "mechanical\measurement_guide.md",
            "mechanical\exports\paper_gauge_1to1.svg",
            "firmware\TOOLCHAIN_AND_UPSTREAM.md"
        ) | ForEach-Object {
            $full = Join-Path $Root $_
            $mark = if (Test-Path -LiteralPath $full) { "[OK]" } else { "[MISSING]" }
            Write-Host "  $mark $_"
        }
        exit 0
    }

    "demo" {
        Ensure-OfflineAssets
        $serverScript = Join-Path $Root "services\demo_server.py"
        $stdoutLog = Join-Path $env:TEMP ("khanhchos_demo_out_" + [guid]::NewGuid().ToString("N") + ".log")
        $stderrLog = Join-Path $env:TEMP ("khanhchos_demo_err_" + [guid]::NewGuid().ToString("N") + ".log")

        Write-Host "Dang khoi dong KhanhChos Studio Demo (offline-ready; bind=$BindHost)..." -ForegroundColor Cyan
        $proc = $null
        $demoExit = 0
        try {
            $argLine = "`"$serverScript`" --host `"$BindHost`" --port $Port"
            $proc = Start-Process -FilePath $PythonExe -ArgumentList $argLine -WorkingDirectory $Root -NoNewWindow -PassThru -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog

            $readyUrl = $null
            $deadline = (Get-Date).AddSeconds(15)
            while ((Get-Date) -lt $deadline) {
                if ($proc.HasExited) {
                    $errTxt = if (Test-Path -LiteralPath $stderrLog) { Get-Content -LiteralPath $stderrLog -Raw } else { "" }
                    throw "Demo server thoat som (exit $($proc.ExitCode)): $errTxt"
                }
                if (Test-Path -LiteralPath $stdoutLog) {
                    $outTxt = Get-Content -LiteralPath $stdoutLog -Raw -ErrorAction SilentlyContinue
                    if ($outTxt -match "READY (https?://\S+)") {
                        $readyUrl = $matches[1]
                        break
                    }
                }
                Start-Sleep -Milliseconds 150
            }

            if (-not $readyUrl) {
                throw "Het thoi gian cho server khoi dong (15s)."
            }

            $browserUrl = if ($BindHost -eq "0.0.0.0" -or $BindHost -eq "::") { "http://127.0.0.1:$Port" } else { $readyUrl }
            Write-Host "==================================================" -ForegroundColor Green
            Write-Host " KhanhChos Xiaozhi Studio dang chay tai:" -ForegroundColor Green
            Write-Host "   $browserUrl (listening on $readyUrl)" -ForegroundColor White
            Write-Host " Nhan Ctrl+C de dung sach may chu." -ForegroundColor Yellow
            Write-Host "==================================================" -ForegroundColor Green

            if (-not $NoBrowser) {
                try {
                    Start-Process $browserUrl | Out-Null
                } catch {
                    Write-Host "Khong tu mo duoc trinh duyet. Hay mo URL tren thu cong." -ForegroundColor Yellow
                }
            }

            while (-not $proc.HasExited) {
                Start-Sleep -Milliseconds 300
            }
            if ($null -ne $proc.ExitCode -and $proc.ExitCode -ne 0 -and $proc.ExitCode -ne -1073741510 -and $proc.ExitCode -ne 3221225786) {
                $demoExit = $proc.ExitCode
                $errTxt = if (Test-Path -LiteralPath $stderrLog) { Get-Content -LiteralPath $stderrLog -Raw } else { "" }
                Write-Host "[ERROR] Demo server exited unexpectedly with code $demoExit`n$errTxt" -ForegroundColor Red
            }
        }
        finally {
            if ($proc -and -not $proc.HasExited) {
                Write-Host "`nDang dung may chu KhanhChos..." -ForegroundColor Yellow
                try { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue } catch {}
                $proc.WaitForExit(3000) | Out-Null
            }
            Remove-Item -LiteralPath $stdoutLog, $stderrLog -Force -ErrorAction SilentlyContinue
        }
        exit $demoExit
    }
}
