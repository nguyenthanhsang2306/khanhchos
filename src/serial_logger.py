"""Thu dữ liệu CSV 100 Hz từ Arduino UNO R3 qua cổng Serial và ghi chỉ mục metadata.csv."""

from __future__ import annotations

import csv
import time
from pathlib import Path

from src.dataset import REQUIRED_COLUMNS
from src.utils import ensure_dir


def record_run(
    port: str,
    baudrate: int,
    out_csv: str | Path,
    duration_s: float,
    session_id: int,
    run_idx: int,
    scenario: str,
    speed_level: str,
    notes: str = "",
) -> Path:
    """Đọc luồng CSV từ cổng COM trong duration_s giây, kiểm tra nhịp 100 Hz và lưu file."""
    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Chưa cài pyserial. Hãy chạy: .venv\\Scripts\\pip install -r requirements.txt"
        ) from exc

    out_path = Path(out_csv)
    ensure_dir(out_path.parent)

    rows: list[list[str]] = []
    timestamps: list[int] = []

    print(f"Đang kết nối {port} @ {baudrate} baud (chờ UNO khởi động 2s)...")
    with serial.Serial(port, baudrate, timeout=1.0) as ser:
        time.sleep(2.0)
        ser.reset_input_buffer()
        print(f"Bắt đầu ghi lượt [{scenario}] trong {duration_s:.1f}s...")
        t_start = time.monotonic()

        while (time.monotonic() - t_start) < duration_s:
            raw = ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw or raw.startswith("#") or raw.startswith("t_ms"):
                continue
            parts = [p.strip() for p in raw.split(",")]
            if len(parts) < len(REQUIRED_COLUMNS):
                continue
            try:
                t_val = int(float(parts[0]))
            except ValueError:
                continue
            rows.append(parts[: len(REQUIRED_COLUMNS)])
            timestamps.append(t_val)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(REQUIRED_COLUMNS)
        writer.writerows(rows)

    # Cập nhật metadata.csv trong cùng thư mục
    meta_path = out_path.parent / "metadata.csv"
    file_exists = meta_path.exists()
    with open(meta_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["filename", "session_id", "run_id", "scenario", "speed_level", "notes"])
        run_id = f"s{session_id:02d}_r{run_idx:02d}"
        writer.writerow([out_path.name, session_id, run_id, scenario, speed_level, notes])

    dropped = 0
    if len(timestamps) >= 2:
        diffs = [timestamps[i + 1] - timestamps[i] for i in range(len(timestamps) - 1)]
        dropped = sum(1 for d in diffs if d > 15)

    print(f"Đã lưu {len(rows)} mẫu vào {out_path} (số khoảng dt > 15 ms: {dropped}).")
    return out_path
