#!/usr/bin/env python3
"""Reproducible overlay applicator and validator for KhanhChos Xiaozhi ESP32-S3-CAM N16R8.

Applies the custom board directory `main/boards/khanhchos-s3-cam-n16r8/` and patches
`main/Kconfig.projbuild` and `main/CMakeLists.txt` on a clean `78/xiaozhi-esp32`
checkout pinned at SHA `e954b6b32bab1eb660df8a96919494d849d1dcba`.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


OVERLAY_ROOT = Path(__file__).resolve().parent
PATCH_SPEC_PATH = OVERLAY_ROOT / "patches" / "kconfig_cmake_entries.json"
BOARD_SRC_DIR = OVERLAY_ROOT / "main" / "boards" / "khanhchos-s3-cam-n16r8"

BEGIN_KCONFIG_BOARD = "# --- BEGIN KHANHCHOS BOARD ENTRY ---"
END_KCONFIG_BOARD = "# --- END KHANHCHOS BOARD ENTRY ---"
BEGIN_KCONFIG_MENU = "# --- BEGIN KHANHCHOS OPTIONS MENU ---"
END_KCONFIG_MENU = "# --- END KHANHCHOS OPTIONS MENU ---"
BEGIN_CMAKE_BLOCK = "# --- BEGIN KHANHCHOS BOARD CMAKE ---"
END_CMAKE_BLOCK = "# --- END KHANHCHOS BOARD CMAKE ---"


def load_patch_spec() -> dict[str, Any]:
    with PATCH_SPEC_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def check_git_sha(target: Path, expected_sha: str, allow_mismatch: bool) -> list[str]:
    messages: list[str] = []
    if not (target / ".git").exists():
        messages.append("INFO: Target has no .git metadata; skipping git HEAD SHA verification.")
        return messages

    proc = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to query git HEAD in {target}: {proc.stderr.strip()}")
    actual_sha = proc.stdout.strip()
    if actual_sha != expected_sha:
        msg = f"Target git HEAD is {actual_sha}, expected pinned SHA {expected_sha}."
        if not allow_mismatch:
            raise RuntimeError(msg + " Pass --allow-sha-mismatch to override.")
        messages.append(f"WARN: {msg}")
    else:
        messages.append(f"OK: Target git HEAD matches pinned SHA {expected_sha}.")
    return messages


def find_board_choice_span(lines: list[str]) -> tuple[int, int]:
    """Return (choice_line_idx, endchoice_line_idx) for `choice BOARD_TYPE`."""
    choice_idx = -1
    for idx, line in enumerate(lines):
        if re.match(r"^\s*choice\s+BOARD_TYPE\b", line.lstrip("\ufeff")):
            choice_idx = idx
            break
    if choice_idx == -1:
        raise ValueError("Could not find `choice BOARD_TYPE` in main/Kconfig.projbuild.")

    for idx in range(choice_idx + 1, len(lines)):
        if re.match(r"^\s*endchoice\b", lines[idx].lstrip("\ufeff")):
            return choice_idx, idx
    raise ValueError("Could not find matching `endchoice` for `choice BOARD_TYPE`.")


def patch_kconfig_text(original: str, spec: dict[str, Any]) -> tuple[str, bool]:
    kcfg = spec["kconfig_projbuild"]
    board_symbol = spec["board_kconfig_symbol"]
    if board_symbol in original and "KHANHCHOS_ENABLE_SPEAKER_AMP" in original:
        return original, False

    lines = original.splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    _, endchoice_idx = find_board_choice_span(lines)

    board_lines = [BEGIN_KCONFIG_BOARD] + kcfg["board_choice_entry"] + [END_KCONFIG_BOARD]
    menu_lines = [BEGIN_KCONFIG_MENU] + kcfg["feature_submenu_entry"] + [END_KCONFIG_MENU]

    board_block = "".join(item + newline for item in board_lines)
    menu_block = "".join(item + newline for item in menu_lines)

    updated: list[str] = []
    for idx, line in enumerate(lines):
        if idx == endchoice_idx:
            if board_symbol not in original:
                updated.append(board_block)
            updated.append(line)
            if "KHANHCHOS_ENABLE_SPEAKER_AMP" not in original:
                updated.append(menu_block)
        else:
            updated.append(line)
    return "".join(updated), True


def detect_cmake_dir_var(cmake_text: str, spec: dict[str, Any]) -> str:
    cmake_spec = spec["main_cmake"]
    preferred = cmake_spec["preferred_dir_var"]
    legacy = cmake_spec["legacy_dir_var"]
    if re.search(rf"set\s*\(\s*{re.escape(preferred)}\b", cmake_text):
        return preferred
    if re.search(rf"set\s*\(\s*{re.escape(legacy)}\b", cmake_text):
        return legacy
    return preferred


def find_board_cmake_endif(lines: list[str]) -> int:
    """Locate the `endif()` closing the `if(CONFIG_BOARD_TYPE_...)` chain."""
    start_idx = -1
    for idx, line in enumerate(lines):
        cleaned = line.lstrip("\ufeff")
        if re.match(r"^\s*if\s*\(\s*CONFIG_BOARD_TYPE_", cleaned, re.IGNORECASE):
            start_idx = idx
            break
    if start_idx == -1:
        raise ValueError("Could not find `if(CONFIG_BOARD_TYPE_...)` chain in main/CMakeLists.txt.")

    depth = 0
    for idx in range(start_idx, len(lines)):
        stripped = lines[idx].lstrip("\ufeff").split("#", 1)[0].strip()
        if re.match(r"^if\s*\(", stripped, re.IGNORECASE):
            depth += 1
        elif re.match(r"^endif\s*\(", stripped, re.IGNORECASE):
            depth -= 1
            if depth == 0:
                return idx
    raise ValueError("Could not find matching `endif()` for `if(CONFIG_BOARD_TYPE_...)` chain.")


def patch_cmake_text(original: str, spec: dict[str, Any]) -> tuple[str, bool]:
    cmake_spec = spec["main_cmake"]
    if "CONFIG_BOARD_TYPE_KHANHCHOS_S3_CAM_N16R8" in original:
        return original, False

    lines = original.splitlines(keepends=True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    endif_idx = find_board_cmake_endif(lines)
    dir_var = detect_cmake_dir_var(original, spec)
    board_dir = spec["board_type"]

    block_lines = [
        f"{BEGIN_CMAKE_BLOCK}",
        f"{cmake_spec['branch_condition']}",
        f"    set({dir_var} \"{board_dir}\")",
    ]
    for font_line in cmake_spec["font_entries"]:
        block_lines.append(f"    {font_line}")
    block_lines.append(f"{END_CMAKE_BLOCK}")
    cmake_block = "".join(item + newline for item in block_lines)

    updated = lines[:endif_idx] + [cmake_block] + lines[endif_idx:]
    return "".join(updated), True


def validate_config_json(config_json_path: Path) -> list[str]:
    errors: list[str] = []
    if not config_json_path.exists():
        return [f"Missing file: {config_json_path}"]

    try:
        data = json.loads(config_json_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"Invalid JSON in {config_json_path}: {exc}"]

    if data.get("type") != "khanhchos-s3-cam-n16r8":
        errors.append(f"config.json `type` must be 'khanhchos-s3-cam-n16r8', got {data.get('type')!r}")
    if data.get("target") != "esp32s3":
        errors.append(f"config.json `target` must be 'esp32s3', got {data.get('target')!r}")

    builds = {b.get("name"): b for b in data.get("builds", []) if isinstance(b, dict)}
    expected_builds = {
        "khanhchos-s3-cam-n16r8-no-amp": ("CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP=n", "CONFIG_KHANHCHOS_ENABLE_CAMERA=n"),
        "khanhchos-s3-cam-n16r8-amp": ("CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP=y", "CONFIG_KHANHCHOS_ENABLE_CAMERA=n"),
        "khanhchos-s3-cam-n16r8-cam-lab": ("CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP=n", "CONFIG_KHANHCHOS_ENABLE_CAMERA=y"),
    }
    if set(builds.keys()) != set(expected_builds.keys()):
        errors.append(f"config.json builds mismatch: expected {sorted(expected_builds)}, got {sorted(builds)}")
        return errors

    required_common = [
        "CONFIG_ESPTOOLPY_FLASHMODE_QIO=y",
        "CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y",
        "CONFIG_SPIRAM=y",
        "CONFIG_SPIRAM_MODE_OCT=y",
        "CONFIG_PARTITION_TABLE_CUSTOM=y",
        "CONFIG_PARTITION_TABLE_CUSTOM_FILENAME=\"partitions/v2/16m.csv\"",
        "CONFIG_LCD_ST7789_240X240=y",
        "CONFIG_LANGUAGE_VI_VN=y",
        "CONFIG_OTA_URL=\"\"",
    ]
    for name, (amp_flag, cam_flag) in expected_builds.items():
        appended = builds[name].get("sdkconfig_append", [])
        for req in required_common + [amp_flag, cam_flag]:
            if req not in appended:
                errors.append(f"Build '{name}' missing sdkconfig_append entry: {req}")

    return errors


def validate_config_h(config_h_path: Path) -> list[str]:
    errors: list[str] = []
    if not config_h_path.exists():
        return [f"Missing file: {config_h_path}"]

    text = config_h_path.read_text(encoding="utf-8")
    required_defines = [
        ("DISPLAY_SCLK_PIN", "GPIO_NUM_21"),
        ("DISPLAY_MOSI_PIN", "GPIO_NUM_47"),
        ("DISPLAY_DC_PIN", "GPIO_NUM_14"),
        ("DISPLAY_RST_PIN", "GPIO_NUM_2"),
        ("DISPLAY_CS_PIN", "GPIO_NUM_38"),
        ("DISPLAY_BACKLIGHT_PIN", "GPIO_NUM_NC"),
        ("AUDIO_I2S_MIC_GPIO_SCK", "GPIO_NUM_41"),
        ("AUDIO_I2S_MIC_GPIO_WS", "GPIO_NUM_42"),
        ("AUDIO_I2S_MIC_GPIO_DIN", "GPIO_NUM_1"),
        ("AUDIO_INPUT_SAMPLE_RATE", "16000"),
        ("AUDIO_OUTPUT_SAMPLE_RATE", "24000"),
        ("DISPLAY_WIDTH", "240"),
        ("DISPLAY_HEIGHT", "240"),
        ("DISPLAY_INVERT_COLOR", "true"),
        ("DISPLAY_RGB_ORDER", "LCD_RGB_ELEMENT_ORDER_RGB"),
    ]
    for macro, value in required_defines:
        if not re.search(rf"^\s*#define\s+{re.escape(macro)}\s+{re.escape(value)}\b", text, re.MULTILINE):
            errors.append(f"config.h missing expected `#define {macro} {value}`")

    if "#ifdef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP" not in text:
        errors.append("config.h missing `#ifdef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP` guard")
    if "#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA" not in text:
        errors.append("config.h missing `#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA` guard")
    if "PROVISIONAL_UNVERIFIED" not in text:
        errors.append("config.h missing PROVISIONAL_UNVERIFIED warning comment for camera D0-D7")

    # Verify GPIO48 single ownership inside CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP branch.
    amp_branch = re.search(
        r"#ifdef\s+CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP(.*?)#else(.*?)#endif",
        text,
        re.DOTALL,
    )
    if not amp_branch:
        errors.append("config.h missing `#ifdef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP ... #else ... #endif` block")
    else:
        if not re.search(r"#define\s+BUILTIN_LED_GPIO\s+GPIO_NUM_NC\b", amp_branch.group(1)):
            errors.append("config.h must define BUILTIN_LED_GPIO as GPIO_NUM_NC when speaker amp is enabled")
        if not re.search(r"#define\s+AUDIO_I2S_SPK_GPIO_DOUT\s+GPIO_NUM_48\b", amp_branch.group(1)):
            errors.append("config.h must assign AUDIO_I2S_SPK_GPIO_DOUT to GPIO_NUM_48 when speaker amp is enabled")
        if not re.search(r"#define\s+BUILTIN_LED_GPIO\s+GPIO_NUM_48\b", amp_branch.group(2)):
            errors.append("config.h must assign BUILTIN_LED_GPIO to GPIO_NUM_48 when speaker amp is disabled")

    # Verify no peripheral macro assigns GPIO19 or GPIO20 (Native USB OTG).
    for match in re.finditer(r"^\s*#define\s+([A-Z0-9_]+)\s+GPIO_NUM_(19|20)\b", text, re.MULTILINE):
        errors.append(f"config.h assigns reserved Native USB GPIO{match.group(2)} to {match.group(1)}")

    return errors


def validate_single_declare_board(board_dir: Path) -> list[str]:
    errors: list[str] = []
    cc_files = sorted(list(board_dir.glob("*.cc")) + list(board_dir.glob("*.cpp")))
    if not cc_files:
        return [f"No .cc/.cpp board files found in {board_dir}"]

    matches: list[tuple[Path, str]] = []
    for path in cc_files:
        content = path.read_text(encoding="utf-8")
        for m in re.finditer(r"^\s*DECLARE_BOARD\s*\(\s*([A-Za-z0-9_]+)\s*\)\s*;", content, re.MULTILINE):
            matches.append((path, m.group(1)))

    if len(matches) != 1:
        errors.append(f"Expected exactly 1 DECLARE_BOARD(...) in {board_dir}, found {len(matches)}: {matches}")
    elif matches[0][1] != "KhanhChosS3CamBoard":
        errors.append(f"Expected DECLARE_BOARD(KhanhChosS3CamBoard), found DECLARE_BOARD({matches[0][1]})")
    return errors


def verify_target(target: Path, spec: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    board_dir = target / "main" / "boards" / spec["board_type"]
    errors.extend(validate_config_json(board_dir / "config.json"))
    errors.extend(validate_config_h(board_dir / "config.h"))
    errors.extend(validate_single_declare_board(board_dir))

    kconfig_path = target / spec["kconfig_projbuild"]["target_file"]
    if not kconfig_path.exists():
        errors.append(f"Missing {kconfig_path}")
    else:
        kconfig_text = kconfig_path.read_text(encoding="utf-8-sig")
        for sym in ("BOARD_TYPE_KHANHCHOS_S3_CAM_N16R8", "KHANHCHOS_ENABLE_SPEAKER_AMP", "KHANHCHOS_ENABLE_CAMERA"):
            if sym not in kconfig_text:
                errors.append(f"{kconfig_path} missing Kconfig symbol `{sym}`")
        try:
            lines = kconfig_text.splitlines(keepends=True)
            c_idx, e_idx = find_board_choice_span(lines)
            choice_block = "".join(lines[c_idx : e_idx + 1])
            if "BOARD_TYPE_KHANHCHOS_S3_CAM_N16R8" not in choice_block:
                errors.append("BOARD_TYPE_KHANHCHOS_S3_CAM_N16R8 is not inside `choice BOARD_TYPE ... endchoice`")
        except ValueError as exc:
            errors.append(str(exc))

    cmake_path = target / spec["main_cmake"]["target_file"]
    if not cmake_path.exists():
        errors.append(f"Missing {cmake_path}")
    else:
        cmake_text = cmake_path.read_text(encoding="utf-8-sig")
        if "elseif(CONFIG_BOARD_TYPE_KHANHCHOS_S3_CAM_N16R8)" not in cmake_text:
            errors.append(f"{cmake_path} missing `elseif(CONFIG_BOARD_TYPE_KHANHCHOS_S3_CAM_N16R8)`")
        if spec["board_type"] not in cmake_text:
            errors.append(f"{cmake_path} missing board directory string `{spec['board_type']}`")
        if "BUILTIN_TEXT_FONT" not in cmake_text:
            errors.append(f"{cmake_path} missing BUILTIN_TEXT_FONT setting")

    return errors


def apply_overlay(target: Path, dry_run: bool, allow_sha_mismatch: bool) -> int:
    spec = load_patch_spec()
    if not target.is_dir():
        print(f"ERROR: Target directory does not exist: {target}", file=sys.stderr)
        return 2

    for msg in check_git_sha(target, spec["pinned_upstream_sha"], allow_sha_mismatch):
        print(msg)

    kconfig_path = target / spec["kconfig_projbuild"]["target_file"]
    cmake_path = target / spec["main_cmake"]["target_file"]
    for req in (kconfig_path, cmake_path):
        if not req.exists():
            print(f"ERROR: Required upstream file missing: {req}", file=sys.stderr)
            return 2

    kconfig_orig = kconfig_path.read_text(encoding="utf-8-sig")
    cmake_orig = cmake_path.read_text(encoding="utf-8-sig")
    kconfig_new, kconfig_changed = patch_kconfig_text(kconfig_orig, spec)
    cmake_new, cmake_changed = patch_cmake_text(cmake_orig, spec)

    dest_board_dir = target / "main" / "boards" / spec["board_type"]
    src_files = sorted(p for p in BOARD_SRC_DIR.rglob("*") if p.is_file())

    if dry_run:
        print(f"[DRY-RUN] Would copy {len(src_files)} files from {BOARD_SRC_DIR} -> {dest_board_dir}")
        for f in src_files:
            print(f"  - {f.relative_to(BOARD_SRC_DIR)}")
        print(f"[DRY-RUN] {kconfig_path}: {'WOULD PATCH' if kconfig_changed else 'ALREADY PATCHED'}")
        print(f"[DRY-RUN] {cmake_path}: {'WOULD PATCH' if cmake_changed else 'ALREADY PATCHED'}")
        # Validate our own overlay source files even in dry-run!
        src_errs = (
            validate_config_json(BOARD_SRC_DIR / "config.json")
            + validate_config_h(BOARD_SRC_DIR / "config.h")
            + validate_single_declare_board(BOARD_SRC_DIR)
        )
        if src_errs:
            for e in src_errs:
                print(f"ERROR: {e}", file=sys.stderr)
            return 1
        print("[DRY-RUN] Overlay source verification PASSED.")
        return 0

    dest_board_dir.mkdir(parents=True, exist_ok=True)
    for src_file in src_files:
        rel = src_file.relative_to(BOARD_SRC_DIR)
        dst_file = dest_board_dir / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)

    if kconfig_changed:
        kconfig_path.write_text(kconfig_new, encoding="utf-8")
    if cmake_changed:
        cmake_path.write_text(cmake_new, encoding="utf-8")

    print(f"Applied overlay to {dest_board_dir}")
    print(f"  Kconfig patched: {kconfig_changed} ({kconfig_path})")
    print(f"  CMakeLists patched: {cmake_changed} ({cmake_path})")

    errors = verify_target(target, spec)
    if errors:
        for err in errors:
            print(f"VERIFY ERROR: {err}", file=sys.stderr)
        return 1
    print("VERIFY PASSED: config.json, Kconfig, CMakeLists.txt, config.h, and single DECLARE_BOARD verified.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply or verify KhanhChos Xiaozhi ESP32-S3-CAM N16R8 overlay.")
    parser.add_argument("--target", type=Path, required=True, help="Path to clean 78/xiaozhi-esp32 checkout")
    parser.add_argument("--dry-run", action="store_true", help="Print planned changes without modifying --target")
    parser.add_argument("--check", action="store_true", help="Verify an already-patched --target without modifying it")
    parser.add_argument(
        "--allow-sha-mismatch",
        action="store_true",
        help="Allow non-pinned git HEAD SHA if --target has .git metadata",
    )
    args = parser.parse_args()

    if args.dry_run and args.check:
        print("ERROR: Use either --dry-run or --check, not both.", file=sys.stderr)
        return 2

    spec = load_patch_spec()
    if args.check:
        if not args.target.is_dir():
            print(f"ERROR: Target directory does not exist: {args.target}", file=sys.stderr)
            return 2
        for msg in check_git_sha(args.target, spec["pinned_upstream_sha"], args.allow_sha_mismatch):
            print(msg)
        errors = verify_target(args.target, spec)
        if errors:
            for err in errors:
                print(f"CHECK ERROR: {err}", file=sys.stderr)
            return 1
        print("CHECK PASSED: all overlay files, Kconfig, CMake, config.h, and single DECLARE_BOARD verified.")
        return 0

    try:
        return apply_overlay(args.target, args.dry_run, args.allow_sha_mismatch)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
