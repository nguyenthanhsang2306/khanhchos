"""Firmware baseline integrity, xiaozhi-overlay validation, partition table & diag sketch tests."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from firmware import build_firmware  # noqa: E402

OVERLAY_DIR = REPO_ROOT / "firmware" / "xiaozhi-overlay"
if str(OVERLAY_DIR) not in sys.path:
    sys.path.insert(0, str(OVERLAY_DIR))
import apply_overlay  # noqa: E402


EXPECTED_BASELINE_SHA256 = {
    "tests/arduino/01_board_info/01_board_info.ino": "06c58918b3e97f7e8c71c4fa4b4cdce5f252a2563bb10482d45f6d59e18292df",
    "tests/arduino/02_st7789_test/02_st7789_test.ino": "15b5c047cd5637cf1257965d5c794122c6b30451c3da2a1f8c131eb95eed861e",
    "tests/arduino/02b_st7789_faces/02b_st7789_faces.ino": "cf70c50630579ab8e4362494642546f77078471df8349f4022bccc4373f85c69",
    "tests/arduino/02c_teddyy_meme/02c_teddyy_meme.ino": "bdeca72b6eeabc70aecceccd67298e22aa2af2449e1c741430d0575171953f44",
    "tests/arduino/02c_teddyy_meme/meme_assets.h": "f09a10567e152ac38f435a31cc9154a0b33d7325234adddd03be484c5760fdc4",
}

MOCK_KCONFIG_ORIG = """menu "Xiaozhi Assistant"

choice BOARD_TYPE
    prompt "Board Type"
    default BOARD_TYPE_BREAD_COMPACT_WIFI

    config BOARD_TYPE_BREAD_COMPACT_WIFI
        bool "Bread Compact WiFi"
endchoice

endmenu
"""

MOCK_CMAKE_ORIG = """idf_component_register(SRCS "main.cc")

if(CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI)
    set(BOARD_DIR "bread-compact-wifi")
elseif(CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI_S3CAM)
    set(BOARD_DIR "bread-compact-wifi-s3cam")
