"""Mechanical CAD dimensions, AABB clearance, STL release gate, and export artifact tests."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mechanical import cad_engine  # noqa: E402

MECH_DIR = REPO_ROOT / "mechanical"
DIMENSIONS_PATH = MECH_DIR / "dimensions.json"
EXPORTS_DIR = MECH_DIR / "exports"


class TestMechanicalCad(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.dims = cad_engine.load_dimensions(DIMENSIONS_PATH)
        cls.model = cad_engine.build_geometry_model(cls.dims)
        cls.report = cad_engine.run_engineering_checks(cls.model)

    def test_dimensions_schema_units_tolerances_and_sources(self) -> None:
        self.assertEqual(self.dims["units"], "mm")
        self.assertFalse(self.dims["all_measured_verified"])
        self.assertFalse(self.dims["stl_release_allowed"])

        pwr = self.dims["power_architecture"]
        self.assertEqual(pwr["rev_a_mode"], "USB_POWERED_ONLY")
        self.assertTrue(pwr["rev_b_battery_deferred"])

        # ST7789 1.54" diagonal active glass != carrier PCB size
        p05 = self.dims["parts"]["P05"]
        self.assertAlmostEqual(p05["active_area_width_x"]["value_mm"], 27.72, places=2)
        self.assertAlmostEqual(p05["pcb_width_x"]["value_mm"], 32.0, places=2)
        self.assertAlmostEqual(p05["pcb_height_z"]["value_mm"], 43.0, places=2)

        # Every parameterized dimension object with value_mm must specify tolerance_mm, source, verification_status
        checked_count = 0

        def walk(node: object, path: str = "") -> None:
            nonlocal checked_count
            if isinstance(node, dict):
                if "value_mm" in node:
                    checked_count += 1
                    self.assertIn("tolerance_mm", node, f"Missing tolerance_mm at {path}")
                    self.assertGreater(float(node["tolerance_mm"]), 0.0, f"Non-positive tolerance at {path}")
                    self.assertTrue(str(node.get("source", "")).strip(), f"Empty source at {path}")
                    self.assertIn(
                        node.get("verification_status"),
                        {"DATASHEET_NOMINAL", "ESTIMATED_UNMEASURED", "CALIPER_VERIFIED"},
                        f"Unexpected verification_status at {path}",
                    )
                for k, v in node.items():
                    walk(v, f"{path}.{k}" if path else k)
            elif isinstance(node, list):
                for idx, item in enumerate(node):
                    walk(item, f"{path}[{idx}]")

        walk(self.dims)
        self.assertGreaterEqual(checked_count, 35)

    def test_zero_aabb_collisions_and_engineering_clearances(self) -> None:
        self.assertEqual(self.report["overall_geometry_status"], "PASS")
        checks = self.report["checks"]

        self.assertEqual(checks["aabb_interference"]["status"], "PASS")
        self.assertEqual(checks["aabb_interference"]["collision_count"], 0)
        self.assertEqual(checks["enclosure_containment"]["status"], "PASS")

        mic_spk = checks["mic_speaker_separation"]
        self.assertEqual(mic_spk["status"], "PASS")
        self.assertGreaterEqual(mic_spk["surface_to_surface_mm"], 45.0)

        wifi = checks["wifi_antenna_keepout"]
        self.assertEqual(wifi["status"], "PASS")
        self.assertGreaterEqual(wifi["actual_min_clearance_mm"], 10.0)

        fpc = checks["fpc_bend_corridor"]
        self.assertEqual(fpc["status"], "PASS")
        self.assertGreaterEqual(fpc["design_bend_radius_mm"], 6.0)

        tip = checks["antitip_stability"]
        self.assertEqual(tip["status"], "PASS")
        self.assertGreaterEqual(tip["ballasted_tip_angle_deg"], 30.0)

    def test_export_stl_gate_refuses_when_unverified(self) -> None:
        self.assertFalse(self.dims["all_measured_verified"])
        proc = subprocess.run(
            [sys.executable, str(MECH_DIR / "cad_engine.py"), "--export-stl"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0, "--export-stl MUST exit non-zero when unverified")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("REFUSED (--export-stl)", proc.stderr)
        self.assertIn("ESTIMATED_UNMEASURED", proc.stderr)

        stl_dir = EXPORTS_DIR / "stl"
        if stl_dir.exists():
            self.assertEqual(list(stl_dir.glob("*.stl")), [], "No fake .stl files may exist while locked")

    def test_exported_five_artifacts_exist_and_parse(self) -> None:
        expected_files = [
            EXPORTS_DIR / "interference_report.json",
            EXPORTS_DIR / "scene_3d.json",
            EXPORTS_DIR / "preview_views.png",
            EXPORTS_DIR / "exploded_diagram.svg",
            EXPORTS_DIR / "paper_gauge_1to1.svg",
        ]
        for fp in expected_files:
            self.assertTrue(fp.is_file(), f"Missing exported mechanical artifact: {fp}")
            self.assertGreater(fp.stat().st_size, 0, f"Empty exported file: {fp}")

        # 1. interference_report.json
        rep = json.loads((EXPORTS_DIR / "interference_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["overall_geometry_status"], "PASS")
        self.assertEqual(rep["checks"]["aabb_interference"]["collision_count"], 0)
        self.assertFalse(rep["all_measured_verified"])

        # 2. scene_3d.json
        scene = json.loads((EXPORTS_DIR / "scene_3d.json").read_text(encoding="utf-8"))
        self.assertEqual(scene["units"], "mm")
        self.assertFalse(scene["all_measured_verified"])
        self.assertEqual(len(scene["parts"]), 10)
        self.assertEqual(len(scene["keepout_zones"]), 3)

        # 3. preview_views.png
        with Image.open(EXPORTS_DIR / "preview_views.png") as im:
            self.assertEqual(im.format, "PNG")
            w, h = im.size
            self.assertGreaterEqual(w, 600)
            self.assertGreaterEqual(h, 400)

        # 4. exploded_diagram.svg
        exp_raw = (EXPORTS_DIR / "exploded_diagram.svg").read_text(encoding="utf-8")
        exp_root = ET.fromstring(exp_raw)
        self.assertTrue(exp_root.tag.endswith("svg"))
        self.assertIn("PROVISIONAL", exp_raw)

        # 5. paper_gauge_1to1.svg
        pg_raw = (EXPORTS_DIR / "paper_gauge_1to1.svg").read_text(encoding="utf-8")
        pg_root = ET.fromstring(pg_raw)
        self.assertTrue(pg_root.tag.endswith("svg"))
        self.assertIn("100.0 mm", pg_raw)
        self.assertIn("50.0 mm", pg_raw)
        self.assertIn("PROVISIONAL", pg_raw)

    def test_stl_gate_rejects_datasheet_nominal_relabeling_bypass(self) -> None:
        bypass_dims = copy.deepcopy(self.dims)
        bypass_dims["all_measured_verified"] = True
        bypass_dims["stl_release_allowed"] = True

        def relabel(node: object) -> None:
            if isinstance(node, dict):
                if node.get("verification_status") == "ESTIMATED_UNMEASURED":
                    node["verification_status"] = "DATASHEET_NOMINAL"
                for v in node.values():
                    relabel(v)
            elif isinstance(node, list):
                for item in node:
                    relabel(item)

        relabel(bypass_dims)
        unverified = cad_engine.collect_unmeasured_fields(bypass_dims)
        self.assertEqual(len(unverified), 29)
        fake_report = cad_engine.run_engineering_checks(cad_engine.build_geometry_model(bypass_dims))
        self.assertEqual(cad_engine.handle_stl_export(bypass_dims, fake_report), 2)


if __name__ == "__main__":
    unittest.main()
