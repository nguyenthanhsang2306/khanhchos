#!/usr/bin/env python3
"""Generate hardware deliverables from hardware/pinmap.json after validation.

Generates:
  - hardware/generated/khanhchos_pins.h
  - hardware/generated/wiring_table.md
  - hardware/generated/wiring_diagram.svg
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path
from typing import Any

HARDWARE_DIR = Path(__file__).resolve().parent
if str(HARDWARE_DIR) not in sys.path:
    sys.path.insert(0, str(HARDWARE_DIR))

from pin_validator import validate_profile  # noqa: E402

PINMAP_PATH = HARDWARE_DIR / "pinmap.json"
GENERATED_DIR = HARDWARE_DIR / "generated"
TARGET_PROFILE = "pcb_v1695_locked"


def _pin_by_net(pins: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(p["net"]): p for p in pins}


def _gpio_str(pin: dict[str, Any]) -> str:
    gpio = pin.get("gpio")
    if gpio is None:
        return str(pin.get("power_rail") or "POWER_TIE")
    return f"GPIO{gpio}"


def generate_c_header(
    pinmap: dict[str, Any],
    profile_name: str,
    validation: dict[str, Any],
) -> str:
    meta = pinmap.get("metadata", {})
    constraints = pinmap.get("mcu_constraints", {})
    profile = pinmap["profiles"][profile_name]
    pins = _pin_by_net(profile["pins"])

    onboard = constraints.get("onboard_peripherals", {})
    rgb_gpio = onboard.get("rgb_led", 48)
    io2_gpio = onboard.get("led_io2", 2)
    uart0 = constraints.get("uart0_ch343p", [43, 44])
    usb_otg = constraints.get("native_usb_otg", [19, 20])

    lines = [
        "/*",
        " * AUTO-GENERATED FILE — DO NOT HAND-EDIT.",
        " * Source   : hardware/pinmap.json",
        f" * Profile  : {profile_name}",
        f" * Status   : PARTIAL_VERIFIED_ST7789_ONLY ({validation['status']})",
        f" * Board    : {meta.get('board_sku')} | {meta.get('pcb_marking')}",
        f" * Upstream : {meta.get('xiaozhi_upstream_repo')} @ {meta.get('xiaozhi_upstream_sha')}",
        " *",
        " * WARNING — PARTIAL_VERIFIED_ST7789_ONLY:",
        f" *   - can_export_formal_solder_diagram = {str(validation['can_export_formal_solder_diagram']).lower()}",
        f" *   - can_emit_peripheral_flash_cmd    = {str(validation['can_emit_peripheral_flash_cmd']).lower()}",
        " *   - ST7789 1.54\" Ver:1.1 is HARDWARE_VERIFIED (Step 3 PASS up to 40 MHz SPI2).",
        " *   - INMP441 (Step 4) and MAX98357A (Step 5, GAP-03) are DESIGN_ONLY.",
        " *   - OV2640 D0-D7 permutation is PROVISIONAL_UNVERIFIED (GAP-02).",
        " *   - 16340 battery / 5V2A module is under SAFETY HOLD (GAP-01): USB power ONLY.",
        " */",
        "",
        "#pragma once",
        "#ifndef KHANHCHOS_PINS_H",
        "#define KHANHCHOS_PINS_H",
        "",
        '#define KHANHCHOS_PINMAP_SCHEMA_VERSION "' + str(pinmap.get("schema_version", "1.0.0")) + '"',
        '#define KHANHCHOS_PINMAP_PROFILE        "' + profile_name + '"',
        '#define KHANHCHOS_HW_STATUS             "PARTIAL_VERIFIED_ST7789_ONLY"',
        '#define KHANHCHOS_PCB_MARKING           "' + str(meta.get("pcb_marking", "")) + '"',
        '#define KHANHCHOS_XIAOZHI_UPSTREAM_SHA  "' + str(meta.get("xiaozhi_upstream_sha", "")) + '"',
        "",
        f"#define KHANHCHOS_CAN_EXPORT_FORMAL_SOLDER  {1 if validation['can_export_formal_solder_diagram'] else 0}",
        f"#define KHANHCHOS_CAN_EMIT_PERIPHERAL_FLASH {1 if validation['can_emit_peripheral_flash_cmd'] else 0}",
        "#define KHANHCHOS_USB_ONLY_POWER_HOLD       1",
        "#define KHANHCHOS_MICROSD_MUST_STAY_EMPTY   1",
        "",
        "/* -------------------------------------------------------------------------- */",
        "/* Fixed Carrier / Silicon-Reserved Pins (DO NOT REASSIGN)                    */",
        "/* Note: Physical carrier pads are separate from usable firmware macros.      */",
        "/* -------------------------------------------------------------------------- */",
        f"#define PIN_BOOT_BUTTON               {pins['BOOT_BUTTON']['gpio']}",
        f"#define KHANHCHOS_PCB_LED_IO2_GPIO    {io2_gpio}   /* Physical carrier pad: shared with ST7789_RST */",
        f"#define KHANHCHOS_PCB_RGB_LED_GPIO    {rgb_gpio}  /* Physical carrier pad: shared with MAX98357A_DIN */",
        f"#define PIN_USB_OTG_DM                {usb_otg[0]}",
        f"#define PIN_USB_OTG_DP                {usb_otg[1]}",
        f"#define PIN_UART0_TX                  {uart0[0]}",
        f"#define PIN_UART0_RX                  {uart0[1]}",
        "",
        "/* -------------------------------------------------------------------------- */",
        "/* Display: 1.54\" ST7789 240x240 SPI2 [HARDWARE_VERIFIED — Step 3 PASS]       */",
        "/* Real hardware power: VCC -> 5V (via U7 W206-3.3), BL -> 3V3, GND -> GND    */",
        "/* -------------------------------------------------------------------------- */",
        f"#define PIN_ST7789_SCL       {pins['ST7789_SCL']['gpio']}",
        f"#define PIN_ST7789_SDA       {pins['ST7789_SDA']['gpio']}",
        f"#define PIN_ST7789_DC        {pins['ST7789_DC']['gpio']}",
        f"#define PIN_ST7789_RST       {pins['ST7789_RST']['gpio']}   /* Shares onboard LED IO2 */",
        f"#define PIN_ST7789_CS        {pins['ST7789_CS']['gpio']}  /* Reuses SD_CMD; MicroSD slot MUST stay empty */",
        "#define ST7789_WIDTH         240",
        "#define ST7789_HEIGHT        240",
        "#define ST7789_SPI_FREQ_HZ   40000000UL",
        "#define ST7789_SPI_FALLBACK_HZ 20000000UL",
        "#define ST7789_MADCTL_ROT0   0x00",
        "#define ST7789_INVERT_COLORS 1",
        "#define ST7789_RGB_ORDER     1",
        "",
        "/* -------------------------------------------------------------------------- */",
        "/* Microphone: INMP441 I2S0 Simplex RX [DESIGN_ONLY — Step 4 Pending]         */",
        "/* STRICTLY 3.3V VDD (max 3.6V). NEVER connect to 5V. L/R tied to GND (Left). */",
        "/* -------------------------------------------------------------------------- */",
        f"#define PIN_INMP441_SCK      {pins['INMP441_SCK']['gpio']}",
        f"#define PIN_INMP441_WS       {pins['INMP441_WS']['gpio']}",
        f"#define PIN_INMP441_SD       {pins['INMP441_SD']['gpio']}",
        "#define INMP441_I2S_PORT     0",
        "#define INMP441_SAMPLE_RATE_HZ 16000",
        "#define INMP441_VDD_MV       3300",
        "",
        "/* -------------------------------------------------------------------------- */",
        "/* Speaker Amp: MAX98357A I2S1 Simplex TX [DESIGN_ONLY / MISSING — GAP-03]    */",
        "/* Speaker 8 Ohm 2 W MUST connect across OUT+/OUT- only (never GPIO or GND).  */",
        "/* -------------------------------------------------------------------------- */",
        "#if defined(CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP) && (CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP)",
        "  /* GPIO48 is reassigned to MAX98357A_DIN; onboard RGB LED MUST be disabled. */",
        "  #ifdef BUILTIN_LED_GPIO",
        "    #undef BUILTIN_LED_GPIO",
        "  #endif",
        "  #define BUILTIN_LED_GPIO             (-1)",
        "  #define KHANHCHOS_BUILTIN_LED_DISABLED 1",
        f"  #define PIN_MAX98357A_BCLK           {pins['MAX98357A_BCLK']['gpio']}  /* Reuses SD_CLK; keep SD slot empty */",
        f"  #define PIN_MAX98357A_LRC            {pins['MAX98357A_LRC']['gpio']}  /* Reuses SD_D0; keep SD slot empty */",
        f"  #define PIN_MAX98357A_DIN            {pins['MAX98357A_DIN']['gpio']}  /* Shares onboard RGB LED pin */",
        "  #define MAX98357A_I2S_PORT           1",
        "  #define MAX98357A_SAMPLE_RATE_HZ     24000",
        "#else",
        "  /* Profile keeps onboard RGB LED disabled by default on V1695; opt in via CONFIG_KHANHCHOS_USE_RGB_LED=1 */",
        "  #ifndef BUILTIN_LED_GPIO",
        "    #if defined(CONFIG_KHANHCHOS_USE_RGB_LED) && (CONFIG_KHANHCHOS_USE_RGB_LED)",
        "      #define BUILTIN_LED_GPIO KHANHCHOS_PCB_RGB_LED_GPIO",
        "    #else",
        "      #define BUILTIN_LED_GPIO (-1)",
        "    #endif",
        "  #endif",
        "  #define KHANHCHOS_BUILTIN_LED_DISABLED 1",
        f"  #define PIN_MAX98357A_BCLK_PLANNED   {pins['MAX98357A_BCLK']['gpio']}",
        f"  #define PIN_MAX98357A_LRC_PLANNED    {pins['MAX98357A_LRC']['gpio']}",
        f"  #define PIN_MAX98357A_DIN_PLANNED    {pins['MAX98357A_DIN']['gpio']}",
        "#endif",
        "",
        "/* -------------------------------------------------------------------------- */",
        "/* Camera: TY-OV2640-V1.0 DVP [D0-D7 PROVISIONAL_UNVERIFIED — GAP-02]         */",
        "/* Verify D0-D7 continuity/schematic against PCB V1695 before production use. */",
        "/* -------------------------------------------------------------------------- */",
        "#if defined(CONFIG_KHANHCHOS_ENABLE_CAMERA) && (CONFIG_KHANHCHOS_ENABLE_CAMERA)",
        f"  #define PIN_CAM_SIOD       {pins['CAM_SIOD']['gpio']}",
        f"  #define PIN_CAM_SIOC       {pins['CAM_SIOC']['gpio']}",
        f"  #define PIN_CAM_VSYNC      {pins['CAM_VSYNC']['gpio']}",
        f"  #define PIN_CAM_HREF       {pins['CAM_HREF']['gpio']}",
        f"  #define PIN_CAM_PCLK       {pins['CAM_PCLK']['gpio']}",
        f"  #define PIN_CAM_XCLK       {pins['CAM_XCLK']['gpio']}",
        f"  #define PIN_CAM_D0         {pins['CAM_D0']['gpio']}",
        f"  #define PIN_CAM_D1         {pins['CAM_D1']['gpio']}",
        f"  #define PIN_CAM_D2         {pins['CAM_D2']['gpio']}",
        f"  #define PIN_CAM_D3         {pins['CAM_D3']['gpio']}",
        f"  #define PIN_CAM_D4         {pins['CAM_D4']['gpio']}",
        f"  #define PIN_CAM_D5         {pins['CAM_D5']['gpio']}",
        f"  #define PIN_CAM_D6         {pins['CAM_D6']['gpio']}",
        f"  #define PIN_CAM_D7         {pins['CAM_D7']['gpio']}",
        "  #define PIN_CAM_PWDN       (-1)",
        "  #define PIN_CAM_RESET      (-1)",
        "  #define KHANHCHOS_CAM_D0_D7_VERIFIED 0",
        "#endif",
        "",
        "#endif /* KHANHCHOS_PINS_H */",
        "",
    ]
    return "\n".join(lines)


def generate_wiring_table_md(
    pinmap: dict[str, Any],
    profile_name: str,
    validation: dict[str, Any],
) -> str:
    meta = pinmap.get("metadata", {})
    constraints = pinmap.get("mcu_constraints", {})
    profile = pinmap["profiles"][profile_name]
    readme_pins = _pin_by_net(pinmap["profiles"]["readme_v4_2_provisional"]["pins"])
    locked_pins = _pin_by_net(profile["pins"])

    lines = [
        "# Bảng Đấu Nối Chuẩn PCB V1695 (`pcb_v1695_locked`) — KhanhChos Xiaozhi ESP32-S3",
        "",
        "> [!WARNING]",
        "> **TRẠNG THÁI XÁC MINH: `PARTIAL_VERIFIED_ST7789_ONLY`**",
        f"> - `can_export_formal_solder_diagram`: **`{validation['can_export_formal_solder_diagram']}`**",
        f"> - `can_emit_peripheral_flash_cmd`: **`{validation['can_emit_peripheral_flash_cmd']}`**",
        f"> - `can_compile_lab_unverified_targets`: **`{validation['can_compile_lab_unverified_targets']}`**",
        "> - Chỉ **Bo ESP32-S3 (Bước 1)** và **Màn hình ST7789 (Bước 3)** đã đo PASS trên phần cứng thật. Micro `INMP441` (Bước 4), ampli `MAX98357A` (Bước 5 — chưa mua `GAP-03`), và thứ tự `OV2640 D0–D7` (`GAP-02`) **chưa xác minh phần cứng**. Pin `16340` và mạch `5V 2A` bị **KHÓA AN TOÀN (`GAP-01`)**: chỉ cấp nguồn qua cổng **USB-UART (`CH343P`)**.",
        "",
        "## 1. Thông tin bo mạch & baseline nguồn",
        "",
        f"- **SKU / PCB:** `{meta.get('board_sku')}` · `{meta.get('pcb_marking')}`",
        f"- **Cầu USB–UART:** `{meta.get('usb_uart_bridge')}` (`GPIO43/44`) · **Native USB-OTG:** `GPIO19/20`",
        f"- **Camera gắn sẵn:** `{meta.get('camera_module')}`",
        f"- **LCD đã PASS:** `{meta.get('lcd_module')}`",
        f"- **Xiaozhi Upstream SHA:** `{meta.get('xiaozhi_upstream_sha')}`",
        "",
        "## 2. Bảng đấu nối chân chi tiết (`pcb_v1695_locked`)",
        "",
        "| Net | Subsystem | Owner | ESP32-S3 GPIO / Rail | Chiều | Điện áp | Verification Tier | Nguồn chứng cứ | Ghi chú & Chân dùng chung |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for pin in profile["pins"]:
        shared = ", ".join(pin.get("shared_with", [])) or "—"
        note = str(pin.get("notes", "")).replace("|", "\\|")
        evidence = str(pin.get("evidence_source", "")).replace("|", "\\|")
        lines.append(
            f"| `{pin['net']}` | `{pin['subsystem']}` | `{pin['owner']}` | "
            f"`{_gpio_str(pin)}` | `{pin['direction']}` | `{pin['rail_voltage']}` | "
            f"`{pin['verification_tier']}` | `{evidence}` | {note} *(shared: {shared})* |"
        )

    lines.extend(
        [
            "",
            "## 3. Các chân bị chiếm / bảo vệ trên ESP32-S3 N16R8 & PCB V1695",
            "",
            "| Nhóm | GPIO | Trạng thái | Lý do / Ràng buộc |",
            "| :--- | :--- | :--- | :--- |",
            f"| **Flash SPI (QIO 16 MB)** | `{constraints['flash_spi_reserved']}` | CẤM DÙNG | Bus Flash nội bộ, không đưa ra header (`FLASH_SPI_RESERVED`). |",
            f"| **Octal PSRAM (OPI 8 MB)** | `{constraints['octal_psram_r8_reserved']}` (in mặt sau: `{constraints['octal_psram_silkscreen_r8']}`) | CẤM DÙNG | Bus PSRAM Octal; chạm vào gây crash ngay khi bật OPI PSRAM. |",
            f"| **Native USB-OTG** | `{constraints['native_usb_otg']}` | GIỮ NGUYÊN | `D-/D+` của cổng `USB-OTG`; không dùng cho LCD SPI như bản mẫu upstream. |",
            f"| **UART0 (`CH343P`)** | `{constraints['uart0_ch343p']}` | GIỮ NGUYÊN | Cổng nạp & Serial Monitor `115200 baud` qua `USB-UART`. |",
            f"| **Strapping Pins** | `{constraints['strapping_pins']}` | HẠN CHẾ / CẢNH BÁO | `GPIO0` là nút `BOOT`; không kéo/lái output làm sai mức khởi động hoặc `VDD_SPI` (`GPIO45`). |",
            f"| **Khe MicroSD (`~`)** | `{constraints['onboard_peripherals']['microsd_slot']}` | **ĐỂ TRỐNG KHE THẺ** | Nhường `GPIO38` (`ST7789_CS`), `GPIO39` (`MAX98357A_BCLK`), `GPIO40` (`MAX98357A_LRC`). |",
            f"| **LED `IO2`** | `GPIO{constraints['onboard_peripherals']['led_io2']}` | Dùng chung có kiểm soát | `ST7789_RST` dùng `GPIO2`; LED `IO2` nháy khi reset LCD (đã PASS Bước 3). |",
            f"| **Onboard RGB LED** | `GPIO{constraints['onboard_peripherals']['rgb_led']}` | Tắt khi gắn ampli | `MAX98357A_DIN` dự kiến dùng `GPIO48` → bắt buộc `#undef BUILTIN_LED_GPIO` (`-1`). |",
            "",
            "## 4. Ghi chú xung đột với `README.md §4.2` (`GAP-05`) & Log `02_st7789_test.ino`",
            "",
            "1. **Xung đột `README.md §4.2` (đã bị thay thế bởi `pcb_v1695_locked`):**",
            "",
            "| Net | `README.md §4.2` (Cũ — Không dùng) | `pcb_v1695_locked` (Đang khóa) | Nguyên nhân thay đổi trên PCB V1695 |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )

    conflict_nets = [
        ("ST7789_RST", "GPIO48 là RGB LED trên PCB V1695; chuyển RST sang GPIO2 (LED IO2) — đã PASS Bước 3."),
        ("ST7789_CS", "Gán cứng GPIO38 (SD_CMD, giữ khe SD trống) thay vì nối GND để chủ động SPI CS."),
        ("ST7789_VCC", "Đấu thực tế `VCC -> 5V` (qua U7 W206-3.3) và `BL -> 3V3` vì V1695 chỉ có 1 chân `3V3`."),
        ("INMP441_SD", "Chuyển từ GPIO40 sang GPIO1 để nhường GPIO39/40 làm BCLK/LRC liên tiếp cho MAX98357A."),
        ("MAX98357A_LRC", "Chuyển từ GPIO38 sang GPIO40 (khi khe SD trống)."),
        ("MAX98357A_DIN", "Chuyển từ GPIO1 sang GPIO48 (tắt `BUILTIN_LED_GPIO`), hoặc dùng GPIO38 nếu kéo `TFT_CS=GND`."),
    ]
    for net, reason in conflict_nets:
        old_val = _gpio_str(readme_pins[net]) if net in readme_pins else "3V3 (ghi chú §4.2)"
        new_val = _gpio_str(locked_pins[net])
        lines.append(f"| `{net}` | `{old_val}` | `{new_val}` | {reason} |")

    lines.extend(
        [
            "",
            "2. **Ghi chú chuỗi log tĩnh trong `tests/arduino/02_st7789_test/02_st7789_test.ino`:**",
            "   - Hàm `printStatus()` (dòng 274) in chuỗi cố định `\"(BL=3V3, VCC=3V3)\"`, và comment dòng 15 ghi `VCC->3V3`.",
            "   - Đấu nối thực tế đã đo PASS trong `NHAT_KY_TIEN_DO.md` (Bước 3) và `02b`/`02c` là **`VCC -> 5V` (qua LDO `U7 W206-3.3` trên bo màn) và `BL -> 3V3`** (mức logic SPI vẫn là `3.3 V`).",
            "",
            "## 5. Cảnh báo kiểm tra & Cổng chứng cứ (`pin_validator.py`)",
            "",
            "### Check-Required Warnings",
        ]
    )
    for warn in validation["check_required_warnings"]:
        lines.append(f"- **`[{warn['code']}]`** {warn['message']}")

    lines.extend(["", "### Evidence Gates (Đang chặn xuất sơ đồ hàn chính thức & flash ngoại vi chưa kiểm thử)"])
    for gate in validation["evidence_gates"]:
        gap = f" (`{gate['gap_id']}`)" if gate.get("gap_id") else ""
        lines.append(f"- **`[{gate['code']}]`**{gap}: {gate['reason']}")

    lines.append("")
    return "\n".join(lines)


def _svg_card(
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    badge: str,
    border_col: str,
    badge_bg: str,
    rows: list[tuple[str, str]],
) -> str:
    parts = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="{border_col}" stroke-width="2.5"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="34" rx="10" fill="{border_col}"/>',
        f'<rect x="{x}" y="{y + 20}" width="{w}" height="14" fill="{border_col}"/>',
        f'<text x="{x + 12}" y="{y + 22}" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="bold" fill="#ffffff">{escape(title)}</text>',
        f'<rect x="{x + 10}" y="{y + 42}" width="{w - 20}" height="22" rx="5" fill="{badge_bg}" stroke="{border_col}" stroke-width="1"/>',
        f'<text x="{x + 18}" y="{y + 57}" font-family="Consolas, monospace" font-size="11.5" font-weight="bold" fill="#0f172a">{escape(badge)}</text>',
    ]
    cy = y + 84
    for left, right in rows:
        parts.append(
            f'<text x="{x + 12}" y="{cy}" font-family="Consolas, monospace" font-size="12" fill="#0f172a">'
            f'<tspan font-weight="bold">{escape(left)}</tspan> {escape(right)}</text>'
        )
        cy += 20
    return "\n  ".join(parts)


def generate_wiring_diagram_svg(
    pinmap: dict[str, Any],
    profile_name: str,
    validation: dict[str, Any],
) -> str:
    profile = pinmap["profiles"][profile_name]
    pins = _pin_by_net(profile["pins"])

    w, h = 1440, 1020
    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        '  <defs>',
        '    <marker id="arrowBlue" markerWidth="10" markerHeight="7" refX="8" refY="3.5" orient="auto">',
        '      <polygon points="0 0, 10 3.5, 0 7" fill="#0284c7"/>',
        '    </marker>',
        '    <marker id="arrowGreen" markerWidth="10" markerHeight="7" refX="8" refY="3.5" orient="auto">',
        '      <polygon points="0 0, 10 3.5, 0 7" fill="#16a34a"/>',
        '    </marker>',
        '    <marker id="arrowAmber" markerWidth="10" markerHeight="7" refX="8" refY="3.5" orient="auto">',
        '      <polygon points="0 0, 10 3.5, 0 7" fill="#d97706"/>',
        '    </marker>',
        '    <marker id="arrowRed" markerWidth="10" markerHeight="7" refX="8" refY="3.5" orient="auto">',
        '      <polygon points="0 0, 10 3.5, 0 7" fill="#dc2626"/>',
        '    </marker>',
        '  </defs>',
        f'  <rect x="0" y="0" width="{w}" height="{h}" fill="#f8fafc"/>',
        "",
        "  <!-- PROMINENT RED SAFETY & EVIDENCE GATE BANNER -->",
        '  <rect x="20" y="16" width="1400" height="78" rx="10" fill="#fef2f2" stroke="#dc2626" stroke-width="3.5"/>',
        '  <rect x="20" y="16" width="1400" height="28" rx="10" fill="#dc2626"/>',
        '  <rect x="20" y="34" width="1400" height="10" fill="#dc2626"/>',
        '  <text x="720" y="36" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="15" font-weight="bold" fill="#ffffff">'
        'WARNING: BLOCK-ONLY ILLUSTRATION (PARTIAL_VERIFIED_ST7789_ONLY) — NOT FOR BLIND SOLDERING'
        '</text>',
        '  <text x="720" y="64" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="bold" fill="#991b1b">'
        'KHONG DUNG HAN MU KHI CHUA CO SCHEMATIC PDF DAY DU CUA PCB V1695 (GAP-02) &amp; CHUA DO THONG MACH / JUMPER TAM!'
        '</text>',
        '  <text x="720" y="84" text-anchor="middle" font-family="Consolas, monospace" font-size="12" fill="#7f1d1d">'
        f'can_export_formal_solder_diagram={validation["can_export_formal_solder_diagram"]} | '
        f'can_emit_peripheral_flash_cmd={validation["can_emit_peripheral_flash_cmd"]} | '
        'USB POWER ONLY (GAP-01: 16340 BATTERY HOLD ACTIVE)'
        '</text>',
        "",
        "  <!-- TITLE SUBHEADER -->",
        '  <text x="24" y="118" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="bold" fill="#0f172a">'
        'KhanhChos Xiaozhi AI Robot — PCB V1695 Locked Block Architecture (ESP32-S3-CAM N16R8)'
        '</text>',
        '  <text x="24" y="138" font-family="Consolas, monospace" font-size="12" fill="#334155">'
        'Profile: pcb_v1695_locked | MCU: ESP32-S3 WROOM V1695 (16MB QIO Flash, 8MB OPI PSRAM) | Wire Rule: 22-24 AWG Power/Speaker, 0.1mm Signal-Only'
        '</text>',
        "",
        "  <!-- ROUTING LINES (UNDER CARDS) -->",
        "  <!-- CH343P USB-UART -> ESP32-S3 -->",
        '  <polyline points="420,235 500,235" fill="none" stroke="#0284c7" stroke-width="3" marker-end="url(#arrowBlue)"/>',
        '  <text x="460" y="226" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="bold" fill="#0369a1">5V + UART0</text>',
        "  <!-- ST7789 <-> ESP32-S3 -->",
        '  <polyline points="420,475 500,475" fill="none" stroke="#16a34a" stroke-width="3" marker-end="url(#arrowGreen)"/>',
        '  <text x="460" y="465" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="bold" fill="#15803d">SPI2 40MHz</text>',
        "  <!-- INMP441 -> ESP32-S3 -->",
        '  <polyline points="420,690 460,690 460,595 500,595" fill="none" stroke="#d97706" stroke-width="3" stroke-dasharray="7,4" marker-end="url(#arrowAmber)"/>',
        '  <text x="460" y="712" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="bold" fill="#b45309">I2S0 16kHz</text>',
        "  <!-- ESP32-S3 <-> OV2640 -->",
        '  <polyline points="940,310 1020,310" fill="none" stroke="#d97706" stroke-width="3" stroke-dasharray="7,4" marker-end="url(#arrowAmber)"/>',
        '  <text x="980" y="300" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="bold" fill="#b45309">DVP 14-pin</text>',
        "  <!-- ESP32-S3 -> MAX98357A -->",
        '  <polyline points="940,585 1020,585" fill="none" stroke="#dc2626" stroke-width="3" stroke-dasharray="7,4" marker-end="url(#arrowRed)"/>',
        '  <text x="980" y="575" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="bold" fill="#b91c1c">I2S1 TX</text>',
        "  <!-- MAX98357A -> Speaker BTL -->",
        '  <polyline points="1220,750 1220,805" fill="none" stroke="#dc2626" stroke-width="3.5" marker-end="url(#arrowRed)"/>',
        '  <text x="1295" y="782" text-anchor="middle" font-family="Consolas, monospace" font-size="11" font-weight="bold" fill="#b91c1c">OUT+/OUT- BTL</text>',
        "",
        "  <!-- BLOCK 1: CH343P USB-UART & POWER -->",
        "  "
        + _svg_card(
            20,
            158,
            400,
            175,
            "WCH CH343P USB-UART & 5V Input",
            "[VERIFIED — Step 1/3 USB-Only Power]",
            "#0284c7",
            "#e0f2fe",
            [
                ("USB-C Port :", "USB-UART (CH343P), 115200 baud"),
                ("UART0 Pins :", "GPIO43 (TX), GPIO44 (RX) [RESERVED]"),
                ("5V Rail    :", "PC USB 2.0 ~500mA budget (475mA pk)"),
                ("3V3 LDO    :", "Onboard 1117C 33 (800mA max)"),
            ],
        ),
        "",
        "  <!-- BLOCK 2: ST7789 VERIFIED -->",
        "  "
        + _svg_card(
            20,
            352,
            400,
            265,
            "1.54\" TFT ST7789 Ver:1.1 (240x240)",
            "[VERIFIED — Step 3 PASS @ 40 MHz]",
            "#16a34a",
            "#dcfce7",
            [
                ("VCC / BL   :", "VCC->5V (U7 W206-3.3), BL->3V3 (U6)"),
                ("GND        :", "GND (Check NO GND-VCC bridge!)"),
                ("SCL / SDA  :", f"GPIO{pins['ST7789_SCL']['gpio']} (SCLK) / GPIO{pins['ST7789_SDA']['gpio']} (MOSI)"),
                ("DC / RST   :", f"GPIO{pins['ST7789_DC']['gpio']} (DC) / GPIO{pins['ST7789_RST']['gpio']} (RST + IO2 LED)"),
                ("CS         :", f"GPIO{pins['ST7789_CS']['gpio']} (SD_CMD; MicroSD EMPTY)"),
                ("Config     :", "SPI_MODE0, INVON(0x21), RGB, rot=0"),
                ("Log Note   :", "02_st7789_test prints static VCC=3V3"),
                ("Avoid Pin  :", "Do NOT plug BL into adjacent EN pin!"),
            ],
        ),
        "",
        "  <!-- BLOCK 3: INMP441 DESIGN_ONLY -->",
        "  "
        + _svg_card(
            20,
            636,
            400,
            225,
            "INMP441 MEMS I2S Mic (CU212906)",
            "[DESIGN_ONLY — Step 4 Pending]",
            "#d97706",
            "#fef3c7",
            [
                ("VDD Power  :", "STRICTLY 3.3V (max 3.6V) — NEVER 5V!"),
                ("GND / L/R  :", "GND -> GND | L/R -> GND (Left ch)"),
                ("SCK (BCLK) :", f"GPIO{pins['INMP441_SCK']['gpio']} (1.024 MHz @ 16kHz)"),
                ("WS (LRCLK) :", f"GPIO{pins['INMP441_WS']['gpio']} (16 kHz)"),
                ("SD (DATA)  :", f"GPIO{pins['INMP441_SD']['gpio']} (I2S0 Simplex RX)"),
                ("Bring-Up   :", "Use jumper headers before soldering"),
            ],
        ),
        "",
        "  <!-- CENTER BLOCK: ESP32-S3-CAM N16R8 V1695 -->",
        "  "
        + _svg_card(
            500,
            158,
            440,
            462,
            "ESP32-S3-CAM N16R8 (PCB V1695)",
            "[PASS Step 1 — 16MB QIO Flash + 8MB OPI PSRAM]",
            "#1e293b",
            "#e2e8f0",
            [
                ("PCB Silk   :", "ESP32-S3 WROOM / V1695 127294G"),
                ("Flash SPI  :", "GPIO26-32 [INTERNAL RESERVED]"),
                ("OPI PSRAM  :", "GPIO33-37 (rear: 35-37) [RESERVED]"),
                ("USB-OTG    :", "GPIO19 (D-), GPIO20 (D+) [PROTECTED]"),
                ("UART0      :", "GPIO43 (TX), GPIO44 (RX) [CH343P]"),
                ("Strapping  :", "GPIO0(BOOT), 3, 45, 46 [GUARDED]"),
                ("MicroSD (~):", "GPIO38, 39, 40 [SLOT MUST BE EMPTY]"),
                ("LED IO2    :", "GPIO2 (Shared w/ ST7789_RST)"),
                ("RGB LED    :", "GPIO48 (DISABLE for MAX98357A_DIN)"),
                ("SPI2 LCD   :", "SCL=21, SDA=47, DC=14, RST=2, CS=38"),
                ("I2S0 Mic   :", "SCK=41, WS=42, SD=1 (3.3V only)"),
                ("I2S1 Amp   :", "BCLK=39, LRC=40, DIN=48 (or 38)"),
                ("Camera DVP :", "SIOD=4, SIOC=5, VSYNC=6, HREF=7"),
                ("Cam Clocks :", "PCLK=13, XCLK=15 (20 MHz)"),
                ("Cam D0-D7* :", "11, 9, 8, 10, 12, 18, 17, 16 (GAP-02)"),
                ("Power Pins :", "1x 3V3 pin + 5V pin (Avoid EN pin)"),
                ("FQBN Lock  :", "QIO 80MHz, OPI PSRAM, CDC=Disabled"),
                ("SDK / Core :", "Arduino-ESP32 3.3.12 (IDF v5.5.5)"),
            ],
        ),
        "",
        "  <!-- CENTER-MID SAFETY HOLD CALLOUT: GAP-01 -->",
        "  "
        + _svg_card(
            500,
            638,
            440,
            150,
            "16340 Battery + 5V 2A Module [GAP-01]",
            "[SAFETY HOLD — DO NOT CONNECT]",
            "#dc2626",
            "#fee2e2",
            [
                ("Hold Rule  :", "Overrides README Sec 3 (<0.1V rule)"),
                ("Missing    :", "Cell chemistry (avoid 3V CR123A!),"),
                ("           :", "BMS, R_PROG datasheet, back-feed mux"),
                ("Power Rule :", "USB-only until Stage 9 sign-off"),
            ],
        ),
        "",
        "  <!-- CENTER-BOTTOM RAIL & WIRE SUMMARY -->",
        "  "
        + _svg_card(
            500,
            805,
            440,
            135,
            "Power Rails & Wire Gauge Guardrails",
            "[USB-ONLY REV A — NO DUAL-5V BACKFEED]",
            "#0284c7",
            "#e0f2fe",
            [
                ("5V / 3V3   :", "5V_USB: 475/500mA | 3V3: 496.4/800mA"),
                ("0.1mm Wire :", "~2.14 Ohm/m (~0.43V@1A) SIGNAL ONLY"),
                ("22-24 AWG  :", "Mandatory for 5V/GND & 8-Ohm speaker"),
            ],
        ),
        "",
        "  <!-- BLOCK 4: OV2640 CAMERA -->",
        "  "
        + _svg_card(
            1020,
            158,
            400,
            305,
            "Camera TY-OV2640-V1.0 (Onboard FPC)",
            "[UNVERIFIED D0-D7 — GAP-02 / Step 6]",
            "#d97706",
            "#fef3c7",
            [
                ("SCCB I2C   :", f"SIOD=GPIO{pins['CAM_SIOD']['gpio']}, SIOC=GPIO{pins['CAM_SIOC']['gpio']} [SILKSCREEN]"),
                ("Sync/Clk   :", f"VSYNC={pins['CAM_VSYNC']['gpio']}, HREF={pins['CAM_HREF']['gpio']}, PCLK={pins['CAM_PCLK']['gpio']}, XCLK={pins['CAM_XCLK']['gpio']}"),
                ("D0 - D3*   :", f"GPIO{pins['CAM_D0']['gpio']}, {pins['CAM_D1']['gpio']}, {pins['CAM_D2']['gpio']}, {pins['CAM_D3']['gpio']} [UNVERIFIED]"),
                ("D4 - D7*   :", f"GPIO{pins['CAM_D4']['gpio']}, {pins['CAM_D5']['gpio']}, {pins['CAM_D6']['gpio']}, {pins['CAM_D7']['gpio']} [UNVERIFIED]"),
                ("Risk Note  :", "D0-D7 uses ESP32S3-EYE convention;"),
                ("           :", "must verify PCB V1695 schematic or"),
                ("           :", "probe SCCB ID (0x30) before QVGA."),
                ("Power Draw :", "~120 mA peak on 3.3V LDO when active"),
            ],
        ),
        "",
        "  <!-- BLOCK 5: MAX98357A AMP -->",
        "  "
        + _svg_card(
            1020,
            495,
            400,
            255,
            "MAX98357A I2S Class-D Amp (I2S1 TX)",
            "[MISSING — CAN MUA / GAP-03 / Step 5]",
            "#dc2626",
            "#fee2e2",
            [
                ("VIN / GND  :", "VIN -> 5V (100uF + 0.1uF cap), GND"),
                ("BCLK / LRC :", f"GPIO{pins['MAX98357A_BCLK']['gpio']} / GPIO{pins['MAX98357A_LRC']['gpio']} (Keep SD slot empty)"),
                ("DIN        :", f"GPIO{pins['MAX98357A_DIN']['gpio']} (Must disable RGB LED!)"),
                ("Alt DIN    :", "GPIO38 if ST7789_CS tied to GND"),
                ("SD / GAIN  :", "Module pull-up default (9 dB)"),
                ("Wire Gauge :", "22-24 AWG for VIN/GND and OUT+/OUT-"),
            ],
        ),
        "",
        "  <!-- BLOCK 6: SPEAKER 8 OHM 2W -->",
        "  "
        + _svg_card(
            1020,
            805,
            400,
            135,
            "Speaker 3525 (8 Ohm 2 W)",
            "[PENDING Step 5 — BTL ONLY]",
            "#dc2626",
            "#fee2e2",
            [
                ("Wiring     :", "Strictly across MAX98357A OUT+ / OUT-"),
                ("FORBIDDEN  :", "NEVER connect to GPIO or tie OUT- GND"),
                ("Wire Gauge :", "22-24 AWG (NEVER 0.1mm magnet wire)"),
            ],
        ),
        "",
        "  <!-- FOOTER LEGEND -->",
        '  <rect x="20" y="955" width="1400" height="48" rx="8" fill="#e2e8f0" stroke="#94a3b8" stroke-width="1.5"/>',
        '  <circle cx="48" cy="979" r="8" fill="#16a34a"/>',
        '  <text x="64" y="984" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="bold" fill="#0f172a">HARDWARE_VERIFIED (Step 1 &amp; 3)</text>',
        '  <circle cx="310" cy="979" r="8" fill="#d97706"/>',
        '  <text x="326" y="984" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="bold" fill="#0f172a">DESIGN_ONLY / UNVERIFIED (Steps 4 &amp; 6)</text>',
        '  <circle cx="655" cy="979" r="8" fill="#dc2626"/>',
        '  <text x="671" y="984" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="bold" fill="#0f172a">MISSING / SAFETY HOLD (GAP-01, GAP-03, BTL Rule)</text>',
        '  <text x="1400" y="984" text-anchor="end" font-family="Consolas, monospace" font-size="11.5" fill="#334155">'
        'Generated by hardware/generate_artifacts.py</text>',
        "</svg>",
        "",
    ]
    return "\n".join(svg_parts)


def main() -> int:
    with PINMAP_PATH.open("r", encoding="utf-8") as f:
        pinmap = json.load(f)

    validation = validate_profile(pinmap, TARGET_PROFILE)
    if not validation["valid"]:
        print(f"ERROR: Profile '{TARGET_PROFILE}' failed validation:", file=sys.stderr)
        for err in validation["hard_errors"]:
            print(f"  - [{err['code']}] {err['message']}", file=sys.stderr)
        return 1

    GENERATED_DIR.mkdir(parents=True, exist_ok=True)

    header_path = GENERATED_DIR / "khanhchos_pins.h"
    table_path = GENERATED_DIR / "wiring_table.md"
    svg_path = GENERATED_DIR / "wiring_diagram.svg"

    header_content = generate_c_header(pinmap, TARGET_PROFILE, validation)
    table_content = generate_wiring_table_md(pinmap, TARGET_PROFILE, validation)
    svg_content = generate_wiring_diagram_svg(pinmap, TARGET_PROFILE, validation)

    # Validate SVG XML well-formedness before writing
    ET.fromstring(svg_content)

    header_path.write_text(header_content, encoding="utf-8")
    table_path.write_text(table_content, encoding="utf-8")
    svg_path.write_text(svg_content, encoding="utf-8")

    print(f"Validated profile '{TARGET_PROFILE}': hard_errors=0, warnings={len(validation['check_required_warnings'])}, evidence_gates={len(validation['evidence_gates'])}")
    print(f"Gates: can_export_formal_solder_diagram={validation['can_export_formal_solder_diagram']}, can_emit_peripheral_flash_cmd={validation['can_emit_peripheral_flash_cmd']}")
    print(f"Generated: {header_path}")
    print(f"Generated: {table_path}")
    print(f"Generated: {svg_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
