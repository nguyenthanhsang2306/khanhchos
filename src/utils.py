"""Các hàm tiện ích dùng chung và bộ sinh dữ liệu mô phỏng 6 buổi (240 lượt)."""

from __future__ import annotations

import csv
import json
import os
import random
from pathlib import Path
from typing import Any

import numpy as np
import yaml


def load_config(path: str | Path) -> dict[str, Any]:
    """Đọc file cấu hình YAML."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def set_seed(seed: int) -> None:
    """Cố định seed cho random và numpy để tái lập thí nghiệm."""
    random.seed(seed)
    np.random.seed(seed)


def ensure_dir(path: str | Path) -> Path:
    """Tạo thư mục nếu chưa tồn tại và trả về đối tượng Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_json(obj: Any, path: str | Path) -> None:
    """Lưu dictionary/list ra JSON chuẩn UTF-8."""
    p = Path(path)
    ensure_dir(p.parent)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


def load_json(path: str | Path) -> Any:
    """Đọc dữ liệu từ file JSON."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _simulate_single_run(
    rng: np.random.Generator,
    scenario: str,
    speed_level: str,
    n_samples: int = 350,
) -> list[dict[str, Any]]:
    """Sinh một lượt đo IMU 100 Hz (3.5 giây) mô phỏng 4 tình huống thực tế của xe UNO R3."""
    t_ms = np.arange(n_samples, dtype=int) * 10
    base_pwm = 110 if speed_level == "low1" else 135

    # Nhiễu nền khi xe lăn bánh trên mặt sàn phẳng
    ax = rng.normal(0.0, 0.04, size=n_samples)
    ay = rng.normal(0.0, 0.04, size=n_samples)
    az = 1.0 + rng.normal(0.0, 0.04, size=n_samples)
    gx = rng.normal(0.0, 2.0, size=n_samples)
    gy = rng.normal(0.0, 2.5, size=n_samples)
    gz = rng.normal(0.0, 2.0, size=n_samples)
    pwm = np.full(n_samples, base_pwm, dtype=int)
    bumper = np.zeros(n_samples, dtype=int)
    brake_cmd = np.zeros(n_samples, dtype=int)

    # Xe đứng yên 200 ms đầu (20 mẫu) để kiểm tra trọng lực tĩnh +1 g
    pwm[:20] = 0
    ax[:20] = rng.normal(0.0, 0.015, size=20)
    ay[:20] = rng.normal(0.0, 0.015, size=20)
    az[:20] = 1.0 + rng.normal(0.0, 0.015, size=20)
    gx[:20] = rng.normal(0.0, 0.6, size=20)
    gy[:20] = rng.normal(0.0, 0.6, size=20)
    gz[:20] = rng.normal(0.0, 0.6, size=20)

    # Pha tăng tốc nhẹ từ mẫu 20..40
    ramp = np.linspace(0.08, 0.22, 20)
    ax[20:40] += ramp

    if scenario == "normal":
        # Chạy đều, đổi tốc độ nhẹ ở giữa lượt
        ax += 0.05 * np.sin(np.linspace(0, 6 * np.pi, n_samples))
        if rng.random() < 0.5:
            pwm[180:] = base_pwm + 15
            ax[180:195] += 0.12

    elif scenario == "brake":
        # Ra lệnh phanh gấp tại mốc ngẫu nhiên (1.4s - 2.2s)
        idx_brake = int(rng.integers(140, 220))
        brake_cmd[idx_brake:] = 1
        pwm[idx_brake:] = 0
        # Giảm tốc mượt trong ~180 ms (đỉnh -0.85 đến -1.35 g), rung Z nhẹ
        decel_len = 18
        decel_profile = -rng.uniform(0.85, 1.35) * np.sin(np.linspace(0, np.pi, decel_len))
        ax[idx_brake : idx_brake + decel_len] += decel_profile
        az[idx_brake : idx_brake + decel_len] += rng.uniform(0.10, 0.28) * np.sin(
            np.linspace(0, 2 * np.pi, decel_len)
        )
        gy[idx_brake : idx_brake + decel_len] += rng.uniform(15.0, 35.0) * np.sin(
            np.linspace(0, np.pi, decel_len)
        )

    elif scenario == "bump":
        # Đi qua gờ thấp: gai mạnh theo trục Z và pitch gy, giảm tốc X vừa phải
        idx_bump = int(rng.integers(130, 230))
        bump_len = 14
        t_b = np.linspace(0, 2 * np.pi, bump_len)
        az[idx_bump : idx_bump + bump_len] += rng.uniform(0.75, 1.35) * np.sin(t_b)
        gy[idx_bump : idx_bump + bump_len] += rng.uniform(55.0, 95.0) * np.sin(t_b)
        ax[idx_bump : idx_bump + bump_len] += rng.uniform(-0.55, -0.30) * np.sin(
            np.linspace(0, np.pi, bump_len)
        )

    elif scenario == "collision":
        # Va chạm vật cản mềm: công tắc cản kích tại idx_impact, sau 250 ms mới ngắt phanh
        idx_impact = int(rng.integers(150, 230))
        bumper[idx_impact : idx_impact + 20] = 1
        idx_brake = min(n_samples - 1, idx_impact + 25)
        brake_cmd[idx_brake:] = 1
        pwm[idx_brake:] = 0

        # Xung va chạm sắc nét: giảm tốc X lớn (-2.0..-3.6 g), bật nảy X, rung Z và góc quay gy
        imp_len = 10
        impact_ax = np.array([-0.6, -1.9, -2.8, -2.1, -0.9, 0.45, 0.25, -0.2, 0.1, 0.0])
        scale = rng.uniform(0.85, 1.30)
        ax[idx_impact : idx_impact + imp_len] += scale * impact_ax
        az[idx_impact : idx_impact + imp_len] += rng.uniform(0.5, 1.0) * np.sin(
            np.linspace(0, 2.5 * np.pi, imp_len)
        )
        gy[idx_impact : idx_impact + imp_len] += rng.uniform(80.0, 150.0) * np.sin(
            np.linspace(0, 1.5 * np.pi, imp_len)
        )
        gx[idx_impact : idx_impact + imp_len] += rng.normal(0.0, 25.0, size=imp_len)

    else:
        raise ValueError(f"Tình huống không hợp lệ: {scenario}")

    rows: list[dict[str, Any]] = []
    for i in range(n_samples):
        rows.append(
            {
                "t_ms": int(t_ms[i]),
                "ax_g": round(float(np.clip(ax[i], -7.9, 7.9)), 4),
                "ay_g": round(float(np.clip(ay[i], -7.9, 7.9)), 4),
                "az_g": round(float(np.clip(az[i], -7.9, 7.9)), 4),
                "gx_dps": round(float(gx[i]), 2),
                "gy_dps": round(float(gy[i]), 2),
                "gz_dps": round(float(gz[i]), 2),
                "pwm": int(pwm[i]),
                "bumper": int(bumper[i]),
                "brake_cmd": int(brake_cmd[i]),
            }
        )
    return rows


def generate_synthetic_dataset(
    out_dir: str | Path,
    seed: int = 42,
    sessions: int = 6,
    runs_per_scenario: int = 10,
) -> Path:
    """Sinh đủ 6 buổi × 4 tình huống × 10 lượt = 240 file CSV mô phỏng kèm metadata.csv."""
    out_path = ensure_dir(out_dir)
    rng = np.random.default_rng(seed)
    scenarios = ["normal", "brake", "bump", "collision"]
    columns = [
        "t_ms",
        "ax_g",
        "ay_g",
        "az_g",
        "gx_dps",
        "gy_dps",
        "gz_dps",
        "pwm",
        "bumper",
        "brake_cmd",
    ]

    meta_rows: list[dict[str, Any]] = []
    global_run_counter = 0

    for session_id in range(1, sessions + 1):
        plan_items: list[str] = []
        for sc in scenarios:
            plan_items.extend([sc] * runs_per_scenario)
        rng.shuffle(plan_items)

        for local_idx, scenario in enumerate(plan_items, start=1):
            global_run_counter += 1
            speed_level = "low1" if (local_idx % 2 == 1) else "low2"
            filename = f"session_{session_id:02d}_run_{local_idx:02d}_{scenario}.csv"
            filepath = out_path / filename

            sim_rows = _simulate_single_run(rng, scenario, speed_level)
            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()
                writer.writerows(sim_rows)

            meta_rows.append(
                {
                    "filename": filename,
                    "session_id": session_id,
                    "run_id": f"s{session_id:02d}_r{local_idx:02d}_{global_run_counter:03d}",
                    "scenario": scenario,
                    "speed_level": speed_level,
                    "notes": "synthetic_100hz_mpu6050_8g",
                }
            )

    meta_path = out_path / "metadata.csv"
    with open(meta_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["filename", "session_id", "run_id", "scenario", "speed_level", "notes"],
        )
        writer.writeheader()
        writer.writerows(meta_rows)

    return out_path
