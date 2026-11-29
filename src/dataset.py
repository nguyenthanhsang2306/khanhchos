"""Đọc dữ liệu CSV 100 Hz, trích 4 đặc trưng cửa sổ 100 ms và chia tập theo session_id."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

REQUIRED_COLUMNS = [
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

FEATURE_NAMES = ["peak_decel_x", "peak_az_dev", "range_ax", "peak_abs_gy"]


@dataclass
class RunRecord:
    """Biểu diễn một lượt chạy của xe ở tần số lấy mẫu 100 Hz."""

    run_id: str
    session_id: int
    scenario: str
    speed_level: str
    filename: str
    t_ms: np.ndarray
    ax_g: np.ndarray
    ay_g: np.ndarray
    az_g: np.ndarray
    gx_dps: np.ndarray
    gy_dps: np.ndarray
    gz_dps: np.ndarray
    pwm: np.ndarray
    bumper: np.ndarray
    brake_cmd: np.ndarray

    def first_bumper_ms(self) -> int | None:
        """Trả về thời điểm (ms) đầu tiên công tắc cản trước kích (bumper == 1)."""
        idx = np.where(self.bumper > 0)[0]
        if len(idx) == 0:
            return None
        return int(self.t_ms[idx[0]])

    def first_brake_ms(self) -> int | None:
        """Trả về thời điểm (ms) đầu tiên có lệnh phanh hoặc cắt nguồn."""
        idx = np.where(self.brake_cmd > 0)[0]
        if len(idx) == 0:
            return None
        return int(self.t_ms[idx[0]])


def extract_window_features(ax: np.ndarray, az: np.ndarray, gy: np.ndarray) -> np.ndarray:
    """
    Trích 4 đặc trưng từ cửa sổ 10 mẫu (100 ms) — khớp công thức và đơn vị với UNO R3:
      0: peak_decel_x = max(-ax_g)
      1: peak_az_dev  = max(|az_g - 1.0|)
      2: range_ax     = max(ax_g) - min(ax_g)
      3: peak_abs_gy  = max(|gy_dps|)
    """
    peak_decel_x = float(-np.min(ax))
    peak_az_dev = float(np.max(np.abs(az - 1.0)))
    range_ax = float(np.max(ax) - np.min(ax))
    peak_abs_gy = float(np.max(np.abs(gy)))
    return np.array([peak_decel_x, peak_az_dev, range_ax, peak_abs_gy], dtype=np.float32)


def load_single_run_csv(
    csv_path: str | Path,
    run_id: str = "",
    session_id: int = 0,
    scenario: str = "unknown",
    speed_level: str = "unknown",
) -> RunRecord:
    """Đọc 1 file CSV lượt chạy, kiểm tra đủ cột bắt buộc và bỏ qua dòng lỗi."""
    path = Path(csv_path)
    cols: dict[str, list[float]] = {k: [] for k in REQUIRED_COLUMNS}

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"File CSV rỗng: {path}")
        missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"File {path} thiếu cột bắt buộc: {missing}")

        for row in reader:
            try:
                parsed = {c: float(row[c]) for c in REQUIRED_COLUMNS}
            except (TypeError, ValueError):
                continue
            for c in REQUIRED_COLUMNS:
                cols[c].append(parsed[c])

    if len(cols["t_ms"]) == 0:
        raise ValueError(f"Không có mẫu hợp lệ trong file: {path}")

    if not run_id:
        run_id = path.stem

    if session_id == 0:
        m = re.search(r"session[_-]?(\d+)", path.stem, re.IGNORECASE)
        if m:
            session_id = int(m.group(1))

    if scenario == "unknown":
        for sc in ("collision", "brake", "bump", "normal"):
            if sc in path.stem.lower():
                scenario = sc
                break

    return RunRecord(
        run_id=run_id,
        session_id=int(session_id),
        scenario=scenario,
        speed_level=speed_level,
        filename=path.name,
        t_ms=np.asarray(cols["t_ms"], dtype=np.int64),
        ax_g=np.asarray(cols["ax_g"], dtype=np.float32),
        ay_g=np.asarray(cols["ay_g"], dtype=np.float32),
        az_g=np.asarray(cols["az_g"], dtype=np.float32),
        gx_dps=np.asarray(cols["gx_dps"], dtype=np.float32),
        gy_dps=np.asarray(cols["gy_dps"], dtype=np.float32),
        gz_dps=np.asarray(cols["gz_dps"], dtype=np.float32),
        pwm=np.asarray(cols["pwm"], dtype=np.int32),
        bumper=np.asarray(cols["bumper"], dtype=np.int32),
        brake_cmd=np.asarray(cols["brake_cmd"], dtype=np.int32),
    )


def load_runs(data_dir: str | Path) -> list[RunRecord]:
    """Nạp toàn bộ các lượt đo trong thư mục (ưu tiên đọc chỉ mục từ metadata.csv)."""
    root = Path(data_dir)
    if not root.exists():
        raise FileNotFoundError(f"Không tìm thấy thư mục dữ liệu: {root}")

    meta_path = root / "metadata.csv"
    runs: list[RunRecord] = []

    if meta_path.exists():
        with open(meta_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                fpath = root / row["filename"]
                if not fpath.exists():
                    continue
                runs.append(
                    load_single_run_csv(
                        fpath,
                        run_id=row.get("run_id", fpath.stem),
                        session_id=int(row.get("session_id", 0)),
                        scenario=row.get("scenario", "unknown"),
                        speed_level=row.get("speed_level", "unknown"),
                    )
                )
    else:
        for fpath in sorted(root.glob("*.csv")):
            if fpath.name == "metadata.csv":
                continue
            runs.append(load_single_run_csv(fpath))

    return runs


def split_runs_by_session(
    runs: list[RunRecord],
    train_sessions: list[int],
    val_sessions: list[int],
    test_sessions: list[int],
) -> tuple[list[RunRecord], list[RunRecord], list[RunRecord]]:
    """Chia tập Train / Validation / Test tuyệt đối theo session_id để tránh rò rỉ cửa sổ."""
    train_set = set(train_sessions)
    val_set = set(val_sessions)
    test_set = set(test_sessions)

    train_runs = [r for r in runs if r.session_id in train_set]
    val_runs = [r for r in runs if r.session_id in val_set]
    test_runs = [r for r in runs if r.session_id in test_set]
    return train_runs, val_runs, test_runs


def build_window_dataset(
    runs: list[RunRecord],
    window_size: int = 10,
    stride: int = 2,
    detect_max_ms: int = 150,
    ambiguous_margin_ms: int = 40,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """
    Cắt cửa sổ nhân quả 100 ms (10 mẫu @ 100 Hz, bước 20 ms) thành ma trận (X, y).
    - Cửa sổ chỉ dùng các mẫu tới thời điểm quyết định t_end.
    - Với lượt collision: loại bỏ cửa sổ sau lệnh phanh/cắt nguồn; bỏ cửa sổ sát mốc cản
      trong vùng [t_bumper - ambiguous_margin_ms, t_bumper) vì nhãn chưa rõ.
    """
    features_list: list[np.ndarray] = []
    labels_list: list[int] = []
    meta_list: list[dict[str, Any]] = []

    for run in runs:
        n = len(run.t_ms)
        if n < window_size:
            continue

        t_bumper = run.first_bumper_ms() if run.scenario == "collision" else None
        t_brake = run.first_brake_ms() if run.scenario == "collision" else None

        for end_idx in range(window_size - 1, n, stride):
            start_idx = end_idx - window_size + 1
            t_end = int(run.t_ms[end_idx])

            if run.scenario == "collision":
                if t_bumper is None:
                    continue
                if t_brake is not None and t_end >= t_brake:
                    continue
                if (t_bumper - ambiguous_margin_ms) <= t_end < t_bumper:
                    continue
                if t_end > (t_bumper + detect_max_ms):
                    continue

                label = 1 if (t_bumper <= t_end <= t_bumper + detect_max_ms) else 0
            else:
                label = 0

            feat = extract_window_features(
                run.ax_g[start_idx : end_idx + 1],
                run.az_g[start_idx : end_idx + 1],
                run.gy_dps[start_idx : end_idx + 1],
            )
            features_list.append(feat)
            labels_list.append(label)
            meta_list.append(
                {
                    "run_id": run.run_id,
                    "session_id": run.session_id,
                    "scenario": run.scenario,
                    "t_end_ms": t_end,
                }
            )

    if not features_list:
        return (
            np.empty((0, len(FEATURE_NAMES)), dtype=np.float32),
            np.empty((0,), dtype=np.int64),
            [],
        )

    return np.vstack(features_list), np.asarray(labels_list, dtype=np.int64), meta_list
