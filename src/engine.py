"""Đánh giá theo cửa sổ, phát lại theo sự kiện thời gian thực và chọn mô hình trên Validation."""

from __future__ import annotations

from typing import Any

import numpy as np

from src.dataset import RunRecord, build_window_dataset, extract_window_features
from src.models import CollisionTreeModel, ThresholdBaseline


def evaluate_windows(model: Any, X: np.ndarray, y: np.ndarray) -> dict[str, Any]:
    """Tính các chỉ số phân loại trên từng cửa sổ trượt 100 ms."""
    if len(y) == 0:
        return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0, "confusion_matrix": [[0, 0], [0, 0]]}

    y_pred = model.predict(X)
    tn = int(np.sum((y == 0) & (y_pred == 0)))
    fp = int(np.sum((y == 0) & (y_pred == 1)))
    fn = int(np.sum((y == 1) & (y_pred == 0)))
    tp = int(np.sum((y == 1) & (y_pred == 1)))

    acc = (tp + tn) / max(1, len(y))
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    return {
        "accuracy": round(float(acc), 4),
        "precision": round(float(prec), 4),
        "recall": round(float(rec), 4),
        "f1": round(float(f1), 4),
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }


def predict_run_first_alarm(
    model: Any,
    run: RunRecord,
    window_size: int = 10,
    stride: int = 2,
) -> int | None:
    """Phát lại một lượt chạy theo thời gian thực và trả về mốc t_ms cảnh báo đầu tiên."""
    n = len(run.t_ms)
    if n < window_size:
        return None

    feats = []
    t_ends = []
    for end_idx in range(window_size - 1, n, stride):
        start_idx = end_idx - window_size + 1
        feats.append(
            extract_window_features(
                run.ax_g[start_idx : end_idx + 1],
                run.az_g[start_idx : end_idx + 1],
                run.gy_dps[start_idx : end_idx + 1],
            )
        )
        t_ends.append(int(run.t_ms[end_idx]))

    if not feats:
        return None

    X_run = np.vstack(feats)
    preds = model.predict(X_run)
    pos_indices = np.where(preds == 1)[0]
    if len(pos_indices) == 0:
        return None
    return t_ends[int(pos_indices[0])]


def evaluate_events(
    model: Any,
    runs: list[RunRecord],
    window_size: int = 10,
    stride: int = 2,
    detect_min_ms: int = 0,
    detect_max_ms: int = 150,
    target_hit_rate: float = 0.90,
    target_max_fa_rate: float = 0.10,
) -> dict[str, Any]:
    """
    Chấm điểm theo sự kiện (event-level) đúng chuẩn kế hoạch:
    - Lấy cảnh báo đầu tiên của mỗi lượt.
    - Nếu cảnh báo trước t_bumper: ghi nhận early_alarm (không tính là phát hiện đúng).
    - Nếu trong [0, 150] ms sau t_bumper: tính phát hiện đúng + lưu độ trễ.
    - Thống kê báo nhầm tách riêng cho normal, brake, bump.
    """
    total_collision = 0
    detected = 0
    early_alarms = 0
    missed_or_late = 0
    latencies_ms: list[int] = []

    non_collision_totals = {"normal": 0, "brake": 0, "bump": 0}
    false_alarms_by_scenario = {"normal": 0, "brake": 0, "bump": 0}

    for run in runs:
        t_detect = predict_run_first_alarm(model, run, window_size=window_size, stride=stride)

        if run.scenario == "collision":
            total_collision += 1
            t_bumper = run.first_bumper_ms()
            if t_bumper is None or t_detect is None:
                missed_or_late += 1
            elif t_detect < t_bumper:
                early_alarms += 1
            elif (t_bumper + detect_min_ms) <= t_detect <= (t_bumper + detect_max_ms):
                detected += 1
                latencies_ms.append(int(t_detect - t_bumper))
            else:
                missed_or_late += 1
        else:
            sc = run.scenario if run.scenario in non_collision_totals else "normal"
            non_collision_totals[sc] += 1
            if t_detect is not None:
                false_alarms_by_scenario[sc] += 1

    total_non_collision = sum(non_collision_totals.values())
    total_false_alarms = sum(false_alarms_by_scenario.values())

    hit_rate = detected / max(1, total_collision)
    fa_rate = total_false_alarms / max(1, total_non_collision)

    median_lat = float(np.median(latencies_ms)) if latencies_ms else None
    max_lat = int(np.max(latencies_ms)) if latencies_ms else None

    return {
        "collision_total": total_collision,
        "detected": detected,
        "early_alarms": early_alarms,
        "missed_or_late": missed_or_late,
        "hit_rate": round(float(hit_rate), 4),
        "non_collision_total": total_non_collision,
        "false_alarms_total": total_false_alarms,
        "false_alarm_rate": round(float(fa_rate), 4),
        "non_collision_totals": non_collision_totals,
        "false_alarms_by_scenario": false_alarms_by_scenario,
        "median_latency_ms": median_lat,
        "max_latency_ms": max_lat,
        "meets_plan_targets": bool(hit_rate >= target_hit_rate and fa_rate <= target_max_fa_rate),
    }


