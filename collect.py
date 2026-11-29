"""Thu thập một lượt CSV 100 Hz từ Arduino UNO R3 qua Serial."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.serial_logger import record_run
from src.utils import load_config


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ghi dữ liệu CSV từ Arduino UNO R3")
    parser.add_argument("--config", type=str, default="configs/default.yaml")
    parser.add_argument("--port", type=str, default=None, help="Cổng COM (mặc định lấy từ config)")
    parser.add_argument("--session", type=int, required=True, help="Số thứ tự buổi đo (1..6)")
    parser.add_argument("--run", type=int, required=True, help="Số thứ tự lượt đo trong buổi")
    parser.add_argument(
        "--scenario",
        type=str,
        required=True,
        choices=["normal", "brake", "bump", "collision"],
        help="Nhãn tình huống của lượt đo",
    )
    parser.add_argument("--speed", type=str, default="low1", help="Mức tốc độ (ví dụ low1, low2)")
    parser.add_argument("--duration", type=float, default=5.0, help="Thời lượng ghi (giây)")
    parser.add_argument("--notes", type=str, default="", help="Ghi chú mặt sàn / vật cản")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)
    port = args.port or cfg["serial"]["port"]
    baud = int(cfg["serial"]["baudrate"])
    data_dir = Path(cfg["data"]["data_dir"])
    out_csv = data_dir / f"session_{args.session:02d}_run_{args.run:02d}_{args.scenario}.csv"

    record_run(
        port=port,
        baudrate=baud,
        out_csv=out_csv,
        duration_s=args.duration,
        session_id=args.session,
        run_idx=args.run,
        scenario=args.scenario,
        speed_level=args.speed,
        notes=args.notes,
    )


if __name__ == "__main__":
    main()
