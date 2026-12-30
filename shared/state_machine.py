"""Exact Python mirror of Xiaozhi DeviceStateMachine (SHA e954b6b3)."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple


SCHEMA_PATH = Path(__file__).resolve().parent / "protocol_schema.json"


def load_protocol_schema(path: Path = SCHEMA_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class DeviceStateMachine:
    """Thread-safe state machine matching main/device_state_machine.cc."""

    def __init__(self, initial_state: str = "unknown", schema: Optional[dict] = None) -> None:
        data = schema or load_protocol_schema()
        self.states: List[str] = list(data["device_states"])
        self.transitions: Dict[str, set[str]] = {
            k: set(v) for k, v in data["transitions"].items()
        }
        if initial_state not in self.states:
            raise ValueError(f"Unknown initial state: {initial_state}")
        self._state = initial_state
        self._lock = threading.Lock()
        self._listeners: List[Tuple[int, Callable[[str, str], None]]] = []
        self._next_id = 1

    def get_state(self) -> str:
        with self._lock:
            return self._state

    @classmethod
    def get_state_name(cls, state: str, schema: Optional[dict] = None) -> str:
        data = schema or load_protocol_schema()
        return state if state in data["device_states"] else "invalid_state"

    def can_transition_to(self, target: str) -> bool:
        with self._lock:
            return self._is_valid(self._state, target)

    def _is_valid(self, src: str, dst: str) -> bool:
        if dst not in self.transitions:
            return False
        if src == dst:
            return True
        return dst in self.transitions.get(src, set())

    def transition_to(self, new_state: str) -> bool:
        callbacks: List[Callable[[str, str], None]] = []
        with self._lock:
            old_state = self._state
            if old_state == new_state:
                return True
            if not self._is_valid(old_state, new_state):
                return False
            self._state = new_state
            callbacks = [cb for _, cb in self._listeners]
        for cb in callbacks:
            cb(old_state, new_state)
        return True

    def add_state_change_listener(self, cb: Callable[[str, str], None]) -> int:
        with self._lock:
            lid = self._next_id
            self._next_id += 1
            self._listeners.append((lid, cb))
            return lid

    def remove_state_change_listener(self, listener_id: int) -> None:
        with self._lock:
            self._listeners = [(i, cb) for i, cb in self._listeners if i != listener_id]

    def reset_for_test(self, state: str = "idle") -> None:
        if state not in self.states:
            raise ValueError(f"Unknown state: {state}")
        with self._lock:
            self._state = state


def boot_to_idle(sm: Optional[DeviceStateMachine] = None) -> DeviceStateMachine:
    machine = sm or DeviceStateMachine("unknown")
    for s in ("starting", "activating", "idle"):
        if not machine.transition_to(s):
            raise RuntimeError(f"Failed startup transition to {s}")
    return machine
