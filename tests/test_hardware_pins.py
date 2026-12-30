"""Hardware pinmap & generated wiring artifact tests for KhanhChos ESP32-S3-CAM N16R8."""
from __future__ import annotations

import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from hardware import pin_validator  # noqa: E402

PINMAP_PATH = REPO_ROOT / "hardware" / "pinmap.json"
GEN_DIR = REPO_ROOT / "hardware" / "generated"
BOM_PATH = REPO_ROOT / "hardware" / "bom.json"


class TestHardwarePins(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pinmap = json.loads(PINMAP_PATH.read_text(encoding="utf-8"))
        cls.all_report = pin_validator.validate_all(cls.pinmap)

    def test_validate_all_suite_passes(self) -> None:
        self.assertTrue(self.all_report["suite_passed"], self.all_report["summary"])
        summary = self.all_report["summary"]
        self.assertTrue(summary["locked_valid"])
        self.assertEqual(summary["negative_tests_passed"], 4)
        self.assertEqual(summary["negative_tests_total"], 4)
        self.assertEqual(summary["incompatible_refs_rejected"], 2)
        self.assertEqual(summary["incompatible_refs_total"], 2)

    def test_pcb_v1695_locked_valid_but_gated(self) -> None:
        res = pin_validator.validate_profile(self.pinmap, "pcb_v1695_locked")
        self.assertTrue(res["valid"], f"Unexpected hard errors: {res['hard_errors']}")
        self.assertEqual(res["hard_errors"], [])
        self.assertFalse(res["allow_formal_solder_export"])
        self.assertFalse(res["all_nontrivial_peripherals_verified"])
        self.assertFalse(res["can_export_formal_solder_diagram"])
        self.assertFalse(res["can_emit_peripheral_flash_cmd"])
        self.assertTrue(res["can_compile_lab_unverified_targets"])

        # Native USB (19/20), Flash (26-32), Octal PSRAM (33-37), UART0 (43-44) must stay untouched
        active = set(res["active_gpios"])
        self.assertTrue(active.isdisjoint({19, 20, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 43, 44}))

        # Power budgets within max limits
        pwr = res["power_summary"]
        self.assertLessEqual(pwr["5V_USB"]["total_ma"], pwr["5V_USB"]["max_current_ma"])
        self.assertLessEqual(pwr["3V3_LDO"]["total_ma"], pwr["3V3_LDO"]["max_current_ma"])

        # Evidence gates explicitly block unverified OV2640 / MAX98357A / INMP441
        gate_codes = {g["code"] for g in res["evidence_gates"]}
        self.assertIn("FORMAL_SOLDER_EXPORT_LOCKED", gate_codes)
        self.assertTrue(any("OV2640" in code for code in gate_codes))
        self.assertTrue(any("MAX98357A" in code for code in gate_codes))

    def test_readme_v4_2_provisional_rejected(self) -> None:
        res = pin_validator.validate_profile(self.pinmap, "readme_v4_2_provisional")
        self.assertEqual(res["status"], "PROVISIONAL_SUPERSEDED")
        self.assertFalse(res["valid"])
        self.assertFalse(res["can_export_formal_solder_diagram"])
        self.assertFalse(res["can_emit_peripheral_flash_cmd"])
        self.assertIn("DUPLICATE_GPIO_OWNER", res["actual_error_codes"])
        self.assertIn("BATTERY_SAFETY_HOLD_ACTIVE", res["actual_error_codes"])

    def test_upstream_s3cam_ref_rejected(self) -> None:
        res = pin_validator.validate_profile(self.pinmap, "upstream_s3cam_ref")
        self.assertEqual(res["status"], "UPSTREAM_REFERENCE_INCOMPATIBLE")
        self.assertFalse(res["valid"])
        self.assertFalse(res["can_export_formal_solder_diagram"])
        self.assertFalse(res["can_emit_peripheral_flash_cmd"])
        self.assertIn("NATIVE_USB_COLLISION", res["actual_error_codes"])
        self.assertIn("STRAPPING_PIN_OUTPUT_CONFLICT", res["actual_error_codes"])

    def test_negative_profiles_all_fail_as_expected(self) -> None:
        neg_profiles = [
            "neg_usb_lcd_19_20",
            "neg_led_rst_48",
            "neg_cam_swapped_d0_d7",
            "neg_missing_mapping",
        ]
        for prof in neg_profiles:
            with self.subTest(profile=prof):
                res = pin_validator.validate_profile(self.pinmap, prof)
                self.assertTrue(res["is_negative_test"])
                self.assertFalse(res["valid"])
                self.assertTrue(
                    res["negative_test_passed"],
                    f"{prof} missing expected errors: expected={res['expected_error_codes']}, actual={res['actual_error_codes']}",
                )
                self.assertFalse(res["can_export_formal_solder_diagram"])
                self.assertFalse(res["can_emit_peripheral_flash_cmd"])

    def test_generated_khanhchos_pins_h(self) -> None:
        hdr_path = GEN_DIR / "khanhchos_pins.h"
        self.assertTrue(hdr_path.is_file(), f"Missing {hdr_path}")
        txt = hdr_path.read_text(encoding="utf-8")
        expected_tokens = [
            "#define KHANHCHOS_CAN_EXPORT_FORMAL_SOLDER  0",
            "#define KHANHCHOS_CAN_EMIT_PERIPHERAL_FLASH 0",
            "#define KHANHCHOS_USB_ONLY_POWER_HOLD       1",
            "#define PIN_ST7789_SCL       21",
            "#define PIN_ST7789_SDA       47",
            "#define PIN_ST7789_DC        14",
            "#define PIN_ST7789_RST       2",
            "#define PIN_ST7789_CS        38",
            "#define PIN_INMP441_SCK      41",
            "#define PIN_INMP441_WS       42",
            "#define PIN_INMP441_SD       1",
            "#define PIN_MAX98357A_BCLK           39",
            "#define PIN_MAX98357A_LRC            40",
            "#define PIN_MAX98357A_DIN            48",
            "#define BUILTIN_LED_GPIO             (-1)",
            "#define KHANHCHOS_CAM_D0_D7_VERIFIED 0",
        ]
        for tok in expected_tokens:
            self.assertIn(tok, txt, f"khanhchos_pins.h missing {tok!r}")

    def test_generated_wiring_table_md(self) -> None:
        md_path = GEN_DIR / "wiring_table.md"
        self.assertTrue(md_path.is_file(), f"Missing {md_path}")
        txt = md_path.read_text(encoding="utf-8")
        for token in (
            "PARTIAL_VERIFIED_ST7789_ONLY",
            "`can_export_formal_solder_diagram`: **`False`**",
            "`can_emit_peripheral_flash_cmd`: **`False`**",
            "`ST7789_SCL`",
            "`INMP441_SCK`",
            "`MAX98357A_DIN`",
            "`CAM_D0`",
            "`CAM_D7`",
            "GAP-01",
        ):
            self.assertIn(token, txt, f"wiring_table.md missing {token!r}")

    def test_generated_wiring_diagram_svg(self) -> None:
        svg_path = GEN_DIR / "wiring_diagram.svg"
        self.assertTrue(svg_path.is_file(), f"Missing {svg_path}")
        raw = svg_path.read_text(encoding="utf-8")
        root = ET.fromstring(raw)
        self.assertTrue(root.tag.endswith("svg"), f"Unexpected root tag: {root.tag}")
        for token in ("GPIO21", "GPIO47", "GPIO38", "GPIO19", "GPIO20", "PARTIAL_VERIFIED_ST7789_ONLY"):
            self.assertIn(token, raw, f"wiring_diagram.svg missing {token!r}")

    def test_bom_json(self) -> None:
        self.assertTrue(BOM_PATH.is_file(), f"Missing {BOM_PATH}")
        bom = json.loads(BOM_PATH.read_text(encoding="utf-8"))
        gap_ids = {h["gap_id"] for h in bom.get("safety_holds", [])}
        self.assertEqual(gap_ids, {"GAP-01", "GAP-02", "GAP-03"})
        item_ids = {item["bom_id"] for item in bom.get("items", [])}
        for bid in [f"P{i:02d}" for i in range(1, 11)] + [f"A{i:02d}" for i in range(1, 8)]:
            self.assertIn(bid, item_ids, f"Missing BOM item {bid}")


if __name__ == "__main__":
    unittest.main()
