"""Phát lại (replay) 1 lượt CSV theo đúng cơ chế cửa sổ trượt 20 ms trên Arduino UNO R3."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.dataset import extract_window_features, load_single_run_csv
from src.models import CollisionTreeModel
from src.utils import load_config, load_json, save_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phát lại và suy luận 1 lượt đo CSV")
    parser.add_argument("--csv", type=str, required=True, help="Đường dẫn tới file CSV lượt đo")
    parser.add_argument("--model", type=str, default="outputs/models/best_tree.json", help="Đường dẫn best_tree.json")
    parser.add_argument("--config", type=str, default="configs/default.yaml", help="Đường dẫn cấu hình YAML")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)
    data_cfg = cfg["data"]
    win_size = int(data_cfg["window_size"])
    stride = int(data_cfg["stride"])

    run = load_single_run_csv(args.csv)
    model = CollisionTreeModel.from_dict(load_json(args.model))

    t_bumper = run.first_bumper_ms()
    first_detect_ms = None
    detect_features = None

    for end_idx in range(win_size - 1, len(run.t_ms), stride):
        start_idx = end_idx - win_size + 1
        feat = extract_window_features(
            run.ax_g[start_idx : end_idx + 1],
            run.az_g[start_idx : end_idx + 1],
            run.gy_dps[start_idx : end_idx + 1],
        )
        pred = int(model.predict(feat.reshape(1, -1))[0])
        if pred == 1:
            first_detect_ms = int(run.t_ms[end_idx])
            detect_features = [round(float(v), 4) for v in feat]
            break

    latency_ms = (first_detect_ms - t_bumper) if (first_detect_ms is not None and t_bumper is not None) else None

    print("=== KET QUA PHAT LAI (REPLAY) ===")
    print(f"  File:           {run.filename}")
    print(f"  Tinh huong:     {run.scenario}")
    print(f"  Moc can bumper: {t_bumper} ms")
    print(f"  Canh bao dau:   {first_detect_ms} ms")
    print(f"  Do tre:         {latency_ms} ms")
    print(f"  Dac trung luc bat: {detect_features}")

    summary = {
        "filename": run.filename,
        "scenario": run.scenario,
        "t_bumper_ms": t_bumper,
        "first_detect_ms": first_detect_ms,
        "latency_ms": latency_ms,
        "detect_features": detect_features,
    }
    out_path = Path(cfg["output"]["log_dir"]) / f"replay_{Path(args.csv).stem}.json"
    save_json(summary, out_path)
    print(f"  Da luu tom tat: {out_path}")


if __name__ == "__main__":
    main()
