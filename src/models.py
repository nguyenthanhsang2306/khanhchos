"""Các mô hình phát hiện va chạm: Baseline ngưỡng, Cây quyết định (+ fallback NumPy) và khung CNN1D+GRU."""

from __future__ import annotations

from typing import Any

import numpy as np

try:
    from sklearn.tree import DecisionTreeClassifier as SklearnDecisionTree

    HAS_SKLEARN = True
except ImportError:
    SklearnDecisionTree = None
    HAS_SKLEARN = False


class ThresholdBaseline:
    """Phương pháp đối chứng đơn giản: phân loại va chạm bằng 1 ngưỡng trên peak_decel_x."""

    def __init__(self, threshold: float = 1.5, feature_index: int = 0) -> None:
        self.threshold = float(threshold)
        self.feature_index = int(feature_index)

    def predict(self, X: np.ndarray) -> np.ndarray:
        return (X[:, self.feature_index] >= self.threshold).astype(np.int64)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "ThresholdBaseline",
            "threshold": self.threshold,
            "feature_index": self.feature_index,
        }


class NumpyDecisionTree:
    """Cây quyết định CART nhị phân thuần NumPy (dùng khi máy chưa cài scikit-learn)."""

    def __init__(
        self,
        max_depth: int = 3,
        min_samples_leaf: int = 5,
        class_weight: str | None = "balanced",
    ) -> None:
        self.max_depth = int(max_depth)
        self.min_samples_leaf = int(min_samples_leaf)
        self.class_weight = class_weight
        self.nodes: list[dict[str, Any]] = []

    def fit(self, X: np.ndarray, y: np.ndarray) -> "NumpyDecisionTree":
        n_samples = len(y)
        if self.class_weight == "balanced":
            n_pos = max(1, int(np.sum(y == 1)))
            n_neg = max(1, int(np.sum(y == 0)))
            w0 = n_samples / (2.0 * n_neg)
            w1 = n_samples / (2.0 * n_pos)
            weights = np.where(y == 1, w1, w0)
        else:
            weights = np.ones(n_samples, dtype=np.float64)

        self.nodes = []
        self._build_node(X, y, weights, depth=0)
        return self

    def _weighted_gini(self, w_pos: float, w_neg: float) -> float:
        total = w_pos + w_neg
        if total <= 0.0:
            return 0.0
        p1 = w_pos / total
        p0 = w_neg / total
        return 1.0 - (p0 * p0 + p1 * p1)

    def _build_node(
        self,
        X: np.ndarray,
        y: np.ndarray,
        weights: np.ndarray,
        depth: int,
    ) -> int:
        node_idx = len(self.nodes)
        w_pos = float(np.sum(weights[y == 1]))
        w_neg = float(np.sum(weights[y == 0]))
        pred_class = 1 if w_pos >= w_neg else 0

        # Điều kiện dừng thành nút lá
        if (
            depth >= self.max_depth
            or len(y) < 2 * self.min_samples_leaf
            or np.all(y == y[0])
        ):
            self.nodes.append(
                {"feature": -1, "threshold": 0.0, "left": -1, "right": -1, "value": pred_class}
            )
            return node_idx

        best_gain = 0.0
        best_feat = -1
        best_thresh = 0.0
        parent_gini = self._weighted_gini(w_pos, w_neg)
        total_w = w_pos + w_neg

        n_features = X.shape[1]
        for f_idx in range(n_features):
            col = X[:, f_idx]
            order = np.argsort(col)
            col_sorted = col[order]
            y_sorted = y[order]
            w_sorted = weights[order]

            w_pos_cum = np.cumsum(np.where(y_sorted == 1, w_sorted, 0.0))
            w_neg_cum = np.cumsum(np.where(y_sorted == 0, w_sorted, 0.0))

            for i in range(self.min_samples_leaf - 1, len(y) - self.min_samples_leaf):
                if col_sorted[i] == col_sorted[i + 1]:
                    continue
                lw_pos = float(w_pos_cum[i])
                lw_neg = float(w_neg_cum[i])
                rw_pos = w_pos - lw_pos
                rw_neg = w_neg - lw_neg

                lw = lw_pos + lw_neg
                rw = rw_pos + rw_neg
                if lw <= 0.0 or rw <= 0.0:
                    continue

                gini_split = (lw / total_w) * self._weighted_gini(lw_pos, lw_neg) + (
                    rw / total_w
                ) * self._weighted_gini(rw_pos, rw_neg)
                gain = parent_gini - gini_split

                if gain > best_gain + 1e-12:
                    best_gain = gain
                    best_feat = f_idx
                    best_thresh = 0.5 * float(col_sorted[i] + col_sorted[i + 1])

        if best_feat == -1:
            self.nodes.append(
                {"feature": -1, "threshold": 0.0, "left": -1, "right": -1, "value": pred_class}
            )
            return node_idx

        # Giữ chỗ trước cho nút hiện tại rồi đệ quy tạo hai nhánh con
        self.nodes.append({})
        left_mask = X[:, best_feat] <= best_thresh
        right_mask = ~left_mask

        left_idx = self._build_node(X[left_mask], y[left_mask], weights[left_mask], depth + 1)
        right_idx = self._build_node(X[right_mask], y[right_mask], weights[right_mask], depth + 1)

        self.nodes[node_idx] = {
            "feature": int(best_feat),
            "threshold": float(best_thresh),
            "left": int(left_idx),
            "right": int(right_idx),
            "value": int(pred_class),
        }
        return node_idx

    def predict(self, X: np.ndarray) -> np.ndarray:
        preds = np.zeros(len(X), dtype=np.int64)
        for i, row in enumerate(X):
            idx = 0
            while self.nodes[idx]["feature"] != -1:
                feat = self.nodes[idx]["feature"]
                thresh = self.nodes[idx]["threshold"]
                idx = self.nodes[idx]["left"] if row[feat] <= thresh else self.nodes[idx]["right"]
            preds[i] = self.nodes[idx]["value"]
        return preds