endif()
"""


class TestFirmwareOverlay(unittest.TestCase):
    def test_baseline_arduino_sketches_sha256_unchanged(self) -> None:
        for rel_path, expected_sha in EXPECTED_BASELINE_SHA256.items():
            with self.subTest(file=rel_path):
                fp = REPO_ROOT / rel_path
                self.assertTrue(fp.is_file(), f"Missing baseline file {fp}")
                actual_sha = build_firmware.sha256_file(fp)
                self.assertEqual(
                    actual_sha,
                    expected_sha,
                    f"Baseline read-only file modified! {rel_path}: {actual_sha} != {expected_sha}",
                )

    def test_xiaozhi_overlay_config_json_h_and_single_declare_board(self) -> None:
        board_dir = OVERLAY_DIR / "main" / "boards" / "khanhchos-s3-cam-n16r8"
        cfg_json = board_dir / "config.json"
        cfg_h = board_dir / "config.h"

        self.assertEqual(apply_overlay.validate_config_json(cfg_json), [])
        self.assertEqual(apply_overlay.validate_config_h(cfg_h), [])
        self.assertEqual(apply_overlay.validate_single_declare_board(board_dir), [])

        # Explicit checks: OTA disabled, GPIO19/20 free, GPIO48 single-owner, camera gated
        cfg_data = json.loads(cfg_json.read_text(encoding="utf-8"))
        for b in cfg_data["builds"]:
            self.assertIn('CONFIG_OTA_URL=""', b["sdkconfig_append"])

        pinmap_res = build_firmware.validate_pinmap_parity()
        self.assertTrue(pinmap_res["passed"], pinmap_res["errors"])

    def test_apply_overlay_end_to_end_on_mock_upstream(self) -> None:
        with tempfile.TemporaryDirectory(prefix="khanhchos_mock_upstream_") as tmp:
            mock_root = Path(tmp)
            kconfig_p = mock_root / "main" / "Kconfig.projbuild"
            cmake_p = mock_root / "main" / "CMakeLists.txt"
            kconfig_p.parent.mkdir(parents=True, exist_ok=True)
            kconfig_p.write_text(MOCK_KCONFIG_ORIG, encoding="utf-8")
            cmake_p.write_text(MOCK_CMAKE_ORIG, encoding="utf-8")

            script = OVERLAY_DIR / "apply_overlay.py"

            # 1. Dry-run leaves mock upstream untouched
            dry_proc = subprocess.run(
                [sys.executable, str(script), "--target", str(mock_root), "--dry-run"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dry_proc.returncode, 0, dry_proc.stdout + "\n" + dry_proc.stderr)
            self.assertFalse((mock_root / "main" / "boards" / "khanhchos-s3-cam-n16r8").exists())
            self.assertEqual(kconfig_p.read_text(encoding="utf-8"), MOCK_KCONFIG_ORIG)

            # 2. Apply overlay to mock upstream
            apply_proc = subprocess.run(
                [sys.executable, str(script), "--target", str(mock_root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(apply_proc.returncode, 0, apply_proc.stdout + "\n" + apply_proc.stderr)

            # 3. Verify --check passes cleanly
            chk_proc = subprocess.run(
                [sys.executable, str(script), "--target", str(mock_root), "--check"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk_proc.returncode, 0, chk_proc.stdout + "\n" + chk_proc.stderr)

            # 4. Idempotent re-apply does not duplicate blocks
            kconfig_once = kconfig_p.read_text(encoding="utf-8")
            cmake_once = cmake_p.read_text(encoding="utf-8")
            reapply_proc = subprocess.run(
                [sys.executable, str(script), "--target", str(mock_root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(reapply_proc.returncode, 0, reapply_proc.stderr)
            self.assertEqual(kconfig_p.read_text(encoding="utf-8"), kconfig_once)
            self.assertEqual(cmake_p.read_text(encoding="utf-8"), cmake_once)

    def test_partitions_16m_csv_valid(self) -> None:
        csv_path = REPO_ROOT / "firmware" / "esp-idf-diag" / "partitions_16m.csv"
        res = build_firmware.validate_partitions_csv(csv_path)
        self.assertTrue(res["passed"], f"Partition errors: {res['errors']}")
        names = [p["name"] for p in res["partitions"]]
        self.assertEqual(names, ["nvs", "otadata", "phy_init", "app0", "app1", "storage"])
        self.assertEqual(res["partitions"][-1]["end"], 16 * 1024 * 1024)

    def test_arduino_diag_sketches_03_to_06(self) -> None:
        static_res = build_firmware.validate_sketches_static()
        self.assertTrue(static_res["passed"], static_res["sketches"])

        diag_dir = REPO_ROOT / "firmware" / "arduino_diag"
        s03 = (diag_dir / "03_inmp441_test" / "03_inmp441_test.ino").read_text(encoding="utf-8")
        self.assertIn("MIC_SCK_PIN = 41", s03)
        self.assertIn("MIC_WS_PIN  = 42", s03)
        self.assertIn("MIC_SD_PIN  = 1", s03)
        self.assertIn("micRunning = false", s03)

        s04 = (diag_dir / "04_max98357a_test" / "04_max98357a_test.ino").read_text(encoding="utf-8")
        self.assertIn("#define KHANHCHOS_HAS_AMP 0", s04)

        s05 = (diag_dir / "05_ov2640_test" / "05_ov2640_test.ino").read_text(encoding="utf-8")
        self.assertIn("#define KHANHCHOS_CAMERA_PINS_VERIFIED 0", s05)
        self.assertIn("esp_camera_fb_return(fb)", s05)

        s06 = (diag_dir / "06_khanhchos_minimal_diag" / "06_khanhchos_minimal_diag.ino").read_text(encoding="utf-8")
        self.assertIn("ESP.getChipModel()", s06)
        self.assertIn("esp_psram_is_initialized()", s06)
        self.assertIn("GPIO19/20 untouched", s06)


if __name__ == "__main__":
    unittest.main()
