"""Xuất Decision Tree đã huấn luyện thành header C++ (if/else) chạy trên Arduino UNO R3."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from src.models import CollisionTreeModel
from src.utils import ensure_dir


def _emit_node_code(
    nodes: list[dict[str, Any]],
    node_idx: int,
    feature_names: list[str],
    indent: int = 1,
) -> list[str]:
    """Đệ quy sinh mã C++ if/else từ danh sách nút cây."""
    pad = "  " * indent
    node = nodes[node_idx]
    feat = int(node["feature"])
    if feat < 0:
        val = int(node["value"])
        label_comment = "va cham" if val == 1 else "khong va cham"
        return [f"{pad}return {val}; // {label_comment}"]

    fname = feature_names[feat]
    thresh = float(node["threshold"])
    lines = [f"{pad}if (f.{fname} <= {thresh:.6f}f) {{"]
    lines.extend(_emit_node_code(nodes, int(node["left"]), feature_names, indent + 1))
    lines.append(f"{pad}}} else {{")
    lines.extend(_emit_node_code(nodes, int(node["right"]), feature_names, indent + 1))
    lines.append(f"{pad}}}")
    return lines


def export_tree_to_c_header(
    tree_model: CollisionTreeModel,
    feature_names: list[str],
    out_path: str | Path,
    test_vectors: tuple[np.ndarray, np.ndarray] | None = None,
) -> Path:
    """
    Xuất cây quyết định ra file collision_tree.h tương thích Arduino UNO R3 (2 KB SRAM):
    - Bộ đệm 10 mẫu × 6 kênh × int16_t = 120 byte.
    - Công thức 4 đặc trưng giống hệt src/dataset.py.
    """
    p = Path(out_path)
    ensure_dir(p.parent)

    nodes = tree_model.export_nodes()
    tree_lines = _emit_node_code(nodes, 0, feature_names, indent=1)

    vec_comments = ["/* Vector doi chieu Python <-> UNO R3 (peak_decel_x, peak_az_dev, range_ax, peak_abs_gy -> pred):"]
    if test_vectors is not None and len(test_vectors[0]) > 0:
        X_vec, y_pred_vec = test_vectors
        for i in range(min(5, len(X_vec))):
            row = X_vec[i]
            vec_comments.append(
                f" *   #{i+1}: {{{row[0]:.4f}f, {row[1]:.4f}f, {row[2]:.4f}f, {row[3]:.4f}f}} -> {int(y_pred_vec[i])}"
            )
    vec_comments.append(" */")

    content_lines = [
        "#ifndef COLLISION_TREE_H",
        "#define COLLISION_TREE_H",
        "",
        "#include <stdint.h>",
        "#include <math.h>",
        "",
        f"// Tu dong sinh tu CollisionTreeModel (backend={tree_model.backend}, max_depth={tree_model.max_depth}, min_samples_leaf={tree_model.min_samples_leaf})",
        "",
        "struct ImuFeatures {",
        "  float peak_decel_x;",
        "  float peak_az_dev;",
        "  float range_ax;",
        "  float peak_abs_gy;",
        "};",
        "",
        "// Bo dem vong 10 mau x 6 kenh x 2 byte = 120 byte (ax, ay, az, gx, gy, gz)",
        "static inline ImuFeatures extract_imu_features(",
        "    const int16_t buf[][6],",
        "    int count,",
        "    float acc_lsb_per_g,",
        "    float gyro_lsb_per_dps) {",
        "  ImuFeatures feat = {0.0f, 0.0f, 0.0f, 0.0f};",
        "  if (count <= 0) {",
        "    return feat;",
        "  }",
        "  float min_ax = 1e6f;",
        "  float max_ax = -1e6f;",
        "  float max_az_dev = 0.0f;",
        "  float max_abs_gy = 0.0f;",
        "",
        "  for (int i = 0; i < count; ++i) {",
        "    float ax_g = (float)buf[i][0] / acc_lsb_per_g;",
        "    float az_g = (float)buf[i][2] / acc_lsb_per_g;",
        "    float gy_dps = (float)buf[i][4] / gyro_lsb_per_dps;",
        "",
        "    if (ax_g < min_ax) min_ax = ax_g;",
        "    if (ax_g > max_ax) max_ax = ax_g;",
        "",
        "    float az_dev = fabsf(az_g - 1.0f);",
        "    if (az_dev > max_az_dev) max_az_dev = az_dev;",
        "",
        "    float abs_gy = fabsf(gy_dps);",
        "    if (abs_gy > max_abs_gy) max_abs_gy = abs_gy;",
        "  }",
        "",
        "  feat.peak_decel_x = -min_ax;",
        "  feat.peak_az_dev  = max_az_dev;",
        "  feat.range_ax     = max_ax - min_ax;",
        "  feat.peak_abs_gy  = max_abs_gy;",
        "  return feat;",
        "}",
        "",
        "static inline uint8_t predict_collision(const ImuFeatures& f) {",
    ]
    content_lines.extend(tree_lines)
    content_lines.append("}")
    content_lines.append("")
    content_lines.extend(vec_comments)
    content_lines.append("")
    content_lines.append("#endif // COLLISION_TREE_H")
    content_lines.append("")

    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(content_lines))

    return p