class CollisionTreeModel:
    """Lớp bọc thống nhất cho DecisionTreeClassifier (scikit-learn hoặc NumPy fallback)."""

    def __init__(
        self,
        max_depth: int = 3,
        min_samples_leaf: int = 5,
        class_weight: str | None = "balanced",
        random_state: int = 42,
    ) -> None:
        self.max_depth = int(max_depth)
        self.min_samples_leaf = int(min_samples_leaf)
        self.class_weight = class_weight
        self.random_state = int(random_state)
        self.backend = "sklearn" if HAS_SKLEARN else "numpy_cart"
        self.nodes: list[dict[str, Any]] = []
        self._clf: Any = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "CollisionTreeModel":
        if HAS_SKLEARN and SklearnDecisionTree is not None:
            self._clf = SklearnDecisionTree(
                max_depth=self.max_depth,
                min_samples_leaf=self.min_samples_leaf,
                class_weight=self.class_weight,
                random_state=self.random_state,
            )
            self._clf.fit(X, y)
            self.backend = "sklearn"
            self.nodes = self._extract_sklearn_nodes()
        else:
            np_tree = NumpyDecisionTree(
                max_depth=self.max_depth,
                min_samples_leaf=self.min_samples_leaf,
                class_weight=self.class_weight,
            )
            np_tree.fit(X, y)
            self._clf = np_tree
            self.backend = "numpy_cart"
            self.nodes = np_tree.nodes
        return self

    def _extract_sklearn_nodes(self) -> list[dict[str, Any]]:
        tree = self._clf.tree_
        nodes: list[dict[str, Any]] = []
        for i in range(tree.node_count):
            feat = int(tree.feature[i])
            left = int(tree.children_left[i])
            right = int(tree.children_right[i])
            val = int(np.argmax(tree.value[i, 0]))
            nodes.append(
                {
                    "feature": -1 if feat < 0 else feat,
                    "threshold": float(tree.threshold[i]) if feat >= 0 else 0.0,
                    "left": left,
                    "right": right,
                    "value": val,
                }
            )
        return nodes

    def export_nodes(self) -> list[dict[str, Any]]:
        return self.nodes

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.nodes:
            preds = np.zeros(len(X), dtype=np.int64)
            for i, row in enumerate(X):
                idx = 0
                while self.nodes[idx]["feature"] != -1:
                    feat = self.nodes[idx]["feature"]
                    thresh = self.nodes[idx]["threshold"]
                    idx = (
                        self.nodes[idx]["left"]
                        if row[feat] <= thresh
                        else self.nodes[idx]["right"]
                    )
                preds[i] = self.nodes[idx]["value"]
            return preds
        return self._clf.predict(X)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "CollisionTreeModel",
            "backend": self.backend,
            "max_depth": self.max_depth,
            "min_samples_leaf": self.min_samples_leaf,
            "class_weight": self.class_weight,
            "nodes": self.nodes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CollisionTreeModel":
        model = cls(
            max_depth=data["max_depth"],
            min_samples_leaf=data["min_samples_leaf"],
            class_weight=data.get("class_weight", "balanced"),
        )
        model.backend = data.get("backend", "json")
        model.nodes = data["nodes"]
        return model


# Khung mở rộng cho P8 (CNN 1D + GRU chạy trên máy tính với PyTorch)
try:
    import torch
    import torch.nn as nn

    class CNN1DGRUModel(nn.Module):
        """Kiến trúc mở rộng 6 kênh IMU -> Conv1D -> GRU cho giai đoạn P8."""

        def __init__(self, in_channels: int = 6, hidden_size: int = 32, num_classes: int = 2) -> None:
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv1d(in_channels, 16, kernel_size=3, padding=1),
                nn.ReLU(),
                nn.Conv1d(16, 32, kernel_size=3, padding=1),
                nn.ReLU(),
            )
            self.gru = nn.GRU(32, hidden_size, batch_first=True)
            self.fc = nn.Linear(hidden_size, num_classes)

        def forward(self, x: "torch.Tensor") -> "torch.Tensor":
            # x: (batch, seq_len, 6)
            z = self.conv(x.transpose(1, 2)).transpose(1, 2)
            out, _ = self.gru(z)
            return self.fc(out[:, -1, :])

except ImportError:
    CNN1DGRUModel = None  # PyTorch là tùy chọn cho P8
