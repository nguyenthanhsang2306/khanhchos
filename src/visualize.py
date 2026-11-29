"""Trực quan hóa tín hiệu 4 tình huống, phân bố đặc trưng và ma trận nhầm lẫn."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from src.dataset import RunRecord
from src.utils import ensure_dir


def plot_sample_runs(runs: list[RunRecord], save_path: str | Path) -> Path:
    """Vẽ 4 đồ thị mẫu tương ứng 4 tình huống: normal, brake, bump, collision."""
    p = Path(save_path)
    ensure_dir(p.parent)

    scenarios = ["normal", "brake", "bump", "collision"]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharex=False)
    axes_flat = axes.flatten()

    for ax_plot, sc in zip(axes_flat, scenarios):
        match = next((r for r in runs if r.scenario == sc), None)
        if match is None:
            ax_plot.set_title(f"{sc} (không có dữ liệu)")
            continue

        t_s = match.t_ms / 1000.0
        ax_plot.plot(t_s, match.ax_g, label="ax (g)", linewidth=1.4)
        ax_plot.plot(t_s, match.az_g, label="az (g)", linewidth=1.2, alpha=0.85)
        ax_plot.plot(t_s, match.gy_dps / 100.0, label="gy / 100 (dps)", linewidth=1.1, linestyle="--")

        t_bump = match.first_bumper_ms()
        t_brk = match.first_brake_ms()
        if t_bump is not None:
            ax_plot.axvline(t_bump / 1000.0, color="red", linestyle=":", linewidth=1.6, label="bumper")
        if t_brk is not None:
            ax_plot.axvline(t_brk / 1000.0, color="purple", linestyle="-.", linewidth=1.3, label="brake_cmd")

        ax_plot.set_title(f"Tinh huong: {sc} ({match.run_id})")
        ax_plot.set_xlabel("Thoi gian (s)")
        ax_plot.set_ylabel("Gia tri")
        ax_plot.grid(True, alpha=0.3)
        ax_plot.legend(fontsize=8, loc="upper right")

    fig.suptitle("Dang song IMU 100 Hz theo 4 tinh huong", fontsize=13)
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def plot_feature_distributions(
    X: np.ndarray,
    meta: list[dict[str, Any]],
    feature_names: list[str],
    save_path: str | Path,
) -> Path:
    """Vẽ biểu đồ boxplot phân bố 4 đặc trưng trên 4 tình huống để kiểm tra khả năng tách lớp."""
    p = Path(save_path)
    ensure_dir(p.parent)

    scenarios = ["normal", "brake", "bump", "collision"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    axes_flat = axes.flatten()

    for f_idx, (ax_plot, fname) in enumerate(zip(axes_flat, feature_names)):
        grouped = []
        for sc in scenarios:
            vals = [float(X[i, f_idx]) for i, m in enumerate(meta) if m["scenario"] == sc]
            grouped.append(vals if vals else [0.0])

        ax_plot.boxplot(grouped, tick_labels=scenarios)
        ax_plot.set_title(f"Dac trung: {fname}")
        ax_plot.grid(True, axis="y", alpha=0.3)

    fig.suptitle("Phan bo 4 dac trung cua so 100 ms theo tinh huong", fontsize=13)
    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p


def plot_confusion_matrix(
    cm: list[list[int]],
    save_path: str | Path,
    title: str = "Ma tran nham lan (cua so 100 ms - Tap Test)",
) -> Path:
    """Vẽ ma trận nhầm lẫn 2x2 lưu thành ảnh PNG."""
    p = Path(save_path)
    ensure_dir(p.parent)

    arr = np.asarray(cm, dtype=int)
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    im = ax.imshow(arr, cmap="Blues")
    fig.colorbar(im, ax=ax)

    labels = ["Khong va cham (0)", "Va cham (1)"]
    ax.set_xticks([0, 1], labels=labels)
    ax.set_yticks([0, 1], labels=labels)
    ax.set_xlabel("Du doan")
    ax.set_ylabel("Nhan thuc te")
    ax.set_title(title)

    thresh = arr.max() / 2.0 if arr.size else 0
    for i in range(2):
        for j in range(2):
            color = "white" if arr[i, j] > thresh else "black"
            ax.text(j, i, f"{arr[i, j]}", ha="center", va="center", color=color, fontsize=13, fontweight="bold")

    fig.tight_layout()
    fig.savefig(p, dpi=150)
    plt.close(fig)
    return p
