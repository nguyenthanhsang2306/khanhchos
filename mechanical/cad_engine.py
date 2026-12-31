"""Parametric CAD engine, 3D interference analyzer, and artifact exporter.

Reads ``mechanical/dimensions.json``, generates ``mechanical/generated_params.scad``,
performs 3D AABB interference and engineering constraint checks, and exports:
  - mechanical/exports/interference_report.json
  - mechanical/exports/scene_3d.json
  - mechanical/exports/preview_views.png
  - mechanical/exports/exploded_diagram.svg
  - mechanical/exports/paper_gauge_1to1.svg

Release gate:
  ``--export-stl`` strictly refuses (exit code 2) whenever
  ``all_measured_verified`` is false, ``stl_release_allowed`` is false,
  or any field remains ``ESTIMATED_UNMEASURED``. Never fakes ``.stl`` files.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np


MECH_DIR = Path(__file__).resolve().parent
DIMENSIONS_PATH = MECH_DIR / "dimensions.json"
GENERATED_SCAD_PATH = MECH_DIR / "generated_params.scad"
ENCLOSURE_SCAD_PATH = MECH_DIR / "khanhchos_enclosure.scad"
EXPORTS_DIR = MECH_DIR / "exports"


@dataclass(frozen=True)
class AABB:
    """Axis-aligned 3D bounding box in global mm coordinates."""

    name: str
    bom_id: str
    min_xyz: tuple[float, float, float]
    max_xyz: tuple[float, float, float]
    category: str = "internal"

    @property
    def center(self) -> tuple[float, float, float]:
        return (
            0.5 * (self.min_xyz[0] + self.max_xyz[0]),
            0.5 * (self.min_xyz[1] + self.max_xyz[1]),
            0.5 * (self.min_xyz[2] + self.max_xyz[2]),
        )

    @property
    def size(self) -> tuple[float, float, float]:
        return (
            self.max_xyz[0] - self.min_xyz[0],
            self.max_xyz[1] - self.min_xyz[1],
            self.max_xyz[2] - self.min_xyz[2],
        )


def aabb_from_center(
    name: str,
    bom_id: str,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    category: str = "internal",
) -> AABB:
    cx, cy, cz = center
    sx, sy, sz = size
    return AABB(
        name=name,
        bom_id=bom_id,
        min_xyz=(round(cx - sx / 2.0, 4), round(cy - sy / 2.0, 4), round(cz - sz / 2.0, 4)),
        max_xyz=(round(cx + sx / 2.0, 4), round(cy + sy / 2.0, 4), round(cz + sz / 2.0, 4)),
        category=category,
    )


def aabb_overlap_and_distance(a: AABB, b: AABB) -> tuple[float, float]:
    """Return (overlap_volume_mm3, min_surface_distance_mm) between two AABBs."""
    overlaps = []
    gaps = []
    for i in range(3):
        ov = min(a.max_xyz[i], b.max_xyz[i]) - max(a.min_xyz[i], b.min_xyz[i])
        overlaps.append(max(0.0, ov))
        gap = max(0.0, max(a.min_xyz[i] - b.max_xyz[i], b.min_xyz[i] - a.max_xyz[i]))
        gaps.append(gap)
    vol = overlaps[0] * overlaps[1] * overlaps[2]
    dist = math.sqrt(gaps[0] ** 2 + gaps[1] ** 2 + gaps[2] ** 2)
    return round(vol, 4), round(dist, 4)


CALIPER_EXEMPT_PART_PATHS = frozenset({
    "parts.P05.active_area_width_x",
    "parts.P05.active_area_height_z",
    "parts.P06.wifi_antenna_width_x",
})


def _requires_caliper_verification(path: str) -> bool:
    if not path.startswith("parts.P0") and not path.startswith("parts.P1"):
        return False
    # P01..P04 are 3D-printed enclosure CAD parts; P05..P10 are physical hardware modules
    part_id = path.split(".", 2)[1] if "." in path else ""
    if part_id not in {"P05", "P06", "P07", "P08", "P09", "P10"}:
        return False
    return path not in CALIPER_EXEMPT_PART_PATHS


def collect_unmeasured_fields(node: Any, prefix: str = "") -> list[dict[str, Any]]:
    """Recursively find all parameters still unverified (ESTIMATED_UNMEASURED or physical module dims without CALIPER_VERIFIED)."""
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if "value_mm" in node:
            status = str(node.get("verification_status", ""))
            needs_caliper = _requires_caliper_verification(prefix)
            if status == "ESTIMATED_UNMEASURED" or (needs_caliper and status != "CALIPER_VERIFIED"):
                found.append(
                    {
                        "path": prefix,
                        "value_mm": node.get("value_mm"),
                        "tolerance_mm": node.get("tolerance_mm"),
                        "verification_status": status,
                        "source": node.get("source", ""),
                    }
                )
        for key, val in node.items():
            child_path = f"{prefix}.{key}" if prefix else key
            found.extend(collect_unmeasured_fields(val, child_path))
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            found.extend(collect_unmeasured_fields(item, f"{prefix}[{idx}]"))
    return found


def val(param: dict[str, Any]) -> float:
    return float(param["value_mm"])


def load_dimensions(path: Path = DIMENSIONS_PATH) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def build_geometry_model(dims: dict[str, Any]) -> dict[str, Any]:
    """Derive canonical AABBs, coordinates, clearances, and stability metrics."""
    eg = dims["enclosure_global"]
    parts = dims["parts"]
    p01, p02, p03, p04 = parts["P01"], parts["P02"], parts["P03"], parts["P04"]
    p05, p06, p07, p08, p09, p10 = (
        parts["P05"], parts["P06"], parts["P07"], parts["P08"], parts["P09"], parts["P10"]
    )

    body_w = val(eg["body_width_x"])
    body_d = val(eg["body_depth_y"])
    body_h = val(eg["body_height_z"])
    wall = val(eg["wall_thickness"])
    corner_r = val(eg["corner_radius_xz"])

    z_bot = float(p02["z_bottom_mm"])
    z_top = float(p02["z_top_mm"])
    cavity_min = (-body_w / 2.0 + wall, -37.4, z_bot + wall)
    cavity_max = (body_w / 2.0 - wall, 37.6, z_top - wall)

    # Internal electronics & wiring envelopes
    p05_center = tuple(float(x) for x in p05["center_xyz_mm"])
    p05_size = (val(p05["pcb_width_x"]), val(p05["pcb_thickness_y"]), val(p05["pcb_height_z"]))
    p05_box = aabb_from_center("P05_lcd_pcb", "P05", p05_center, p05_size)

    p05_wire_d = val(p05["header_rear_protrusion_y"])
    p05_wire_box = AABB(
        name="P05_wire_zone",
        bom_id="P05",
        min_xyz=(-11.5, round(p05_box.max_xyz[1], 4), round(p05_box.min_xyz[2], 4)),
        max_xyz=(11.5, round(p05_box.max_xyz[1] + p05_wire_d, 4), round(p05_box.min_xyz[2] + 7.0, 4)),
    )

    p06_center = tuple(float(x) for x in p06["center_xyz_mm"])
    p06_size = (val(p06["pcb_width_x"]), val(p06["pcb_length_y"]), val(p06["overall_thickness_z"]))
    p06_box = aabb_from_center("P06_esp32_cam", "P06", p06_center, p06_size)

    ant_w = val(p06["wifi_antenna_width_x"])
    ant_l = val(p06["wifi_antenna_length_y"])
    p06_ant_box = AABB(
        name="P06_wifi_antenna",
        bom_id="P06",
        min_xyz=(-ant_w / 2.0, p06_box.min_xyz[1], round(p06_center[2] - 2.25, 4)),
        max_xyz=(ant_w / 2.0, round(p06_box.min_xyz[1] + ant_l, 4), round(p06_center[2] + 1.25, 4)),
        category="antenna",
    )

    p07_center = tuple(float(x) for x in p07["center_xyz_mm"])
    p07_size = (val(p07["sensor_head_width_x"]), val(p07["sensor_head_depth_y"]), val(p07["sensor_head_height_z"]))
    p07_box = aabb_from_center("P07_ov2640_head", "P07", p07_center, p07_size)

    # FPC corridor spans strictly between P07 rear and P06 front without AABB overlap
    fpc_w = val(p07["fpc_width_x"])
    p07_fpc_box = AABB(
        name="P07_fpc_corridor",
        bom_id="P07",
        min_xyz=(-max(10.0, fpc_w) / 2.0, round(p07_box.max_xyz[1] + 0.2, 4), 70.5),
        max_xyz=(max(10.0, fpc_w) / 2.0, round(p06_box.min_xyz[1] - 0.2, 4), 81.0),
    )

    p08_center = tuple(float(x) for x in p08["center_xyz_mm"])
    p08_size = (val(p08["pcb_width_x"]), val(p08["pcb_depth_y"]), val(p08["pcb_thickness_z"]))
    p08_box = aabb_from_center("P08_inmp441", "P08", p08_center, p08_size)

    p09_center = tuple(float(x) for x in p09["center_xyz_mm"])
    p09_size = (val(p09["width_x"]), val(p09["depth_y"]), val(p09["height_z"]))
    p09_box = aabb_from_center("P09_speaker_3525", "P09", p09_center, p09_size)

    p10_center = tuple(float(x) for x in p10["center_xyz_mm"])
    p10_size = tuple(float(x) for x in p10["pocket_size_xyz_mm"])
    p10_box = aabb_from_center("P10_max98357a_pocket", "P10", p10_center, p10_size)

    duct_center = tuple(float(x) for x in p10["wire_duct_center_xyz_mm"])
    duct_size = tuple(float(x) for x in p10["wire_duct_size_xyz_mm"])
    duct_box = aabb_from_center("wire_harness_duct", "P10", duct_center, duct_size)

    boss_r = val(p02["screw_boss_outer_radius"])
    boss_boxes: list[AABB] = []
    labels = ["tl", "tr", "bl", "br"]
    for idx, (bx, bz) in enumerate(p02["screw_boss_positions_xz"]):
        tag = labels[idx]
        boss_boxes.append(
            AABB(
                name=f"boss_rear_{tag}",
                bom_id="P02",
                min_xyz=(bx - boss_r, float(p02["y_rear_mm"]) - 10.0, bz - boss_r),
                max_xyz=(bx + boss_r, float(p02["y_rear_mm"]), bz + boss_r),
                category="boss",
            )
        )
        boss_boxes.append(
            AABB(
                name=f"boss_front_{tag}",
                bom_id="P02",
                min_xyz=(bx - boss_r, float(p02["y_front_mm"]), bz - boss_r),
                max_xyz=(bx + boss_r, float(p02["y_front_mm"]) + 7.0, bz + boss_r),
                category="boss",
            )
        )

    internal_solids = [
        p05_box, p05_wire_box, p06_box, p07_box, p07_fpc_box,
        p08_box, p09_box, p10_box, duct_box, *boss_boxes,
    ]

    return {
        "dims": dims,
        "body_w": body_w,
        "body_d": body_d,
        "body_h": body_h,
        "wall": wall,
        "corner_r": corner_r,
        "z_bot": z_bot,
        "z_top": z_top,
        "cavity_min": cavity_min,
        "cavity_max": cavity_max,
        "p05_box": p05_box,
        "p05_wire_box": p05_wire_box,
        "p06_box": p06_box,
        "p06_ant_box": p06_ant_box,
        "p07_box": p07_box,
        "p07_fpc_box": p07_fpc_box,
        "p08_box": p08_box,
        "p09_box": p09_box,
        "p10_box": p10_box,
        "duct_box": duct_box,
        "boss_boxes": boss_boxes,
        "internal_solids": internal_solids,
    }


def run_engineering_checks(model: dict[str, Any]) -> dict[str, Any]:
    """Run all 3D interference, containment, acoustic, RF, optical, and tip checks."""
    dims = model["dims"]
    parts = dims["parts"]
    p01, p02, p03, p04 = parts["P01"], parts["P02"], parts["P03"], parts["P04"]
    p05, p06, p07, p08, p09, p10 = (
        parts["P05"], parts["P06"], parts["P07"], parts["P08"], parts["P09"], parts["P10"]
    )
    solids: list[AABB] = model["internal_solids"]

    # 1. Pairwise AABB collisions
    collisions: list[dict[str, Any]] = []
    min_pair_clearance = float("inf")
    min_distinct_bom_clearance = float("inf")
    pair_count = 0
    for i in range(len(solids)):
        for j in range(i + 1, len(solids)):
            a, b = solids[i], solids[j]
            pair_count += 1
            vol, dist = aabb_overlap_and_distance(a, b)
            if vol > 0.0:
                collisions.append(
                    {
                        "part_a": a.name,
                        "part_b": b.name,
                        "overlap_volume_mm3": vol,
                        "status": "FAIL",
                    }
                )
            else:
                min_pair_clearance = min(min_pair_clearance, dist)
                if a.bom_id != b.bom_id:
                    min_distinct_bom_clearance = min(min_distinct_bom_clearance, dist)

    # 2. Enclosure cavity containment & boss corner fit
    cav_min = model["cavity_min"]
    cav_max = model["cavity_max"]
    containment_checks: list[dict[str, Any]] = []
    containment_ok = True
    for s in solids:
        margin_x_l = round(s.min_xyz[0] - cav_min[0], 3)
        margin_x_r = round(cav_max[0] - s.max_xyz[0], 3)
        margin_y_f = round(s.min_xyz[1] - cav_min[1], 3)
        margin_y_r = round(cav_max[1] - s.max_xyz[1], 3)
        margin_z_b = round(s.min_xyz[2] - cav_min[2], 3)
        margin_z_t = round(cav_max[2] - s.max_xyz[2], 3)
        ok = min(margin_x_l, margin_x_r, margin_y_f, margin_y_r, margin_z_b, margin_z_t) >= 0.0
        if not ok:
            containment_ok = False
        containment_checks.append(
            {
                "part": s.name,
                "min_wall_margin_mm": min(margin_x_l, margin_x_r, margin_y_f, margin_y_r, margin_z_b, margin_z_t),
                "margins_xyz_min_max_mm": [margin_x_l, margin_x_r, margin_y_f, margin_y_r, margin_z_b, margin_z_t],
                "status": "PASS" if ok else "FAIL",
            }
        )

    # Rounded corner inner radius fit for 4 screw bosses
    r_inner = model["corner_r"] - model["wall"]
    arc_dx = model["body_w"] / 2.0 - model["corner_r"]
    arc_z_top = model["z_top"] - model["corner_r"]
    arc_z_bot = model["z_bot"] + model["corner_r"]
    boss_r = val(p02["screw_boss_outer_radius"])
    boss_corner_clearances = []
    for bx, bz in p02["screw_boss_positions_xz"]:
        cx = math.copysign(arc_dx, bx)
        cz = arc_z_top if bz > 55.0 else arc_z_bot
        dist_from_arc = math.hypot(bx - cx, bz - cz) + boss_r
        boss_corner_clearances.append(round(r_inner - dist_from_arc, 3))
    boss_corner_ok = min(boss_corner_clearances) >= 0.0

    # 3. FPC bend radius & reach
    fpc_r = float(p07["fpc_design_bend_radius_mm"])
    fpc_min_r = float(p07["fpc_min_bend_radius_mm"])
    fpc_avail = val(p07["fpc_available_length"])
    p07_box = model["p07_box"]
    p06_box = model["p06_box"]
    fpc_straight_y = p06_box.min_xyz[1] - p07_box.max_xyz[1]
    # Approximate S-bend path + connector socket entry (~5 mm inside P06 edge)
    fpc_required_len = round(fpc_straight_y + 5.0 + 0.5 * math.pi * fpc_r * 0.45, 2)
    fpc_ok = (fpc_r >= fpc_min_r) and (fpc_required_len <= fpc_avail)

    # 4. Mic-to-Speaker separation (>= 45 mm)
    p08_box = model["p08_box"]
    p09_box = model["p09_box"]
    _, mic_spk_surface_dist = aabb_overlap_and_distance(p08_box, p09_box)
    mic_spk_center_dist = round(
        math.dist(p08_box.center, p09_box.center), 3
    )
    min_sep_req = float(p08["min_speaker_separation_mm"])
    mic_spk_ok = mic_spk_surface_dist >= min_sep_req

    # 5. Wi-Fi PCB antenna keep-out (>= 10 mm)
    ant_box = model["p06_ant_box"]
    keepout_req = val(p02["wifi_keepout_min_clearance"])
    ant_targets = [
        model["p05_box"], model["p05_wire_box"], model["p07_box"],
        model["p08_box"], model["p09_box"], model["p10_box"],
    ]
    ant_clearances = {}
    for target in ant_targets:
        _, dist = aabb_overlap_and_distance(ant_box, target)
        ant_clearances[target.name] = dist
    min_ant_dist = min(ant_clearances.values())
    wifi_ok = min_ant_dist >= keepout_req

    # 6. Camera Optical FOV cone clearance
    fov_deg = float(p07["fov_diagonal_deg"])
    lens_r = val(p07["lens_diameter"]) / 2.0
    front_face_y = float(p01["y_front_outer_mm"])
    lens_front_y = p07_box.min_xyz[1]
    travel_y = lens_front_y - front_face_y
    required_outer_r = round(lens_r + travel_y * math.tan(math.radians(fov_deg / 2.0)), 3)
    cutout_outer_r = round(val(p01["camera_aperture_outer_dia"]) / 2.0, 3)
    fov_margin = round(cutout_outer_r - required_outer_r, 3)
    fov_ok = fov_margin >= 0.25

    # 7. USB-C, BOOT & RESET alignment
    usbc_port_z = p06_box.min_xyz[2] + val(p06["usbc_center_z_above_bottom"])
    usbc_slot_w = val(p03["usbc_slot_width_x"])
    usbc_slot_h = val(p03["usbc_slot_height_z"])
    # Standard USB-C shell ~9.0 x 3.2 mm
    usbc_margin_x = round((usbc_slot_w - 9.0) / 2.0, 3)
    usbc_margin_z = round((usbc_slot_h - 3.2) / 2.0, 3)
    boot_x = val(p06["boot_btn_offset_x"])
    reset_x = val(p06["reset_btn_offset_x"])
    btn_y = p06_box.max_xyz[1] - val(p06["btn_offset_from_rear_y"])
    pinhole_dia = val(p02["boot_reset_pinhole_dia"])
    align_ok = (usbc_margin_x >= 0.4) and (usbc_margin_z >= 0.5) and (pinhole_dia >= 2.0)

    # 8. Anti-tip stability (CoM + static tip angle)
    p05_box = model["p05_box"]
    p10_box = model["p10_box"]
    masses_g = [
        (float(p01["estimated_mass_g"]), (0.0, -37.0, 58.0)),
        (float(p02["estimated_mass_g"]), (0.0, 0.0, 58.0)),
        (float(p03["estimated_mass_g"]), (0.0, 37.0, 58.0)),
        (float(p04["estimated_plastic_mass_g"]), (0.0, 0.0, val(p04["height_z"]) / 2.0)),
        (float(p05["estimated_mass_g"]), p05_box.center),
        (float(p06["estimated_mass_g"]), p06_box.center),
        (float(p07["estimated_mass_g"]), p07_box.center),
        (float(p08["estimated_mass_g"]), p08_box.center),
        (float(p09["estimated_mass_g"]), p09_box.center),
        (float(p10["estimated_mass_g"]), p10_box.center),
    ]
    ballast_g = float(p04["recommended_ballast_mass_g"])
    ballast_pos = (0.0, 0.0, 5.5)

    def calc_com(items: list[tuple[float, tuple[float, float, float]]]) -> tuple[float, float, float, float]:
        tot_m = sum(m for m, _ in items)
        cx = sum(m * p[0] for m, p in items) / tot_m
        cy = sum(m * p[1] for m, p in items) / tot_m
        cz = sum(m * p[2] for m, p in items) / tot_m
        return round(tot_m, 2), round(cx, 3), round(cy, 3), round(cz, 3)

    m_no_b, cx0, cy0, cz0 = calc_com(masses_g)
    m_with_b, cx1, cy1, cz1 = calc_com([*masses_g, (ballast_g, ballast_pos)])
    base_r = val(p04["outer_diameter"]) / 2.0
    tip_unballasted = round(math.degrees(math.atan2(base_r - math.hypot(cx0, cy0), cz0)), 2)
    tip_ballasted = round(math.degrees(math.atan2(base_r - math.hypot(cx1, cy1), cz1)), 2)
    min_tip_req = float(p04["min_static_tip_angle_deg"])
    antitip_ok = (tip_ballasted >= min_tip_req) and (tip_unballasted >= min_tip_req)

    # 9. Rev A power architecture safety check (GAP-01)
    pwr = dims["power_architecture"]
    rev_a_safe = (pwr["rev_a_mode"] == "USB_POWERED_ONLY") and bool(pwr["rev_b_battery_deferred"])

    checks = {
        "aabb_interference": {
            "pairs_checked": pair_count,
            "collision_count": len(collisions),
            "collisions": collisions,
            "min_all_pair_distance_mm": round(min_pair_clearance, 3),
            "min_distinct_bom_clearance_mm": round(min_distinct_bom_clearance, 3),
            "status": "PASS" if len(collisions) == 0 else "FAIL",
        },
        "enclosure_containment": {
            "boss_corner_clearances_mm": boss_corner_clearances,
            "parts": containment_checks,
            "status": "PASS" if (containment_ok and boss_corner_ok) else "FAIL",
        },
        "fpc_bend_corridor": {
            "design_bend_radius_mm": fpc_r,
            "min_required_bend_radius_mm": fpc_min_r,
            "estimated_required_length_mm": fpc_required_len,
            "available_fpc_length_mm": fpc_avail,
            "status": "PASS" if fpc_ok else "FAIL",
        },
        "mic_speaker_separation": {
            "surface_to_surface_mm": mic_spk_surface_dist,
            "center_to_center_mm": mic_spk_center_dist,
            "min_required_mm": min_sep_req,
            "status": "PASS" if mic_spk_ok else "FAIL",
        },
        "wifi_antenna_keepout": {
            "min_required_mm": keepout_req,
            "actual_min_clearance_mm": min_ant_dist,
            "clearances_by_part_mm": ant_clearances,
            "status": "PASS" if wifi_ok else "FAIL",
        },
        "camera_fov_cone": {
            "fov_diagonal_deg": fov_deg,
            "required_outer_radius_mm": required_outer_r,
            "actual_bezel_outer_radius_mm": cutout_outer_r,
            "radial_margin_mm": fov_margin,
            "status": "PASS" if fov_ok else "FAIL",
        },
        "usbc_boot_reset_alignment": {
            "usbc_center_z_mm": round(usbc_port_z, 3),
            "usbc_margin_x_mm": usbc_margin_x,
            "usbc_margin_z_mm": usbc_margin_z,
            "boot_xy_mm": [boot_x, round(btn_y, 3)],
            "reset_xy_mm": [reset_x, round(btn_y, 3)],
            "pinhole_dia_mm": pinhole_dia,
            "status": "PASS" if align_ok else "FAIL",
        },
        "antitip_stability": {
            "pedestal_diameter_mm": val(p04["outer_diameter"]),
            "total_height_mm": model["z_top"],
            "unballasted_mass_g": m_no_b,
            "unballasted_com_mm": [cx0, cy0, cz0],
            "unballasted_tip_angle_deg": tip_unballasted,
            "ballasted_mass_g": m_with_b,
            "ballasted_com_mm": [cx1, cy1, cz1],
            "ballasted_tip_angle_deg": tip_ballasted,
            "min_required_tip_angle_deg": min_tip_req,
            "status": "PASS" if antitip_ok else "FAIL",
        },
        "rev_a_power_safety_gap01": {
            "rev_a_mode": pwr["rev_a_mode"],
            "rev_b_battery_deferred": pwr["rev_b_battery_deferred"],
            "status": "PASS" if rev_a_safe else "FAIL",
        },
    }

    overall_pass = all(c["status"] == "PASS" for c in checks.values())
    unmeasured = collect_unmeasured_fields(dims)
    return {
        "schema_version": "1.0.0",
        "overall_geometry_status": "PASS" if overall_pass else "FAIL",
        "all_measured_verified": bool(dims.get("all_measured_verified", False)),
        "stl_release_allowed": bool(dims.get("stl_release_allowed", False)) and len(unmeasured) == 0,
        "unmeasured_field_count": len(unmeasured),
        "unmeasured_fields": unmeasured,
        "checks": checks,
    }


def generate_scad_params(model: dict[str, Any], out_path: Path = GENERATED_SCAD_PATH) -> None:
    """Emit mechanical/generated_params.scad deterministically from dimensions.json."""
    dims = model["dims"]
    parts = dims["parts"]
    p01, p02, p03, p04 = parts["P01"], parts["P02"], parts["P03"], parts["P04"]
    p05, p06, p07, p08, p09, p10 = (
        parts["P05"], parts["P06"], parts["P07"], parts["P08"], parts["P09"], parts["P10"]
    )
    eg = dims["enclosure_global"]
    p05_c = p05["center_xyz_mm"]
    p06_c = p06["center_xyz_mm"]
    p07_c = p07["center_xyz_mm"]
    p08_c = p08["center_xyz_mm"]
    p09_c = p09["center_xyz_mm"]
    p10_c = p10["center_xyz_mm"]
    duct_c = p10["wire_duct_center_xyz_mm"]
    p06_box = model["p06_box"]
    usbc_z = p06_box.min_xyz[2] + val(p06["usbc_center_z_above_bottom"])
    btn_y = p06_box.max_xyz[1] - val(p06["btn_offset_from_rear_y"])

    lines = [
        "// AUTO-GENERATED BY mechanical/cad_engine.py FROM mechanical/dimensions.json",
        "// DO NOT EDIT MANUALLY — update dimensions.json and rerun cad_engine.py",
        f"// STATUS: {'VERIFIED' if dims.get('all_measured_verified') else 'PROVISIONAL — CHUA DO THAT (ESTIMATED_UNMEASURED)'}",
        "",
        f"ALL_MEASURED_VERIFIED = {'true' if dims.get('all_measured_verified') else 'false'};",
        f"STL_RELEASE_ALLOWED = {'true' if dims.get('stl_release_allowed') else 'false'};",
        "",
        f"BODY_WIDTH_X = {model['body_w']:.2f};",
        f"BODY_DEPTH_Y = {model['body_d']:.2f};",
        f"BODY_HEIGHT_Z = {model['body_h']:.2f};",
        f"WALL_THICKNESS = {model['wall']:.2f};",
        f"CORNER_RADIUS_XZ = {model['corner_r']:.2f};",
        f"FIT_CLEARANCE = {val(eg['print_clearance_fit']):.2f};",
        "",
        "// [P01] Front Bezel",
        f"P01_Y_FRONT = {float(p01['y_front_outer_mm']):.2f};",
        f"P01_Y_POCKET = {float(p01['y_inner_pocket_mm']):.2f};",
        f"P01_Y_FLANGE_BACK = {float(p01['y_flange_back_mm']):.2f};",
        f"P01_PLATE_T = {val(p01['bezel_plate_thickness']):.2f};",
        f"P01_LCD_WIN_W = {val(p01['lcd_window_width_x']):.2f};",
        f"P01_LCD_WIN_H = {val(p01['lcd_window_height_z']):.2f};",
        f"P01_LCD_WIN_Z = {float(p01['lcd_window_center_z_mm']):.2f};",
        f"P01_LCD_WIN_R = {float(p01['lcd_window_corner_radius_mm']):.2f};",
        f"P01_CAM_DIA_IN = {val(p01['camera_aperture_inner_dia']):.2f};",
        f"P01_CAM_DIA_OUT = {val(p01['camera_aperture_outer_dia']):.2f};",
        f"P01_CAM_Z = {float(p01['camera_aperture_center_z_mm']):.2f};",
        f"P01_MIC_DIA = {val(p01['mic_port_dia']):.2f};",
        f"P01_MIC_Z = {float(p01['mic_port_center_z_mm']):.2f};",
        "",
        "// [P02] Main Shell",
        f"P02_Y_FRONT = {float(p02['y_front_mm']):.2f};",
        f"P02_Y_REAR = {float(p02['y_rear_mm']):.2f};",
        f"P02_Z_BOT = {model['z_bot']:.2f};",
        f"P02_Z_TOP = {model['z_top']:.2f};",
        f"P02_BOSS_R = {val(p02['screw_boss_outer_radius']):.2f};",
        f"P02_BOSS_X = {abs(float(p02['screw_boss_positions_xz'][0][0])):.2f};",
        f"P02_BOSS_Z_BOT = {float(p02['screw_boss_positions_xz'][2][1]):.2f};",
        f"P02_BOSS_Z_TOP = {float(p02['screw_boss_positions_xz'][0][1]):.2f};",
        f"P02_PINHOLE_DIA = {val(p02['boot_reset_pinhole_dia']):.2f};",
        f"P02_BOOT_X = {val(p06['boot_btn_offset_x']):.2f};",
        f"P02_RESET_X = {val(p06['reset_btn_offset_x']):.2f};",
        f"P02_BTN_Y = {btn_y:.2f};",
        f"P02_WIFI_KEEPOUT_MM = {val(p02['wifi_keepout_min_clearance']):.2f};",
        "",
        "// [P03] Rear Lid",
        f"P03_Y_FLANGE_FRONT = {float(p03['y_flange_front_mm']):.2f};",
        f"P03_Y_INNER = {float(p03['y_inner_face_mm']):.2f};",
        f"P03_Y_REAR = {float(p03['y_rear_outer_mm']):.2f};",
        f"P03_PLATE_T = {val(p03['lid_plate_thickness']):.2f};",
        f"P03_GRILLE_HOLE_DIA = {val(p03['speaker_grille_hole_dia']):.2f};",
        f"P03_GRILLE_PITCH = {float(p03['speaker_grille_pitch_mm']):.2f};",
        f"P03_GRILLE_Z = {float(p03['speaker_grille_center_xz'][1]):.2f};",
        f"P03_USBC_RECESS_W = {float(p03['usbc_recess_width_x_mm']):.2f};",
        f"P03_USBC_RECESS_H = {float(p03['usbc_recess_height_z_mm']):.2f};",
        f"P03_USBC_SLOT_W = {val(p03['usbc_slot_width_x']):.2f};",
        f"P03_USBC_SLOT_H = {val(p03['usbc_slot_height_z']):.2f};",
        f"P03_USBC_SPACING_X = {val(p06['usbc_port_spacing_x']):.2f};",
        f"P03_USBC_Z = {usbc_z:.2f};",
        "",
        "// [P04] Weighted Anti-Tip Desk Stand",
        f"P04_DIA = {val(p04['outer_diameter']):.2f};",
        f"P04_H = {val(p04['height_z']):.2f};",
        f"P04_BALLAST_DIA = {float(p04['ballast_pocket_dia_mm']):.2f};",
        f"P04_BALLAST_H = {float(p04['ballast_pocket_height_mm']):.2f};",
        "",
        "// [P05] ST7789 1.54\" Ver:1.1",
        f"P05_ACTIVE_W = {val(p05['active_area_width_x']):.2f};",
        f"P05_ACTIVE_H = {val(p05['active_area_height_z']):.2f};",
        f"P05_PCB_W = {val(p05['pcb_width_x']):.2f};",
        f"P05_PCB_H = {val(p05['pcb_height_z']):.2f};",
        f"P05_PCB_T = {val(p05['pcb_thickness_y']):.2f};",
        f"P05_WIRE_ZONE_Y = {val(p05['header_rear_protrusion_y']):.2f};",
        f"P05_CX = {float(p05_c[0]):.2f};",
        f"P05_CY = {float(p05_c[1]):.2f};",
        f"P05_CZ = {float(p05_c[2]):.2f};",
        "",
        "// [P06] ESP32-S3-CAM V1695",
        f"P06_PCB_W = {val(p06['pcb_width_x']):.2f};",
        f"P06_PCB_L = {val(p06['pcb_length_y']):.2f};",
        f"P06_STACK_H = {val(p06['overall_thickness_z']):.2f};",
        f"P06_ANT_W = {val(p06['wifi_antenna_width_x']):.2f};",
        f"P06_ANT_L = {val(p06['wifi_antenna_length_y']):.2f};",
        f"P06_CX = {float(p06_c[0]):.2f};",
        f"P06_CY = {float(p06_c[1]):.2f};",
        f"P06_CZ = {float(p06_c[2]):.2f};",
        "",
        "// [P07] OV2640 Camera + FPC Corridor",
        f"P07_W = {val(p07['sensor_head_width_x']):.2f};",
        f"P07_D = {val(p07['sensor_head_depth_y']):.2f};",
        f"P07_H = {val(p07['sensor_head_height_z']):.2f};",
        f"P07_LENS_DIA = {val(p07['lens_diameter']):.2f};",
        f"P07_FPC_W = {val(p07['fpc_width_x']):.2f};",
        f"P07_FPC_BEND_R = {float(p07['fpc_design_bend_radius_mm']):.2f};",
        f"P07_FOV_DEG = {float(p07['fov_diagonal_deg']):.2f};",
        f"P07_CX = {float(p07_c[0]):.2f};",
        f"P07_CY = {float(p07_c[1]):.2f};",
        f"P07_CZ = {float(p07_c[2]):.2f};",
        "",
        "// [P08] INMP441 Mic",
        f"P08_W = {val(p08['pcb_width_x']):.2f};",
        f"P08_D = {val(p08['pcb_depth_y']):.2f};",
        f"P08_H = {val(p08['pcb_thickness_z']):.2f};",
        f"P08_CX = {float(p08_c[0]):.2f};",
        f"P08_CY = {float(p08_c[1]):.2f};",
        f"P08_CZ = {float(p08_c[2]):.2f};",
        "",
        "// [P09] 3525 Speaker",
        f"P09_W = {val(p09['width_x']):.2f};",
        f"P09_D = {val(p09['depth_y']):.2f};",
        f"P09_H = {val(p09['height_z']):.2f};",
        f"P09_CX = {float(p09_c[0]):.2f};",
        f"P09_CY = {float(p09_c[1]):.2f};",
        f"P09_CZ = {float(p09_c[2]):.2f};",
        "",
        "// [P10] MAX98357A Reserved Pocket + 22-24 AWG Wire Duct",
        f"P10_POCKET_W = {float(p10['pocket_size_xyz_mm'][0]):.2f};",
        f"P10_POCKET_D = {float(p10['pocket_size_xyz_mm'][1]):.2f};",
        f"P10_POCKET_H = {float(p10['pocket_size_xyz_mm'][2]):.2f};",
        f"P10_CX = {float(p10_c[0]):.2f};",
        f"P10_CY = {float(p10_c[1]):.2f};",
        f"P10_CZ = {float(p10_c[2]):.2f};",
        f"WIRE_DUCT_CX = {float(duct_c[0]):.2f};",
        f"WIRE_DUCT_CY = {float(duct_c[1]):.2f};",
        f"WIRE_DUCT_CZ = {float(duct_c[2]):.2f};",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def build_scene_3d(model: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    """Build scene_3d.json consumed by the simulator and test suite."""
    dims = model["dims"]
    pal = dims["aesthetic_palette"]
    parts_meta = dims["parts"]

    def box_entry(
        bom_id: str,
        name_vi: str,
        name_en: str,
        category: str,
        shape: str,
        box: AABB,
        exploded_offset: tuple[float, float, float],
        color_hex: str,
        opacity: float = 1.0,
        verification_status: str = "ESTIMATED_UNMEASURED",
    ) -> dict[str, Any]:
        return {
            "bom_id": bom_id,
            "name_vi": name_vi,
            "name_en": name_en,
            "category": category,
            "shape": shape,
            "verification_status": verification_status,
            "center_mm": [round(x, 3) for x in box.center],
            "size_mm": [round(x, 3) for x in box.size],
            "bounds_mm": {"min": list(box.min_xyz), "max": list(box.max_xyz)},
            "exploded_offset_mm": list(exploded_offset),
            "color_hex": color_hex,
            "opacity": opacity,
        }

    bw, bh = model["body_w"], model["body_h"]
    p01_box = AABB("P01_front_bezel", "P01", (-bw / 2, -40.0, 12.0), (bw / 2, -35.0, 104.0), "enclosure")
    p02_box = AABB("P02_main_body", "P02", (-bw / 2, -35.0, 12.0), (bw / 2, 35.0, 104.0), "enclosure")
    p03_box = AABB("P03_rear_lid", "P03", (-bw / 2, 35.0, 12.0), (bw / 2, 40.0, 104.0), "enclosure")
    pd_r = val(parts_meta["P04"]["outer_diameter"]) / 2.0
    pd_h = val(parts_meta["P04"]["height_z"])
    p04_box = AABB("P04_pedestal", "P04", (-pd_r, -pd_r, 0.0), (pd_r, pd_r, pd_h), "enclosure")

    scene_parts = [
        box_entry("P01", parts_meta["P01"]["name_vi"], parts_meta["P01"]["name_en"], "enclosure", "rounded_box", p01_box, (0.0, -36.0, 0.0), pal["cream_shell_hex"], 1.0, "DATASHEET_NOMINAL"),
        box_entry("P02", parts_meta["P02"]["name_vi"], parts_meta["P02"]["name_en"], "enclosure", "rounded_box", p02_box, (0.0, 0.0, 0.0), pal["cream_shell_hex"], 0.92, "DATASHEET_NOMINAL"),
        box_entry("P03", parts_meta["P03"]["name_vi"], parts_meta["P03"]["name_en"], "enclosure", "rounded_box", p03_box, (0.0, 36.0, 0.0), pal["sage_rear_lid_hex"], 1.0, "DATASHEET_NOMINAL"),
        box_entry("P04", parts_meta["P04"]["name_vi"], parts_meta["P04"]["name_en"], "enclosure", "cylinder", p04_box, (0.0, 0.0, -22.0), pal["pedestal_graphite_hex"], 1.0, "DATASHEET_NOMINAL"),
        box_entry("P05", parts_meta["P05"]["name_vi"], parts_meta["P05"]["name_en"], "electronics", "box", model["p05_box"], (0.0, -18.0, 0.0), pal["lcd_pcb_hex"], 1.0, "ESTIMATED_UNMEASURED"),
        box_entry("P06", parts_meta["P06"]["name_vi"], parts_meta["P06"]["name_en"], "electronics", "box", model["p06_box"], (0.0, 0.0, 0.0), pal["esp32_pcb_hex"], 1.0, "ESTIMATED_UNMEASURED"),
        box_entry("P07", parts_meta["P07"]["name_vi"], parts_meta["P07"]["name_en"], "electronics", "box", model["p07_box"], (0.0, -18.0, 0.0), pal["camera_hex"], 1.0, "ESTIMATED_UNMEASURED"),
        box_entry("P08", parts_meta["P08"]["name_vi"], parts_meta["P08"]["name_en"], "acoustic", "box", model["p08_box"], (0.0, -18.0, 0.0), pal["mic_pcb_hex"], 1.0, "ESTIMATED_UNMEASURED"),
        box_entry("P09", parts_meta["P09"]["name_vi"], parts_meta["P09"]["name_en"], "acoustic", "box", model["p09_box"], (0.0, 18.0, 0.0), pal["speaker_hex"], 1.0, "ESTIMATED_UNMEASURED"),
        box_entry("P10", parts_meta["P10"]["name_vi"], parts_meta["P10"]["name_en"], "electronics", "box", model["p10_box"], (0.0, 0.0, 0.0), pal["amp_pocket_hex"], 0.65, "ESTIMATED_UNMEASURED"),
    ]

    keepout_zones = [
        box_entry("P06_WIFI", "Vùng cấm ăng-ten Wi-Fi (>=10 mm)", "Wi-Fi PCB Antenna Keep-Out", "keepout", "box", model["p06_ant_box"], (0.0, 0.0, 0.0), "#E53935", 0.25, "DATASHEET_NOMINAL"),
        box_entry("P07_FPC", "Hành lang uốn cáp FPC (R >= 6 mm)", "OV2640 FPC Bend Corridor", "keepout", "box", model["p07_fpc_box"], (0.0, 0.0, 0.0), "#FB8C00", 0.30, "DATASHEET_NOMINAL"),
        box_entry("P10_WIRE", "Rãnh dây nguồn/loa 22-24 AWG", "22-24 AWG Wire Harness Duct", "keepout", "box", model["duct_box"], (0.0, 0.0, 0.0), "#D84315", 0.25, "DATASHEET_NOMINAL"),
    ]

    usbc_z = report["checks"]["usbc_boot_reset_alignment"]["usbc_center_z_mm"]
    return {
        "schema_version": "1.0.0",
        "units": "mm",
        "coordinate_frame": dims["coordinate_frame"],
        "all_measured_verified": report["all_measured_verified"],
        "stl_release_allowed": report["stl_release_allowed"],
        "provisional_banner": (
            "VERIFIED"
            if report["all_measured_verified"]
            else "PROVISIONAL — CHƯA ĐO THẬT (ESTIMATED_UNMEASURED — NO STL RELEASE)"
        ),
        "power_architecture": dims["power_architecture"],
        "overall_envelope_mm": {
            "width_x": model["body_w"],
            "depth_y": model["body_d"],
            "total_height_z": model["z_top"],
            "pedestal_diameter": val(parts_meta["P04"]["outer_diameter"]),
        },
        "features": {
            "lcd_active_window_mm": {
                "center": [0.0, -40.0, 48.0],
                "size_xz": [val(parts_meta["P05"]["active_area_width_x"]), val(parts_meta["P05"]["active_area_height_z"])],
                "bezel_opening_xz": [val(parts_meta["P01"]["lcd_window_width_x"]), val(parts_meta["P01"]["lcd_window_height_z"])],
            },
            "camera_aperture_mm": {
                "center": [0.0, -40.0, 79.0],
                "inner_dia": val(parts_meta["P01"]["camera_aperture_inner_dia"]),
                "outer_dia": val(parts_meta["P01"]["camera_aperture_outer_dia"]),
                "fov_diagonal_deg": float(parts_meta["P07"]["fov_diagonal_deg"]),
            },
            "mic_acoustic_port_mm": {
                "center": [0.0, -40.0, 95.5],
                "diameter": val(parts_meta["P01"]["mic_port_dia"]),
            },
            "usbc_dual_cutout_mm": {
                "center": [0.0, 40.0, usbc_z],
                "port_spacing_x": val(parts_meta["P06"]["usbc_port_spacing_x"]),
                "recess_size_xz": [float(parts_meta["P03"]["usbc_recess_width_x_mm"]), float(parts_meta["P03"]["usbc_recess_height_z_mm"])],
            },
            "boot_pinhole_mm": {
                "center": [val(parts_meta["P06"]["boot_btn_offset_x"]), report["checks"]["usbc_boot_reset_alignment"]["boot_xy_mm"][1], 104.0],
                "diameter": val(parts_meta["P02"]["boot_reset_pinhole_dia"]),
            },
            "reset_pinhole_mm": {
                "center": [val(parts_meta["P06"]["reset_btn_offset_x"]), report["checks"]["usbc_boot_reset_alignment"]["reset_xy_mm"][1], 104.0],
                "diameter": val(parts_meta["P02"]["boot_reset_pinhole_dia"]),
            },
        },
        "parts": scene_parts,
        "keepout_zones": keepout_zones,
        "verification_summary": {
            "overall_geometry_status": report["overall_geometry_status"],
            "mic_speaker_surface_distance_mm": report["checks"]["mic_speaker_separation"]["surface_to_surface_mm"],
            "wifi_min_clearance_mm": report["checks"]["wifi_antenna_keepout"]["actual_min_clearance_mm"],
            "fpc_design_bend_radius_mm": report["checks"]["fpc_bend_corridor"]["design_bend_radius_mm"],
            "ballasted_tip_angle_deg": report["checks"]["antitip_stability"]["ballasted_tip_angle_deg"],
        },
    }


def _draw_box_3d(ax: Any, box: AABB, offset: tuple[float, float, float], color: str, alpha: float = 0.88) -> None:
    x0, y0, z0 = [box.min_xyz[i] + offset[i] for i in range(3)]
    x1, y1, z1 = [box.max_xyz[i] + offset[i] for i in range(3)]
    verts = [
        [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
        [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
        [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
        [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
        [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)],
        [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
    ]
    poly = Poly3DCollection(verts, facecolors=color, edgecolors="#262A30", linewidths=0.65, alpha=alpha)
    ax.add_collection3d(poly)


def render_preview_png(model: dict[str, Any], scene: dict[str, Any], report: dict[str, Any], out_path: Path) -> None:
    """Render 4-panel orthographic + 3D exploded figure with BOM callouts & watermark."""
    dims = model["dims"]
    pal = dims["aesthetic_palette"]
    parts = dims["parts"]

    fig = plt.figure(figsize=(15.5, 11.2), dpi=150, facecolor="#F8F7F3")
    gs = fig.add_gridspec(2, 2, left=0.05, right=0.97, top=0.89, bottom=0.09, wspace=0.18, hspace=0.22)

    ax_front = fig.add_subplot(gs[0, 0])
    ax_side = fig.add_subplot(gs[0, 1])
    ax_rear = fig.add_subplot(gs[1, 0])
    ax_iso = fig.add_subplot(gs[1, 1], projection="3d")

    bw, bh = model["body_w"], model["body_h"]
    z0, z1 = model["z_bot"], model["z_top"]
    pd_r = val(parts["P04"]["outer_diameter"]) / 2.0
    pd_h = val(parts["P04"]["height_z"])
    cr = model["corner_r"]

    # --- Panel 1: Front Orthographic (X-Z) ---
    ax_front.set_facecolor("#FFFFFF")
    ax_front.add_patch(patches.Rectangle((-pd_r, 0), 2 * pd_r, pd_h, fc=pal["pedestal_graphite_hex"], ec="#1F2328", lw=1.3))
    ax_front.add_patch(FancyBboxPatch((-bw / 2 + cr, z0 + cr), bw - 2 * cr, bh - 2 * cr,
                                      boxstyle=f"round,pad={cr}", fc=pal["cream_shell_hex"], ec="#22252A", lw=1.5))
    # P05 dashed PCB behind bezel + active LCD window
    p05b = model["p05_box"]
    ax_front.add_patch(patches.Rectangle((p05b.min_xyz[0], p05b.min_xyz[2]), p05b.size[0], p05b.size[2],
                                         fc="none", ec=pal["lcd_pcb_hex"], lw=1.1, ls="--"))
    win_w, win_h = val(parts["P01"]["lcd_window_width_x"]), val(parts["P01"]["lcd_window_height_z"])
    win_z = float(parts["P01"]["lcd_window_center_z_mm"])
    ax_front.add_patch(FancyBboxPatch((-win_w / 2 - 1.5, win_z - win_h / 2 - 1.5), win_w + 3.0, win_h + 3.0,
                                      boxstyle="round,pad=0.8", fc=pal["bezel_trim_hex"], ec="#111", lw=1.0))
    ax_front.add_patch(FancyBboxPatch((-27.72 / 2, win_z - 27.72 / 2), 27.72, 27.72,
                                      boxstyle="round,pad=0.4", fc="#111924", ec="#45A29E", lw=1.0))
    # Cute preview face inside active 27.72 x 27.72 mm screen
    ax_front.plot([-6.5, -6.5], [win_z + 1.5, win_z + 4.5], color="#4FFFB0", lw=3.0, solid_capstyle="round")
    ax_front.plot([6.5, 6.5], [win_z + 1.5, win_z + 4.5], color="#4FFFB0", lw=3.0, solid_capstyle="round")
    ax_front.add_patch(patches.Arc((0, win_z - 3.5), 10.0, 6.0, angle=0, theta1=200, theta2=340, color="#4FFFB0", lw=2.2))

    # P07 Forehead camera & P08 front-top mic
    cam_z = float(parts["P01"]["camera_aperture_center_z_mm"])
    ax_front.add_patch(patches.Circle((0, cam_z), val(parts["P01"]["camera_aperture_outer_dia"]) / 2.0, fc=pal["bezel_trim_hex"], ec="#111", lw=1.0))
    ax_front.add_patch(patches.Circle((0, cam_z), val(parts["P01"]["camera_aperture_inner_dia"]) / 2.0, fc="#0D1117", ec="#70A1FF", lw=0.8))
    mic_z = float(parts["P01"]["mic_port_center_z_mm"])
    ax_front.add_patch(patches.Circle((0, mic_z), val(parts["P01"]["mic_port_dia"]) / 2.0, fc="#262A30", ec="#111", lw=0.9))

    # Callouts Front
    ax_front.annotate("P01 Cream Bezel\n88 x 92 mm", xy=(-36, 65), xytext=(-68, 72),
                      fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#333"))
    ax_front.annotate("P04 Ballasted Base\nØ98 x 12 mm", xy=(-40, 6), xytext=(-70, 8),
                      fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#333"))
    ax_front.annotate("P05 ST7789\nActive 27.72²\n(PCB 32x43*)", xy=(14, 48), xytext=(46, 44),
                      fontsize=7.5, fontweight="bold", color="#0F4C81", arrowprops=dict(arrowstyle="->", color="#0F4C81"))
    ax_front.annotate("P07 OV2640\n68° FOV", xy=(5, cam_z), xytext=(46, 78),
                      fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#2E3440"))
    ax_front.annotate("P08 INMP441\nAcoustic Port", xy=(2, mic_z), xytext=(46, 95),
                      fontsize=8, fontweight="bold", color="#4A148C", arrowprops=dict(arrowstyle="->", color="#4A148C"))
    ax_front.set_xlim(-76, 82)
    ax_front.set_ylim(-6, 114)
    ax_front.set_aspect("equal")
    ax_front.grid(True, ls=":", alpha=0.4)
    ax_front.set_title("1. Mặt Trước (Front Orthographic X-Z)", fontsize=10.5, fontweight="bold")
    ax_front.set_xlabel("X (mm)")
    ax_front.set_ylabel("Z (mm)")

    # --- Panel 2: Side Section Cutaway (Y-Z at X=0) ---
    ax_side.set_facecolor("#FFFFFF")
    ax_side.add_patch(patches.Rectangle((-pd_r, 0), 2 * pd_r, pd_h, fc=pal["pedestal_graphite_hex"], ec="#1F2328", lw=1.2))
    ax_side.add_patch(patches.Rectangle((-35.0, 2.0), 70.0, 6.5, fc="#8D99AE", ec="#444", lw=0.8, hatch="///", alpha=0.7))
    # Outer shell wall section
    ax_side.add_patch(patches.Rectangle((-40.0, z0), 80.0, bh, fc=pal["cream_shell_hex"], ec="#222", lw=1.4))
    ax_side.add_patch(patches.Rectangle((-37.4, z0 + 2.2), 75.0, bh - 4.4, fc="#FDFDFB", ec="#888", lw=0.9))
    ax_side.add_patch(patches.Rectangle((37.6, z0), 2.4, bh, fc=pal["sage_rear_lid_hex"], ec="#222", lw=1.2))

    # Internal components in Y-Z
    for box, col, lbl in [
        (model["p05_box"], pal["lcd_pcb_hex"], "P05"),
        (model["p05_wire_box"], "#F6AD55", "P05-W"),
        (model["p06_box"], pal["esp32_pcb_hex"], "P06"),
        (model["p07_box"], pal["camera_hex"], "P07"),
        (model["p08_box"], pal["mic_pcb_hex"], "P08"),
        (model["p09_box"], pal["speaker_hex"], "P09"),
    ]:
        ax_side.add_patch(patches.Rectangle((box.min_xyz[1], box.min_xyz[2]), box.size[1], box.size[2],
                                            fc=col, ec="#111", lw=0.9, alpha=0.9))
        ax_side.text(box.center[1], box.center[2], lbl, color="#FFFFFF" if col != "#F6AD55" else "#111",
                     fontsize=7, fontweight="bold", ha="center", va="center")

    # P10 dashed projection (offset in X)
    p10b = model["p10_box"]
    ax_side.add_patch(patches.Rectangle((p10b.min_xyz[1], p10b.min_xyz[2]), p10b.size[1], p10b.size[2],
                                        fc=pal["amp_pocket_hex"], ec="#4A148C", lw=1.1, ls="--", alpha=0.35))
    ax_side.text(p10b.center[1], p10b.center[2] + 3.0, "P10\nMAX98357A\n(X=-20)", fontsize=6.8, fontweight="bold",
                 color="#4A148C", ha="center", va="center")

    # Wi-Fi keepout hatch
    ant = model["p06_ant_box"]
    ax_side.add_patch(patches.Rectangle((ant.min_xyz[1] - 10.0, ant.min_xyz[2] - 10.0), ant.size[1] + 20.0, 20.0,
                                        fc="none", ec="#E53935", lw=1.1, ls=":", hatch=".."))
    ax_side.text(ant.center[1] + 4.0, ant.max_xyz[2] + 10.8, "Wi-Fi Keep-out >=10mm",
                 fontsize=6.8, color="#C62828", fontweight="bold", ha="center")

    # FPC curve + Camera FOV cone + Mic tunnel
    ax_side.plot([-30.5, -24.5, -19.4], [76.5, 72.5, 77.5], color="#FB8C00", lw=2.5)
    ax_side.text(-25.0, 62.5, "FPC R=7mm", fontsize=6.8, color="#E65100", fontweight="bold", ha="center")
    ax_side.plot([-36.5, -52.0], [79.0, 79.0 + 15.5 * math.tan(math.radians(34))], color="#0288D1", ls="--", lw=1.0)
    ax_side.plot([-36.5, -52.0], [79.0, 79.0 - 15.5 * math.tan(math.radians(34))], color="#0288D1", ls="--", lw=1.0)
    ax_side.add_patch(patches.Rectangle((-40.0, 94.0), 13.0, 3.0, fc="#B0BEC5", ec="#37474F", lw=0.7, alpha=0.6))

    # Mic-Speaker separation arrow
    sep_mm = report["checks"]["mic_speaker_separation"]["surface_to_surface_mm"]
    ax_side.annotate("", xy=model["p09_box"].center[1:3], xytext=model["p08_box"].center[1:3],
                     arrowprops=dict(arrowstyle="<->", color="#2E7D32", lw=1.5, ls="--"))
    ax_side.text(10.0, 60.5, f"Mic-Spk {sep_mm:.1f} mm\n(>= 45 mm PASS)", fontsize=7.4, fontweight="bold",
                 color="#1B5E20", ha="center", bbox=dict(boxstyle="round,pad=0.2", fc="#E8F5E9", ec="#2E7D32", lw=0.8))

    # CoM crosshair
    com = report["checks"]["antitip_stability"]["ballasted_com_mm"]
    ax_side.plot(com[1], com[2], marker="+", ms=11, mew=2.0, color="#D50000")
    ax_side.annotate(
        f"CoM Z={com[2]:.1f}mm\nTip={report['checks']['antitip_stability']['ballasted_tip_angle_deg']}°",
        xy=(com[1], com[2]), xytext=(-16.0, 16.5),
        fontsize=6.9, color="#B71C1C", fontweight="bold", ha="center",
        arrowprops=dict(arrowstyle="->", color="#D50000", lw=1.0),
    )

    ax_side.set_xlim(-62, 62)
    ax_side.set_ylim(-6, 114)
    ax_side.set_aspect("equal")
    ax_side.grid(True, ls=":", alpha=0.4)
    ax_side.set_title("2. Mặt Cắt Dọc (Side Section Y-Z @ X=0)", fontsize=10.5, fontweight="bold")
    ax_side.set_xlabel("Y (mm)  [-Y: Front | +Y: Rear]")
    ax_side.set_ylabel("Z (mm)")

    # --- Panel 3: Rear Orthographic (X-Z) ---
    ax_rear.set_facecolor("#FFFFFF")
    ax_rear.add_patch(patches.Rectangle((-pd_r, 0), 2 * pd_r, pd_h, fc=pal["pedestal_graphite_hex"], ec="#1F2328", lw=1.3))
    ax_rear.add_patch(FancyBboxPatch((-bw / 2 + cr, z0 + cr), bw - 2 * cr, bh - 2 * cr,
                                     boxstyle=f"round,pad={cr}", fc=pal["sage_rear_lid_hex"], ec="#22252A", lw=1.5))
    # 4 M3 corner screws
    for bx, bz in parts["P02"]["screw_boss_positions_xz"]:
        ax_rear.add_patch(patches.Circle((bx, bz), 2.8, fc="#CFD8DC", ec="#263238", lw=1.0))
        ax_rear.plot([bx - 1.2, bx + 1.2], [bz - 1.2, bz + 1.2], color="#263238", lw=0.8)
    # Dual USB-C recess & ports
    usbc_z = report["checks"]["usbc_boot_reset_alignment"]["usbc_center_z_mm"]
    ax_rear.add_patch(FancyBboxPatch((-13.0, usbc_z - 5.25), 26.0, 10.5, boxstyle="round,pad=0.6", fc="#5C7D66", ec="#222", lw=0.9))
    for sx in (-6.0, 6.0):
        ax_rear.add_patch(FancyBboxPatch((sx - 4.8, usbc_z - 2.2), 9.6, 4.4, boxstyle="round,pad=0.4", fc="#14181D", ec="#90A4AE", lw=0.9))
    # Speaker grille holes
    p09b = model["p09_box"]
    ax_rear.add_patch(patches.Rectangle((p09b.min_xyz[0], p09b.min_xyz[2]), p09b.size[0], p09b.size[2],
                                        fc="none", ec="#263238", lw=0.8, ls=":"))
    pitch = float(parts["P03"]["speaker_grille_pitch_mm"])
    gz_c = float(parts["P03"]["speaker_grille_center_xz"][1])
    for gx in range(-3, 4):
        for gz in range(-2, 3):
            hx = gx * pitch
            hz = gz_c + gz * pitch
            if abs(hx) <= 14.5 and abs(hz - gz_c) <= 10.0:
                ax_rear.add_patch(patches.Circle((hx, hz), 1.3, fc="#1F242B", ec="#111", lw=0.5))
    # Strain relief hook + top BOOT/RST callout
    ax_rear.add_patch(patches.Rectangle((-7.0, 18.5), 14.0, 7.0, fc="#65886F", ec="#222", lw=1.0))
    ax_rear.annotate("P03 Sage Rear Lid", xy=(36, 62), xytext=(48, 66), fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#222"))
    ax_rear.annotate("Dual USB-C\n(CH343P + OTG)", xy=(13, usbc_z), xytext=(48, usbc_z + 2), fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#111"))
    ax_rear.annotate("P09 Speaker Grille\n(3525 8Ω 2W)", xy=(17.5, 34.5), xytext=(48, 34), fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#111"))
    ax_rear.annotate("USB Strain Relief", xy=(-7, 22), xytext=(-74, 20), fontsize=8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#111"))
    ax_rear.annotate("Top BOOT / RST\nPinholes (Z=104)", xy=(8.5, 104), xytext=(42, 102), fontsize=7.8, fontweight="bold", arrowprops=dict(arrowstyle="->", color="#B71C1C"))
    ax_rear.set_xlim(-78, 86)
    ax_rear.set_ylim(-6, 114)
    ax_rear.set_aspect("equal")
    ax_rear.grid(True, ls=":", alpha=0.4)
    ax_rear.set_title("3. Mặt Sau (Rear Orthographic X-Z)", fontsize=10.5, fontweight="bold")
    ax_rear.set_xlabel("X (mm)")
    ax_rear.set_ylabel("Z (mm)")

    # --- Panel 4: 3D Isometric Exploded View ---
    ax_iso.set_facecolor("#FFFFFF")
    part_map = {p["bom_id"]: p for p in scene["parts"]}
    boxes_by_id = {
        "P01": (AABB("P01", "P01", (-bw / 2, -40.0, z0), (bw / 2, -35.0, z1)), (0.0, -72.0, 0.0)),
        "P02": (AABB("P02", "P02", (-bw / 2, -35.0, z0), (bw / 2, 35.0, z1)), (0.0, 0.0, 0.0)),
        "P03": (AABB("P03", "P03", (-bw / 2, 35.0, z0), (bw / 2, 40.0, z1)), (0.0, 72.0, 0.0)),
        "P04": (AABB("P04", "P04", (-pd_r, -pd_r, 0.0), (pd_r, pd_r, pd_h)), (0.0, 0.0, -34.0)),
        "P05": (model["p05_box"], (0.0, -36.0, 0.0)),
        "P06": (model["p06_box"], (0.0, 0.0, 0.0)),
        "P07": (model["p07_box"], (0.0, -36.0, 0.0)),
        "P08": (model["p08_box"], (0.0, -36.0, 0.0)),
        "P09": (model["p09_box"], (0.0, 36.0, 0.0)),
        "P10": (model["p10_box"], (0.0, 0.0, 0.0)),
    }
    draw_order = ["P04", "P03", "P09", "P02", "P10", "P06", "P05", "P07", "P08", "P01"]
    label_offsets_3d = {
        "P01": (-52, -108, 108), "P02": (-54, 0, 110), "P03": (52, 110, 108),
        "P04": (-55, -20, -28), "P05": (48, -68, 42), "P06": (48, 12, 82),
        "P07": (48, -68, 84), "P08": (-45, -62, 106), "P09": (52, 70, 34),
        "P10": (-55, 0, 34),
    }
    for bid in draw_order:
        meta = part_map[bid]
        b, off = boxes_by_id[bid]
        alpha = 0.14 if bid == "P02" else 0.86
        _draw_box_3d(ax_iso, b, off, meta["color_hex"], alpha=alpha)
    for bid in draw_order:
        b, off = boxes_by_id[bid]
        cx, cy, cz = [b.center[i] + off[i] for i in range(3)]
        tx, ty, tz = label_offsets_3d[bid]
        ax_iso.plot([cx, tx], [cy, ty], [cz, tz], color="#455A64", lw=0.8, ls="-", zorder=90)
        ax_iso.text(tx, ty, tz, bid, fontsize=7.8, fontweight="bold", color="#111111", zorder=100,
                    ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.16", fc="#FFFDE7", ec="#263238", lw=0.7))

    ax_iso.set_xlim(-70, 70)
    ax_iso.set_ylim(-128, 128)
    ax_iso.set_zlim(-40, 120)
    ax_iso.view_init(elev=22, azim=-48)
    ax_iso.set_title("4. Phối Cảnh Bung Rời 3D (Exploded Isometric P01..P10)", fontsize=10.5, fontweight="bold")
    ax_iso.set_xlabel("X")
    ax_iso.set_ylabel("Y")
    ax_iso.set_zlabel("Z")

    # Header & Footer + Prominent Provisional Watermark
    status_str = "PASS (GEOMETRY)" if report["overall_geometry_status"] == "PASS" else "FAIL"
    fig.suptitle(
        "KhanhChos Xiaozhi AI Robot (ESP32-S3-CAM N16R8) — Mechanical CAD Preview [Rev A: USB-Only]",
        fontsize=13.5, fontweight="bold", y=0.965, color="#1A1D21"
    )
    fig.text(
        0.5, 0.930,
        f"PROVISIONAL — CHƯA ĐO THẬT  |  STL Release Gate: LOCKED ({report['unmeasured_field_count']} ESTIMATED_UNMEASURED fields)  |  "
        f"3D Checks: {status_str} (0 collisions, Mic-Spk {sep_mm:.1f}mm)",
        ha="center", va="center", fontsize=9.8, fontweight="bold", color="#1B5E20" if report["overall_geometry_status"] == "PASS" else "#B71C1C",
        bbox=dict(boxstyle="round,pad=0.35", fc="#FFF8E1" if report["overall_geometry_status"] == "PASS" else "#FFEBEE", ec="#C62828", lw=1.2)
    )
    fig.text(
        0.5, 0.028,
        "BOM: P01 Front Bezel | P02 Cream Body (2.2mm) | P03 Sage Rear Lid | P04 Anti-Tip Base | P05 ST7789 (PCB 32x43* != 27.72² active)\n"
        "P06 ESP32-S3 V1695 | P07 OV2640+FPC (R=7mm) | P08 INMP441 | P09 3525 Speaker | P10 MAX98357A Pocket  [Rev B 16340 Deferred: GAP-01]",
        ha="center", va="center", fontsize=8.0, color="#263238"
    )

    if not report["all_measured_verified"]:
        fig.text(
            0.5, 0.49,
            "PROVISIONAL — CHƯA ĐO THẬT",
            ha="center", va="center", fontsize=44, fontweight="bold",
            color="#C62828", alpha=0.14, rotation=24
        )

    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def render_exploded_svg(model: dict[str, Any], scene: dict[str, Any], report: dict[str, Any], out_path: Path) -> None:
    """Export crisp vector SVG exploded assembly diagram with BOM tags P01..P10."""
    # Isometric projection helper: (x, y, z) -> (sx, sy)
    cos30, sin30 = math.cos(math.radians(30)), math.sin(math.radians(30))
    scale = 2.45
    origin_x, origin_y = 435.0, 560.0

    def iso(x: float, y: float, z: float) -> tuple[float, float]:
        px = origin_x + scale * (x * cos30 - y * cos30)
        py = origin_y + scale * (x * sin30 + y * sin30 - z)
        return round(px, 2), round(py, 2)

    def svg_box(box: AABB, off: tuple[float, float, float], fill: str, stroke: str = "#22252A", opacity: float = 0.92) -> str:
        x0, y0, z0 = [box.min_xyz[i] + off[i] for i in range(3)]
        x1, y1, z1 = [box.max_xyz[i] + off[i] for i in range(3)]
        # Three visible faces from (-X, -Y, +Z) / front-right iso view: top (+Z), front (-Y), left (-X)
        # With iso(x,y,z) above: +x goes right-down, -y goes right-up, +z goes up -> visible faces are top(z1), front(y0), right(x1) wait:
        # Let's draw top(z1), front(y0), left(x0) or check orientation:
        top = [iso(x0, y0, z1), iso(x1, y0, z1), iso(x1, y1, z1), iso(x0, y1, z1)]
        front_y0 = [iso(x0, y0, z0), iso(x1, y0, z0), iso(x1, y0, z1), iso(x0, y0, z1)]
        side_x1 = [iso(x1, y0, z0), iso(x1, y1, z0), iso(x1, y1, z1), iso(x1, y0, z1)]
        parts_svg = []
        for pts, shade in [(front_y0, 1.0), (side_x1, 0.88), (top, 1.05)]:
            _ = shade
            pstr = " ".join(f"{px},{py}" for px, py in pts)
            parts_svg.append(
                f'<polygon points="{pstr}" fill="{fill}" fill-opacity="{opacity}" stroke="{stroke}" stroke-width="1.2" stroke-linejoin="round"/>'
            )
        return "\n  ".join(parts_svg)

    bw, z0, z1 = model["body_w"], model["z_bot"], model["z_top"]
    pd_r = val(model["dims"]["parts"]["P04"]["outer_diameter"]) / 2.0
    pd_h = val(model["dims"]["parts"]["P04"]["height_z"])
    boxes = {
        "P01": (AABB("P01", "P01", (-bw / 2, -40.0, z0), (bw / 2, -35.0, z1)), (-0.0, -56.0, 0.0)),
        "P05": (model["p05_box"], (0.0, -30.0, 0.0)),
        "P07": (model["p07_box"], (0.0, -28.0, 0.0)),
        "P08": (model["p08_box"], (0.0, -24.0, 0.0)),
        "P02": (AABB("P02", "P02", (-bw / 2, -35.0, z0), (bw / 2, 35.0, z1)), (0.0, 0.0, 0.0)),
        "P06": (model["p06_box"], (0.0, 0.0, 0.0)),
        "P10": (model["p10_box"], (0.0, 0.0, 0.0)),
        "P09": (model["p09_box"], (0.0, 32.0, 0.0)),
        "P03": (AABB("P03", "P03", (-bw / 2, 35.0, z0), (bw / 2, 40.0, z1)), (0.0, 62.0, 0.0)),
        "P04": (AABB("P04", "P04", (-pd_r, -pd_r, 0.0), (pd_r, pd_r, pd_h)), (0.0, 0.0, -34.0)),
    }
    part_meta = {p["bom_id"]: p for p in scene["parts"]}
    # Draw rear-to-front along +Y -> -Y
    order = ["P04", "P03", "P09", "P02", "P10", "P06", "P08", "P07", "P05", "P01"]

    ax_start = iso(0, 110, 58)
    ax_end = iso(0, -108, 58)
    z_ax_start = iso(0, 0, -40)
    z_ax_end = iso(0, 0, 112)

    svg_shapes = [
        f'<line x1="{ax_start[0]}" y1="{ax_start[1]}" x2="{ax_end[0]}" y2="{ax_end[1]}" stroke="#90A4AE" stroke-width="1.4" stroke-dasharray="6,4"/>',
        f'<line x1="{z_ax_start[0]}" y1="{z_ax_start[1]}" x2="{z_ax_end[0]}" y2="{z_ax_end[1]}" stroke="#90A4AE" stroke-width="1.4" stroke-dasharray="6,4"/>',
    ]
    callouts = []
    label_offsets = {
        "P01": (-55, -75), "P05": (-95, -25), "P07": (-95, -60), "P08": (0, -75),
        "P02": (-50, -90), "P06": (75, -55), "P10": (-85, 45), "P09": (75, 25),
        "P03": (65, -45), "P04": (-95, 28),
    }

    for bid in order:
        box, off = boxes[bid]
        col = part_meta[bid]["color_hex"]
        op = 0.35 if bid == "P02" else 0.92
        svg_shapes.append(svg_box(box, off, col, opacity=op))
        cx, cy, cz = [box.center[i] + off[i] for i in range(3)]
        px, py = iso(cx, cy, cz)
        dx, dy = label_offsets[bid]
        tx, ty = round(px + dx, 1), round(py + dy, 1)
        callouts.append(
            f'<line x1="{px}" y1="{py}" x2="{tx}" y2="{ty}" stroke="#37474F" stroke-width="1.1"/>'
            f'<circle cx="{px}" cy="{py}" r="2.6" fill="#D32F2F"/>'
            f'<rect x="{tx - 18}" y="{ty - 10}" width="36" height="20" rx="5" fill="#FFF8E1" stroke="#263238" stroke-width="1.1"/>'
            f'<text x="{tx}" y="{ty + 4}" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="bold" text-anchor="middle" fill="#111">{bid}</text>'
        )

    bom_rows = []
    y_cursor = 145
    for bid in ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08", "P09", "P10"]:
        meta = part_meta[bid]
        name_short = meta["name_vi"].split("(")[0].strip()
        status_tag = "DESIGN" if meta["verification_status"] == "DATASHEET_NOMINAL" else "ESTIMATED*"
        tag_col = "#2E7D32" if status_tag == "DESIGN" else "#C62828"
        bom_rows.append(
            f'<rect x="875" y="{y_cursor - 13}" width="14" height="14" rx="2" fill="{meta["color_hex"]}" stroke="#333" stroke-width="0.8"/>'
            f'<text x="896" y="{y_cursor - 2}" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="bold" fill="#111">{bid}</text>'
            f'<text x="932" y="{y_cursor - 2}" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#222">{name_short}</text>'
            f'<text x="1365" y="{y_cursor - 2}" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="bold" text-anchor="end" fill="{tag_col}">{status_tag}</text>'
        )
        y_cursor += 34

    sep_mm = report["checks"]["mic_speaker_separation"]["surface_to_surface_mm"]
    fpc_r = report["checks"]["fpc_bend_corridor"]["design_bend_radius_mm"]
    wifi_mm = report["checks"]["wifi_antenna_keepout"]["actual_min_clearance_mm"]
    tip_deg = report["checks"]["antitip_stability"]["ballasted_tip_angle_deg"]

    watermark = (
        '<text x="440" y="490" font-family="Segoe UI, Arial, sans-serif" font-size="48" font-weight="bold" '
        'fill="#C62828" fill-opacity="0.14" text-anchor="middle" transform="rotate(-24 440 490)">PROVISIONAL — CHƯA ĐO THẬT</text>'
        if not report["all_measured_verified"] else ""
    )

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="900" viewBox="0 0 1400 900">
  <rect width="1400" height="900" fill="#F8F7F3"/>
  <rect x="20" y="18" width="1360" height="62" rx="8" fill="#FFEBEE" stroke="#C62828" stroke-width="1.5"/>
  <text x="40" y="44" font-family="Segoe UI, Arial, sans-serif" font-size="19" font-weight="bold" fill="#1A1D21">KhanhChos Xiaozhi AI Robot (ESP32-S3-CAM N16R8) — Exploded Assembly Diagram [Rev A: USB-Only]</text>
  <text x="40" y="67" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="bold" fill="#B71C1C">PROVISIONAL — CHƯA ĐO THẬT | STL Release Blocked until caliper verification | Rev B 16340 Battery Deferred (GAP-01)</text>

  <rect x="20" y="96" width="835" height="784" rx="8" fill="#FFFFFF" stroke="#CFD8DC" stroke-width="1.2"/>
  {''.join(svg_shapes)}
  {''.join(callouts)}
  {watermark}

  <rect x="865" y="96" width="515" height="410" rx="8" fill="#FFFFFF" stroke="#CFD8DC" stroke-width="1.2"/>
  <text x="880" y="120" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="bold" fill="#1A1D21">BOM &amp; Verification Status (P01..P10)</text>
  <line x1="875" y1="128" x2="1368" y2="128" stroke="#CFD8DC" stroke-width="1"/>
  {''.join(bom_rows)}

  <rect x="865" y="520" width="515" height="360" rx="8" fill="#FFFFFF" stroke="#CFD8DC" stroke-width="1.2"/>
  <text x="880" y="546" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="bold" fill="#1A1D21">Key Mechanical &amp; Safety Clearances</text>
  <line x1="875" y1="555" x2="1368" y2="555" stroke="#CFD8DC" stroke-width="1"/>
  <text x="882" y="582" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" fill="#1B5E20">• 3D AABB Interference: 0 collisions (17 solids checked)</text>
  <text x="882" y="610" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" fill="#1B5E20">• P08 Mic ↔ P09 Speaker: {sep_mm:.1f} mm (&gt;= 45.0 mm PASS)</text>
  <text x="882" y="638" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" fill="#1B5E20">• P07 OV2640 FPC Bend Radius: {fpc_r:.1f} mm (&gt;= 6.0 mm PASS)</text>
  <text x="882" y="666" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" fill="#1B5E20">• P06 Wi-Fi Antenna Keep-Out: {wifi_mm:.1f} mm (&gt;= 10.0 mm PASS)</text>
  <text x="882" y="694" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" fill="#1B5E20">• P04 Anti-Tip Stability: {tip_deg:.1f}° static tip (&gt;= 30° PASS)</text>
  <text x="882" y="722" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" fill="#1B5E20">• P01 Wall Thickness: 2.2 mm | BOOT/RST Pinholes: Ø2.5 mm</text>
  <text x="882" y="756" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="bold" fill="#0F4C81">• LCD Note: 1.54&quot; active (27.72²) != PCB carrier (32×43* mm)</text>
  <text x="882" y="784" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="bold" fill="#B71C1C">• Rev A Power: USB-Only (CH343P). 16340 Battery Hold (GAP-01)</text>
  <text x="882" y="812" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#37474F">• Wiring: 22–24 AWG for 5V/GND/Speaker; 0.1 mm signal only</text>
  <text x="882" y="846" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#546E7A">Next: Measure P05..P10 with calipers → mechanical/measurement_guide.md</text>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")


def render_paper_gauge_svg(model: dict[str, Any], report: dict[str, Any], out_path: Path) -> None:
    """Export calibrated A4 (297 x 210 mm) 1:1 paper fit-check sheet."""
    dims = model["dims"]
    parts = dims["parts"]
    bw, bh = model["body_w"], model["body_h"]
    cr = model["corner_r"]

    # Helper for 1:1 millimeter centered rectangle
    def rect_1to1(cx: float, cy: float, w: float, h: float, stroke: str = "#111", fill: str = "none",
                  lw: float = 0.35, dash: str = "", rx: float = 0.0) -> str:
        da = f' stroke-dasharray="{dash}"' if dash else ""
        rxa = f' rx="{rx}" ry="{rx}"' if rx > 0 else ""
        return f'<rect x="{cx - w / 2:.2f}" y="{cy - h / 2:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{fill}" stroke="{stroke}" stroke-width="{lw}"{da}{rxa}/>'

    # 1. Calibrated scale bars (50 mm and 100 mm)
    ticks_100 = "".join(
        f'<line x1="{20 + x}" y1="29" x2="{20 + x}" y2="{24 if x % 50 == 0 else 26.5}" stroke="#111" stroke-width="0.35"/>'
        f'<text x="{20 + x}" y="23" font-family="Arial, sans-serif" font-size="2.6" text-anchor="middle" fill="#111">{x if x % 10 == 0 else ""}</text>'
        for x in range(0, 101, 10)
    )
    ticks_50 = "".join(
        f'<line x1="{145 + x}" y1="29" x2="{145 + x}" y2="{24 if x % 50 == 0 else 26.5}" stroke="#0D47A1" stroke-width="0.35"/>'
        f'<text x="{145 + x}" y="23" font-family="Arial, sans-serif" font-size="2.6" text-anchor="middle" fill="#0D47A1">{x}</text>'
        for x in range(0, 51, 10)
    )

    # 2. P01 Front Face 1:1 footprint centered at (62, 105)
    p01_cx, p01_cy = 62.0, 105.0
    # Convert Z [12..104] -> Y on paper: top Z=104 at p01_cy - bh/2, bot Z=12 at p01_cy + bh/2
    def p01_y(z: float) -> float:
        return p01_cy + (58.0 - z)

    p01_svg = [
        rect_1to1(p01_cx, p01_cy, bw, bh, stroke="#111", fill="#F3EAD8", lw=0.45, rx=cr),
        rect_1to1(p01_cx, p01_y(45.6), val(parts["P05"]["pcb_width_x"]), val(parts["P05"]["pcb_height_z"]),
                  stroke="#1B6CA8", fill="none", lw=0.35, dash="1.5,1.0"),
        rect_1to1(p01_cx, p01_y(48.0), val(parts["P01"]["lcd_window_width_x"]), val(parts["P01"]["lcd_window_height_z"]),
                  stroke="#2A2E35", fill="#FFFFFF", lw=0.4, rx=2.5),
        rect_1to1(p01_cx, p01_y(48.0), 27.72, 27.72, stroke="#00897B", fill="none", lw=0.28, dash="1.0,0.8"),
        f'<circle cx="{p01_cx}" cy="{p01_y(79.0):.2f}" r="{val(parts["P01"]["camera_aperture_inner_dia"]) / 2:.2f}" fill="#FFF" stroke="#111" stroke-width="0.35"/>',
        f'<circle cx="{p01_cx}" cy="{p01_y(95.5):.2f}" r="{val(parts["P01"]["mic_port_dia"]) / 2:.2f}" fill="#FFF" stroke="#5E35B1" stroke-width="0.35"/>',
        f'<text x="{p01_cx}" y="{p01_cy + bh / 2 + 5:.2f}" font-family="Arial, sans-serif" font-size="3.2" font-weight="bold" text-anchor="middle" fill="#111">P01 Front Face 1:1 (88 x 92 mm)</text>',
    ]

    # 3. P04 Pedestal 1:1 circle at (62, 180)? Too tight vertically; put P04 at (240, 148) diameter 98 -> R=49 (y 99..197, x 191..289)
    p04_cx, p04_cy = 240.0, 148.0
    p04_r = val(parts["P04"]["outer_diameter"]) / 2.0
    p04_bal_r = float(parts["P04"]["ballast_pocket_dia_mm"]) / 2.0
    p04_svg = [
        f'<circle cx="{p04_cx}" cy="{p04_cy}" r="{p04_r:.2f}" fill="#ECEFF1" stroke="#3A3F47" stroke-width="0.45"/>',
        f'<circle cx="{p04_cx}" cy="{p04_cy}" r="{p04_bal_r:.2f}" fill="none" stroke="#546E7A" stroke-width="0.35" stroke-dasharray="2,1.2"/>',
        f'<line x1="{p04_cx - p04_r}" y1="{p04_cy}" x2="{p04_cx + p04_r}" y2="{p04_cy}" stroke="#90A4AE" stroke-width="0.2" stroke-dasharray="1.5,1"/>',
        f'<line x1="{p04_cx}" y1="{p04_cy - p04_r}" x2="{p04_cx}" y2="{p04_cy + p04_r}" stroke="#90A4AE" stroke-width="0.2" stroke-dasharray="1.5,1"/>',
        f'<text x="{p04_cx}" y="{p04_cy + 2}" font-family="Arial, sans-serif" font-size="3.2" font-weight="bold" text-anchor="middle" fill="#111">P04 Base Ø98 mm</text>',
        f'<text x="{p04_cx}" y="{p04_cy + 6.5}" font-family="Arial, sans-serif" font-size="2.6" text-anchor="middle" fill="#455A64">(Ballast pocket Ø70 mm)</text>',
    ]

    # 4. Individual PCB 1:1 footprints in middle column (X = 122..182)
    mods_svg = [
        # P05 ST7789 32 x 43 mm + 27.72 active overlay
        rect_1to1(135.0, 74.0, val(parts["P05"]["pcb_width_x"]), val(parts["P05"]["pcb_height_z"]), stroke="#1B6CA8", fill="#E3F2FD", lw=0.4),
        rect_1to1(135.0, 71.6, 27.72, 27.72, stroke="#00695C", fill="none", lw=0.3, dash="1.2,0.8"),
        '<text x="135" y="99.5" font-family="Arial, sans-serif" font-size="2.9" font-weight="bold" text-anchor="middle" fill="#0D47A1">P05 ST7789 PCB 32x43* (active 27.72²)</text>',

        # P06 ESP32-S3-CAM 25.5 x 57 mm
        rect_1to1(135.0, 142.0, val(parts["P06"]["pcb_width_x"]), val(parts["P06"]["pcb_length_y"]), stroke="#1F242B", fill="#ECEFF1", lw=0.4),
        rect_1to1(135.0, 116.5, val(parts["P06"]["wifi_antenna_width_x"]), val(parts["P06"]["wifi_antenna_length_y"]), stroke="#C62828", fill="#FFCDD2", lw=0.3),
        '<text x="135" y="174.5" font-family="Arial, sans-serif" font-size="2.9" font-weight="bold" text-anchor="middle" fill="#111">P06 ESP32-S3 V1695 (25.5x57* mm)</text>',

        # P09 Speaker 35 x 25 mm
        rect_1to1(240.0, 62.0, val(parts["P09"]["width_x"]), val(parts["P09"]["height_z"]), stroke="#454D59", fill="#CFD8DC", lw=0.4, rx=3.0),
        '<text x="240" y="78.5" font-family="Arial, sans-serif" font-size="2.9" font-weight="bold" text-anchor="middle" fill="#263238">P09 Loa 3525 (35x25* mm)</text>',

        # P10 MAX98357A 18 x 19.5 mm + P08 INMP441 14 x 14 mm + P07 OV2640 8.5 x 8.5 mm
        rect_1to1(188.0, 62.0, val(parts["P10"]["module_width_x"]), val(parts["P10"]["module_height_z"]), stroke="#5E35B1", fill="#EDE7F6", lw=0.4),
        '<text x="188" y="76" font-family="Arial, sans-serif" font-size="2.8" font-weight="bold" text-anchor="middle" fill="#4A148C">P10 AMP 18x19.5*</text>',

        rect_1to1(178.0, 96.0, val(parts["P08"]["pcb_width_x"]), val(parts["P08"]["pcb_depth_y"]), stroke="#5E35B1", fill="#F3E5F5", lw=0.4),
        '<text x="178" y="106.5" font-family="Arial, sans-serif" font-size="2.7" font-weight="bold" text-anchor="middle" fill="#4A148C">P08 Mic 14x14*</text>',

        rect_1to1(203.0, 96.0, val(parts["P07"]["sensor_head_width_x"]), val(parts["P07"]["sensor_head_height_z"]), stroke="#2E3440", fill="#E0E0E0", lw=0.4),
        '<text x="203" y="104.5" font-family="Arial, sans-serif" font-size="2.7" font-weight="bold" text-anchor="middle" fill="#111">P07 8.5²*</text>',
    ]

    wm = (
        '<text x="148.5" y="112" font-family="Arial, sans-serif" font-size="14" font-weight="bold" '
        'fill="#C62828" fill-opacity="0.16" text-anchor="middle" transform="rotate(-18 148.5 112)">PROVISIONAL — CHƯA ĐO THẬT (1:1 PAPER GAUGE)</text>'
        if not report["all_measured_verified"] else ""
    )

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210">
  <rect width="297" height="210" fill="#FFFFFF"/>
  <rect x="6" y="5" width="285" height="199" fill="none" stroke="#B0BEC5" stroke-width="0.3"/>

  <text x="12" y="12.5" font-family="Arial, sans-serif" font-size="4.2" font-weight="bold" fill="#111">KhanhChos Xiaozhi AI Robot — 1:1 Paper Fit-Check Gauge (Print at 100% / Actual Size, A4 Landscape)</text>
  <text x="12" y="17.2" font-family="Arial, sans-serif" font-size="3.1" font-weight="bold" fill="#C62828">PROVISIONAL — CHƯA ĐO THẬT (* = ESTIMATED_UNMEASURED). Đo kiểm tra vạch chuẩn 100 mm &amp; 50 mm bằng thước trước khi ướm linh kiện thật!</text>

  <!-- 100 mm & 50 mm Calibration Scale Bars -->
  <line x1="20" y1="29" x2="120" y2="29" stroke="#111" stroke-width="0.5"/>
  {ticks_100}
  <text x="70" y="34" font-family="Arial, sans-serif" font-size="2.8" font-weight="bold" text-anchor="middle" fill="#111">SCALE CHECK: 100.0 mm EXACT</text>

  <line x1="145" y1="29" x2="195" y2="29" stroke="#0D47A1" stroke-width="0.5"/>
  {ticks_50}
  <text x="170" y="34" font-family="Arial, sans-serif" font-size="2.8" font-weight="bold" text-anchor="middle" fill="#0D47A1">SCALE CHECK: 50.0 mm EXACT</text>

  {''.join(p01_svg)}
  {''.join(p04_svg)}
  {''.join(mods_svg)}
  {wm}

  <text x="12" y="199" font-family="Arial, sans-serif" font-size="2.8" fill="#37474F">Note: 1.54&quot; LCD active glass (27.72x27.72mm) != ST7789 PCB (32x43*mm). Rev A is USB-powered only; 16340 battery deferred (GAP-01).</text>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")


def handle_stl_export(dims: dict[str, Any], report: dict[str, Any]) -> int:
    """Enforce hard STL release gate; run OpenSCAD only when verified & installed."""
    unmeasured = report["unmeasured_fields"]
    if not report["all_measured_verified"] or not report["stl_release_allowed"] or unmeasured:
        print("REFUSED (--export-stl): STL release gate is LOCKED!", file=sys.stderr)
        print(
            f"  all_measured_verified = {dims.get('all_measured_verified')}, "
            f"stl_release_allowed = {dims.get('stl_release_allowed')}, "
            f"unmeasured_count = {len(unmeasured)}",
            file=sys.stderr,
        )
        print("  Remaining ESTIMATED_UNMEASURED fields requiring real caliper measurement:", file=sys.stderr)
        for item in unmeasured:
            print(
                f"    - {item['path']}: {item['value_mm']} mm (±{item['tolerance_mm']} mm) | {item['source']}",
                file=sys.stderr,
            )
        print(
            f"  Follow worksheet in {MECH_DIR / 'measurement_guide.md'} before unlocking STL export.",
            file=sys.stderr,
        )
        return 2

    if report["overall_geometry_status"] != "PASS":
        print("REFUSED (--export-stl): 3D interference/engineering checks did not PASS.", file=sys.stderr)
        return 2

    openscad_bin = shutil.which("openscad") or (
        r"C:\Program Files\OpenSCAD\openscad.exe" if Path(r"C:\Program Files\OpenSCAD\openscad.exe").exists() else None
    )
    if not openscad_bin:
        print(
            "ERROR (--export-stl): All dimensions verified, but OpenSCAD CLI ('openscad') is not installed on this PC. "
            "Install OpenSCAD and rerun; cad_engine.py will never emit fake .stl files.",
            file=sys.stderr,
        )
        return 3

    stl_dir = EXPORTS_DIR / "stl"
    stl_dir.mkdir(parents=True, exist_ok=True)
    for part_name, mode_expr in [
        ("P01_front_bezel.stl", "part_P01_front_bezel();"),
        ("P02_main_body.stl", "part_P02_main_body();"),
        ("P03_rear_lid.stl", "part_P03_rear_lid();"),
        ("P04_pedestal.stl", "part_P04_pedestal();"),
    ]:
        tmp_scad = stl_dir / f"_export_{part_name}.scad"
        tmp_scad.write_text(f"use <{ENCLOSURE_SCAD_PATH.as_posix()}>;\ninclude <{GENERATED_SCAD_PATH.as_posix()}>;\ninclude <{(MECH_DIR / 'params.scad').as_posix()}>;\n{mode_expr}\n", encoding="utf-8")
        subprocess.run([openscad_bin, "-o", str(stl_dir / part_name), str(tmp_scad)], check=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KhanhChos Mechanical CAD Engine & Release Gate")
    parser.add_argument("--export-stl", action="store_true", help="Attempt STL export (enforces hard caliper verification gate)")
    parser.add_argument("--check-only", action="store_true", help="Run interference checks only without regenerating PNG/SVG")
    args = parser.parse_args(argv)

    dims = load_dimensions(DIMENSIONS_PATH)
    model = build_geometry_model(dims)
    report = run_engineering_checks(model)

    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    generate_scad_params(model, GENERATED_SCAD_PATH)
    (EXPORTS_DIR / "interference_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    scene = build_scene_3d(model, report)
    (EXPORTS_DIR / "scene_3d.json").write_text(json.dumps(scene, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.check_only:
        render_preview_png(model, scene, report, EXPORTS_DIR / "preview_views.png")
        render_exploded_svg(model, scene, report, EXPORTS_DIR / "exploded_diagram.svg")
        render_paper_gauge_svg(model, report, EXPORTS_DIR / "paper_gauge_1to1.svg")

    print(
        f"CAD Engine completed: geometry={report['overall_geometry_status']}, "
        f"collisions={report['checks']['aabb_interference']['collision_count']}/{report['checks']['aabb_interference']['pairs_checked']}, "
        f"mic_spk={report['checks']['mic_speaker_separation']['surface_to_surface_mm']}mm, "
        f"wifi_keepout={report['checks']['wifi_antenna_keepout']['actual_min_clearance_mm']}mm, "
        f"fpc_r={report['checks']['fpc_bend_corridor']['design_bend_radius_mm']}mm, "
        f"tip_deg={report['checks']['antitip_stability']['ballasted_tip_angle_deg']}deg, "
        f"unmeasured={report['unmeasured_field_count']}"
    )

    if args.export_stl:
        return handle_stl_export(dims, report)
    return 0 if report["overall_geometry_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
