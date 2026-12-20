#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phan tich du lieu CSV va ve 6 bieu do bao cao cho do an HC-SR04 + 2x OP07CP.

Chi su dung thu vien chuan Python + numpy + matplotlib (khong can pyserial).
Ho tro 5 lenh con: calib, filters, step, surface, demo-test.
Bo loc Kalman 2 trang thai [d, v]^T + Innovation Gate duoc chay offline trong lenh filters.
"""

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

MAIN_COLS = [
    "t_ms",
    "raw_cm",
    "med_cm",
    "ema_cm",
    "v_target_V",
    "v_op1_V",
    "v_op2_V",
    "sw_alarm",
    "hw_alarm",
    "valid",
    "mode",
]
STEP_COLS = ["t_ms", "v_target_V", "v_op1_V", "v_op2_V"]

SKIP_PREFIXES = ("#", "===", "chan:", "lenh:", "tieu de", "kc:")
TIMESTAMP_RE = re.compile(r"^\d{1,2}:\d{2}:\d{2}(?:\.\d+)?\s*->\s*")


def _strip_serial_line(raw_line: str) -> str:
    line = raw_line.strip()
    return TIMESTAMP_RE.sub("", line).strip()


def _to_float(val: str) -> Optional[float]:
    try:
        x = float(val.strip())
        if math.isnan(x) or math.isinf(x):
            return None
        return x
    except (ValueError, AttributeError):
        return None


def _json_safe(val: object) -> object:
    """Chuyen NaN/Inf ve None de PowerShell 5.1 ConvertFrom-Json doc on dinh."""
    if isinstance(val, dict):
        return {str(k): _json_safe(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_json_safe(v) for v in val]
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    if isinstance(val, (np.floating, float)):
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(val, (np.integer, int)):
        return int(val)
    return val


def load_csv_rows(path: Path, expected_kind: str = "auto") -> List[Dict[str, object]]:
    """Doc file CSV tu Serial Monitor, bo qua timestamp, chu thich va loc dung schema."""
    if not path.exists():
        raise FileNotFoundError(f"Khong tim thay file: {path}")

    raw_lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    lines = [_strip_serial_line(ln) for ln in raw_lines]

    # Neu la log buoc nhay co dau # STEP_START / # STEP_END, cat dung khoi du lieu cuoi cung
    if expected_kind == "step":
        start_indices = [i for i, ln in enumerate(lines) if "# STEP_START" in ln]
        if start_indices:
            s_idx = start_indices[-1] + 1
            e_idx = len(lines)
            for j in range(s_idx, len(lines)):
                if "# STEP_END" in lines[j]:
                    e_idx = j
                    break
            lines = lines[s_idx:e_idx]

    header: Optional[List[str]] = None
    rows: List[Dict[str, object]] = []

    for line in lines:
        if not line:
            continue
        low = line.lower()
        if any(low.startswith(pref) for pref in SKIP_PREFIXES):
            continue
        if "," not in line:
            continue

        parts = [c.strip() for c in next(csv.reader([line]))]
        if not parts:
            continue

        # Nhan dien dong tieu de & loc dung schema theo expected_kind
        if parts[0].lower() in ("t_ms", "true_cm") or _to_float(parts[0]) is None:
            if any(col in parts for col in ("t_ms", "raw_cm", "v_op1_V", "true_cm")):
                if expected_kind == "main":
                    if "raw_cm" in parts and len(parts) == len(MAIN_COLS):
                        header = parts
                elif expected_kind == "step":
                    if "raw_cm" not in parts and "v_op1_V" in parts and len(parts) == len(STEP_COLS):
                        header = parts
                else:
                    header = parts
            continue

        if expected_kind == "main":
            if len(parts) != len(MAIN_COLS):
                continue
            cols = header if (header is not None and len(header) == len(MAIN_COLS)) else MAIN_COLS
        elif expected_kind == "step":
            if len(parts) != len(STEP_COLS):
                continue
            cols = header if (header is not None and len(header) == len(STEP_COLS)) else STEP_COLS
        else:
            cols = header
            if cols is None:
                if len(parts) == len(STEP_COLS):
                    cols = STEP_COLS
                elif len(parts) == len(MAIN_COLS):
                    cols = MAIN_COLS
                else:
                    continue

        if len(parts) != len(cols):
            continue

        record: Dict[str, object] = {}
        ok = True
        for name, val in zip(cols, parts):
            if name == "mode":
                record[name] = val
            else:
                num = _to_float(val)
                if num is None:
                    ok = False
                    break
                record[name] = num
        if ok:
            rows.append(record)

    return rows


def extract_true_cm_from_name(path: Path) -> Optional[float]:
    m = re.search(r"(\d+(?:\.\d+)?)\s*cm", path.stem, re.IGNORECASE)
    if not m:
        return None
    return float(m.group(1))


def compute_step_metrics(
    rows: List[Dict[str, object]], r_kohm: float = 10.0
) -> Dict[str, object]:
    """Tinh V0, Vf, tau_ms (moc 63.2%) va C_est_uF tu du lieu lenh 's'."""
    if not rows:
        raise ValueError("Khong co dong du lieu hop le trong file step.")

    t_ms = np.array([float(r["t_ms"]) for r in rows], dtype=float)
    v_target = np.array([float(r["v_target_V"]) for r in rows], dtype=float)
    v_op1 = np.array([float(r["v_op1_V"]) for r in rows], dtype=float)
    v_op2 = np.array([float(r["v_op2_V"]) for r in rows], dtype=float)

    order = np.argsort(t_ms)
    t_ms, v_target, v_op1, v_op2 = t_ms[order], v_target[order], v_op1[order], v_op2[order]

    expected_t = np.arange(-50, 601, 10)
    if len(t_ms) != len(expected_t) or not np.array_equal(t_ms, expected_t):
        raise ValueError(
            f"Can du 66 mau tu -50 den 600 ms (buoc 10 ms), hien chi co {len(t_ms)} mau."
        )

    neg_mask = t_ms < 0.0
    if np.any(neg_mask):
        v0 = float(np.mean(v_op1[neg_mask]))
    else:
        v0 = float(v_op1[0])

    t_max = float(np.max(t_ms))
    tail_mask = t_ms >= max(0.0, 0.85 * t_max)
    vf = float(np.mean(v_op1[tail_mask]))

    dv = vf - v0
    if abs(dv) < 0.1:
        raise ValueError(
            f"Bien do buoc nhay qua nho (|dV| = {abs(dv):.3f} V < 0.1 V), kiem tra lai day dau noi mach RC / A2."
        )
    v_632 = v0 + 0.6321205588 * dv

    pos_idx = np.where(t_ms >= 0.0)[0]
    tau_ms = float("nan")
    for k in range(len(pos_idx) - 1):
        i0, i1 = pos_idx[k], pos_idx[k + 1]
        y0, y1 = v_op1[i0], v_op1[i1]
        if dv >= 0 and y0 <= v_632 <= y1 and y1 > y0:
            frac = (v_632 - y0) / (y1 - y0)
            tau_ms = float(t_ms[i0] + frac * (t_ms[i1] - t_ms[i0]))
            break
        if dv < 0 and y0 >= v_632 >= y1 and y1 < y0:
            frac = (v_632 - y0) / (y1 - y0)
            tau_ms = float(t_ms[i0] + frac * (t_ms[i1] - t_ms[i0]))
            break

    c_est_uF = (tau_ms / r_kohm) if not math.isnan(tau_ms) and r_kohm > 0 else float("nan")

    return {
        "t_ms": t_ms,
        "v_target": v_target,
        "v_op1": v_op1,
        "v_op2": v_op2,
        "v0": v0,
        "vf": vf,
        "dv": dv,
        "v_632": v_632,
        "tau_ms": tau_ms,
        "c_est_uF": c_est_uF,
    }


def run_calib(
    out_dir: Path,
    dir_path: Optional[Path] = None,
    input_path: Optional[Path] = None,
) -> Dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    grouped: Dict[float, List[Dict[str, object]]] = {}

    if dir_path is not None:
        files = sorted(dir_path.glob("*.csv"))
        if not files:
            raise ValueError(f"Khong tim thay file *.csv trong thu muc: {dir_path}")
        for fp in files:
            t_cm = extract_true_cm_from_name(fp)
            if t_cm is None:
                continue
            rows = load_csv_rows(fp, expected_kind="main")
            if rows:
                grouped.setdefault(t_cm, []).extend(rows)
    elif input_path is not None:
        rows = load_csv_rows(input_path, expected_kind="auto")
        for r in rows:
            if "true_cm" not in r:
                raise ValueError("File --input cua lenh calib can co cot 'true_cm'.")
            grouped.setdefault(float(r["true_cm"]), []).append(r)
    else:
        raise ValueError("Can truyen --dir hoac --input cho lenh calib.")

    if not grouped:
        raise ValueError("Khong co du lieu hieu chuan hop le (kiem tra ten file dang XXcm.csv).")

    sorted_trues = sorted(grouped.keys())
    all_meas: List[float] = []
    all_true: List[float] = []

    means, biases, stds, rmses, valid_pcts = [], [], [], [], []
    per_dist_vals: Dict[float, np.ndarray] = {}
    per_dist_vars: Dict[float, float] = {}
    red_flag_dists: List[float] = []
    yellow_flag_dists: List[float] = []

    print("\n=== KET QUA HIEU CHUAN TINH HC-SR04 ===")
    print("| True (cm) | N_total | Valid (%) | Mean (cm) | Bias (cm) | Std (cm) | RMSE (cm) | Trang thai |")
    print("|---:|---:|---:|---:|---:|---:|---:|:---|")

    for t_cm in sorted_trues:
        rows = grouped[t_cm]
        n_total = len(rows)
        vals = np.array(
            [
                float(r["raw_cm"])
                for r in rows
                if float(r.get("valid", 1.0)) >= 0.5 and float(r["raw_cm"]) > 0.0
            ],
            dtype=float,
        )
        n_valid = len(vals)
        vpct = 100.0 * n_valid / n_total if n_total > 0 else 0.0
        if n_valid == 0:
            if n_total > 0:
                red_flag_dists.append(float(t_cm))
            print(f"| {t_cm:6.1f} | {n_total:5d} | {vpct:6.1f}% | N/A | N/A | N/A | N/A | CANH BAO DO |")
            continue

        mean_v = float(np.mean(vals))
        bias_v = float(np.mean(vals - t_cm))
        std_v = float(np.std(vals, ddof=1)) if n_valid > 1 else 0.0
        rmse_v = float(np.sqrt(np.mean((vals - t_cm) ** 2)))
        span_v = float(np.max(vals) - np.min(vals))

        is_red = (std_v > 0.8) or (abs(bias_v) > 2.0) or (span_v > 5.0) or (vpct < 90.0)
        is_yellow = (not is_red) and (abs(bias_v) > 1.0)
        if is_red:
            red_flag_dists.append(float(t_cm))
            status_str = "CANH BAO DO"
        elif is_yellow:
            yellow_flag_dists.append(float(t_cm))
            status_str = "Canh bao vang"
        else:
            status_str = "OK"

        means.append(mean_v)
        biases.append(bias_v)
        stds.append(std_v)
        rmses.append(rmse_v)
        valid_pcts.append(vpct)
        per_dist_vals[float(t_cm)] = vals
        if n_valid > 1:
            per_dist_vars[float(t_cm)] = float(std_v ** 2)

        all_meas.extend(vals.tolist())
        all_true.extend([t_cm] * n_valid)
        print(
            f"| {t_cm:6.1f} | {n_total:5d} | {vpct:6.1f}% | {mean_v:7.2f} | {bias_v:+7.2f} | {std_v:6.2f} | {rmse_v:7.2f} | {status_str} |"
        )

    if len(means) < 2:
        raise ValueError("Can it nhat 2 moc khoang cach chuan khac nhau de hoi quy tuyen tinh OLS.")

    meas_arr = np.array(all_meas, dtype=float)
    true_arr = np.array(all_true, dtype=float)
    if len(meas_arr) < 2:
        raise ValueError("Can it nhat 2 mau hop le de hoi quy tuyen tinh.")

    cal_a, cal_b = np.polyfit(meas_arr, true_arr, 1)
    corr_arr = cal_a * meas_arr + cal_b
    rmse_before = float(np.sqrt(np.mean((meas_arr - true_arr) ** 2)))
    rmse_after = float(np.sqrt(np.mean((corr_arr - true_arr) ** 2)))

    ss_res = float(np.sum((true_arr - corr_arr) ** 2))
    ss_tot = float(np.sum((true_arr - np.mean(true_arr)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0

    # Kiem chung cheo Leave-One-Distance-Out (LODO): bat buoc tat ca fold hop le
    lodo_rmse: Optional[float] = None
    if len(per_dist_vals) >= 3:
        sq_errs: List[float] = []
        valid_keys = sorted(per_dist_vals.keys())
        lodo_complete = True
        for hold_cm in valid_keys:
            tr_meas = np.concatenate([per_dist_vals[k] for k in valid_keys if k != hold_cm])
            tr_true = np.concatenate(
                [np.full(len(per_dist_vals[k]), k, dtype=float) for k in valid_keys if k != hold_cm]
            )
            if len(tr_meas) < 2 or float(np.ptp(tr_meas)) < 1e-9:
                lodo_complete = False
                break
            a_h, b_h = np.polyfit(tr_meas, tr_true, 1)
            pred_h = a_h * per_dist_vals[hold_cm] + b_h
            sq_errs.extend(((pred_h - hold_cm) ** 2).tolist())
        if lodo_complete and sq_errs:
            lodo_rmse = float(math.sqrt(float(np.mean(sq_errs))))

    valid_trues = np.array(sorted(per_dist_vals.keys()), dtype=float)
    means_arr = np.array(means, dtype=float)
    biases_arr = np.array(biases, dtype=float)
    stds_arr = np.array(stds, dtype=float)

    # Tinh phuong sai nhieu tinh: bao cao R_20 va R_median rieng; dung median voi san 0.04 cm^2
    r_20: Optional[float] = per_dist_vars.get(20.0)
    r_median = float(np.median(list(per_dist_vars.values()))) if per_dist_vars else 0.09
    rec_kalman_r = max(r_median, 0.04)

    recommend_cal = (
        (lodo_rmse is not None)
        and (lodo_rmse < rmse_before)
        and (len(red_flag_dists) == 0)
    )

    print(f"\nPhuong trinh hieu chuan OLS: d_corr = {cal_a:.5f} * d_meas + ({cal_b:+.5f}) cm (R^2 = {r2:.5f})")
    print(f"RMSE truoc hieu chuan: {rmse_before:.3f} cm  -->  Sau hieu chuan (in-sample): {rmse_after:.3f} cm")
    if lodo_rmse is not None:
        print(f"Kiem chung cheo LODO CV RMSE: {lodo_rmse:.3f} cm (so voi Raw {rmse_before:.3f} cm)")
    else:
        print("Kiem chung cheo LODO CV RMSE: N/A (can >= 3 moc va tat ca fold khong suy bien)")

    r20_str = f"{r_20:.5f} cm^2" if r_20 is not None else "N/A"
    print(f"Phuong sai thuc nghiem: R_20 = {r20_str} | R_median = {r_median:.5f} cm^2")
    print(
        f"Goi y tham so --kalman-r (median cac moc, san 0.04): {rec_kalman_r:.4f} cm^2 "
        f"(sigma_thiet_ke = {math.sqrt(rec_kalman_r):.3f} cm)"
    )

    if red_flag_dists:
        print(f"[CANH BAO DO] Cac moc can do lai: {', '.join(f'{d:.0f}cm' for d in red_flag_dists)}")
    if yellow_flag_dists:
        print(f"[CANH BAO VANG] Cac moc bias > 1 cm: {', '.join(f'{d:.0f}cm' for d in yellow_flag_dists)}")

    if recommend_cal:
        print("\n[DAT KIEM CHUNG] Co the copy vao uno_hcsr04_op07.ino (sau khi da thu xong toan bo du lieu):")
        print(f"const float CAL_A = {cal_a:.4f}f;")
        print(f"const float CAL_B = {cal_b:.4f}f;")
    else:
        print("\n[CHUA KHUYEN NGHI NAP FIRMWARE] Khong copy CAL_A/CAL_B vao uno_hcsr04_op07.ino luc nay!")
        print("  Ly do: LODO CV chua tot hon du lieu tho hoac con moc CANH BAO DO -> giu CAL_A = 1.000f, CAL_B = 0.000f.")

    summary_payload = _json_safe(
        {
            "cal_a": float(cal_a),
            "cal_b": float(cal_b),
            "r2": r2,
            "rmse_before": rmse_before,
            "rmse_after": rmse_after,
            "lodo_rmse": lodo_rmse,
            "r_20": r_20,
            "r_median": r_median,
            "kalman_r_rec": float(rec_kalman_r),
            "recommend_cal": bool(recommend_cal),
            "red_flag_dists": red_flag_dists,
            "yellow_flag_dists": yellow_flag_dists,
        }
    )
    summary_path = out_dir / "calib_summary.json"
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    print(f"Da luu tom tat JSON: {summary_path}")

    # Ve fig1_calibration.png
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5), dpi=150)

    ax1.errorbar(valid_trues, means_arr, yerr=stds_arr, fmt="o", capsize=4, label="Do thuc te (Mean ± Std)", color="#1f77b4")
    x_line = np.linspace(float(np.min(valid_trues)), float(np.max(valid_trues)), 100)
    ax1.plot(x_line, x_line, "--", color="#555555", label="Ly tuong (y = x)")
    y_fit_meas = (x_line - cal_b) / cal_a if abs(cal_a) > 1e-9 else x_line
    ax1.plot(x_line, y_fit_meas, "-", color="#d62728", linewidth=1.8, label=f"Hoi quy (R^2={r2:.4f})")
    ax1.set_title("Dac tinh tinh HC-SR04 (Truoc hieu chuan)")
    ax1.set_xlabel("Khoang cach that (cm)")
    ax1.set_ylabel("Khoang cach do (cm)")
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(loc="upper left", fontsize=8.5)
    lodo_txt = f"{lodo_rmse:.3f} cm" if lodo_rmse is not None else "N/A"
    ax1.text(
        0.04,
        0.70,
        f"d_corr = {cal_a:.4f}*d + ({cal_b:+.3f})\nRMSE fit: {rmse_before:.3f} -> {rmse_after:.3f} cm\nLODO CV: {lodo_txt}",
        transform=ax1.transAxes,
        fontsize=8.5,
        bbox=dict(boxstyle="round", facecolor="white", alpha=0.85),
    )

    ax2.axhline(0.0, color="#555555", linestyle="--", linewidth=1.1)
    ax2.errorbar(valid_trues, biases_arr, yerr=stds_arr, fmt="s-", capsize=4, color="#ff7f0e", label="Bias ± Std")
    ax2.set_title("Sai so he thong (Bias) & Do tan man theo khoang cach")
    ax2.set_xlabel("Khoang cach that (cm)")
    ax2.set_ylabel("Sai so (d_meas - d_true) [cm]")
    ax2.grid(True, linestyle=":", alpha=0.6)
    ax2.legend(fontsize=8.5)

    fig.tight_layout()
    fig_path = out_dir / "fig1_calibration.png"
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)
    print(f"Da luu bieu do: {fig_path}")

    return {
        "cal_a": float(cal_a),
        "cal_b": float(cal_b),
        "rmse_before": rmse_before,
        "rmse_after": rmse_after,
        "lodo_rmse": lodo_rmse,
        "r2": r2,
        "r_20": r_20,
        "r_median": r_median,
        "kalman_r_rec": float(rec_kalman_r),
        "recommend_cal": bool(recommend_cal),
    }


def run_kalman_cv(
    t_ms: np.ndarray,
    raw_cm: np.ndarray,
    valid_mask: np.ndarray,
    r_var: float = 0.09,
    q_a: float = 400.0,
    max_lost_sec: float = 0.5,
    p_v_init: float = 400.0,
    v_max: float = 100.0,
    track_min_cm: float = 2.0,
    track_max_cm: float = 50.0,
) -> Dict[str, object]:
    """Bo loc Kalman 2 trang thai [d, v]^T (Constant-Velocity + Innovation Gate + Tracking Range)."""
    n = len(t_ms)
    r_safe = max(float(r_var), 1e-4)
    q_safe = max(float(q_a), 0.0)
    pv_safe = max(float(p_v_init), 1.0)
    v_lim = max(float(v_max), 1.0)
    upper_bound = float(track_max_cm) if track_max_cm is not None else 400.0

    pos = np.full(n, np.nan, dtype=float)
    vel = np.full(n, np.nan, dtype=float)
    is_predicted = np.zeros(n, dtype=bool)
    is_gated = np.zeros(n, dtype=bool)
    is_out_of_range = np.zeros(n, dtype=bool)

    H = np.array([[1.0, 0.0]], dtype=float)
    I2 = np.eye(2, dtype=float)
    x = np.zeros(2, dtype=float)
    P = np.diag([r_safe, pv_safe])

    initialized = False
    need_confirm = False
    cand_z: Optional[float] = None
    lost_sec = 0.0
    gate_streak = 0
    last_gated_z = 0.0

    gate_exceed_count = 0
    rejected_count = 0
    reinit_count = 0
    lost_track_count = 0
    out_of_range_count = 0

    for i in range(n):
        if i == 0:
            dt_real = 0.1
        else:
            dt_raw = (float(t_ms[i]) - float(t_ms[i - 1])) / 1000.0
            if math.isfinite(dt_raw) and dt_raw > 0.0:
                dt_real = dt_raw
                if initialized:
                    if (lost_sec + dt_real) > max_lost_sec + 1e-9:
                        initialized = False
                        need_confirm = True
                        cand_z = None
                        gate_streak = 0
                        lost_sec = 0.0
                        lost_track_count += 1
                elif dt_real > max_lost_sec + 1e-9:
                    cand_z = None
            else:
                dt_real = 0.1
        dt = min(max(dt_real, 0.02), 0.5)

        raw_val = float(raw_cm[i])
        val_ok = bool(valid_mask[i]) and math.isfinite(raw_val) and raw_val > 0.0
        in_range_ok = val_ok and (track_min_cm <= raw_val <= upper_bound)
        if val_ok and not in_range_ok:
            is_out_of_range[i] = True
            out_of_range_count += 1

        if not initialized:
            if not in_range_ok:
                cand_z = None
                continue
            if not need_confirm:
                x = np.array([raw_val, 0.0], dtype=float)
                P = np.diag([r_safe, pv_safe])
                initialized = True
                lost_sec = 0.0
                gate_streak = 0
                cand_z = None
                pos[i] = x[0]
                vel[i] = x[1]
            else:
                if cand_z is not None and abs(raw_val - cand_z) < 5.0:
                    x = np.array([raw_val, 0.0], dtype=float)
                    P = np.diag([r_safe, pv_safe])
                    initialized = True
                    need_confirm = False
                    lost_sec = 0.0
                    gate_streak = 0
                    cand_z = None
                    reinit_count += 1
                    pos[i] = x[0]
                    vel[i] = x[1]
                else:
                    cand_z = raw_val
            continue

        F = np.array([[1.0, dt], [0.0, 1.0]], dtype=float)
        dt2 = dt * dt
        dt3 = dt2 * dt
        dt4 = dt2 * dt2
        Q = q_safe * np.array([[0.25 * dt4, 0.5 * dt3], [0.5 * dt3, dt2]], dtype=float)

        x_pred = F @ x
        P_pred = F @ P @ F.T + Q
        x_pred[1] = float(np.clip(x_pred[1], -v_lim, v_lim))
        pred_in_phys = 2.0 <= float(x_pred[0]) <= 400.0

        if not in_range_ok:
            lost_sec += dt_real
            gate_streak = 0
            if lost_sec <= max_lost_sec + 1e-9 and pred_in_phys:
                x = x_pred
                P = P_pred
                pos[i] = x[0]
                vel[i] = x[1]
                is_predicted[i] = True
            else:
                initialized = False
                need_confirm = True
                cand_z = None
                lost_track_count += 1
            continue

        if not pred_in_phys:
            initialized = False
            need_confirm = True
            cand_z = raw_val
            gate_streak = 0
            lost_sec = 0.0
            lost_track_count += 1
            continue

        z = raw_val
        y = z - float(x_pred[0])
        S = float(P_pred[0, 0]) + r_safe
        gate = max(3.5 * math.sqrt(max(S, 1e-9)), 2.5)

        if abs(y) > gate:
            gate_exceed_count += 1
            gate_streak += 1
            if gate_streak >= 2 and abs(z - last_gated_z) < 5.0:
                x = np.array([z, 0.0], dtype=float)
                P = np.diag([r_safe, pv_safe])
                gate_streak = 0
                lost_sec = 0.0
                reinit_count += 1
                pos[i] = x[0]
                vel[i] = x[1]
            else:
                lost_sec += dt_real
                last_gated_z = z
                is_gated[i] = True
                rejected_count += 1
                if lost_sec <= max_lost_sec + 1e-9 and pred_in_phys:
                    x = x_pred
                    P = P_pred
                    pos[i] = x[0]
                    vel[i] = x[1]
                    is_predicted[i] = True
                else:
                    initialized = False
                    need_confirm = True
                    cand_z = None
                    gate_streak = 0
                    lost_track_count += 1
            continue

        gate_streak = 0
        lost_sec = 0.0
        K = (P_pred @ H.T) / S
        x = x_pred + K.ravel() * y
        x[1] = float(np.clip(x[1], -v_lim, v_lim))
        I_KH = I2 - (K @ H)
        P = I_KH @ P_pred @ I_KH.T + r_safe * (K @ K.T)
        P = 0.5 * (P + P.T)
        pos[i] = x[0]
        vel[i] = x[1]

    return {
        "pos": pos,
        "vel": vel,
        "is_predicted": is_predicted,
        "is_gated": is_gated,
        "is_out_of_range": is_out_of_range,
        "gate_exceed_count": gate_exceed_count,
        "gated_count": rejected_count,
        "rejected_count": rejected_count,
        "reinit_count": reinit_count,
        "lost_track_count": lost_track_count,
        "out_of_range_count": out_of_range_count,
    }


def _find_boundary_zoom_window(
    t_s: np.ndarray,
    raw: np.ndarray,
    valid_mask: np.ndarray,
    sw_alarm: np.ndarray,
    hw_alarm: np.ndarray,
) -> Tuple[float, float, str]:
    """Tim doan can canh quanh bien 20 cm hoac xung nhieu HW khi SW giu on dinh (+/-5 mau)."""
    n = len(t_s)
    qualifying: List[Tuple[int, int, int]] = []
    i = 1
    while i < n - 1:
        if hw_alarm[i] != hw_alarm[i - 1]:
            j = i
            while j + 1 < n and hw_alarm[j + 1] == hw_alarm[i]:
                j += 1
            run_len = j - i + 1
            if run_len <= 3 and i >= 5 and (j + 5) < n and hw_alarm[j + 1] == hw_alarm[i - 1]:
                lo = i - 5
                hi = j + 6
                if bool(np.all(valid_mask[lo:hi])):
                    uniq_sw = np.unique(sw_alarm[lo:hi])
                    if len(uniq_sw) == 1:
                        qualifying.append((i, j, int(uniq_sw[0])))
            i = j + 1
        else:
            i += 1

    if qualifying:
        first_i, first_j, sw_val = qualifying[0]
        group_end_j = first_j
        for ni, nj, nsw in qualifying[1:]:
            if (
                nsw == sw_val
                and (float(t_s[ni]) - float(t_s[first_i])) <= 2.0
                and len(np.unique(sw_alarm[first_i : nj + 1])) == 1
                and bool(np.all(valid_mask[first_i : nj + 1]))
            ):
                group_end_j = nj
            else:
                break

        t_first = float(t_s[first_i])
        t_last = float(t_s[group_end_j])
        t_c = 0.5 * (t_first + t_last)
        half_span = max(1.5, 0.5 * (t_last - t_first) + 1.0)
        z_min = max(float(t_s[0]), t_c - half_span)
        z_max = min(float(t_s[-1]), t_c + half_span)

        # Thu hep cua so ve dung mien SW giu nguyen sw_val quanh xung de tieu de khop toan do thi
        left_idx = first_i
        while left_idx > 0 and sw_alarm[left_idx - 1] == sw_val and float(t_s[left_idx - 1]) >= z_min:
            left_idx -= 1
        right_idx = group_end_j
        while right_idx + 1 < n and sw_alarm[right_idx + 1] == sw_val and float(t_s[right_idx + 1]) <= z_max:
            right_idx += 1
        z_min = max(z_min, float(t_s[left_idx]))
        z_max = min(z_max, float(t_s[right_idx]))

        if sw_val == 0:
            title = "Can canh: Xung canh bao HW do nhieu can thiep, SW (Median 5) giu on dinh"
        else:
            title = "Can canh vung bien 20 cm: OP07 #2 dao trang thai khi SW (Hysteresis) giu on dinh"
        return (z_min, z_max, title)

    for k in range(1, n):
        if sw_alarm[k] != sw_alarm[k - 1] or hw_alarm[k] != hw_alarm[k - 1]:
            t_c = float(t_s[k])
            return (
                max(float(t_s[0]), t_c - 2.5),
                min(float(t_s[-1]), t_c + 2.5),
                "Can canh vung chuyen nguong quanh 20 cm (SW vs HW_OPAMP)",
            )

    valid_idx = np.where(valid_mask)[0]
    best_i = int(valid_idx[np.argmin(np.abs(raw[valid_idx] - 20.0))])
    t_c = float(t_s[best_i])
    return (
        max(float(t_s[0]), t_c - 2.5),
        min(float(t_s[-1]), t_c + 2.5),
        "Can canh vung chuyen nguong quanh 20 cm (SW vs HW_OPAMP)",
    )


def _jitter_std(
    arr: np.ndarray,
    mask: np.ndarray,
    t_ms: Optional[np.ndarray] = None,
    max_dt_sec: float = 0.5,
) -> float:
    """Tinh nhieu cao tan chi tren cac cap mau goc lien ke (khong vuot qua khoang trong thoi gian)."""
    diffs = []
    for i in range(1, len(arr)):
        if mask[i] and mask[i - 1] and math.isfinite(float(arr[i])) and math.isfinite(float(arr[i - 1])):
            if t_ms is not None:
                dt_s = (float(t_ms[i]) - float(t_ms[i - 1])) / 1000.0
                if not math.isfinite(dt_s) or dt_s <= 0.0 or dt_s > max_dt_sec + 1e-9:
                    continue
            diffs.append(float(arr[i]) - float(arr[i - 1]))
    if len(diffs) < 2:
        return float("nan")
    return float(np.std(diffs, ddof=1) / math.sqrt(2.0))


def _fmt_num(val: float, fmt: str = ".3f") -> str:
    if not math.isfinite(val):
        return "N/A"
    return format(val, fmt)


def _collect_unique_legend(axes_list) -> Tuple[List, List[str]]:
    """Gom handles/labels duy nhat qua nhieu truc de tao legend dung chung."""
    seen = set()
    handles_out: List = []
    labels_out: List[str] = []
    for ax in axes_list:
        h_list, l_list = ax.get_legend_handles_labels()
        for h, lbl in zip(h_list, l_list):
            if lbl not in seen:
                seen.add(lbl)
                handles_out.append(h)
                labels_out.append(lbl)
    return handles_out, labels_out


def _find_sw_hold_spans(
    valid_mask: np.ndarray,
    sw_alarm: np.ndarray,
    hw_alarm: np.ndarray,
    min_len: int = 5,
) -> List[Tuple[int, int]]:
    """Tim cac doan lien tiep SW giu chot canh bao (SW=1) trong khi HW=0."""
    hold_mask = valid_mask & (sw_alarm == 1) & (hw_alarm == 0)
    spans: List[Tuple[int, int]] = []
    i = 0
    n = len(hold_mask)
    while i < n:
        if hold_mask[i]:
            j = i
            while j + 1 < n and hold_mask[j + 1]:
                j += 1
            if (j - i + 1) >= min_len:
                spans.append((i, j))
            i = j + 1
        else:
            i += 1
    return spans


def _surface_sort_key(fp: Path) -> Tuple[int, int, str]:
    """Sap xep dieu kien be mat (0 deg mem) truoc, sau do den goc nghieng tang dan."""
    stem = fp.stem.lower()
    m_ang = re.search(r"(\d+)\s*deg", stem)
    ang = int(m_ang.group(1)) if m_ang else 0
    if stem.startswith("vai"):
        return (0, 0, stem)
    if stem.startswith("mut"):
        return (0, 1, stem)
    if m_ang and ang == 0 and not (stem.startswith("bia") or stem.startswith("sach") or stem.startswith("phang")):
        return (0, 2, stem)
    if m_ang:
        return (1, ang, stem)
    return (2, 0, stem)


def run_filters(
    input_path: Path,
    out_dir: Path,
    kalman_r: float = 0.09,
    kalman_qa: float = 400.0,
    track_max_cm: float = 50.0,
    boundary_input: Optional[Path] = None,
) -> Dict[str, float]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = load_csv_rows(input_path, expected_kind="main")
    if not rows:
        raise ValueError(f"Khong co du lieu CSV hop le trong {input_path}")

    t_ms = np.array([float(r["t_ms"]) for r in rows], dtype=float)
    t_s = (t_ms - t_ms[0]) / 1000.0
    raw = np.array([float(r["raw_cm"]) for r in rows], dtype=float)
    med = np.array([float(r["med_cm"]) for r in rows], dtype=float)
    ema = np.array([float(r["ema_cm"]) for r in rows], dtype=float)
    v_target = np.array([float(r["v_target_V"]) for r in rows], dtype=float)
    v_op1 = np.array([float(r["v_op1_V"]) for r in rows], dtype=float)
    v_op2 = np.array([float(r["v_op2_V"]) for r in rows], dtype=float)
    sw_alarm = np.array([int(round(float(r["sw_alarm"]))) for r in rows], dtype=int)
    hw_alarm = np.array([int(round(float(r["hw_alarm"]))) for r in rows], dtype=int)
    valid_mask = np.array(
        [float(r["valid"]) >= 0.5 and float(r["raw_cm"]) > 0.0 for r in rows],
        dtype=bool,
    )

    if not np.any(valid_mask):
        raise ValueError("Khong co mau hop le (valid=1) trong file filters.")

    kf = run_kalman_cv(
        t_ms,
        raw,
        valid_mask,
        r_var=kalman_r,
        q_a=kalman_qa,
        max_lost_sec=0.5,
        p_v_init=400.0,
        v_max=100.0,
        track_min_cm=2.0,
        track_max_cm=track_max_cm,
    )
    kal = np.asarray(kf["pos"], dtype=float)
    is_pred = np.asarray(kf["is_predicted"], dtype=bool)
    is_gated = np.asarray(kf["is_gated"], dtype=bool)
    is_oor = np.asarray(kf["is_out_of_range"], dtype=bool)
    gate_exc = int(kf["gate_exceed_count"])
    rej_cnt = int(kf["rejected_count"])
    reinit_count = int(kf["reinit_count"])
    lost_cnt = int(kf["lost_track_count"])
    oor_cnt = int(kf["out_of_range_count"])
    pred_count = int(np.sum(is_pred))

    raw_plot = np.where(valid_mask, raw, np.nan)
    med_plot = np.where(valid_mask, med, np.nan)
    ema_plot = np.where(valid_mask, ema, np.nan)

    # Danh gia cong bang ca 4 bo loc tren CUNG tap eval_mask (bao gom predict-only khi Kalman dang bam)
    eval_mask = valid_mask & np.isfinite(kal)
    n_valid = int(np.sum(valid_mask))
    n_eval = int(np.sum(eval_mask))
    coverage_pct = (100.0 * n_eval / n_valid) if n_valid > 0 else 0.0

    def _stats_on_eval(arr: np.ndarray) -> Tuple[float, float, Optional[int]]:
        if n_eval == 0:
            return float("nan"), float("nan"), None
        sub = arr[eval_mask]
        std_val = float(np.std(sub, ddof=1)) if n_eval > 1 else float("nan")
        jit_val = _jitter_std(arr, eval_mask, t_ms=t_ms, max_dt_sec=0.5)
        dev_cnt = int(np.sum(np.abs(sub - med[eval_mask]) > 3.0))
        return jit_val, std_val, dev_cnt

    jit_raw, std_raw, dev_raw = _stats_on_eval(raw)
    jit_med, std_med, dev_med = _stats_on_eval(med)
    jit_ema, std_ema, dev_ema = _stats_on_eval(ema)
    jit_kal, std_kal, dev_kal = _stats_on_eval(kal)

    # Bang cheo SW vs HW tinh tren TOAN BO mau hop le (doc lap voi coverage cua Kalman)
    sw_v = sw_alarm[valid_mask]
    hw_v = hw_alarm[valid_mask]
    c00 = int(np.sum((sw_v == 0) & (hw_v == 0)))
    c11 = int(np.sum((sw_v == 1) & (hw_v == 1)))
    c10 = int(np.sum((sw_v == 1) & (hw_v == 0)))
    c01 = int(np.sum((sw_v == 0) & (hw_v == 1)))
    agree_pct = float(100.0 * np.mean(sw_v == hw_v))
    disagree_cnt = c10 + c01
    sw_on_cnt = c11 + c10
    hw_given_sw_pct = (100.0 * c11 / sw_on_cnt) if sw_on_cnt > 0 else float("nan")
    buf_rmse_mv = float(np.sqrt(np.mean((v_op1 - v_target) ** 2)) * 1000.0)

    print("\n=== KET QUA SO SANH 4 BO LOC SO & DOI CHUNG SW vs HW ===")
    print(f"So mau: {len(rows)} (hop le: {n_valid}, mat Echo/ngoai dai: {int(np.sum(~valid_mask))})")
    print(
        f"Kalman CV [d, v]^T (offline): R={kalman_r:.4f} cm^2, q_a={kalman_qa:.1f} cm^2/s^4, "
        f"TrackRange=[2, {track_max_cm:.0f}] cm"
    )
    print(
        f"  Coverage={n_eval}/{n_valid} ({coverage_pct:.1f}%) | OutOfRange={oor_cnt}, "
        f"GateExceeded={gate_exc}, Rejected={rej_cnt}, Re-init={reinit_count}, "
        f"Predict-only={pred_count}, LostTrack={lost_cnt}"
    )
    print(f"Danh gia cong bang tren CUNG tap eval_mask (N_eval = {n_eval}/{n_valid} mau, gom predict-only):")
    print("| Thuat toan | Nhieu cao tan (cm) | Std tong (cm) | Lech >3 cm vs Med | Ghi chu |")
    print("|:---|---:|---:|---:|:---|")
    print(f"| Raw | {_fmt_num(jit_raw)} | {_fmt_num(std_raw)} | {dev_raw if dev_raw is not None else 'N/A'} | Du lieu tho HC-SR04 |")
    print(f"| Median 5 mau | {_fmt_num(jit_med)} | {_fmt_num(std_med)} | {dev_med if dev_med is not None else 'N/A'} | Loc phi tuyen tren UNO |")
    print(f"| EMA (alpha=0.30) | {_fmt_num(jit_ema)} | {_fmt_num(std_ema)} | {dev_ema if dev_ema is not None else 'N/A'} | ~Kalman 1D xac lap (Q/R=0.1286) |")
    print(f"| Kalman CV [d,v]^T | {_fmt_num(jit_kal)} | {_fmt_num(std_kal)} | {dev_kal if dev_kal is not None else 'N/A'} | Offline + Gate + TrackRange |")
    print(f"Do lech tong hop V_OP1 vs V_target (bao gom tre loc RC 100 ms + buffer): RMSE = {buf_rmse_mv:.1f} mV")
    print(
        f"Dong thuan SW vs HW_OPAMP (tren toan bo {n_valid} mau hop le): {agree_pct:.2f}% "
        f"(lech {disagree_cnt} mau) | P(HW=1 | SW=1) = {c11}/{sw_on_cnt} ({_fmt_num(hw_given_sw_pct, '.1f')}%)"
    )
    print(f"Bang cheo SW x HW: (SW=0,HW=0)={c00} | (SW=1,HW=1)={c11} | (SW=1,HW=0)={c10} | (SW=0,HW=1)={c01}")

    # Bieu do 2: So sanh 4 bo loc so (tu dong chia 2 tang neu co mau vuot xa vung theo doi)
    max_raw_valid = float(np.nanmax(raw_plot))
    zoom_top = max(55.0, float(track_max_cm) + 5.0)
    gated_plot_mask = is_gated & valid_mask
    oor_plot_mask = is_oor & valid_mask
    pred_mask = is_pred & np.isfinite(kal)

    if max_raw_valid > zoom_top + 15.0:
        fig2, (ax_full, ax_zoom) = plt.subplots(
            2,
            1,
            figsize=(10.8, 7.2),
            dpi=150,
            sharex=True,
            gridspec_kw={"height_ratios": [1.0, 1.55]},
        )
        ax_full.plot(t_s, raw_plot, "o-", markersize=2.8, linewidth=0.85, alpha=0.55, color="#7f7f7f", label="Raw (tho)")
        ax_full.plot(t_s, med_plot, "-", linewidth=1.7, color="#1f77b4", label="Median 5 mau")
        ax_full.plot(t_s, ema_plot, "-", linewidth=1.7, color="#2ca02c", label="EMA (alpha=0.30 ~ Kalman 1D)")
        ax_full.plot(t_s, kal, "-", linewidth=2.0, color="#ff7f0e", label="Kalman CV [d,v]^T (offline + Gate)")
        if np.any(gated_plot_mask):
            ax_full.scatter(
                t_s[gated_plot_mask],
                raw_plot[gated_plot_mask],
                marker="x",
                s=44,
                color="#d62728",
                zorder=5,
                label="Mau bi Innovation Gate tu choi",
            )
        if np.any(oor_plot_mask):
            ax_full.scatter(
                t_s[oor_plot_mask],
                raw_plot[oor_plot_mask],
                marker="^",
                s=34,
                color="#9467bd",
                alpha=0.85,
                zorder=4,
                label=f"Vuot vung theo doi (>{track_max_cm:.0f} cm)",
            )
        ax_full.axhline(20.0, color="#d62728", linestyle="--", linewidth=1.2, label="Nguong canh bao 20 cm")
        ax_full.set_title("So sanh 4 phuong phap loc so — Toan dai du lieu (giu nguyen mau >50 cm)", fontsize=10.5)
        ax_full.set_ylabel("Khoang cach (cm)")
        ax_full.grid(True, linestyle=":", alpha=0.6)

        ax_zoom.plot(t_s, raw_plot, "o-", markersize=3.0, linewidth=0.9, alpha=0.55, color="#7f7f7f", label="Raw (tho)")
        ax_zoom.plot(t_s, med_plot, "-", linewidth=1.8, color="#1f77b4", label="Median 5 mau")
        ax_zoom.plot(t_s, ema_plot, "-", linewidth=1.8, color="#2ca02c", label="EMA (alpha=0.30 ~ Kalman 1D)")
        ax_zoom.plot(t_s, kal, "-", linewidth=2.1, color="#ff7f0e", label="Kalman CV [d,v]^T (offline + Gate)")
        gated_zoom_mask = gated_plot_mask & (raw <= zoom_top)
        if np.any(gated_zoom_mask):
            ax_zoom.scatter(
                t_s[gated_zoom_mask],
                raw_plot[gated_zoom_mask],
                marker="x",
                s=46,
                color="#d62728",
                zorder=5,
                label="Mau bi Innovation Gate tu choi",
            )
        if np.any(pred_mask):
            ax_zoom.plot(
                t_s[pred_mask],
                kal[pred_mask],
                marker="o",
                markerfacecolor="white",
                markeredgecolor="#d95f02",
                markersize=4.2,
                linewidth=0,
                zorder=5,
                label="Kalman predict-only (chua cap nhat)",
            )
        over_zoom_mask = valid_mask & (raw > zoom_top)
        if np.any(over_zoom_mask):
            ax_zoom.scatter(
                t_s[over_zoom_mask],
                np.full(int(np.sum(over_zoom_mask)), zoom_top - 1.5),
                marker="^",
                s=34,
                color="#9467bd",
                alpha=0.85,
                zorder=4,
                label=f"Vuot truc (>{zoom_top:.0f} cm)",
            )
        ax_zoom.axhline(20.0, color="#d62728", linestyle="--", linewidth=1.3, label="Nguong canh bao 20 cm")
        ax_zoom.set_ylim(0.0, zoom_top)
        ax_zoom.set_title(f"Phong dai vung lam viec (0-{zoom_top:.0f} cm)", fontsize=10.5)
        ax_zoom.set_xlabel("Thoi gian (s)")
        ax_zoom.set_ylabel("Khoang cach (cm)")
        ax_zoom.grid(True, linestyle=":", alpha=0.6)

        h_f2, l_f2 = _collect_unique_legend([ax_full, ax_zoom])
        fig2.legend(h_f2, l_f2, loc="upper center", bbox_to_anchor=(0.5, 0.992), ncol=4, fontsize=8.0, frameon=True)
        fig2.tight_layout(rect=[0.0, 0.0, 1.0, 0.89])
    else:
        fig2, ax = plt.subplots(figsize=(10.5, 5.6), dpi=150)
        ax.plot(t_s, raw_plot, "o-", markersize=3, linewidth=0.9, alpha=0.55, color="#7f7f7f", label="Raw (tho)")
        ax.plot(t_s, med_plot, "-", linewidth=1.8, color="#1f77b4", label="Median 5 mau")
        ax.plot(t_s, ema_plot, "-", linewidth=1.8, color="#2ca02c", label="EMA (alpha=0.30 ~ Kalman 1D)")
        ax.plot(t_s, kal, "-", linewidth=2.1, color="#ff7f0e", label="Kalman CV [d,v]^T (offline + Gate)")
        if np.any(gated_plot_mask):
            ax.scatter(
                t_s[gated_plot_mask],
                raw_plot[gated_plot_mask],
                marker="x",
                s=48,
                color="#d62728",
                zorder=5,
                label="Mau bi Innovation Gate tu choi",
            )
        if np.any(pred_mask):
            ax.plot(
                t_s[pred_mask],
                kal[pred_mask],
                marker="o",
                markerfacecolor="white",
                markeredgecolor="#d95f02",
                markersize=4.2,
                linewidth=0,
                zorder=5,
                label="Kalman predict-only (chua cap nhat)",
            )
        if np.any(oor_plot_mask):
            ax.scatter(
                t_s[oor_plot_mask],
                raw_plot[oor_plot_mask],
                marker="^",
                s=36,
                color="#9467bd",
                alpha=0.85,
                zorder=4,
                label=f"Vuot vung theo doi (>{track_max_cm:.0f} cm)",
            )
        ax.axhline(20.0, color="#d62728", linestyle="--", linewidth=1.3, label="Nguong canh bao 20 cm")
        fig2.suptitle("So sanh 4 phuong phap loc so: Raw vs Median 5 vs EMA vs Kalman CV", fontsize=11.5, y=0.985)
        ax.set_xlabel("Thoi gian (s)")
        ax.set_ylabel("Khoang cach (cm)")
        ax.grid(True, linestyle=":", alpha=0.6)
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=3, fontsize=8.0, frameon=True)
        fig2.tight_layout(rect=[0.0, 0.0, 1.0, 0.93])
    fig2_path = out_dir / "fig2_filters_compare.png"
    fig2.savefig(fig2_path, dpi=150)
    plt.close(fig2)

    # Bieu do 4: Doi chung SW vs HW_OPAMP (3 tang, legend dat ngoai vung du lieu)
    fig4, (ax_top, ax_mid, ax_bot) = plt.subplots(3, 1, figsize=(10.6, 8.9), dpi=150, sharex=True)
    fig4.suptitle(f"Doi chung chuoi xu ly SW vs HW_OPAMP (Dong thuan {agree_pct:.1f}%)", fontsize=12, y=0.985)

    hold_spans = _find_sw_hold_spans(valid_mask, sw_alarm, hw_alarm, min_len=5)
    for idx_s, (s_idx, e_idx) in enumerate(hold_spans):
        t_start = float(t_s[s_idx])
        t_end = float(t_s[e_idx])
        ax_top.axvspan(t_start, t_end, color="#fff2b2", alpha=0.45, zorder=0)
        ax_mid.axvspan(t_start, t_end, color="#fff2b2", alpha=0.45, zorder=0)
        ax_bot.axvspan(
            t_start,
            t_end,
            color="#fff2b2",
            alpha=0.45,
            zorder=0,
            label="Vung giu chot SW (SW=1, HW=0)" if idx_s == 0 else None,
        )

    ax_top.plot(t_s, raw_plot, ".", markersize=3.5, alpha=0.45, color="#7f7f7f", label="Raw (cm)")
    ax_top.plot(t_s, med_plot, "-", linewidth=1.8, color="#1f77b4", label="Median (cm)")
    ax_top.plot(t_s, kal, "--", linewidth=1.5, color="#ff7f0e", label="Kalman CV (cm)")
    ax_top.axhspan(20.0, 22.0, color="#ff9896", alpha=0.30, label="Vung tre SW (20-22 cm)")
    ax_top.axhline(20.0, color="#d62728", linestyle="--", linewidth=1.0)
    ax_top.axhline(22.0, color="#d62728", linestyle=":", linewidth=1.0)
    over_top_mask = valid_mask & (raw > zoom_top)
    if np.any(over_top_mask):
        ax_top.scatter(
            t_s[over_top_mask],
            np.full(int(np.sum(over_top_mask)), zoom_top - 1.5),
            marker="^",
            s=30,
            color="#9467bd",
            alpha=0.85,
            zorder=4,
            label=f"Raw >{zoom_top:.0f} cm (xem Fig2)",
        )
    ax_top.set_ylim(0.0, zoom_top)
    ax_top.set_ylabel("Khoang cach (cm)")
    ax_top.grid(True, linestyle=":", alpha=0.6)
    ax_top.legend(loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=3, fontsize=8.0, frameon=True)

    ax_mid.plot(t_s, v_target, "--", linewidth=1.4, color="#555555", label="V_target (PWM quy doi)")
    ax_mid.plot(t_s, v_op1, "-", linewidth=1.7, color="#1f77b4", label="V_OP1 (Buffer A2*2)")
    ax_mid.plot(t_s, v_op2, "-", linewidth=1.7, color="#9467bd", label="V_OP2 (Comparator A3*2)")
    ax_mid.axhline(3.60, color="#d62728", linestyle="--", linewidth=1.0, label="Nguong HW ON (3.60V)")
    ax_mid.axhline(2.80, color="#2ca02c", linestyle=":", linewidth=1.1, label="Nguong HW OFF (2.80V)")
    ax_mid.set_ylim(0.0, max(8.0, float(np.nanmax(v_op2)) + 0.6))
    ax_mid.set_ylabel("Dien ap (V)")
    ax_mid.grid(True, linestyle=":", alpha=0.6)
    ax_mid.legend(loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=3, fontsize=8.0, frameon=True)

    ax_bot.step(t_s, sw_alarm, where="post", linewidth=2.0, color="#1f77b4", label="SW Alarm (D13 SW)")
    ax_bot.step(t_s, hw_alarm + 0.05, where="post", linestyle="--", linewidth=1.8, color="#d62728", label="HW Alarm (OP07 #2, dich +0.05)")
    ax_bot.set_yticks([0, 1])
    ax_bot.set_yticklabels(["0 (An toan)", "1 (Canh bao)"])
    ax_bot.set_ylim(-0.15, 1.25)
    ax_bot.set_xlabel("Thoi gian (s)")
    ax_bot.set_ylabel("Trang thai")
    ax_bot.grid(True, linestyle=":", alpha=0.6)
    ax_bot.legend(loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=3, fontsize=8.0, frameon=True)

    fig4.tight_layout(rect=[0.0, 0.0, 1.0, 0.91])
    fig4.subplots_adjust(hspace=0.45)
    fig4_path = out_dir / "fig4_sw_vs_hw.png"
    fig4.savefig(fig4_path, dpi=150)
    plt.close(fig4)

    # Bieu do 6: Zoom can canh vung bien 20 cm (ho tro --boundary-input doc lap)
    if boundary_input is not None:
        b_rows = load_csv_rows(boundary_input, expected_kind="main")
        if not b_rows:
            raise ValueError(f"Khong co du lieu CSV hop le trong {boundary_input}")
        b_t_ms = np.array([float(r["t_ms"]) for r in b_rows], dtype=float)
        b_t_s = (b_t_ms - b_t_ms[0]) / 1000.0
        b_raw = np.array([float(r["raw_cm"]) for r in b_rows], dtype=float)
        b_med = np.array([float(r["med_cm"]) for r in b_rows], dtype=float)
        b_v_op1 = np.array([float(r["v_op1_V"]) for r in b_rows], dtype=float)
        b_v_op2 = np.array([float(r["v_op2_V"]) for r in b_rows], dtype=float)
        b_sw = np.array([int(round(float(r["sw_alarm"]))) for r in b_rows], dtype=int)
        b_hw = np.array([int(round(float(r["hw_alarm"]))) for r in b_rows], dtype=int)
        b_valid = np.array(
            [float(r["valid"]) >= 0.5 and float(r["raw_cm"]) > 0.0 for r in b_rows],
            dtype=bool,
        )
        if not np.any(b_valid):
            raise ValueError(f"Khong co mau hop le trong {boundary_input}")
        b_kf = run_kalman_cv(
            b_t_ms,
            b_raw,
            b_valid,
            r_var=kalman_r,
            q_a=kalman_qa,
            max_lost_sec=0.5,
            p_v_init=400.0,
            v_max=100.0,
            track_min_cm=2.0,
            track_max_cm=track_max_cm,
        )
        b_kal = np.asarray(b_kf["pos"], dtype=float)
        b_is_gated = np.asarray(b_kf["is_gated"], dtype=bool)
        b_raw_plot = np.where(b_valid, b_raw, np.nan)
        b_med_plot = np.where(b_valid, b_med, np.nan)
    else:
        b_t_s = t_s
        b_raw, b_valid = raw, valid_mask
        b_sw, b_hw = sw_alarm, hw_alarm
        b_v_op1, b_v_op2 = v_op1, v_op2
        b_kal = kal
        b_is_gated = is_gated
        b_raw_plot, b_med_plot = raw_plot, med_plot

    t_zmin, t_zmax, zoom_title = _find_boundary_zoom_window(b_t_s, b_raw, b_valid, b_sw, b_hw)
    zmask = (b_t_s >= t_zmin) & (b_t_s <= t_zmax)
    fig6, (z_top, z_mid, z_bot) = plt.subplots(3, 1, figsize=(10, 7.6), dpi=150, sharex=True)

    spike_times = b_t_s[zmask & b_is_gated & b_valid]
    for idx_sp, t_sp in enumerate(spike_times):
        t_val = float(t_sp)
        z_top.axvline(
            t_val,
            color="#d62728",
            linestyle=":",
            linewidth=1.0,
            alpha=0.55,
            zorder=1,
            label="Gai Raw bi Gate loai" if idx_sp == 0 else None,
        )
        z_mid.axvline(t_val, color="#d62728", linestyle=":", linewidth=1.0, alpha=0.55, zorder=1)
        z_bot.axvline(t_val, color="#d62728", linestyle=":", linewidth=1.0, alpha=0.55, zorder=1)

    z_top.plot(b_t_s[zmask], b_raw_plot[zmask], "o-", markersize=4, linewidth=1.0, alpha=0.6, color="#7f7f7f", label="Raw (cm)")
    z_top.plot(b_t_s[zmask], b_med_plot[zmask], "s-", markersize=3.5, linewidth=1.8, color="#1f77b4", label="Median (cm)")
    z_top.plot(b_t_s[zmask], b_kal[zmask], "--", linewidth=1.8, color="#ff7f0e", label="Kalman CV (cm)")
    z_top.axhspan(20.0, 22.0, color="#ff9896", alpha=0.25, label="Vung tre SW (20-22 cm)")
    z_top.axhline(20.0, color="#d62728", linestyle="--", linewidth=1.1)
    z_top.axhline(22.0, color="#d62728", linestyle=":", linewidth=1.1)
    z_top.set_ylabel("Khoang cach (cm)")
    z_top.set_title(zoom_title)
    z_top.grid(True, linestyle=":", alpha=0.6)
    z_top.legend(loc="best", fontsize=8, ncol=2)

    z_mid.plot(b_t_s[zmask], b_v_op1[zmask], "o-", markersize=3.5, linewidth=1.7, color="#1f77b4", label="V_OP1 (Buffer)")
    z_mid.plot(b_t_s[zmask], b_v_op2[zmask], "s-", markersize=3.5, linewidth=1.7, color="#9467bd", label="V_OP2 (Comparator)")
    z_mid.axhline(3.60, color="#d62728", linestyle="--", linewidth=1.0, label="3.60 V")
    z_mid.axhline(2.80, color="#2ca02c", linestyle=":", linewidth=1.1, label="2.80 V")
    z_mid.set_ylabel("Dien ap (V)")
    z_mid.grid(True, linestyle=":", alpha=0.6)
    z_mid.legend(loc="best", fontsize=8, ncol=2)

    z_bot.step(b_t_s[zmask], b_sw[zmask], where="post", linewidth=2.1, color="#1f77b4", label="SW Alarm (Median + Hyst)")
    z_bot.step(b_t_s[zmask], b_hw[zmask] + 0.05, where="post", linestyle="--", linewidth=1.9, color="#d62728", label="HW Alarm (OP07 #2, dich +0.05)")
    z_bot.set_yticks([0, 1])
    z_bot.set_yticklabels(["0 (An toan)", "1 (Canh bao)"])
    z_bot.set_ylim(-0.15, 1.25)
    z_bot.set_xlabel("Thoi gian (s)")
    z_bot.set_ylabel("Trang thai")
    z_bot.grid(True, linestyle=":", alpha=0.6)
    z_bot.legend(loc="best", fontsize=8.5)

    fig6.tight_layout()
    fig6_path = out_dir / "fig6_boundary_zoom.png"
    fig6.savefig(fig6_path, dpi=150)
    plt.close(fig6)

    print(f"Da luu bieu do: {fig2_path}")
    print(f"Da luu bieu do: {fig4_path}")
    print(f"Da luu bieu do: {fig6_path}")

    return {
        "jit_raw": jit_raw,
        "jit_med": jit_med,
        "jit_ema": jit_ema,
        "jit_kal": jit_kal,
        "coverage_pct": coverage_pct,
        "spikes_raw": float(dev_raw if dev_raw is not None else 0),
        "spikes_kal": float(dev_kal if dev_kal is not None else 0),
        "gated_count": float(rej_cnt),
        "gate_exceed_count": float(gate_exc),
        "reinit_count": float(reinit_count),
        "out_of_range_count": float(oor_cnt),
        "lost_track_count": float(lost_cnt),
        "agree_pct": agree_pct,
        "buf_rmse_mv": buf_rmse_mv,
    }


def run_step(
    input_path: Path,
    out_dir: Path,
    no_buffer_path: Optional[Path] = None,
    r_kohm: float = 10.0,
    r_load_kohm: float = 10.0,
) -> Dict[str, float]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = load_csv_rows(input_path, expected_kind="step")
    m = compute_step_metrics(rows, r_kohm=r_kohm)

    t_ms = m["t_ms"]
    v_target = m["v_target"]
    v_op1 = m["v_op1"]
    v0, vf, v_632 = float(m["v0"]), float(m["vf"]), float(m["v_632"])
    tau_ms, c_est = float(m["tau_ms"]), float(m["c_est_uF"])

    tau_ideal = r_kohm * 10.0 if r_kohm > 0 else 100.0
    print("\n=== KET QUA DAP UNG BUOC MACH LOC RC ===")
    print(f"V0 = {v0:.3f} V | Vf = {vf:.3f} V | Moc 63.2% = {v_632:.3f} V")
    print(f"Hang so thoi gian do duoc: tau = {tau_ms:.2f} ms (ly thuyet {tau_ideal:.1f} ms voi C=10 uF)")
    print(f"Dien dung uoc luong (voi R = {r_kohm:.1f} kOhm): C_est = {c_est:.2f} uF")

    m_nb = None
    if no_buffer_path is not None:
        rows_nb = load_csv_rows(no_buffer_path, expected_kind="step")
        r_thev_nb = (r_kohm * r_load_kohm) / (r_kohm + r_load_kohm) if r_load_kohm > 0 else r_kohm
        m_nb = compute_step_metrics(rows_nb, r_kohm=r_thev_nb)
        ratio_v = (float(m_nb["dv"]) / float(m["dv"])) * 100.0 if abs(float(m["dv"])) > 1e-6 else float("nan")
        print(
            f"Doi chung KHONG buffer (tai R_L={r_load_kohm:.1f} kOhm, R_th={r_thev_nb:.2f} kOhm): "
            f"V0={m_nb['v0']:.3f} V -> Vf={m_nb['vf']:.3f} V (bien do con {ratio_v:.1f}%), "
            f"tau={m_nb['tau_ms']:.2f} ms, C_est={m_nb['c_est_uF']:.2f} uF"
        )

    fig, ax = plt.subplots(figsize=(10.4, 5.8), dpi=150)
    ax.step(t_ms, v_target, where="post", linestyle="--", linewidth=1.4, color="#555555", label="V_target (PWM quy doi: 135 -> 185)")
    ax.plot(t_ms, v_op1, "o-", markersize=3, linewidth=2.0, color="#1f77b4", label=f"Co Buffer OP07 #1 (tau={tau_ms:.1f} ms, C~{c_est:.1f} uF)")

    t_pos = np.linspace(0.0, float(np.max(t_ms)), 200)
    v_ideal = v0 + (vf - v0) * (1.0 - np.exp(-t_pos / tau_ideal))
    ax.plot(t_pos, v_ideal, ":", linewidth=1.8, color="#2ca02c", label=f"Ly thuyet 4A (tau={tau_ideal:.1f} ms, V0/Vf do)")

    if not math.isnan(tau_ms):
        ax.axhline(v_632, color="#d62728", linestyle="--", linewidth=1.0, alpha=0.8)
        ax.axvline(tau_ms, color="#d62728", linestyle="--", linewidth=1.0, alpha=0.8)
        ax.plot([tau_ms], [v_632], "D", color="#d62728", markersize=7, label=f"Diem 63.2% 4A ({tau_ms:.1f} ms, {v_632:.2f} V)")

    if m_nb is not None:
        tau_ideal_nb = r_thev_nb * 10.0 if r_thev_nb > 0 else tau_ideal
        v0_nb, vf_nb = float(m_nb["v0"]), float(m_nb["vf"])
        tau_nb = float(m_nb["tau_ms"])
        v632_nb = float(m_nb["v_632"])
        ax.plot(
            m_nb["t_ms"],
            m_nb["v_op1"],
            "s-",
            markersize=2.8,
            linewidth=1.7,
            color="#ff7f0e",
            label=f"Khong Buffer + tai {r_load_kohm:.0f}k (Vf={vf_nb:.2f} V, dV={ratio_v:.1f}%, tau={tau_nb:.1f} ms)",
        )
        v_ideal_nb = v0_nb + (vf_nb - v0_nb) * (1.0 - np.exp(-t_pos / tau_ideal_nb))
        ax.plot(
            t_pos,
            v_ideal_nb,
            ":",
            linewidth=1.6,
            color="#8c564b",
            label=f"Ly thuyet 4B (tau={tau_ideal_nb:.1f} ms, V0/Vf do)",
        )
        if not math.isnan(tau_nb):
            ax.axvline(tau_nb, color="#8c564b", linestyle=":", linewidth=0.95, alpha=0.7)
            ax.plot(
                [tau_nb],
                [v632_nb],
                "D",
                color="#8c564b",
                markersize=6.2,
                label=f"Diem 63.2% 4B ({tau_nb:.1f} ms, {v632_nb:.2f} V)",
            )
        min_y = min(float(np.min(v_op1)), float(np.min(m_nb["v_op1"])))
        max_y = max(float(np.max(v_target)), float(np.max(v_op1)), float(np.max(m_nb["v_op1"])))
        ax.set_ylim(min_y - 0.42, max_y + 0.12)
        ax.legend(loc="lower right", fontsize=7.5, ncol=2)
    else:
        ax.legend(loc="best", fontsize=8.5)

    if m_nb is not None:
        step_title = "Dap ung buoc mach loc RC & Vai tro cach ly tro khang cua OP07CP #1"
    else:
        step_title = "Dap ung buoc mach loc RC co Buffer OP07CP #1 (chua co duong doi chung khong buffer)"
    ax.set_title(step_title)
    ax.set_xlabel("Thoi gian t (ms)")
    ax.set_ylabel("Dien ap (V)")
    ax.grid(True, linestyle=":", alpha=0.6)
    fig.tight_layout()
    fig_path = out_dir / "fig3_rc_step_response.png"
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)
    print(f"Da luu bieu do: {fig_path}")

    return {
        "v0": v0,
        "vf": vf,
        "tau_ms": tau_ms,
        "c_est_uF": c_est,
    }


def run_surface(dir_path: Path, out_dir: Path, true_cm: float = 20.0) -> List[Dict[str, object]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(dir_path.glob("*.csv"), key=_surface_sort_key)
    if not files:
        raise ValueError(f"Khong tim thay file *.csv trong thu muc: {dir_path}")

    results: List[Dict[str, object]] = []
    print(f"\n=== KHAO SAT VAT LIEU & GOC NGHIENG (MOC THAT = {true_cm:.1f} cm) ===")
    print("| Dieu kien | N_total | N_valid | Mau khong hop le (%) | |d_do - d_chuan| >10cm (% tren N_valid) | Mean (cm) | Bias (cm) | Std (cm) |")
    print("|:---|---:|---:|---:|---:|---:|---:|---:|")

    for fp in files:
        rows = load_csv_rows(fp, expected_kind="main")
        if not rows:
            continue
        n_total = len(rows)
        vals = np.array(
            [
                float(r["raw_cm"])
                for r in rows
                if float(r.get("valid", 1.0)) >= 0.5 and float(r["raw_cm"]) > 0.0
            ],
            dtype=float,
        )
        n_valid = len(vals)
        invalid_pct = 100.0 * (1.0 - n_valid / n_total) if n_total > 0 else 100.0

        if n_valid > 0:
            mean_v = float(np.mean(vals))
            bias_v = mean_v - true_cm
            std_v = float(np.std(vals, ddof=1)) if n_valid > 1 else 0.0
            off_target_pct = 100.0 * float(np.sum(np.abs(vals - true_cm) > 10.0)) / n_valid
            print(
                f"| {fp.stem} | {n_total:5d} | {n_valid:5d} | {invalid_pct:8.1f}% | "
                f"{off_target_pct:8.1f}% | {mean_v:7.2f} | {bias_v:+7.2f} | {std_v:6.2f} |"
            )
        else:
            mean_v = float("nan")
            bias_v = float("nan")
            std_v = float("nan")
            off_target_pct = float("nan")
            print(f"| {fp.stem} | {n_total:5d} | 0 | {invalid_pct:8.1f}% | N/A | N/A | N/A | N/A |")

        results.append(
            {
                "label": fp.stem,
                "n_total": n_total,
                "n_valid": n_valid,
                "lost_pct": invalid_pct,
                "off_target_pct": off_target_pct,
                "mean": mean_v,
                "bias": bias_v,
                "std": std_v,
            }
        )

    if not results:
        raise ValueError("Khong co file du lieu hop le cho lenh surface.")

    labels = [str(r["label"]) for r in results]
    x = np.arange(len(labels))
    n_valids = [int(r["n_valid"]) for r in results]
    biases = np.array([0.0 if n_v == 0 or math.isnan(float(r["bias"])) else float(r["bias"]) for r, n_v in zip(results, n_valids)])
    stds = np.array([0.0 if n_v == 0 or math.isnan(float(r["std"])) else float(r["std"]) for r, n_v in zip(results, n_valids)])
    invalid_pcts = np.array([float(r["lost_pct"]) for r in results])
    off_targets = np.array([0.0 if n_v == 0 or math.isnan(float(r["off_target_pct"])) else float(r["off_target_pct"]) for r, n_v in zip(results, n_valids)])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.2), dpi=150)

    ax1.axhline(0.0, color="#555555", linestyle="--", linewidth=1.0)
    bar_x = [xi for xi, nv in zip(x, n_valids) if nv > 0]
    bar_b = [bi for bi, nv in zip(biases, n_valids) if nv > 0]
    bar_s = [si for si, nv in zip(stds, n_valids) if nv > 0]
    if bar_x:
        ax1.bar(bar_x, bar_b, yerr=bar_s, capsize=4, color="#1f77b4", alpha=0.85)
    for xi, nv in zip(x, n_valids):
        if nv == 0:
            ax1.text(xi, 0.2, "N/A", ha="center", va="bottom", fontsize=8.5, color="#d62728", fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=25, ha="right", fontsize=8.5)
    ax1.set_title(f"Sai so Bias ± Std tai {true_cm:.0f} cm theo be mat/goc")
    ax1.set_ylabel("Bias (cm)")
    ax1.grid(True, axis="y", linestyle=":", alpha=0.6)

    valid_abs_biases = sorted(abs(float(b)) for b, nv in zip(biases, n_valids) if nv > 0)
    if len(valid_abs_biases) >= 2 and valid_abs_biases[-2] > 0.0 and valid_abs_biases[-1] > 5.0 * valid_abs_biases[-2]:
        thresh = 2.0 * valid_abs_biases[-2]
        zoom_idx = [idx_r for idx_r, (b, nv) in enumerate(zip(biases, n_valids)) if nv > 0 and abs(float(b)) <= thresh]
        if zoom_idx:
            peak_idx = int(np.argmax([abs(float(b)) if nv > 0 else -1.0 for b, nv in zip(biases, n_valids)]))
            ins_bounds = [0.08, 0.48, 0.60, 0.44] if peak_idx >= len(x) / 2.0 else [0.34, 0.48, 0.60, 0.44]
            ax_ins = ax1.inset_axes(ins_bounds)
            zx = np.arange(len(zoom_idx))
            zb = [float(biases[idx_r]) for idx_r in zoom_idx]
            zs = [float(stds[idx_r]) for idx_r in zoom_idx]
            ax_ins.axhline(0.0, color="#555555", linestyle="--", linewidth=0.9)
            ax_ins.bar(zx, zb, yerr=zs, capsize=3, color="#1f77b4", alpha=0.85)
            ax_ins.set_xticks(zx)
            ax_ins.set_xticklabels([labels[idx_r] for idx_r in zoom_idx], rotation=20, ha="right", fontsize=7)
            ax_ins.tick_params(axis="y", labelsize=7)
            ax_ins.set_title("Phong dai nhom bias nho", fontsize=8)
            ax_ins.grid(True, axis="y", linestyle=":", alpha=0.5)

    bar_w = 0.38
    bars_inv = ax2.bar(x - bar_w / 2.0, invalid_pcts, width=bar_w, color="#d62728", alpha=0.82, label="Mau khong hop le (%)")
    bars_off = ax2.bar(x + bar_w / 2.0, off_targets, width=bar_w, color="#ff7f0e", alpha=0.82, label="|d_do - d_chuan| > 10 cm (% tren N_valid)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, rotation=25, ha="right", fontsize=8.5)
    max_y2 = max(105.0, float(np.max(np.maximum(invalid_pcts, off_targets))) + 12.0)
    ax2.set_ylim(0.0, max_y2)
    ax2.set_title("Ty le mau khong hop le & Sai lech >10 cm")
    ax2.set_ylabel("Ty le (%)")
    ax2.grid(True, axis="y", linestyle=":", alpha=0.6)
    ax2.legend(loc="upper left", fontsize=7.5)
    for bar, val in zip(bars_inv, invalid_pcts):
        ax2.text(bar.get_x() + bar.get_width() / 2.0, val + 1.5, f"{val:.0f}%", ha="center", va="bottom", fontsize=7.5)
    for bar, val, nv in zip(bars_off, off_targets, n_valids):
        lbl = "N/A" if nv == 0 else f"{val:.0f}%"
        ax2.text(bar.get_x() + bar.get_width() / 2.0, val + 1.5, lbl, ha="center", va="bottom", fontsize=7.5)

    fig.tight_layout()
    fig_path = out_dir / "fig5_surface_angle.png"
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)
    print(f"Da luu bieu do: {fig_path}")

    return results


def _pwm_from_cm(d_cm: float) -> int:
    c = max(0.0, min(50.0, d_cm))
    return int(135.0 + c + 0.5)


def _write_main_csv(path: Path, rows: List[Tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(MAIN_COLS)
        w.writerows(rows)


def _write_step_csv(path: Path, rows: List[Tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(STEP_COLS)
        w.writerows(rows)


def run_demo_test(out_dir: Path) -> None:
    """Sinh du lieu mo phong hop ly va chay kiem thu toan bo 4 bai phan tich."""
    out_dir.mkdir(parents=True, exist_ok=True)
    demo_dir = out_dir / "demo_data"
    rng = np.random.default_rng(42)

    # 1. Du lieu hieu chuan tinh
    calib_dir = demo_dir / "calib"
    for true_cm in (5, 10, 15, 20, 25, 30, 40, 50):
        rows = []
        for i in range(40):
            t_ms = (i + 1) * 100
            valid = 0 if (true_cm == 50 and i == 17) else 1
            if valid:
                raw = 1.02 * true_cm - 0.35 + float(rng.normal(0.0, 0.22))
                med = raw
                ema = raw
            else:
                raw, med, ema = -1.0, -1.0, -1.0
            pwm = _pwm_from_cm(true_cm if not valid else raw)
            vt = 5.0 * (pwm + 1) / 256.0
            vo1 = vt + float(rng.normal(0.0, 0.008))
            vo2 = 6.2 if (true_cm <= 20) else 1.4
            sw = 1 if true_cm <= 20 else 0
            hw = sw
            rows.append((t_ms, f"{raw:.2f}", f"{med:.2f}", f"{ema:.2f}", f"{vt:.3f}", f"{vo1:.3f}", f"{vo2:.3f}", sw, hw, valid, "SW"))
        _write_main_csv(calib_dir / f"{true_cm}cm.csv", rows)

    # 2. Du lieu vat lieu va goc nghieng o 20 cm
    surf_dir = demo_dir / "surface"
    surf_specs = [
        ("bia_0deg", 0.10, 0.20, 0.00),
        ("sach_15deg", 0.35, 0.28, 0.03),
        ("sach_30deg", 1.15, 0.55, 0.12),
        ("sach_45deg", 2.80, 1.10, 0.48),
        ("vai_0deg", 0.65, 0.45, 0.08),
        ("mut_0deg", 1.90, 0.85, 0.35),
    ]
    for label, bias_m, std_m, drop_p in surf_specs:
        rows = []
        for i in range(40):
            t_ms = (i + 1) * 100
            valid = 0 if float(rng.random()) < drop_p else 1
            if valid:
                raw = 20.0 + bias_m + float(rng.normal(0.0, std_m))
                med, ema = raw, raw
            else:
                raw, med, ema = -1.0, -1.0, -1.0
            vt = 3.047
            rows.append((t_ms, f"{raw:.2f}", f"{med:.2f}", f"{ema:.2f}", f"{vt:.3f}", f"{vt:.3f}", "6.100", 1, 1, valid, "SW"))
        _write_main_csv(surf_dir / f"{label}.csv", rows)

    # 3. Du lieu chuyen dong cho bo loc so & SW vs HW
    motion_rows = []
    med_hist: List[float] = []
    ema_val: Optional[float] = None
    sw_state = 0
    hw_state = 0
    v_rc = 3.438
    applied_pwm = 175
    for i in range(150):
        t_ms = (i + 1) * 100
        if i < 40:
            true_d = 40.0
        elif i < 65:
            true_d = max(19.2, 40.0 - (i - 40) * 0.85)
        elif i < 76:
            true_d = 19.3
        elif i < 95:
            true_d = max(12.0, 19.3 - (i - 76) * 0.5)
        else:
            true_d = min(36.0, 12.0 + (i - 95) * 0.9)

        is_valid = 0 if i in (108, 109) else 1
        if is_valid:
            raw = true_d + float(rng.normal(0.0, 0.28))
            if i in (22, 125):
                raw += 11.5  # gai nhieu mo phong
            if i == 70:
                raw = 20.65  # 1 mau vuot nhe 20 cm -> OP2 dao ngan trong khi SW giu vung
            med_hist.append(raw)
            if len(med_hist) > 5:
                med_hist.pop(0)
            med = float(np.median(med_hist))
            ema_val = raw if ema_val is None else (0.30 * raw + 0.70 * ema_val)

            if med <= 20.0:
                sw_state = 1
            elif med >= 22.0:
                sw_state = 0
            next_pwm = _pwm_from_cm(raw)
        else:
            raw, med, ema_val_out = -1.0, -1.0, -1.0
            next_pwm = applied_pwm

        v_target = 5.0 * (applied_pwm + 1) / 256.0
        alpha_rc = 1.0 - math.exp(-100.0 / 100.0)
        v_rc = v_rc + alpha_rc * (v_target - v_rc)
        v_op1 = v_rc + float(rng.normal(0.0, 0.008))
        if i == 71:
            # Phan anh dao trang thai ngan tai OP2 (0.73V) mot nhip sau mau 20.65 cm
            v_op1 = 3.07
            v_op2 = 0.73
        else:
            v_op2 = 7.20 if v_op1 < 3.047 else 0.70

        if v_op2 >= 3.60:
            hw_state = 1
        elif v_op2 <= 2.80:
            hw_state = 0

        med_out = med if is_valid else -1.0
        ema_out = (ema_val if ema_val is not None else -1.0) if is_valid else -1.0
        motion_rows.append(
            (t_ms, f"{raw:.2f}", f"{med_out:.2f}", f"{ema_out:.2f}", f"{v_target:.3f}", f"{v_op1:.3f}", f"{v_op2:.3f}", sw_state, hw_state, is_valid, "HW_OPAMP")
        )
        applied_pwm = next_pwm
    motion_path = demo_dir / "motion_filters.csv"
    _write_main_csv(motion_path, motion_rows)

    # 4. Du lieu buoc nhay RC (co buffer vs khong buffer tai 10k)
    step_buf_rows = []
    step_nb_rows = []
    v_low = 5.0 * 136.0 / 256.0
    v_high = 5.0 * 186.0 / 256.0
    tau_buf = 105.0
    tau_nb = 52.0
    for step_idx in range(-5, 61):
        t_ms = step_idx * 10
        vt = v_low if step_idx < 0 else v_high
        if step_idx < 0:
            vb = v_low + float(rng.normal(0.0, 0.005))
            vn = 0.5 * v_low + float(rng.normal(0.0, 0.005))
        else:
            vb = v_low + (v_high - v_low) * (1.0 - math.exp(-t_ms / tau_buf)) + float(rng.normal(0.0, 0.006))
            vn = 0.5 * (v_low + (v_high - v_low) * (1.0 - math.exp(-t_ms / tau_nb))) + float(rng.normal(0.0, 0.006))
        vo2_b = 6.20 if vb < 3.047 else 1.42
        vo2_n = 6.20 if vn < 3.047 else 1.42
        step_buf_rows.append((t_ms, f"{vt:.3f}", f"{vb:.3f}", f"{vo2_b:.3f}"))
        step_nb_rows.append((t_ms, f"{vt:.3f}", f"{vn:.3f}", f"{vo2_n:.3f}"))

    step_buf_path = demo_dir / "step_buffered.csv"
    step_nb_path = demo_dir / "step_nobuffer.csv"
    _write_step_csv(step_buf_path, step_buf_rows)
    _write_step_csv(step_nb_path, step_nb_rows)

    cal_res = run_calib(out_dir=out_dir, dir_path=calib_dir)
    run_filters(
        input_path=motion_path,
        out_dir=out_dir,
        kalman_r=cal_res["kalman_r_rec"],
        kalman_qa=400.0,
    )
    run_step(input_path=step_buf_path, out_dir=out_dir, no_buffer_path=step_nb_path)
    run_surface(dir_path=surf_dir, out_dir=out_dir, true_cm=20.0)
    print(f"\n[DEMO-TEST HOAN TAT] Da tao du lieu mau va 6 bieu do trong: {out_dir}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Phan tich du lieu thuc nghiem HC-SR04 + 2x OP07CP va xuat 6 bieu do PNG."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cal = sub.add_parser("calib", help="Hieu chuan tinh tu thu muc chua XXcm.csv hoac file CSV tong hop")
    p_cal.add_argument("--dir", type=Path, help="Thu muc chua cac file dang 5cm.csv, 10cm.csv...")
    p_cal.add_argument("--input", type=Path, help="File CSV tong hop co cot true_cm")
    p_cal.add_argument("--out", type=Path, default=Path("plots"), help="Thu muc luu bieu do")

    p_flt = sub.add_parser("filters", help="So sanh 4 bo loc so (Raw/Median/EMA/Kalman CV) va doi chung SW vs HW")
    p_flt.add_argument("--input", type=Path, required=True, help="File CSV log chuyen dong")
    p_flt.add_argument("--kalman-r", type=float, default=0.09, help="Phuong sai nhieu do R (cm^2), lay tu lenh calib")
    p_flt.add_argument("--kalman-qa", type=float, default=400.0, help="Mat do nhieu qua trinh gia toc q_a (cm^2/s^4)")
    p_flt.add_argument("--track-max-cm", type=float, default=50.0, help="Gioi han tren vung theo doi muc tieu cua Kalman (cm)")
    p_flt.add_argument("--boundary-input", type=Path, default=None, help="File CSV rieng de ve fig6 (tuy chon, vi du vai_0deg.csv)")
    p_flt.add_argument("--out", type=Path, default=Path("plots"), help="Thu muc luu bieu do")

    p_stp = sub.add_parser("step", help="Phan tich dap ung buoc RC tu lenh 's'")
    p_stp.add_argument("--input", type=Path, required=True, help="File CSV dap ung buoc co buffer")
    p_stp.add_argument("--no-buffer", type=Path, default=None, help="File CSV doi chung khong buffer gan tai")
    p_stp.add_argument("--r-kohm", type=float, default=10.0, help="Gia tri dien tro loc R (kOhm)")
    p_stp.add_argument("--r-load-kohm", type=float, default=10.0, help="Dien tro tai gia o nhanh khong buffer (kOhm)")
    p_stp.add_argument("--out", type=Path, default=Path("plots"), help="Thu muc luu bieu do")

    p_srf = sub.add_parser("surface", help="Khao sat anh huong vat lieu va goc nghieng")
    p_srf.add_argument("--dir", type=Path, required=True, help="Thu muc chua cac file <nhan>.csv")
    p_srf.add_argument("--true-cm", type=float, default=20.0, help="Khoang cach that khi do (cm)")
    p_srf.add_argument("--out", type=Path, default=Path("plots"), help="Thu muc luu bieu do")

    p_dem = sub.add_parser("demo-test", help="Tao du lieu mo phong va kiem tra toan bo 6 bieu do")
    p_dem.add_argument("--out", type=Path, default=Path("plots_demo"), help="Thu muc luu du lieu mau & bieu do")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.cmd == "calib":
        run_calib(out_dir=args.out, dir_path=args.dir, input_path=args.input)
    elif args.cmd == "filters":
        run_filters(
            input_path=args.input,
            out_dir=args.out,
            kalman_r=args.kalman_r,
            kalman_qa=args.kalman_qa,
            track_max_cm=args.track_max_cm,
            boundary_input=args.boundary_input,
        )
    elif args.cmd == "step":
        run_step(
            input_path=args.input,
            out_dir=args.out,
            no_buffer_path=args.no_buffer,
            r_kohm=args.r_kohm,
            r_load_kohm=args.r_load_kohm,
        )
    elif args.cmd == "surface":
        run_surface(dir_path=args.dir, out_dir=args.out, true_cm=args.true_cm)
    elif args.cmd == "demo-test":
        run_demo_test(out_dir=args.out)
    else:
        parser.print_help()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