def select_best_models(
    train_runs: list[RunRecord],
    val_runs: list[RunRecord],
    config: dict[str, Any],
) -> dict[str, Any]:
    """Tìm ngưỡng đối chứng và siêu tham số Decision Tree tốt nhất trên tập Validation."""
    data_cfg = config["data"]
    model_cfg = config["model"]
    eval_cfg = config["eval"]

    win_size = int(data_cfg["window_size"])
    stride = int(data_cfg["stride"])
    post_ms = int(data_cfg["post_bumper_ms"])
    margin_ms = int(data_cfg["ambiguous_margin_ms"])

    X_train, y_train, _ = build_window_dataset(
        train_runs, window_size=win_size, stride=stride, detect_max_ms=post_ms, ambiguous_margin_ms=margin_ms
    )
    X_val, y_val, _ = build_window_dataset(
        val_runs, window_size=win_size, stride=stride, detect_max_ms=post_ms, ambiguous_margin_ms=margin_ms
    )

    # 1. Chọn ngưỡng giảm tốc dọc (peak_decel_x) trên tập Validation làm phương pháp đối chứng
    step = float(model_cfg.get("threshold_grid_step", 0.1))
    candidates = np.arange(0.6, 3.6, step)
    best_baseline = None
    best_base_score = (-1.0, -1.0, -999.0)
    best_base_val_events = None

    for th in candidates:
        cand = ThresholdBaseline(threshold=float(round(th, 2)))
        ev = evaluate_events(
            cand,
            val_runs,
            window_size=win_size,
            stride=stride,
            detect_min_ms=int(eval_cfg["detect_window_min_ms"]),
            detect_max_ms=int(eval_cfg["detect_window_max_ms"]),
        )
        score = (ev["hit_rate"], -ev["false_alarm_rate"], -ev["early_alarms"])
        if score > best_base_score:
            best_base_score = score
            best_baseline = cand
            best_base_val_events = ev

    # 2. Quét lưới Decision Tree: ưu tiên ít bỏ sót, rồi giảm báo nhầm, ưu tiên cây nông
    tree_grid = model_cfg["tree_grid"]
    best_tree = None
    best_tree_score = (-1.0, -1.0, -999, -999.0)
    best_tree_val_events = None
    sweep_history = []

    for depth in tree_grid["max_depth"]:
        for min_leaf in tree_grid["min_samples_leaf"]:
            tree = CollisionTreeModel(
                max_depth=int(depth),
                min_samples_leaf=int(min_leaf),
                class_weight=tree_grid.get("class_weight", "balanced"),
                random_state=int(model_cfg.get("seed", 42)),
            )
            tree.fit(X_train, y_train)
            ev = evaluate_events(
                tree,
                val_runs,
                window_size=win_size,
                stride=stride,
                detect_min_ms=int(eval_cfg["detect_window_min_ms"]),
                detect_max_ms=int(eval_cfg["detect_window_max_ms"]),
            )
            win_metrics = evaluate_windows(tree, X_val, y_val)

            sweep_history.append(
                {
                    "max_depth": int(depth),
                    "min_samples_leaf": int(min_leaf),
                    "val_hit_rate": ev["hit_rate"],
                    "val_false_alarm_rate": ev["false_alarm_rate"],
                    "val_early_alarms": ev["early_alarms"],
                    "val_window_f1": win_metrics["f1"],
                }
            )

            score = (ev["hit_rate"], -ev["false_alarm_rate"], -int(depth), win_metrics["f1"])
            if score > best_tree_score:
                best_tree_score = score
                best_tree = tree
                best_tree_val_events = ev

    return {
        "X_train": X_train,
        "y_train": y_train,
        "X_val": X_val,
        "y_val": y_val,
        "best_baseline": best_baseline,
        "best_base_val_events": best_base_val_events,
        "best_tree": best_tree,
        "best_tree_val_events": best_tree_val_events,
        "sweep_history": sweep_history,
    }
