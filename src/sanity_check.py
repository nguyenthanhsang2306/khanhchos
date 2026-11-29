"""Các bài kiểm tra tính hợp lệ (Sanity Check) trước khi huấn luyện và xuất cây."""

from __future__ import annotations

from typing import Any

import numpy as np

from src.dataset import RunRecord, extract_window_features


def check_sampling_rate(runs: list[RunRecord], expected_hz: int = 100) -> dict[str, Any]:
    """Kiểm tra chu kỳ lấy mẫu thực tế (~10 ms) và tỷ lệ rớt mẫu (dt > 15 ms)."""
    all_dt: list[np.ndarray] = []
    dropped_count = 0
    total_intervals = 0

    for run in runs:
        if len(run.t_ms) < 2:
            continue
        dt = np.diff(run.t_ms)
        all_dt.append(dt)
        dropped_count += int(np.sum(dt > 15))
        total_intervals += len(dt)

    if not all_dt:
        raise ValueError("Không đủ dữ liệu để kiểm tra tần số lấy mẫu.")

    concat_dt = np.concatenate(all_dt)
    median_dt = float(np.median(concat_dt))
    drop_rate_pct = 100.0 * dropped_count / max(1, total_intervals)
    expected_dt = 1000.0 / expected_hz
    passed = abs(median_dt - expected_dt) <= 1.5 and drop_rate_pct < 1.0

    return {
        "passed": bool(passed),
        "median_dt_ms": round(median_dt, 2),
        "drop_rate_pct": round(drop_rate_pct, 3),
    }


def check_static_gravity(runs: list[RunRecord]) -> dict[str, Any]:
    """Kiểm tra trọng lực tĩnh ban đầu (ax≈0, ay≈0, az≈+1g, gy≈0) và kiểm tra cắt đỉnh ±8g."""
    ax_init, ay_init, az_init, gy_init = [], [], [], []
    clipped_runs = 0

    for run in runs:
        if np.any(np.abs(run.ax_g) >= 7.85) or np.any(np.abs(run.az_g) >= 7.85):
            clipped_runs += 1
        mask = run.t_ms < 200
        if np.any(mask):
            ax_init.append(run.ax_g[mask])
            ay_init.append(run.ay_g[mask])
            az_init.append(run.az_g[mask])
            gy_init.append(run.gy_dps[mask])

    if not az_init:
        return {"passed": False, "reason": "Thiếu đoạn đứng yên t_ms < 200"}

    ax_mean = float(np.mean(np.concatenate(ax_init)))
    ay_mean = float(np.mean(np.concatenate(ay_init)))
    az_mean = float(np.mean(np.concatenate(az_init)))
    gy_mean = float(np.mean(np.concatenate(gy_init)))

    passed = (
        abs(ax_mean) < 0.15
        and abs(ay_mean) < 0.15
        and abs(az_mean - 1.0) < 0.15
        and abs(gy_mean) < 5.0
        and clipped_runs == 0
    )
    return {
        "passed": bool(passed),
        "ax_mean_g": round(ax_mean, 3),
        "ay_mean_g": round(ay_mean, 3),
        "az_mean_g": round(az_mean, 3),
        "gy_mean_dps": round(gy_mean, 2),
        "clipped_runs": clipped_runs,
    }


def check_no_session_leakage(
    train_runs: list[RunRecord],
    val_runs: list[RunRecord],
    test_runs: list[RunRecord],
) -> dict[str, Any]:
    """Khẳng định session_id và run_id của Train / Val / Test hoàn toàn tách biệt."""
    s_train = {r.session_id for r in train_runs}
    s_val = {r.session_id for r in val_runs}
    s_test = {r.session_id for r in test_runs}

    id_train = {r.run_id for r in train_runs}
    id_val = {r.run_id for r in val_runs}
    id_test = {r.run_id for r in test_runs}

    session_overlap = bool((s_train & s_val) or (s_train & s_test) or (s_val & s_test))
    run_overlap = bool((id_train & id_val) or (id_train & id_test) or (id_val & id_test))
    passed = (not session_overlap) and (not run_overlap) and len(s_train) > 0 and len(s_val) > 0 and len(s_test) > 0

    if not passed:
        raise AssertionError(
            f"Phát hiện rò rỉ dữ liệu hoặc tập rỗng! Sessions: train={s_train}, val={s_val}, test={s_test}"
        )

    return {
        "passed": True,
        "train_sessions": sorted(s_train),
        "val_sessions": sorted(s_val),
        "test_sessions": sorted(s_test),
        "counts": {
            "train_runs": len(train_runs),
            "val_runs": len(val_runs),
            "test_runs": len(test_runs),
        },
    }


def check_feature_parity(X: np.ndarray, feature_names: list[str]) -> dict[str, Any]:
    """Kiểm tra tính hợp lệ (không NaN/Inf) của ma trận đặc trưng và trích vector mẫu đối chiếu."""
    finite_ok = bool(np.all(np.isfinite(X))) and X.shape[1] == len(feature_names)
    # Vector mẫu cố định để đối chiếu chéo với hàm extract_imu_features() trên UNO R3
    sample_ax = np.array([0.0, -0.2, -2.5, -1.2, 0.3, 0.1, 0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    sample_az = np.array([1.0, 1.1, 1.75, 0.5, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0], dtype=np.float32)
    sample_gy = np.array([0.0, 15.0, -95.0, 40.0, 5.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    ref = extract_window_features(sample_ax, sample_az, sample_gy)
    expected = np.array([2.5, 0.75, 2.8, 95.0], dtype=np.float32)
    parity_ok = bool(np.allclose(ref, expected, atol=1e-4))

    return {
        "passed": bool(finite_ok and parity_ok),
        "shape": list(X.shape),
        "reference_vector": [round(float(v), 4) for v in ref],
    }


def run_all_sanity_checks(
    train_runs: list[RunRecord],
    val_runs: list[RunRecord],
    test_runs: list[RunRecord],
    X_train: np.ndarray,
    feature_names: list[str],
    expected_hz: int = 100,
) -> dict[str, Any]:
    """Chạy toàn bộ các bài sanity check bắt buộc và in tóm tắt ra terminal."""
    all_runs = train_runs + val_runs + test_runs
    results = {
        "sampling_rate": check_sampling_rate(all_runs, expected_hz=expected_hz),
        "static_gravity": check_static_gravity(all_runs),
        "session_split": check_no_session_leakage(train_runs, val_runs, test_runs),
        "feature_parity": check_feature_parity(X_train, feature_names),
    }

    print("\n=== SANITY CHECKS ===")
    for name, res in results.items():
        status = "PASS" if res.get("passed") else "WARN"
        print(f"  [{status}] {name}: {res}")
    return results
