#!/usr/bin/env python3
"""Hardware pinmap validator for KhanhChos Xiaozhi ESP32-S3-CAM N16R8 (PCB V1695).

Validates pin allocations against ESP32-S3 N16R8 silicon constraints, PCB V1695
carrier constraints, electrical direction/voltage safety, power rail budgets,
and hardware verification evidence gates.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

DEFAULT_PINMAP_PATH = Path(__file__).resolve().parent / "pinmap.json"

VALID_DIRECTIONS = {"output", "input", "bidir", "clock", "power"}

EXPECTED_NET_DIRECTIONS: dict[str, set[str]] = {
    "ST7789_SCL": {"output", "clock"},
    "ST7789_SDA": {"output"},
    "ST7789_DC": {"output"},
    "ST7789_RST": {"output"},
    "ST7789_CS": {"output"},
    "ST7789_BL": {"output"},
    "INMP441_SCK": {"clock", "output"},
    "INMP441_WS": {"output", "clock"},
    "INMP441_SD": {"input"},
    "INMP441_LR": {"output"},
    "MAX98357A_BCLK": {"clock", "output"},
    "MAX98357A_LRC": {"output", "clock"},
    "MAX98357A_DIN": {"output"},
    "CAM_SIOD": {"bidir"},
    "CAM_SIOC": {"output", "clock"},
    "CAM_VSYNC": {"input"},
    "CAM_HREF": {"input"},
    "CAM_PCLK": {"input"},
    "CAM_XCLK": {"clock", "output"},
    "CAM_D0": {"input"},
    "CAM_D1": {"input"},
    "CAM_D2": {"input"},
    "CAM_D3": {"input"},
    "CAM_D4": {"input"},
    "CAM_D5": {"input"},
    "CAM_D6": {"input"},
    "CAM_D7": {"input"},
    "BOOT_BUTTON": {"input"},
    "RGB_LED": {"output"},
}

POWER_ONLY_NETS = {
    "ST7789_VCC",
    "ST7789_BL",
    "INMP441_VDD",
    "INMP441_LR",
    "MAX98357A_VIN",
}

RAIL_EXPECTED_VOLTAGE: dict[str, str] = {
    "5V_USB": "5.0V",
    "3V3_LDO": "3.3V",
    "3.3V_LDO": "3.3V",
    "GND": "0V",
}

RAIL_ALIASES: dict[str, str] = {
    "3.3V_LDO": "3V3_LDO",
}

EXPECTED_INCOMPATIBLE_STATUSES = {
    "PROVISIONAL_SUPERSEDED",
    "UPSTREAM_REFERENCE_INCOMPATIBLE",
}


def _make_issue(
    code: str,
    severity: str,
    message: str,
    *,
    net: str | None = None,
    gpio: int | None = None,
    subsystem: str | None = None,
    owner: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    issue: dict[str, Any] = {
        "code": code,
        "severity": severity,
        "message": message,
        "net": net,
        "gpio": gpio,
        "subsystem": subsystem,
        "owner": owner,
    }
    if extra:
        issue.update(extra)
    return issue


def _is_power_tied_net(pin: dict[str, Any]) -> bool:
    net = str(pin.get("net", ""))
    return (
        pin.get("subsystem") == "power"
        or net in POWER_ONLY_NETS
        or net.endswith(("_VCC", "_VDD", "_VIN", "_GND"))
        or (pin.get("gpio") is None and pin.get("power_rail") in {"GND", "3V3_LDO", "5V_USB"})
    )


def _validate_pin_direction_and_voltage(
    pin: dict[str, Any],
    hard_errors: list[dict[str, Any]],
) -> None:
    net = str(pin.get("net", "<unknown>"))
    gpio = pin.get("gpio")
    subsystem = pin.get("subsystem")
    owner = pin.get("owner")
    direction = pin.get("direction")
    rail_voltage = pin.get("rail_voltage")
    power_rail = pin.get("power_rail")

    if direction not in VALID_DIRECTIONS:
        hard_errors.append(
            _make_issue(
                "INVALID_DIRECTION",
                "ERROR",
                f"{net} has unsupported direction '{direction}' (valid: {sorted(VALID_DIRECTIONS)}).",
                net=net,
                gpio=gpio if isinstance(gpio, int) else None,
                subsystem=subsystem,
                owner=owner,
            )
        )
    else:
        if gpio is None:
            if not _is_power_tied_net(pin):
                hard_errors.append(
                    _make_issue(
                        "INVALID_DIRECTION",
                        "ERROR",
                        f"{net} has gpio=null without power-rail tie semantics.",
                        net=net,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
            elif direction != "power":
                hard_errors.append(
                    _make_issue(
                        "INVALID_DIRECTION",
                        "ERROR",
                        f"{net} is tied to rail '{power_rail}' so direction must be 'power', got '{direction}'.",
                        net=net,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
        else:
            if subsystem == "power" or net.endswith(("_VCC", "_VDD", "_VIN")):
                hard_errors.append(
                    _make_issue(
                        "INVALID_DIRECTION",
                        "ERROR",
                        f"Power net {net} cannot be assigned to GPIO{gpio}.",
                        net=net,
                        gpio=gpio if isinstance(gpio, int) else None,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
            elif net in EXPECTED_NET_DIRECTIONS and direction not in EXPECTED_NET_DIRECTIONS[net]:
                allowed = sorted(EXPECTED_NET_DIRECTIONS[net])
                hard_errors.append(
                    _make_issue(
                        "INVALID_DIRECTION",
                        "ERROR",
                        f"{net} on GPIO{gpio} has invalid direction '{direction}' (expected {allowed}).",
                        net=net,
                        gpio=gpio if isinstance(gpio, int) else None,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )

    # Voltage & speaker GPIO / BTL safety checks
    if owner == "speaker" or (
        ("SPEAKER" in net.upper() or "OUT_MINUS" in net.upper() or "OUT_PLUS" in net.upper() or "OUT-" in net.upper() or "OUT+" in net.upper())
        and (gpio is not None or (power_rail is not None and str(power_rail).upper() == "GND") or rail_voltage == "0V")
    ):
        hard_errors.append(
            _make_issue(
                "VOLTAGE_MISMATCH",
                "ERROR",
                f"Forbidden speaker / BTL output wiring on {net} (gpio={gpio}, power_rail={power_rail}); drive 8 Ohm 2 W strictly across MAX98357A OUT+ and OUT-, never GPIO or GND.",
                net=net,
                gpio=gpio if isinstance(gpio, int) else None,
                subsystem=subsystem,
                owner=owner,
            )
        )

    if gpio is None and power_rail is not None:
        expected_v = RAIL_EXPECTED_VOLTAGE.get(str(power_rail))
        if expected_v is None:
            hard_errors.append(
                _make_issue(
                    "VOLTAGE_MISMATCH",
                    "ERROR",
                    f"{net} references unknown power_rail '{power_rail}'.",
                    net=net,
                    subsystem=subsystem,
                    owner=owner,
                )
            )
        elif rail_voltage != expected_v:
            hard_errors.append(
                _make_issue(
                    "VOLTAGE_MISMATCH",
                    "ERROR",
                    f"{net} has conflicting power_rail='{power_rail}' (expects {expected_v}) vs rail_voltage='{rail_voltage}'.",
                    net=net,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

    if gpio is not None and rail_voltage != "3.3V":
        hard_errors.append(
            _make_issue(
                "VOLTAGE_MISMATCH",
                "ERROR",
                f"{net} on GPIO{gpio} specifies rail_voltage='{rail_voltage}', but ESP32-S3 GPIO is strictly 3.3V.",
                net=net,
                gpio=gpio if isinstance(gpio, int) else None,
                subsystem=subsystem,
                owner=owner,
            )
        )

    if net == "INMP441_VDD" and (rail_voltage != "3.3V" or power_rail != "3V3_LDO"):
        hard_errors.append(
            _make_issue(
                "VOLTAGE_MISMATCH",
                "ERROR",
                f"INMP441_VDD must strictly be 3.3V on 3V3_LDO (max 3.6V); got rail_voltage='{rail_voltage}', power_rail='{power_rail}'.",
                net=net,
                subsystem=subsystem,
                owner=owner,
            )
        )

    if net == "ST7789_BL" and (rail_voltage != "3.3V" or (power_rail is not None and RAIL_ALIASES.get(str(power_rail), str(power_rail)) != "3V3_LDO")):
        hard_errors.append(
            _make_issue(
                "VOLTAGE_MISMATCH",
                "ERROR",
                f"ST7789_BL backlight drive must be 3.3V on 3V3_LDO, got rail_voltage='{rail_voltage}', power_rail='{power_rail}'.",
                net=net,
                gpio=gpio if isinstance(gpio, int) else None,
                subsystem=subsystem,
                owner=owner,
            )
        )

    if net == "ST7789_VCC" and (rail_voltage not in {"3.3V", "5.0V"} or (power_rail is not None and RAIL_ALIASES.get(str(power_rail), str(power_rail)) not in {"3V3_LDO", "5V_USB"})):
        hard_errors.append(
            _make_issue(
                "VOLTAGE_MISMATCH",
                "ERROR",
                f"ST7789_VCC must be 3.3V (3V3_LDO) or 5.0V (5V_USB via U7), got rail_voltage='{rail_voltage}', power_rail='{power_rail}'.",
                net=net,
                subsystem=subsystem,
                owner=owner,
            )
        )

    if net == "MAX98357A_VIN" and (rail_voltage not in {"3.3V", "5.0V"} or (power_rail is not None and RAIL_ALIASES.get(str(power_rail), str(power_rail)) not in {"3V3_LDO", "5V_USB"})):
        hard_errors.append(
            _make_issue(
                "VOLTAGE_MISMATCH",
                "ERROR",
                f"MAX98357A_VIN must be 3.3V or 5.0V, got rail_voltage='{rail_voltage}', power_rail='{power_rail}'.",
                net=net,
                subsystem=subsystem,
                owner=owner,
            )
        )


def _validate_power_rails(
    profile: dict[str, Any],
    constraints: dict[str, Any],
    hard_errors: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    rail_limits = constraints.get("power_rails", {})
    budget = profile.get("power_budget_ma", {})
    features = profile.get("features", {})
    summary: dict[str, Any] = {}

    if not budget and (features.get("camera_enabled", False) or features.get("speaker_amp_enabled", False)):
        hard_errors.append(
            _make_issue(
                "POWER_BUDGET_MISSING",
                "ERROR",
                "power_budget_ma cannot be omitted when high-draw peripherals (camera/amp) are enabled.",
                subsystem="power",
            )
        )
        return summary

    for raw_rail, entries in budget.items():
        if raw_rail == "concurrent_peak_projections_ma":
            if isinstance(entries, dict):
                summary[raw_rail] = entries
                full_5v = float(entries.get("full_concurrent_cam_wifi_amp_5v", 0.0))
                if full_5v > 500.0:
                    warnings.append(
                        _make_issue(
                            "POWER_RAIL_USB2_PEAK_EXCEEDED",
                            "WARNING",
                            f"Concurrent Wi-Fi TX + Camera + MAX98357A peak ({full_5v} mA @ 5V) exceeds 500 mA USB host port limit (CH343P is USB 2.0 Full-Speed; PC USB 3.0 still enforces 500 mA USB 2.0 unit budget); use an externally powered 5V >= 1.5-2A USB hub/supply when running all blocks together.",
                            subsystem="power",
                            extra={"peak_5v_ma": full_5v},
                        )
                    )
            continue

        rail_name = RAIL_ALIASES.get(raw_rail, raw_rail)
        if rail_name not in rail_limits:
            hard_errors.append(
                _make_issue(
                    "UNKNOWN_POWER_RAIL",
                    "ERROR",
                    f"Unknown power rail '{raw_rail}' in power_budget_ma (expected one of {sorted(rail_limits.keys())}).",
                    subsystem="power",
                )
            )
            continue

        total_ma = round(sum(float(item.get("ma", 0.0)) for item in entries), 2)
        limit_cfg = rail_limits.get(rail_name, {})
        max_ma = limit_cfg.get("max_current_ma")
        rec_ma = limit_cfg.get("recommended_budget_ma")
        summary[raw_rail] = {
            "normalized_rail": rail_name,
            "total_ma": total_ma,
            "max_current_ma": max_ma,
            "recommended_budget_ma": rec_ma,
            "items": entries,
        }
        if max_ma is not None and total_ma > float(max_ma):
            hard_errors.append(
                _make_issue(
                    "POWER_RAIL_OVER_BUDGET",
                    "ERROR",
                    f"Power rail {raw_rail} total {total_ma} mA exceeds max limit {max_ma} mA.",
                    subsystem="power",
                    extra={"rail": raw_rail, "total_ma": total_ma, "max_current_ma": max_ma},
                )
            )
        elif rec_ma is not None and total_ma > float(rec_ma):
            warnings.append(
                _make_issue(
                    "POWER_RAIL_RECOMMENDED_EXCEEDED",
                    "WARNING",
                    f"Power rail {raw_rail} peak {total_ma} mA exceeds recommended budget {rec_ma} mA (max {max_ma} mA).",
                    subsystem="power",
                    extra={"rail": raw_rail, "total_ma": total_ma, "recommended_budget_ma": rec_ma},
                )
            )
        elif max_ma is not None and total_ma >= 0.80 * float(max_ma):
            warnings.append(
                _make_issue(
                    "POWER_RAIL_HEADROOM_TIGHT",
                    "WARNING",
                    f"Power rail {raw_rail} peak {total_ma} mA uses {total_ma / float(max_ma) * 100:.1f}% of {max_ma} mA budget; verify 5V drop under load.",
                    subsystem="power",
                    extra={"rail": raw_rail, "total_ma": total_ma, "max_current_ma": max_ma},
                )
            )

    return summary


def validate_profile(pinmap: dict[str, Any], profile_name: str) -> dict[str, Any]:
    """Validate a single pinmap profile and return structured diagnostics and gates."""
    profiles = pinmap.get("profiles", {})
    if profile_name not in profiles:
        raise KeyError(f"Profile '{profile_name}' not found in pinmap.json (available: {list(profiles.keys())})")

    profile = profiles[profile_name]
    constraints = pinmap.get("mcu_constraints", {})
    required_nets_map = pinmap.get("required_nets", {})
    features = profile.get("features", {})
    pins = profile.get("pins", [])

    valid_gpios = set(constraints.get("valid_esp32s3_gpios", []))
    exposed_gpios = set(constraints.get("header_exposed_gpios", []))
    flash_spi_gpios = set(constraints.get("flash_spi_reserved", []))
    psram_gpios = set(constraints.get("octal_psram_r8_reserved", []))
    native_usb_gpios = set(constraints.get("native_usb_otg", []))
    uart0_gpios = set(constraints.get("uart0_ch343p", []))
    strapping_gpios = set(constraints.get("strapping_pins", []))
    onboard = constraints.get("onboard_peripherals", {})
    led_io2_gpio = onboard.get("led_io2", 2)
    rgb_led_gpio = onboard.get("rgb_led", 48)
    microsd_gpios = set(onboard.get("microsd_slot", [38, 39, 40]))
    dvp_group_gpios = set(onboard.get("ov2640_dvp_group", []))

    hard_errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    evidence_gates: list[dict[str, Any]] = []

    # Battery safety hold check (GAP-01)
    if features.get("battery_16340_enabled", False):
        hard_errors.append(
            _make_issue(
                "BATTERY_SAFETY_HOLD_ACTIVE",
                "ERROR",
                "16340 battery / 5V 2A module is under safety hold (GAP-01); USB-only power required until cell chemistry, BMS, R_PROG, and back-feed isolation are verified.",
                subsystem="power",
            )
        )

    gpio_owners: dict[int, list[dict[str, Any]]] = defaultdict(list)
    seen_nets: dict[str, dict[str, Any]] = {}
    subsystems_present: set[str] = set()

    for pin in pins:
        net = str(pin.get("net", "<unknown>"))
        gpio = pin.get("gpio")
        subsystem = pin.get("subsystem")
        owner = pin.get("owner")
        direction = pin.get("direction")

        if subsystem:
            subsystems_present.add(str(subsystem))

        if net in seen_nets:
            hard_errors.append(
                _make_issue(
                    "DUPLICATE_NET_NAME",
                    "ERROR",
                    f"Net '{net}' is declared multiple times in profile '{profile_name}'.",
                    net=net,
                    gpio=gpio if isinstance(gpio, int) else None,
                    subsystem=subsystem,
                    owner=owner,
                )
            )
        seen_nets[net] = pin

        _validate_pin_direction_and_voltage(pin, hard_errors)

        if gpio is None:
            continue

        if isinstance(gpio, bool) or not isinstance(gpio, int):
            hard_errors.append(
                _make_issue(
                    "INVALID_GPIO",
                    "ERROR",
                    f"{net} has non-integer GPIO value '{gpio}'.",
                    net=net,
                    subsystem=subsystem,
                    owner=owner,
                )
            )
            continue

        gpio_owners[gpio].append(pin)

        if gpio not in valid_gpios and gpio not in flash_spi_gpios:
            hard_errors.append(
                _make_issue(
                    "INVALID_GPIO",
                    "ERROR",
                    f"{net} references GPIO{gpio}, which does not exist in valid_esp32s3_gpios.",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        if gpio not in exposed_gpios:
            hard_errors.append(
                _make_issue(
                    "NOT_ON_CARRIER_HEADER",
                    "ERROR",
                    f"{net} uses GPIO{gpio}, which is not exposed on the carrier board header/peripherals.",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        if gpio in flash_spi_gpios:
            hard_errors.append(
                _make_issue(
                    "FLASH_SPI_RESERVED",
                    "ERROR",
                    f"{net} collides with internal QIO Flash SPI pin GPIO{gpio} (reserved GPIO26-32).",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        if gpio in psram_gpios:
            hard_errors.append(
                _make_issue(
                    "OCTAL_PSRAM_RESERVED",
                    "ERROR",
                    f"{net} collides with Octal (OPI) PSRAM pin GPIO{gpio} (reserved GPIO33-37).",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        pcb_carrier = bool(features.get("pcb_v1695_carrier", profile_name == "pcb_v1695_locked"))
        pcb_isolated = bool(features.get("pcb_hardware_reworked_isolated", False))

        if gpio in native_usb_gpios and (features.get("keep_native_usb", True) or (pcb_carrier and not pcb_isolated)):
            hard_errors.append(
                _make_issue(
                    "NATIVE_USB_COLLISION",
                    "ERROR",
                    f"{net} uses GPIO{gpio}, colliding with physically wired Native USB-OTG D-/D+ (GPIO19/20).",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        if gpio in uart0_gpios and (features.get("use_uart0_console", True) or (pcb_carrier and not pcb_isolated)):
            hard_errors.append(
                _make_issue(
                    "UART0_COLLISION",
                    "ERROR",
                    f"{net} uses GPIO{gpio}, colliding with physically wired CH343P UART0 console (GPIO43/44).",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        if gpio in strapping_gpios:
            if gpio == 0 and owner != "board":
                hard_errors.append(
                    _make_issue(
                        "STRAPPING_PIN_BOOT_RESERVED",
                        "ERROR",
                        f"{net} attempts to reuse onboard BOOT button strapping pin GPIO0.",
                        net=net,
                        gpio=gpio,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
            elif pcb_carrier and gpio in {3, 45, 46} and owner != "board":
                hard_errors.append(
                    _make_issue(
                        "STRAPPING_PIN_CONFLICT",
                        "ERROR",
                        f"{net} assigns peripheral onto ESP32-S3 strapping pin GPIO{gpio} on PCB V1695 (may alter VDD_SPI or boot straps).",
                        net=net,
                        gpio=gpio,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
            else:
                warnings.append(
                    _make_issue(
                        "STRAPPING_PIN_WARNING",
                        "WARNING",
                        f"{net} uses ESP32-S3 strapping pin GPIO{gpio}; ensure external circuit never alters boot strap levels at reset.",
                        net=net,
                        gpio=gpio,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
                if direction in {"output", "clock", "bidir"}:
                    hard_errors.append(
                        _make_issue(
                            "STRAPPING_PIN_OUTPUT_CONFLICT",
                            "ERROR",
                            f"{net} drives strapping pin GPIO{gpio} as '{direction}', risking improper boot mode or VDD_SPI level.",
                            net=net,
                            gpio=gpio,
                            subsystem=subsystem,
                            owner=owner,
                        )
                    )

        # Onboard peripheral checks
        if gpio == led_io2_gpio and owner != "board":
            warnings.append(
                _make_issue(
                    "ONBOARD_IO2_LED_SHARED",
                    "WARNING",
                    f"{net} shares GPIO{gpio} with onboard LED IO2 (allowed; LED blinks during reset pulses).",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

        if gpio in microsd_gpios:
            if features.get("microsd_slot_enabled", False):
                hard_errors.append(
                    _make_issue(
                        "MICROSD_SLOT_COLLISION",
                        "ERROR",
                        f"{net} uses GPIO{gpio} while microsd_slot_enabled=true (V1695 MicroSD occupies GPIO38-40).",
                        net=net,
                        gpio=gpio,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )
            else:
                warnings.append(
                    _make_issue(
                        "MICROSD_SLOT_MUST_STAY_EMPTY",
                        "WARNING",
                        f"{net} reuses MicroSD pin GPIO{gpio}; MicroSD slot MUST remain physically empty.",
                        net=net,
                        gpio=gpio,
                        subsystem=subsystem,
                        owner=owner,
                    )
                )

        if subsystem == "camera" and dvp_group_gpios and gpio not in dvp_group_gpios:
            hard_errors.append(
                _make_issue(
                    "CAMERA_GROUP_MISMATCH",
                    "ERROR",
                    f"Camera net {net} uses GPIO{gpio}, which is outside PCB V1695 OV2640 DVP pin group {sorted(dvp_group_gpios)}.",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )
        elif subsystem != "camera" and gpio in dvp_group_gpios and not features.get("camera_physically_removed", False):
            hard_errors.append(
                _make_issue(
                    "CAMERA_DVP_GROUP_COLLISION",
                    "ERROR",
                    f"Non-camera net {net} uses GPIO{gpio}, which belongs to physically wired OV2640 DVP bus (GPIO4-13, 15-18).",
                    net=net,
                    gpio=gpio,
                    subsystem=subsystem,
                    owner=owner,
                )
            )

    # Duplicate active GPIO ownership checks
    for gpio, owners in sorted(gpio_owners.items()):
        if len(owners) > 1:
            desc = ", ".join(f"{p.get('net')}({p.get('owner')})" for p in owners)
            hard_errors.append(
                _make_issue(
                    "DUPLICATE_GPIO_OWNER",
                    "ERROR",
                    f"GPIO{gpio} has multiple active owners: {desc}.",
                    net=str(owners[0].get("net")),
                    gpio=gpio,
                    subsystem=owners[0].get("subsystem"),
                    owner=owners[0].get("owner"),
                    extra={"conflicting_nets": [str(p.get("net")) for p in owners]},
                )
            )

    # Onboard RGB LED on GPIO48 check
    rgb_gpio_pins = gpio_owners.get(rgb_led_gpio, [])
    if rgb_gpio_pins:
        non_rgb_owners = [p for p in rgb_gpio_pins if p.get("owner") != "onboard_rgb_led"]
        explicit_rgb_pin = any(p.get("owner") == "onboard_rgb_led" for p in rgb_gpio_pins)
        if features.get("onboard_rgb_led_enabled", False) and non_rgb_owners:
            if not explicit_rgb_pin:
                for p in non_rgb_owners:
                    hard_errors.append(
                        _make_issue(
                            "DUPLICATE_GPIO_OWNER",
                            "ERROR",
                            f"GPIO{rgb_led_gpio} collides with onboard RGB LED while onboard_rgb_led_enabled=true ({p.get('net')}).",
                            net=str(p.get("net")),
                            gpio=rgb_led_gpio,
                            subsystem=p.get("subsystem"),
                            owner=p.get("owner"),
                        )
                    )
            else:
                hard_errors.append(
                    _make_issue(
                        "ONBOARD_RGB_LED_COLLISION",
                        "ERROR",
                        f"Onboard RGB LED on GPIO{rgb_led_gpio} is enabled alongside {[p.get('net') for p in non_rgb_owners]}.",
                        net="RGB_LED",
                        gpio=rgb_led_gpio,
                        subsystem="board_controls",
                        owner="onboard_rgb_led",
                    )
                )
        elif not features.get("onboard_rgb_led_enabled", False) and non_rgb_owners:
            warnings.append(
                _make_issue(
                    "ONBOARD_RGB_LED_SHARED",
                    "WARNING",
                    f"GPIO{rgb_led_gpio} ({', '.join(str(p.get('net')) for p in non_rgb_owners)}) shares onboard RGB LED; firmware MUST undef/disable BUILTIN_LED_GPIO.",
                    net=str(non_rgb_owners[0].get("net")),
                    gpio=rgb_led_gpio,
                    subsystem=non_rgb_owners[0].get("subsystem"),
                    owner=non_rgb_owners[0].get("owner"),
                )
            )

    # Required subsystem nets completeness checks
    is_neg_test = bool(profile.get("is_negative_test", False))
    subsystem_checks = {
        "display": True,
        "mic": True,
        "amp": bool(features.get("speaker_amp_enabled", False)) or ("amp" in subsystems_present),
        "camera": bool(features.get("camera_enabled", False)) or ("camera" in subsystems_present),
    }
    for subsystem, should_check in subsystem_checks.items():
        if not should_check:
            continue
        for req_net in required_nets_map.get(subsystem, []):
            # For reference profiles or negative tests without power ties, keep backward-compatible strictness on core nets and enforce power nets on V1695
            if req_net in POWER_ONLY_NETS and (is_neg_test or profile_name in ("readme_v4_2_provisional", "upstream_s3cam_ref")):
                continue
            if req_net not in seen_nets:
                hard_errors.append(
                    _make_issue(
                        "MISSING_REQUIRED_NET",
                        "ERROR",
                        f"Required {subsystem} net '{req_net}' is missing from profile '{profile_name}'.",
                        net=req_net,
                        subsystem=subsystem,
                    )
                )

    # Camera D0-D7 uniqueness check
    cam_d_pins = [seen_nets[f"CAM_D{i}"] for i in range(8) if f"CAM_D{i}" in seen_nets]
    if cam_d_pins:
        cam_d_gpios = [p.get("gpio") for p in cam_d_pins if isinstance(p.get("gpio"), int)]
        if len(cam_d_gpios) != len(set(cam_d_gpios)):
            warnings.append(
                _make_issue(
                    "CAMERA_D0_D7_DUPLICATE",
                    "WARNING",
                    "OV2640 D0-D7 bus contains duplicate GPIOs (see DUPLICATE_GPIO_OWNER errors).",
                    subsystem="camera",
                    owner="ov2640",
                )
            )

    # Power budget checks
    power_summary = _validate_power_rails(profile, constraints, hard_errors, warnings)

    # Evidence gates & export/flash enforcement
    unverified_groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for pin in pins:
        owner = str(pin.get("owner") or "")
        subsystem = str(pin.get("subsystem") or "")
        tier = str(pin.get("verification_tier") or "UNSPECIFIED")
        net = str(pin.get("net") or "")
        if owner == "board" or subsystem == "board_controls":
            continue
        if tier != "HARDWARE_VERIFIED":
            unverified_groups[(owner, subsystem, tier)].append(net)

    for (owner, subsystem, tier), nets in sorted(unverified_groups.items()):
        gap_id = None
        if owner == "ov2640":
            gap_id = "GAP-02"
        elif owner == "max98357a":
            gap_id = "GAP-03"
        evidence_gates.append(
            {
                "code": f"UNVERIFIED_{owner.upper()}_{tier}",
                "owner": owner,
                "subsystem": subsystem,
                "verification_tier": tier,
                "nets": nets,
                "gap_id": gap_id,
                "blocking": True,
                "reason": f"{owner} ({subsystem}) has {len(nets)} net(s) at tier '{tier}' instead of 'HARDWARE_VERIFIED'.",
            }
        )

    if any(
        str(p.get("net", "")).startswith("CAM_D") and p.get("verification_tier") == "PROVISIONAL_UNVERIFIED"
        for p in pins
    ):
        warnings.append(
            _make_issue(
                "OV2640_D0_D7_UNVERIFIED",
                "WARNING",
                "OV2640 D0-D7 mapping uses ESP32S3-EYE convention (PROVISIONAL_UNVERIFIED, GAP-02); verify continuity against PCB V1695 before camera bring-up.",
                subsystem="camera",
                owner="ov2640",
            )
        )

    allow_formal = bool(profile.get("allow_formal_solder_export", False))
    if not allow_formal:
        evidence_gates.append(
            {
                "code": "FORMAL_SOLDER_EXPORT_LOCKED",
                "owner": "profile",
                "subsystem": "all",
                "verification_tier": str(profile.get("status", "UNKNOWN")),
                "nets": [],
                "gap_id": "GAP-01/GAP-02/GAP-03",
                "blocking": True,
                "reason": str(profile.get("solder_gate_reason") or "allow_formal_solder_export is false."),
            }
        )

    all_nontrivial_verified = len(unverified_groups) == 0
    valid = len(hard_errors) == 0
    can_export_formal_solder_diagram = valid and allow_formal and all_nontrivial_verified
    can_emit_peripheral_flash_cmd = valid and allow_formal and all_nontrivial_verified
    can_compile_lab_unverified_targets = valid

    is_negative_test = bool(profile.get("is_negative_test", False))
    expected_error_codes = list(profile.get("expected_error_codes", []))
    actual_error_codes = sorted({err["code"] for err in hard_errors})
    negative_test_passed: bool | None = None
    if is_negative_test:
        negative_test_passed = set(expected_error_codes).issubset(set(actual_error_codes))

    return {
        "profile_name": profile_name,
        "label": profile.get("label", ""),
        "status": profile.get("status", "UNKNOWN"),
        "is_negative_test": is_negative_test,
        "valid": valid,
        "hard_errors": hard_errors,
        "check_required_warnings": warnings,
        "evidence_gates": evidence_gates,
        "allow_formal_solder_export": allow_formal,
        "all_nontrivial_peripherals_verified": all_nontrivial_verified,
        "can_export_formal_solder_diagram": can_export_formal_solder_diagram,
        "can_emit_peripheral_flash_cmd": can_emit_peripheral_flash_cmd,
        "can_compile_lab_unverified_targets": can_compile_lab_unverified_targets,
        "expected_error_codes": expected_error_codes,
        "actual_error_codes": actual_error_codes,
        "negative_test_passed": negative_test_passed,
        "power_summary": power_summary,
        "pin_count": len(pins),
        "active_gpios": sorted(gpio_owners.keys()),
        "subsystems_present": sorted(subsystems_present),
    }


def validate_all(pinmap: dict[str, Any]) -> dict[str, Any]:
    """Validate every profile in pinmap.json and evaluate overall suite expectations."""
    profiles = pinmap.get("profiles", {})
    results: dict[str, dict[str, Any]] = {}

    neg_total = 0
    neg_passed = 0
    incompatible_rejected = 0
    incompatible_total = 0
    locked_valid = True

    for name in profiles:
        res = validate_profile(pinmap, name)
        results[name] = res
        if res["is_negative_test"]:
            neg_total += 1
            if res["negative_test_passed"]:
                neg_passed += 1
        elif res["status"] in EXPECTED_INCOMPATIBLE_STATUSES:
            incompatible_total += 1
            if not res["valid"]:
                incompatible_rejected += 1
        else:
            if not res["valid"]:
                locked_valid = False

    suite_passed = (
        locked_valid
        and (neg_passed == neg_total)
        and (incompatible_rejected == incompatible_total)
    )

    return {
        "schema_version": pinmap.get("schema_version", "unknown"),
        "suite_passed": suite_passed,
        "summary": {
            "total_profiles": len(results),
            "locked_valid": locked_valid,
            "negative_tests_passed": neg_passed,
            "negative_tests_total": neg_total,
            "incompatible_refs_rejected": incompatible_rejected,
            "incompatible_refs_total": incompatible_total,
        },
        "profiles": results,
    }


def _format_human_profile(res: dict[str, Any]) -> str:
    lines: list[str] = []
    if res["is_negative_test"]:
        tag = "NEG-PASS" if res["negative_test_passed"] else "NEG-FAIL"
    elif res["status"] in EXPECTED_INCOMPATIBLE_STATUSES:
        tag = "REF-REJECTED" if not res["valid"] else "REF-UNEXPECTED-PASS"
    else:
        tag = "VALID (GATED)" if res["valid"] else "INVALID"

    lines.append(f"=== [{tag}] {res['profile_name']} ===")
    lines.append(f"Label  : {res['label']}")
    lines.append(f"Status : {res['status']} | Pins: {res['pin_count']} | Active GPIOs: {len(res['active_gpios'])}")
    lines.append(
        "Gates  : "
        f"can_export_formal_solder_diagram={res['can_export_formal_solder_diagram']} | "
        f"can_emit_peripheral_flash_cmd={res['can_emit_peripheral_flash_cmd']} | "
        f"can_compile_lab_unverified_targets={res['can_compile_lab_unverified_targets']}"
    )

    if res["is_negative_test"]:
        lines.append(f"Expected Error Codes: {res['expected_error_codes']}")
        lines.append(f"Actual Error Codes  : {res['actual_error_codes']}")

    if res["power_summary"]:
        rail_parts = []
        peak_parts = []
        for rail, info in res["power_summary"].items():
            if rail == "concurrent_peak_projections_ma" and isinstance(info, dict):
                for scen, val in info.items():
                    peak_parts.append(f"{scen}={val} mA")
            elif isinstance(info, dict) and "total_ma" in info:
                rail_parts.append(f"{rail}={info['total_ma']}/{info.get('max_current_ma')} mA")
        if rail_parts:
            lines.append("Power  : " + " | ".join(rail_parts))
        if peak_parts:
            lines.append("Peaks  : " + " | ".join(peak_parts))

    if res["hard_errors"]:
        lines.append(f"Hard Errors ({len(res['hard_errors'])}):")
        for err in res["hard_errors"]:
            lines.append(f"  - [{err['code']}] {err['message']}")
    else:
        lines.append("Hard Errors (0): None")

    if res["check_required_warnings"]:
        lines.append(f"Check-Required Warnings ({len(res['check_required_warnings'])}):")
        for warn in res["check_required_warnings"]:
            lines.append(f"  - [{warn['code']}] {warn['message']}")

    if res["evidence_gates"]:
        lines.append(f"Evidence Gates ({len(res['evidence_gates'])}):")
        for gate in res["evidence_gates"]:
            gap = f" [{gate['gap_id']}]" if gate.get("gap_id") else ""
            lines.append(f"  - [{gate['code']}{gap}] {gate['reason']}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate ESP32-S3-CAM N16R8 (PCB V1695) pinmap profiles."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--profile", type=str, help="Validate a single profile name.")
    group.add_argument(
        "--all-profiles",
        action="store_true",
        help="Validate all profiles in pinmap.json.",
    )
    parser.add_argument(
        "--pinmap",
        type=Path,
        default=DEFAULT_PINMAP_PATH,
        help="Path to pinmap.json (default: hardware/pinmap.json).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    with args.pinmap.open("r", encoding="utf-8") as f:
        pinmap = json.load(f)

    if args.profile:
        res = validate_profile(pinmap, args.profile)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(_format_human_profile(res))
        if res["is_negative_test"]:
            return 0 if res["negative_test_passed"] else 1
        return 0 if res["valid"] else 1

    report = validate_all(pinmap)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for res in report["profiles"].values():
            print(_format_human_profile(res))
            print()
        summary = report["summary"]
        print(
            "SUMMARY: "
            f"suite_passed={report['suite_passed']} | "
            f"locked_valid={summary['locked_valid']} | "
            f"negative_tests={summary['negative_tests_passed']}/{summary['negative_tests_total']} | "
            f"incompatible_refs_rejected={summary['incompatible_refs_rejected']}/{summary['incompatible_refs_total']}"
        )
    return 0 if report["suite_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
