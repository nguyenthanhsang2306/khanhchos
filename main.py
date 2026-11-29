"""Điểm chạy chính của pipeline nghiên cứu: sanity check -> train/val -> test -> xuất collision_tree.h."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from src.dataset import build_window_dataset, load_runs, split_runs_by_session
from src.engine import evaluate_events, evaluate_windows, select_best_models
from src.export_arduino import export_tree_to_c_header
from src.sanity_check import run_all_sanity_checks
from src.utils import ensure_dir, generate_synthetic_dataset, load_config, save_json, set_seed
from src.visualize import plot_confusion_matrix, plot_feature_distributions, plot_sample_runs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pipeline nghiên cứu phát hiện va chạm Arduino UNO R3")
    parser.add_argument("--config", type=str, default="configs/default.yaml", help="Đường dẫn file cấu hình YAML")
    parser.add_argument(
        "--mode",
        type=str,
        default="demo-synthetic",
        choices=["demo-synthetic", "sanity", "train", "export"],
        help="Chế độ chạy pipeline",
    )
    return parser.parse_args()


def _print_event_summary(title: str, ev: dict) -> None:
    print(f"\n--- {title} ---")
    print(
        f"  Phat hien va cham: {ev['detected']}/{ev['collision_total']} "
        f"({ev['hit_rate']*100:.1f}%) | Bao som (< bumper): {ev['early_alarms']} | Bo sot/tre: {ev['missed_or_late']}"
    )
    print(
        f"  Bao nham tong: {ev['false_alarms_total']}/{ev['non_collision_total']} "
        f"({ev['false_alarm_rate']*100:.1f}%) | Chi tiet: {ev['false_alarms_by_scenario']} / {ev['non_collision_totals']}"
    )
    print(f"  Do tre phat hien (ms): median={ev['median_latency_ms']}, max={ev['max_latency_ms']}")
    print(f"  Dat chi tieu ke hoach (>=90% hit, <=10% FA): {'DAT' if ev['meets_plan_targets'] else 'CHUA DAT'}")


def main() -> None:
    args = parse_args()
    cfg = load_config(args.config)
    seed = int(cfg["model"]["seed"])
    set_seed(seed)

    data_cfg = cfg["data"]
    out_cfg = cfg["output"]
    eval_cfg = cfg["eval"]

    if args.mode == "demo-synthetic":
        data_dir = generate_synthetic_dataset(data_cfg["synthetic_dir"], seed=seed)
        print(f"=== Che do DEMO-SYNTHETIC | Du lieu mo phong 240 luot tai: {data_dir} ===")
    else:
        data_dir = Path(data_cfg["data_dir"])
        print(f"=== Che do {args.mode.upper()} | Doc du lieu that tai: {data_dir} ===")

    runs = load_runs(data_dir)
    train_runs, val_runs, test_runs = split_runs_by_session(
        runs,
        data_cfg["train_sessions"],
        data_cfg["val_sessions"],
        data_cfg["test_sessions"],
    )

    win_size = int(data_cfg["window_size"])
    stride = int(data_cfg["stride"])
    post_ms = int(data_cfg["post_bumper_ms"])
    margin_ms = int(data_cfg["ambiguous_margin_ms"])

    X_train, y_train, _ = build_window_dataset(
        train_runs, window_size=win_size, stride=stride, detect_max_ms=post_ms, ambiguous_margin_ms=margin_ms
    )

    sanity_results = run_all_sanity_checks(
        train_runs,
        val_runs,
        test_runs,
        X_train,
        data_cfg["feature_names"],
        expected_hz=int(data_cfg["sample_rate_hz"]),
    )

    fig_dir = ensure_dir(out_cfg["figure_dir"])
    plot_sample_runs(runs, fig_dir / "sample_runs.png")

    if args.mode == "sanity":
        save_json(sanity_results, Path(out_cfg["log_dir"]) / "sanity_check.json")
        return

    # Huấn luyện & chọn mô hình trên Validation
    sel = select_best_models(train_runs, val_runs, cfg)
    best_baseline = sel["best_baseline"]
    best_tree = sel["best_tree"]

    print(f"\n=== CHON MO HINH TREN VALIDATION (backend={best_tree.backend}) ===")
    print(f"  Baseline nguong peak_decel_x >= {best_baseline.threshold:.2f} g")
    print(f"  DecisionTree tot nhat: max_depth={best_tree.max_depth}, min_samples_leaf={best_tree.min_samples_leaf}")

    # Đánh giá đúng 1 lần trên tập Test
    X_test, y_test, meta_test = build_window_dataset(
        test_runs, window_size=win_size, stride=stride, detect_max_ms=post_ms, ambiguous_margin_ms=margin_ms
    )

    base_test_win = evaluate_windows(best_baseline, X_test, y_test)
    tree_test_win = evaluate_windows(best_tree, X_test, y_test)

    base_test_ev = evaluate_events(
        best_baseline,
        test_runs,
        window_size=win_size,
        stride=stride,
        detect_min_ms=int(eval_cfg["detect_window_min_ms"]),
        detect_max_ms=int(eval_cfg["detect_window_max_ms"]),
        target_hit_rate=float(eval_cfg["target_hit_rate"]),
        target_max_fa_rate=float(eval_cfg["target_max_false_alarm_rate"]),
    )
    tree_test_ev = evaluate_events(
        best_tree,
        test_runs,
        window_size=win_size,
        stride=stride,
        detect_min_ms=int(eval_cfg["detect_window_min_ms"]),
        detect_max_ms=int(eval_cfg["detect_window_max_ms"]),
        target_hit_rate=float(eval_cfg["target_hit_rate"]),
        target_max_fa_rate=float(eval_cfg["target_max_false_alarm_rate"]),
    )

    print("\n================ KET QUA TREN TAP TEST (80 LUOT) ================")
    print(f"  [Window-level] Baseline F1={base_test_win['f1']:.4f} | DecisionTree F1={tree_test_win['f1']:.4f}")
    _print_event_summary("Baseline nguong gia toc X", base_test_ev)
    _print_event_summary("Decision Tree (da chon)", tree_test_ev)

    # Lưu mô hình, log kết quả và xuất header C++ cho Arduino UNO R3
    model_dir = ensure_dir(out_cfg["model_dir"])
    save_json(best_tree.to_dict(), model_dir / "best_tree.json")

    pos_idx = np.where(y_test == 1)[0][:3]
    neg_idx = np.where(y_test == 0)[0][:2]
    sample_idx = np.concatenate([pos_idx, neg_idx]) if len(X_test) > 0 else np.array([], dtype=int)
    vec_pair = (X_test[sample_idx], best_tree.predict(X_test[sample_idx])) if len(sample_idx) > 0 else None

    header_path = export_tree_to_c_header(
        best_tree,
        data_cfg["feature_names"],
        out_cfg["arduino_header"],
        test_vectors=vec_pair,
    )

    plot_feature_distributions(X_test, meta_test, data_cfg["feature_names"], fig_dir / "feature_distributions.png")
    plot_confusion_matrix(tree_test_win["confusion_matrix"], fig_dir / "confusion_matrix.png")

    report = {
        "mode": args.mode,
        "sanity_checks": sanity_results,
        "validation_sweep": sel["sweep_history"],
        "baseline": {
            "params": best_baseline.to_dict(),
            "val_events": sel["best_base_val_events"],
            "test_windows": base_test_win,
            "test_events": base_test_ev,
        },
        "decision_tree": {
            "params": {
                "backend": best_tree.backend,
                "max_depth": best_tree.max_depth,
                "min_samples_leaf": best_tree.min_samples_leaf,
            },
            "val_events": sel["best_tree_val_events"],
            "test_windows": tree_test_win,
            "test_events": tree_test_ev,
        },
        "arduino_header": str(header_path),
    }
    log_path = Path(out_cfg["log_dir"]) / "results.json"
    save_json(report, log_path)

    print(f"\nDa xuat C header UNO R3: {header_path}")
    print(f"Da luu bao cao JSON:    {log_path}")
    print(f"Da luu bieu do PNG tai: {fig_dir}")


if __name__ == "__main__":
    main()
