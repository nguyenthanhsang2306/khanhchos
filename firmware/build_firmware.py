#!/usr/bin/env python3
"""KhanhChos ESP32-S3-CAM N16R8 Firmware Build & Offline Validation Driver.

- Validates `firmware/esp-idf-diag/partitions_16m.csv` alignment & bounds.
- Validates `firmware/xiaozhi-overlay/` config.json, config.h, and single DECLARE_BOARD.
- Runs `g++ -fsyntax-only` against `config.h` with stub ESP-IDF headers (all 3 profiles).
- Sequentially compiles all 8 Arduino sketches (4 baseline + 4 new diagnostics) into
  isolated `$env:TEMP\\khanhchos_build\\arduino\\<name>` directories via `arduino-cli.exe`.
- Probes `idf.py` (>= 6.0.1) and runs sequential isolated ESP-IDF builds if present, or
  records exact setup instructions without creating fake binaries.
- Emits `firmware/build_reports/build_manifest.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
FIRMWARE_DIR = Path(__file__).resolve().parent
UPSTREAM_PIN_PATH = FIRMWARE_DIR / "upstream_pin.json"
PINMAP_PATH = REPO_ROOT / "hardware" / "pinmap.json"
PARTITIONS_CSV_PATH = FIRMWARE_DIR / "esp-idf-diag" / "partitions_16m.csv"
OVERLAY_DIR = FIRMWARE_DIR / "xiaozhi-overlay"
BOARD_DIR = OVERLAY_DIR / "main" / "boards" / "khanhchos-s3-cam-n16r8"
CONFIG_H_PATH = BOARD_DIR / "config.h"
CONFIG_JSON_PATH = BOARD_DIR / "config.json"
REPORT_PATH = FIRMWARE_DIR / "build_reports" / "build_manifest.json"

sys.dont_write_bytecode = True
sys.path.insert(0, str(OVERLAY_DIR))
import apply_overlay  # noqa: E402


SKETCHES: list[tuple[str, str, Path]] = [
    ("01_board_info", "baseline", REPO_ROOT / "tests" / "arduino" / "01_board_info"),
    ("02_st7789_test", "baseline", REPO_ROOT / "tests" / "arduino" / "02_st7789_test"),
    ("02b_st7789_faces", "baseline", REPO_ROOT / "tests" / "arduino" / "02b_st7789_faces"),
    ("02c_teddyy_meme", "baseline", REPO_ROOT / "tests" / "arduino" / "02c_teddyy_meme"),
    ("03_inmp441_test", "diag", FIRMWARE_DIR / "arduino_diag" / "03_inmp441_test"),
    ("04_max98357a_test", "diag", FIRMWARE_DIR / "arduino_diag" / "04_max98357a_test"),
    ("05_ov2640_test", "diag", FIRMWARE_DIR / "arduino_diag" / "05_ov2640_test"),
    ("06_khanhchos_minimal_diag", "diag", FIRMWARE_DIR / "arduino_diag" / "06_khanhchos_minimal_diag"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_int_size(raw: str) -> int:
    text = raw.strip().upper()
    if text.endswith("K"):
        return int(text[:-1], 0) * 1024
    if text.endswith("M"):
        return int(text[:-1], 0) * 1024 * 1024
    return int(text, 0)


def validate_partitions_csv(csv_path: Path, flash_capacity_bytes: int = 16 * 1024 * 1024) -> dict[str, Any]:
    result: dict[str, Any] = {
        "path": str(csv_path),
        "passed": False,
        "flash_capacity_bytes": flash_capacity_bytes,
        "partitions": [],
        "errors": [],
    }
    if not csv_path.exists():
        result["errors"].append(f"Missing partition table: {csv_path}")
        return result

    rows: list[dict[str, Any]] = []
    for lineno, raw_line in enumerate(csv_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            result["errors"].append(f"Line {lineno}: expected at least 5 CSV columns, got {len(parts)}")
            continue
        name, ptype, subtype, off_str, size_str = parts[:5]
        if not off_str:
            result["errors"].append(f"Line {lineno} ({name}): explicit offset required for strict alignment check")
            continue
        try:
            offset = parse_int_size(off_str)
            size = parse_int_size(size_str)
        except ValueError as exc:
            result["errors"].append(f"Line {lineno} ({name}): invalid offset/size: {exc}")
            continue

        if size <= 0:
            result["errors"].append(f"Line {lineno} ({name}): size must be > 0")
            continue
        if offset < 0x9000:
            result["errors"].append(f"Line {lineno} ({name}): offset 0x{offset:x} overlaps bootloader/table (<0x9000)")
        if ptype == "app":
            if offset % 0x10000 != 0:
                result["errors"].append(f"App partition '{name}' offset 0x{offset:x} is not 64 KiB aligned")
            if size % 0x1000 != 0:
                result["errors"].append(f"App partition '{name}' size 0x{size:x} is not 4 KiB aligned")
        elif ptype == "data":
            if offset % 0x1000 != 0:
                result["errors"].append(f"Data partition '{name}' offset 0x{offset:x} is not 4 KiB aligned")
            if subtype == "ota" and size != 0x2000:
                result["errors"].append(f"otadata partition '{name}' size must be 0x2000, got 0x{size:x}")

        rows.append(
            {
                "name": name,
                "type": ptype,
                "subtype": subtype,
                "offset": offset,
                "offset_hex": f"0x{offset:x}",
                "size": size,
                "size_hex": f"0x{size:x}",
                "end": offset + size,
                "end_hex": f"0x{offset + size:x}",
            }
        )

    rows.sort(key=lambda r: r["offset"])
    for idx in range(len(rows) - 1):
        cur, nxt = rows[idx], rows[idx + 1]
        if cur["end"] > nxt["offset"]:
            result["errors"].append(
                f"Overlap between '{cur['name']}' (end {cur['end_hex']}) and '{nxt['name']}' (start {nxt['offset_hex']})"
            )

    if rows and rows[-1]["end"] > flash_capacity_bytes:
        result["errors"].append(
            f"Partition '{rows[-1]['name']}' end {rows[-1]['end_hex']} exceeds 16 MiB (0x{flash_capacity_bytes:x})"
        )

    required_names = {"nvs", "otadata", "phy_init", "app0", "app1", "storage"}
    present_names = {r["name"] for r in rows}
    missing = sorted(required_names - present_names)
    if missing:
        result["errors"].append(f"Missing required partitions: {missing}")

    result["partitions"] = rows
    result["passed"] = len(result["errors"]) == 0
    return result


def validate_pinmap_parity() -> dict[str, Any]:
    """Cross-check config.h macros against hardware/pinmap.json pcb_v1695_locked."""
    res: dict[str, Any] = {"passed": False, "errors": []}
    if not PINMAP_PATH.exists():
        res["errors"].append(f"Missing {PINMAP_PATH}")
        return res
    pinmap = json.loads(PINMAP_PATH.read_text(encoding="utf-8"))
    locked = pinmap["profiles"]["pcb_v1695_locked"]["pins"]
    by_net = {p["net"]: p["gpio"] for p in locked}
    cfg_text = CONFIG_H_PATH.read_text(encoding="utf-8")

    expected_map = {
        "DISPLAY_SCLK_PIN": by_net["ST7789_SCL"],
        "DISPLAY_MOSI_PIN": by_net["ST7789_SDA"],
        "DISPLAY_DC_PIN": by_net["ST7789_DC"],
        "DISPLAY_RST_PIN": by_net["ST7789_RST"],
        "DISPLAY_CS_PIN": by_net["ST7789_CS"],
        "AUDIO_I2S_MIC_GPIO_SCK": by_net["INMP441_SCK"],
        "AUDIO_I2S_MIC_GPIO_WS": by_net["INMP441_WS"],
        "AUDIO_I2S_MIC_GPIO_DIN": by_net["INMP441_SD"],
        "AUDIO_I2S_SPK_GPIO_BCLK": by_net["MAX98357A_BCLK"],
        "AUDIO_I2S_SPK_GPIO_LRCK": by_net["MAX98357A_LRC"],
        "AUDIO_I2S_SPK_GPIO_DOUT": by_net["MAX98357A_DIN"],
        "CAM_PIN_SIOD": by_net["CAM_SIOD"],
        "CAM_PIN_SIOC": by_net["CAM_SIOC"],
        "CAM_PIN_VSYNC": by_net["CAM_VSYNC"],
        "CAM_PIN_HREF": by_net["CAM_HREF"],
        "CAM_PIN_PCLK": by_net["CAM_PCLK"],
        "CAM_PIN_XCLK": by_net["CAM_XCLK"],
        "CAM_PIN_D0": by_net["CAM_D0"],
        "CAM_PIN_D1": by_net["CAM_D1"],
        "CAM_PIN_D2": by_net["CAM_D2"],
        "CAM_PIN_D3": by_net["CAM_D3"],
        "CAM_PIN_D4": by_net["CAM_D4"],
        "CAM_PIN_D5": by_net["CAM_D5"],
        "CAM_PIN_D6": by_net["CAM_D6"],
        "CAM_PIN_D7": by_net["CAM_D7"],
        "BOOT_BUTTON_GPIO": by_net["BOOT_BUTTON"],
    }
    for macro, gpio in expected_map.items():
        if not re.search(rf"^\s*#define\s+{re.escape(macro)}\s+GPIO_NUM_{gpio}\b", cfg_text, re.MULTILINE):
            res["errors"].append(f"Pinmap mismatch: {macro} expected GPIO_NUM_{gpio}")

    res["passed"] = len(res["errors"]) == 0
    return res


def run_gpp_config_h_syntax_check(*, allow_temp_writes: bool = True) -> dict[str, Any]:
    """Run `g++ -fsyntax-only` on config.h using temporary ESP-IDF stub headers."""
    gpp = shutil.which("g++")
    res: dict[str, Any] = {
        "gpp_path": gpp,
        "status": "SKIPPED",
        "profiles": [],
    }
    if not gpp:
        res["status"] = "MISSING_GPP"
        return res
    if not allow_temp_writes:
        res["status"] = "SKIPPED_READONLY"
        return res

    profiles = [
        ("no-amp", []),
        ("amp", ["-DCONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP=1"]),
        ("cam-lab", ["-DCONFIG_KHANHCHOS_ENABLE_CAMERA=1"]),
    ]

    with tempfile.TemporaryDirectory(prefix="khanhchos_stubs_") as tmp:
        stub_dir = Path(tmp)
        (stub_dir / "driver").mkdir()
        (stub_dir / "driver" / "gpio.h").write_text(
            "#pragma once\n"
            "typedef enum { GPIO_NUM_NC = -1, "
            + ", ".join(f"GPIO_NUM_{i} = {i}" for i in range(49))
            + " } gpio_num_t;\n",
            encoding="utf-8",
        )
        (stub_dir / "driver" / "spi_master.h").write_text(
            "#pragma once\n"
            "typedef enum { SPI1_HOST = 0, SPI2_HOST = 1, SPI3_HOST = 2 } spi_host_device_t;\n",
            encoding="utf-8",
        )
        (stub_dir / "esp_lcd_types.h").write_text(
            "#pragma once\n"
            "typedef enum { LCD_RGB_ELEMENT_ORDER_RGB = 0, LCD_RGB_ELEMENT_ORDER_BGR = 1 } lcd_rgb_element_order_t;\n",
            encoding="utf-8",
        )
        (stub_dir / "sdkconfig.h").write_text("#pragma once\n", encoding="utf-8")

        probe_cpp = stub_dir / "probe_config_h.cpp"
        probe_cpp.write_text(
            f'#include "{CONFIG_H_PATH.as_posix()}"\n'
            "int main() {\n"
            "  volatile int pin = static_cast<int>(DISPLAY_SCLK_PIN);\n"
            "  volatile int led = static_cast<int>(BUILTIN_LED_GPIO);\n"
            "  (void)pin; (void)led;\n"
            "  return 0;\n"
            "}\n",
            encoding="utf-8",
        )

        all_ok = True
        blocked = False
        for name, defs in profiles:
            cmd = [gpp, "-std=c++17", "-fsyntax-only", "-Wall", "-Wextra", f"-I{stub_dir}", *defs, str(probe_cpp)]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                entry = {
                    "profile": name,
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout.strip(),
                    "stderr": proc.stderr.strip(),
                }
                if proc.returncode != 0:
                    all_ok = False
                    if "Illegal System DLL Relocation" in proc.stderr or proc.returncode < 0 or proc.returncode > 1:
                        blocked = True
            except OSError as exc:
                all_ok = False
                blocked = True
                entry = {
                    "profile": name,
                    "exit_code": getattr(exc, "winerror", -1),
                    "stdout": "",
                    "stderr": str(exc),
                }
            res["profiles"].append(entry)

        res["status"] = "PASS" if all_ok else ("HOST_TOOL_BLOCKED" if blocked else "FAIL")
    return res


def validate_sketches_static() -> dict[str, Any]:
    """Lightweight offline static checks for all 8 Arduino sketches."""
    res: dict[str, Any] = {"passed": True, "sketches": []}
    for name, kind, sdir in SKETCHES:
        ino = sdir / f"{name}.ino"
        issues: list[str] = []
        if not ino.exists():
            issues.append(f"Missing {ino}")
        else:
            txt = ino.read_text(encoding="utf-8")
            if "CONFIG_IDF_TARGET_ESP32S3" not in txt:
                issues.append("Missing CONFIG_IDF_TARGET_ESP32S3 compile guard")
            if name == "04_max98357a_test" and "#define KHANHCHOS_HAS_AMP 0" not in txt:
                issues.append("04_max98357a_test must default KHANHCHOS_HAS_AMP to 0")
            if name == "05_ov2640_test":
                if "#define KHANHCHOS_CAMERA_PINS_VERIFIED 0" not in txt:
                    issues.append("05_ov2640_test must default KHANHCHOS_CAMERA_PINS_VERIFIED to 0")
                if "esp_camera_fb_return" not in txt:
                    issues.append("05_ov2640_test must call esp_camera_fb_return")
        if issues:
            res["passed"] = False
        res["sketches"].append({"name": name, "kind": kind, "path": str(ino), "issues": issues})
    return res


def parse_arduino_sizes(output: str) -> dict[str, Any]:
    sizes: dict[str, Any] = {}
    m_flash = re.search(r"Sketch uses (\d+) bytes \((\d+)%\) of program storage space\. Maximum is (\d+) bytes", output)
    if m_flash:
        sizes["flash_used_bytes"] = int(m_flash.group(1))
        sizes["flash_percent"] = int(m_flash.group(2))
        sizes["flash_max_bytes"] = int(m_flash.group(3))
    m_ram = re.search(r"Global variables use (\d+) bytes \((\d+)%\) of dynamic memory.*?Maximum is (\d+) bytes", output)
    if m_ram:
        sizes["ram_used_bytes"] = int(m_ram.group(1))
        sizes["ram_percent"] = int(m_ram.group(2))
        sizes["ram_max_bytes"] = int(m_ram.group(3))
    return sizes


def compile_arduino_sketches(
    arduino_cli: Path,
    fqbn: str,
    sketch_filter: str | None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    base_temp = Path(tempfile.gettempdir()) / "khanhchos_build" / "arduino"
    if not arduino_cli.exists():
        results.append(
            {
                "name": sketch_filter or "arduino-cli",
                "kind": "tool",
                "sketch_dir": "",
                "build_dir": "",
                "status": "MISSING_ARDUINO_CLI",
                "exit_code": 1,
                "error": f"arduino-cli.exe not found at {arduino_cli}",
            }
        )
        return results

    matched_count = 0
    for name, kind, sketch_dir in SKETCHES:
        if sketch_filter and name != sketch_filter:
            continue
        matched_count += 1
        build_dir = base_temp / name
        out_dir = base_temp / f"{name}_out"
        build_dir.mkdir(parents=True, exist_ok=True)
        out_dir.mkdir(parents=True, exist_ok=True)

        cmd = [
            str(arduino_cli),
            "compile",
            "--fqbn",
            fqbn,
            "--build-path",
            str(build_dir),
            "--output-dir",
            str(out_dir),
            str(sketch_dir),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
            rc = proc.returncode
        except OSError as exc:
            combined = str(exc)
            rc = getattr(exc, "winerror", -1)

        bins: list[dict[str, str]] = []
        if rc == 0:
            for bin_path in sorted(out_dir.glob("*.bin")):
                bins.append({"path": str(bin_path), "sha256": sha256_file(bin_path)})

        status = "PASS" if rc == 0 else "FAIL"
        if rc != 0 and (
            "Arduino15" in combined
            or "No platforms installed" in combined
            or "downloads.arduino.cc" in combined
            or "Illegal System DLL Relocation" in combined
            or "Access is denied" in combined
        ):
            status = "BLOCKED_SANDBOX_OR_UNCONFIGURED_CORE"

        results.append(
            {
                "name": name,
                "kind": kind,
                "sketch_dir": str(sketch_dir),
                "build_dir": str(build_dir),
                "output_dir": str(out_dir),
                "fqbn": fqbn,
                "status": status,
                "exit_code": rc,
                "sizes": parse_arduino_sizes(combined),
                "binaries": bins,
                "output_tail": combined.splitlines()[-20:],
            }
        )
    if sketch_filter and matched_count == 0:
        results.append(
            {
                "name": sketch_filter,
                "kind": "unknown",
                "sketch_dir": "",
                "build_dir": "",
                "status": "FAIL",
                "exit_code": 1,
                "error": f"No Arduino sketch matched filter {sketch_filter!r}",
            }
        )
    return results


def _idf_cmd_prefix(idf_py: str) -> list[str]:
    if Path(idf_py).suffix.lower() == ".py":
        return [sys.executable, idf_py]
    return [idf_py]


def parse_idf_version(text: str) -> tuple[int, int, int] | None:
    m = re.search(r"v?(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def probe_and_build_idf(check_only: bool) -> dict[str, Any]:
    idf_py = shutil.which("idf.py")
    info: dict[str, Any] = {
        "idf_py_path": idf_py,
        "idf_path_env": os.environ.get("IDF_PATH"),
        "detected_version": None,
        "meets_6_0_1": False,
        "builds": [],
        "setup_instructions": [
            "1. Install ESP-IDF >= 6.0.1 (release/v6.1 preferred; IDF 5.x is NOT supported for Xiaozhi SHA e954b6b3).",
            "2. Activate environment in PowerShell: & $env:IDF_PATH\\export.ps1",
            "3. Run sequential builds in isolated build dirs:",
            "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\esp-idf-diag -C firmware\\esp-idf-diag set-target esp32s3",
            "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\esp-idf-diag -C firmware\\esp-idf-diag build",
            "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\no-amp -C firmware\\esp-idf-diag -D \"SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.no_amp.defaults\" build",
            "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\amp -C firmware\\esp-idf-diag -D \"SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.with_amp.defaults\" build",
        ],
    }
    if not idf_py:
        info["status"] = "IDF_NOT_INSTALLED"
        return info

    ver_proc = subprocess.run([*_idf_cmd_prefix(idf_py), "--version"], capture_output=True, text=True, check=False)
    ver_out = (ver_proc.stdout + "\n" + ver_proc.stderr).strip()
    info["detected_version"] = ver_out
    parsed = parse_idf_version(ver_out)
    info["meets_6_0_1"] = bool(parsed and parsed >= (6, 0, 1))

    if not info["meets_6_0_1"]:
        info["status"] = "IDF_VERSION_BELOW_6_0_1"
        return info

    if check_only:
        info["status"] = "PROBE_ONLY_READY"
        return info

    diag_dir = FIRMWARE_DIR / "esp-idf-diag"
    base_idf_build = Path(tempfile.gettempdir()) / "khanhchos_build" / "idf"
    targets = [
        ("esp-idf-diag", "sdkconfig.defaults", False),
        ("no-amp", "sdkconfig.defaults;sdkconfig.no_amp.defaults", False),
        ("amp", "sdkconfig.defaults;sdkconfig.with_amp.defaults", True),
    ]
    info["setup_instructions"] = [
        "1. Install ESP-IDF >= 6.0.1 (release/v6.1 preferred; IDF 5.x is NOT supported for Xiaozhi SHA e954b6b3).",
        "2. Activate environment in PowerShell: & $env:IDF_PATH\\export.ps1",
        "3. Run sequential builds in isolated build dirs AND isolated -DSDKCONFIG files:",
        "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\esp-idf-diag -C firmware\\esp-idf-diag -DSDKCONFIG=$env:TEMP\\khanhchos_build\\idf\\esp-idf-diag\\sdkconfig.diag -DSDKCONFIG_DEFAULTS=sdkconfig.defaults build",
        "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\no-amp -C firmware\\esp-idf-diag -DSDKCONFIG=$env:TEMP\\khanhchos_build\\idf\\no-amp\\sdkconfig.no_amp \"-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.no_amp.defaults\" build",
        "   idf.py -B $env:TEMP\\khanhchos_build\\idf\\amp -C firmware\\esp-idf-diag -DSDKCONFIG=$env:TEMP\\khanhchos_build\\idf\\amp\\sdkconfig.amp \"-DSDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.with_amp.defaults\" build",
    ]
    for name, sdk_defaults, expect_amp in targets:
        bdir = base_idf_build / name
        bdir.mkdir(parents=True, exist_ok=True)
        sdkconfig_path = bdir / f"sdkconfig.{name}"
        if sdkconfig_path.exists():
            sdkconfig_path.unlink()
        cmd = [
            *_idf_cmd_prefix(idf_py),
            "-B",
            str(bdir),
            "-C",
            str(diag_dir),
            f"-DSDKCONFIG={sdkconfig_path}",
            f"-DSDKCONFIG_DEFAULTS={sdk_defaults}",
            "build",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        bins = []
        config_verified = False
        config_error = None
        if proc.returncode == 0:
            for b in sorted(bdir.glob("*.bin")):
                bins.append({"path": str(b), "sha256": sha256_file(b)})
            if sdkconfig_path.exists():
                sdk_text = sdkconfig_path.read_text(encoding="utf-8", errors="replace")
                amp_enabled = "CONFIG_KHANHCHOS_DIAG_ENABLE_AMP=y" in sdk_text
                if amp_enabled == expect_amp:
                    config_verified = True
                else:
                    config_error = (
                        f"Effective CONFIG_KHANHCHOS_DIAG_ENABLE_AMP={amp_enabled} != expected {expect_amp}"
                    )
            else:
                config_error = f"Expected profile sdkconfig missing: {sdkconfig_path}"
        ok = (proc.returncode == 0) and config_verified
        info["builds"].append(
            {
                "name": name,
                "build_dir": str(bdir),
                "sdkconfig_path": str(sdkconfig_path),
                "sdkconfig_defaults": sdk_defaults,
                "expected_amp": expect_amp,
                "config_verified": config_verified,
                "config_error": config_error,
                "exit_code": proc.returncode,
                "status": "PASS" if ok else "FAIL",
                "binaries": bins,
                "output_tail": (proc.stdout + "\n" + proc.stderr).splitlines()[-20:],
            }
        )
    info["status"] = "BUILT" if all(b["status"] == "PASS" for b in info["builds"]) else "BUILD_FAILED"
    return info


def resolve_arduino_cli_path(arduino_cfg: dict[str, Any]) -> Path:
    if sys.platform.startswith("linux"):
        cli = shutil.which("arduino-cli")
        if cli:
            return Path(cli)
    return Path(arduino_cfg["arduino_cli_path"])


def main() -> int:
    parser = argparse.ArgumentParser(description="KhanhChos Firmware Build & Verification Tool")
    parser.add_argument("--check-only", action="store_true", help="Run read-only offline validations and tool probes without building binaries or writing files")
    parser.add_argument("--arduino-only", action="store_true", help="Build & verify Arduino ESP32-S3 sketches even when ESP-IDF is not installed")
    parser.add_argument("--run-gpp", action="store_true", help="Allow temp stub generation for g++ syntax check even with --check-only")
    parser.add_argument("--write-manifest", action="store_true", help="Explicitly write build_manifest.json (always enabled outside --check-only)")
    parser.add_argument("--sketch", type=str, default=None, help="Optional single Arduino sketch name to compile")
    args = parser.parse_args()

    upstream_pin = json.loads(UPSTREAM_PIN_PATH.read_text(encoding="utf-8"))
    arduino_cfg = upstream_pin["host_tools"]["arduino_esp32"]
    arduino_cli_path = resolve_arduino_cli_path(arduino_cfg)

    overlay_errors = (
        apply_overlay.validate_config_json(CONFIG_JSON_PATH)
        + apply_overlay.validate_config_h(CONFIG_H_PATH)
        + apply_overlay.validate_single_declare_board(BOARD_DIR)
    )
    partitions_res = validate_partitions_csv(PARTITIONS_CSV_PATH)
    pinmap_res = validate_pinmap_parity()
    allow_gpp_stubs = (not args.check_only) or bool(args.run_gpp)
    gpp_res = run_gpp_config_h_syntax_check(allow_temp_writes=allow_gpp_stubs)
    sketch_static_res = validate_sketches_static()

    if args.check_only:
        arduino_res = {
            "mode": "check-only",
            "arduino_cli_path": str(arduino_cli_path),
            "arduino_cli_exists": arduino_cli_path.exists(),
            "fqbn": arduino_cfg["fqbn"],
            "builds": [],
        }
    else:
        arduino_res = {
            "mode": "compile",
            "arduino_cli_path": str(arduino_cli_path),
            "arduino_cli_exists": arduino_cli_path.exists(),
            "fqbn": arduino_cfg["fqbn"],
            "builds": compile_arduino_sketches(
                arduino_cli_path,
                arduino_cfg["fqbn"],
                args.sketch,
            ),
        }

    idf_res = probe_and_build_idf(check_only=(args.check_only or args.arduino_only))
    if args.arduino_only and idf_res.get("status") == "PROBE_ONLY_READY":
        idf_res["status"] = "SKIPPED_ARDUINO_ONLY"

    manifest = {
        "schema_version": "1.0.0",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "check-only" if args.check_only else ("arduino-only" if args.arduino_only else "full-build"),
        "upstream_sha": upstream_pin["upstream"]["pinned_sha"],
        "checks": {
            "overlay_validation": {
                "passed": len(overlay_errors) == 0,
                "errors": overlay_errors,
            },
            "partitions_16m": partitions_res,
            "pinmap_parity": pinmap_res,
            "gpp_config_h_syntax": gpp_res,
            "sketches_static": sketch_static_res,
        },
        "arduino_cli": arduino_res,
        "esp_idf": idf_res,
    }

    wrote_manifest = False
    if (not args.check_only) or args.write_manifest:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        wrote_manifest = True

    print(f"Manifest written: {REPORT_PATH if wrote_manifest else '(skipped in --check-only mode)'}")
    print(f"  Overlay validation : {'PASS' if not overlay_errors else 'FAIL'}")
    print(f"  Partitions 16M CSV : {'PASS' if partitions_res['passed'] else 'FAIL'}")
    print(f"  Pinmap parity      : {'PASS' if pinmap_res['passed'] else 'FAIL'}")
    print(f"  g++ config.h check : {gpp_res['status']}")
    print(f"  Sketches static    : {'PASS' if sketch_static_res['passed'] else 'FAIL'}")
    print(f"  ESP-IDF probe      : {idf_res['status']}")
    if not args.check_only:
        for b in arduino_res["builds"]:
            print(f"  Arduino [{b['name']}] : {b['status']} (exit={b['exit_code']})")

    hard_failures = bool(overlay_errors) or (not partitions_res["passed"]) or (not pinmap_res["passed"]) or (not sketch_static_res["passed"])
    if gpp_res["status"] == "FAIL":
        hard_failures = True
    if not args.check_only:
        builds = arduino_res.get("builds", [])
        if not builds or any(b.get("status") != "PASS" for b in builds):
            hard_failures = True
        if not args.arduino_only and idf_res["status"] != "BUILT":
            print(
                f"[ERROR] Full build requires ESP-IDF >= 6.0.1 build to pass (status={idf_res['status']}). "
                "Pass --arduino-only to build only Arduino ESP32-S3 sketches.",
                file=sys.stderr,
            )
            hard_failures = True
    return 1 if hard_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
