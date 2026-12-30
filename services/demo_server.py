"""Integrated async HTTP + RFC 6455 WebSocket simulation server for KhanhChos Xiaozhi.

100% Python stdlib transport (asyncio + services.ws_protocol) integrated with
shared.state_machine.DeviceStateMachine, MockAdapter/RealAIAdapter, and static asset serving.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import mimetypes
import sys
import time
import uuid
from collections import deque
from contextlib import suppress
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlsplit

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.ai_adapter import MockAdapter, RealAIAdapter, probe_local_ai  # noqa: E402
from services.audio_fixtures import make_opus_frame, read_wav_rms_envelope  # noqa: E402
from services.ws_protocol import (  # noqa: E402
    BINARY_TYPE_OPUS,
    REQUIRED_XIAOZHI_HEADERS,
    WebSocketClosed,
    WebSocketConnection,
    WebSocketProtocolError,
    accept_websocket,
    pack_binary,
    read_http_headers,
    unpack_binary,
)
from shared.state_machine import DeviceStateMachine, boot_to_idle, load_protocol_schema  # noqa: E402

SIM_DIR = REPO_ROOT / "sim"
HARDWARE_DIR = REPO_ROOT / "hardware"
HARDWARE_GEN_DIR = HARDWARE_DIR / "generated"
MECHANICAL_EXPORTS_DIR = REPO_ROOT / "mechanical" / "exports"
SAMPLES_DIR = REPO_ROOT / "services" / "samples"
SIM_ASSETS_DIR = SIM_DIR / "assets"

mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("audio/wav", ".wav")
mimetypes.add_type("model/stl", ".stl")
mimetypes.add_type("model/obj", ".obj")


def _read_json_safe(path: Path) -> Optional[Any]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


class SessionContext:
    """Per-WebSocket robot session holding DeviceStateMachine, turn monotonicity, and fault state."""

    def __init__(
        self,
        server: "KhanhChosDemoServer",
        ws: WebSocketConnection,
        query: Dict[str, List[str]],
    ) -> None:
        self.server = server
        self.ws = ws
        self.query = query
        self.session_id = uuid.uuid4().hex[:12]
        self.created_at = time.monotonic()

        self.headers_received = {
            h: ws.get_header(h) for h in REQUIRED_XIAOZHI_HEADERS
        }
        self.missing_headers = [
            h for h, v in self.headers_received.items() if not v
        ]

        proto_hdr = ws.get_header("Protocol-Version") or query.get("protocol_version", ["1"])[0]
        try:
            pv = int(proto_hdr)
        except (TypeError, ValueError):
            pv = 1
        self.protocol_version = pv if pv in (1, 2, 3) else 1

        self.device_id = (ws.get_header("Device-Id") or query.get("device_id", [""])[0] or "").strip()
        self.client_id = (ws.get_header("Client-Id") or query.get("client_id", [""])[0] or "").strip()
        self.allow_multi = query.get("allow_multi", ["0"])[0] == "1"

        self.sm = DeviceStateMachine("unknown", schema=server.schema)
        self.turn_counter = 0
        self.active_turn_id = 0
        self._active_turn_aborted = False
        self.active_turn_task: Optional[asyncio.Task] = None
        self.hello_completed = False
        self.closed = False

        self.ai_mode = "mock"
        self.current_emotion = "idle"
        self.current_faces_02b = "IDLE"
        self.current_meme_02c = "HELLO"
        self.rx_audio_packets: deque[bytes] = deque(maxlen=500)

        self.faults: Dict[str, Any] = {
            "slow_ms": 0,
            "drop_mid_sentence": False,
            "no_amp": False,
            "camera_off": False,
            "hello_timeout": False,
        }
        q_fault = query.get("fault", [""])[0].strip()
        if q_fault in ("hello_timeout", "no_server_hello"):
            self.faults["hello_timeout"] = True
        elif q_fault in self.faults and isinstance(self.faults[q_fault], bool):
            self.faults[q_fault] = True

    def next_turn_id(self) -> int:
        self.turn_counter += 1
        self.active_turn_id = self.turn_counter
        self._active_turn_aborted = False
        self.server.last_turn_id = max(self.server.last_turn_id, self.active_turn_id)
        return self.active_turn_id

    def is_turn_alive(self, turn_id: int) -> bool:
        return (
            not self.closed
            and not self.ws.closed
            and turn_id == self.active_turn_id
            and not self._active_turn_aborted
        )

    async def safe_send_json(self, obj: dict, *, turn_id: Optional[int] = None) -> bool:
        if self.closed or self.ws.closed:
            return False
        if turn_id is not None and not self.is_turn_alive(turn_id):
            return False
        try:
            await self.ws.send_json(obj)
            return True
        except (WebSocketClosed, OSError):
            self.closed = True
            return False

    async def safe_send_bytes(self, data: bytes, *, turn_id: Optional[int] = None) -> bool:
        if self.closed or self.ws.closed:
            return False
        if turn_id is not None and not self.is_turn_alive(turn_id):
            return False
        try:
            await self.ws.send_bytes(data)
            return True
        except (WebSocketClosed, OSError):
            self.closed = True
            return False

    async def cancel_active_turn(self, reason: str = "abort") -> int:
        prev_tid = self.active_turn_id
        self._active_turn_aborted = True
        task = self.active_turn_task
        if task is not None and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self.active_turn_task = None
        return prev_tid

    async def shutdown(self, reason: str = "session_closed", code: int = 1000) -> None:
        if self.closed:
            return
        self.closed = True
        await self.cancel_active_turn(reason)
        await self.ws.close(code, reason)

    def _transition_and_record(self, target: str) -> bool:
        ok = self.sm.transition_to(target)
        if ok:
            self.server.last_state = target
        return ok

    def to_status_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "device_id": self.device_id,
            "client_id": self.client_id,
            "protocol_version": self.protocol_version,
            "state": self.sm.get_state(),
            "hello_completed": self.hello_completed,
            "active_turn_id": self.active_turn_id,
            "turn_counter": self.turn_counter,
            "emotion": self.current_emotion,
            "faces_02b": self.current_faces_02b,
            "meme_02c": self.current_meme_02c,
            "ai_mode": self.ai_mode,
            "faults": dict(self.faults),
        }

    async def _cancellable_sleep(self, sec: float, turn_id: int) -> bool:
        if sec <= 0:
            return self.is_turn_alive(turn_id)
        deadline = time.monotonic() + sec
        while True:
            if not self.is_turn_alive(turn_id):
                return False
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return True
            await asyncio.sleep(remaining)

    async def run_turn(
        self,
        turn_id: int,
        *,
        query_text: str,
        mode: Optional[str] = None,
        scene_id: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        is_vision: bool = False,
        pace_ms: int = 0,
    ) -> None:
        try:
            if not self.is_turn_alive(turn_id):
                return

            effective_mode = (mode or self.ai_mode or "mock").strip().lower()
            self.ai_mode = effective_mode

            # Transition to listening (idle -> listening, or speaking -> listening barge-in)
            cur = self.sm.get_state()
            if cur in ("unknown", "starting", "activating"):
                boot_to_idle(self.sm)
            if self.sm.get_state() == "connecting":
                self._transition_and_record("listening")
            elif self.sm.get_state() != "listening":
                self._transition_and_record("listening")

            if not await self.safe_send_json(
                {
                    "type": "system",
                    "state": "listening",
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            ):
                return

            # Emit STT transcript + UI thinking substate
            if not await self.safe_send_json(
                {
                    "type": "stt",
                    "text": query_text,
                    "ui_substate": "thinking",
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            ):
                return

            slow_ms = int(self.faults.get("slow_ms") or 0)
            if slow_ms > 0:
                if not await self._cancellable_sleep(slow_ms / 1000.0, turn_id):
                    return

            if is_vision and self.faults.get("camera_off"):
                await self.safe_send_json(
                    {
                        "type": "error",
                        "code": "CAMERA_OFF",
                        "message": "Camera OV2640 đang tắt (mô phỏng lỗi camera_off).",
                        "session_id": self.session_id,
                        "turn_id": turn_id,
                    },
                    turn_id=turn_id,
                )
                self._transition_and_record("idle")
                await self.safe_send_json(
                    {"type": "system", "state": "idle", "session_id": self.session_id, "turn_id": turn_id},
                    turn_id=turn_id,
                )
                return

            # Run AI adapter
            adapter = self.server.real_adapter if effective_mode == "real" else self.server.mock_adapter
            if is_vision:
                if effective_mode == "real":
                    result = await asyncio.to_thread(
                        adapter.describe_vision,
                        scene_id=scene_id,
                        image_bytes=image_bytes,
                        question=query_text,
                    )
                else:
                    result = adapter.describe_vision(
                        scene_id=scene_id,
                        image_bytes=image_bytes,
                        question=query_text,
                    )
            else:
                if effective_mode == "real":
                    result = await asyncio.to_thread(
                        adapter.process_text, query_text, scene_id=scene_id
                    )
                else:
                    result = adapter.process_text(query_text, scene_id=scene_id)

            if not self.is_turn_alive(turn_id):
                return

            if not result.ok:
                await self.safe_send_json(
                    {
                        "type": "error",
                        "code": result.error_code or "REAL_AI_UNAVAILABLE",
                        "message": result.error_message or "AI thật không khả dụng.",
                        "mode": result.mode,
                        "mode_label": result.mode_label,
                        "session_id": self.session_id,
                        "turn_id": turn_id,
                    },
                    turn_id=turn_id,
                )
                self._transition_and_record("idle")
                await self.safe_send_json(
                    {"type": "system", "state": "idle", "session_id": self.session_id, "turn_id": turn_id},
                    turn_id=turn_id,
                )
                return

            self.current_emotion = result.emotion
            self.current_faces_02b = result.faces_02b
            self.current_meme_02c = result.meme_02c
            self.server.last_emotion = result.emotion
            self.server.last_faces_02b = result.faces_02b
            self.server.last_meme_02c = result.meme_02c

            # Emit LLM emotion + reply
            if not await self.safe_send_json(
                {
                    "type": "llm",
                    "emotion": result.emotion,
                    "faces_02b": result.faces_02b,
                    "meme_02c": result.meme_02c,
                    "text": result.reply,
                    "mode": result.mode,
                    "mode_label": result.mode_label,
                    "case_id": result.case_id,
                    "scene_id": result.scene_id,
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            ):
                return

            # Transition listening -> speaking
            self._transition_and_record("speaking")
            if not await self.safe_send_json(
                {
                    "type": "system",
                    "state": "speaking",
                    "emotion": result.emotion,
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            ):
                return

            if not await self.safe_send_json(
                {
                    "type": "tts",
                    "state": "start",
                    "emotion": result.emotion,
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            ):
                return

            sentences = result.sentences or [result.reply]
            full_env = self.server.get_sample_rms_envelope(result.audio_sample)
            no_amp = bool(self.faults.get("no_amp"))
            drop_mid = bool(self.faults.get("drop_mid_sentence"))

            n_sent = len(sentences)
            chunk_len = max(2, len(full_env) // max(1, n_sent))

            for s_idx, sentence in enumerate(sentences):
                if not self.is_turn_alive(turn_id):
                    return

                if not await self.safe_send_json(
                    {
                        "type": "tts",
                        "state": "sentence_start",
                        "text": sentence,
                        "sentence_index": s_idx,
                        "sentence_count": n_sent,
                        "session_id": self.session_id,
                        "turn_id": turn_id,
                    },
                    turn_id=turn_id,
                ):
                    return

                s_env = [] if no_amp else full_env[s_idx * chunk_len : (s_idx + 1) * chunk_len]
                if not no_amp and not s_env:
                    s_env = [0.15, 0.22, 0.12]

                if not await self.safe_send_json(
                    {
                        "type": "audio_meta",
                        "turn_id": turn_id,
                        "sentence_index": s_idx,
                        "audio_url": f"/samples/{result.audio_sample}",
                        "sample_rate": 16000,
                        "frame_duration_ms": 60,
                        "rms_envelope": s_env,
                        "no_amp": no_amp,
                        "protocol_version": self.protocol_version,
                        "session_id": self.session_id,
                    },
                    turn_id=turn_id,
                ):
                    return

                # Stream binary Opus packets (2-4 packets per sentence for fast responsiveness)
                pkt_energies = [0.0, 0.0] if no_amp else (s_env[:4] or [0.18, 0.24])
                for f_idx, energy in enumerate(pkt_energies):
                    if not self.is_turn_alive(turn_id):
                        return
                    opus_pkt = make_opus_frame(s_idx * 16 + f_idx, energy)
                    framed = pack_binary(
                        self.protocol_version,
                        opus_pkt,
                        msg_type=BINARY_TYPE_OPUS,
                        timestamp=(s_idx * 240 + f_idx * 60),
                    )
                    if not await self.safe_send_bytes(framed, turn_id=turn_id):
                        return

                    if drop_mid and f_idx >= 1:
                        # Fault injection: abrupt transport drop mid-sentence without tts stop
                        self.closed = True
                        try:
                            self.ws._writer.close()
                        except Exception:
                            pass
                        return

                    if pace_ms > 0 or slow_ms > 0:
                        delay_s = max(pace_ms, slow_ms // max(2, len(pkt_energies))) / 1000.0
                        if not await self._cancellable_sleep(delay_s, turn_id):
                            return
                    else:
                        await asyncio.sleep(0)

                if not await self.safe_send_json(
                    {
                        "type": "tts",
                        "state": "sentence_end",
                        "text": sentence,
                        "sentence_index": s_idx,
                        "session_id": self.session_id,
                        "turn_id": turn_id,
                    },
                    turn_id=turn_id,
                ):
                    return

            if not await self.safe_send_json(
                {
                    "type": "tts",
                    "state": "stop",
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            ):
                return

            self._transition_and_record("idle")
            await self.safe_send_json(
                {
                    "type": "system",
                    "state": "idle",
                    "session_id": self.session_id,
                    "turn_id": turn_id,
                },
                turn_id=turn_id,
            )
        except asyncio.CancelledError:
            raise


class KhanhChosDemoServer:
    """Unified asyncio HTTP + WebSocket server for KhanhChos Xiaozhi Studio."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        hello_timeout_sec: float = 10.0,
    ) -> None:
        self.host = host
        self.requested_port = port
        self.port = port
        self.hello_timeout_sec = hello_timeout_sec
        self.started_at = time.monotonic()

        self.schema = load_protocol_schema()
        self.mock_adapter = MockAdapter()
        self.real_adapter = RealAIAdapter()

        self._server: Optional[asyncio.AbstractServer] = None
        self.sessions_by_id: Dict[str, SessionContext] = {}
        self.device_sessions: Dict[str, str] = {}

        self.last_state = "idle"
        self.last_emotion = "idle"
        self.last_faces_02b = "IDLE"
        self.last_meme_02c = "HELLO"
        self.last_turn_id = 0

        self._sample_env_cache: Dict[str, List[float]] = {}
        self._load_sample_envelopes()

    def _load_sample_envelopes(self) -> None:
        manifest = _read_json_safe(SAMPLES_DIR / "samples_manifest.json")
        if manifest:
            for item in manifest.get("audio_files", []):
                fname = item.get("filename")
                env = item.get("rms_envelope_60ms")
                if fname and isinstance(env, list):
                    self._sample_env_cache[fname] = [float(x) for x in env]

    def get_sample_rms_envelope(self, filename: str) -> List[float]:
        if filename in self._sample_env_cache:
            return self._sample_env_cache[filename]
        wav_path = SAMPLES_DIR / filename
        if wav_path.exists():
            try:
                _sr, _dur, env = read_wav_rms_envelope(wav_path)
                self._sample_env_cache[filename] = env
                return env
            except Exception:
                pass
        return [0.12, 0.24, 0.18, 0.08, 0.21, 0.14]

    async def start(self) -> int:
        self._server = await asyncio.start_server(
            self._handle_connection, self.host, self.requested_port
        )
        sock = self._server.sockets[0]
        self.port = int(sock.getsockname()[1])
        return self.port

    async def close(self) -> None:
        for sess in list(self.sessions_by_id.values()):
            await sess.shutdown("server_shutdown")
        self.sessions_by_id.clear()
        self.device_sessions.clear()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _register_device_session(self, session: SessionContext) -> None:
        self.sessions_by_id[session.session_id] = session
        if session.device_id and not session.allow_multi:
            prev_sid = self.device_sessions.get(session.device_id)
            if prev_sid and prev_sid != session.session_id:
                old_sess = self.sessions_by_id.pop(prev_sid, None)
                if old_sess is not None:
                    await old_sess.shutdown("duplicate_device_session", code=4001)
            self.device_sessions[session.device_id] = session.session_id

    def _unregister_session(self, session: SessionContext) -> None:
        self.sessions_by_id.pop(session.session_id, None)
        if session.device_id and self.device_sessions.get(session.device_id) == session.session_id:
            del self.device_sessions[session.device_id]

    async def _send_http_response(
        self,
        writer: asyncio.StreamWriter,
        status_code: int,
        reason: str,
        body: bytes,
        content_type: str = "application/json; charset=utf-8",
        extra_headers: Optional[Dict[str, str]] = None,
        head_only: bool = False,
    ) -> None:
        headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization",
            "Cache-Control": "no-store",
            "Connection": "close",
        }
        if extra_headers:
            headers.update(extra_headers)
        lines = [f"HTTP/1.1 {status_code} {reason}"]
        for k, v in headers.items():
            lines.append(f"{k}: {v}")
        lines.append("")
        lines.append("")
        writer.write("\r\n".join(lines).encode("ascii"))
        if not head_only and body:
            writer.write(body)
        await writer.drain()

    async def _send_json(
        self,
        writer: asyncio.StreamWriter,
        obj: Any,
        status_code: int = 200,
        reason: str = "OK",
        head_only: bool = False,
    ) -> None:
        body = json.dumps(obj, indent=2, ensure_ascii=False).encode("utf-8")
        await self._send_http_response(
            writer,
            status_code,
            reason,
            body,
            content_type="application/json; charset=utf-8",
            head_only=head_only,
        )

    def _safe_resolve_file(self, base_dir: Path, rel_path: str) -> Optional[Path]:
        if not base_dir.exists():
            return None
        cleaned = unquote(rel_path).lstrip("/")
        if "\x00" in cleaned:
            return None
        try:
            base_resolved = base_dir.resolve()
            candidate = (base_resolved / cleaned).resolve()
            if not candidate.is_relative_to(base_resolved):
                return None
            if candidate.is_file():
                return candidate
        except Exception:
            return None
        return None

    async def _serve_static(
        self,
        writer: asyncio.StreamWriter,
        base_dir: Path,
        rel_path: str,
        head_only: bool = False,
    ) -> bool:
        target = self._safe_resolve_file(base_dir, rel_path)
        if target is None:
            return False
        ctype, _ = mimetypes.guess_type(str(target))
        if not ctype:
            ctype = "application/octet-stream"
        elif ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype = f"{ctype}; charset=utf-8"
        data = target.read_bytes()
        await self._send_http_response(
            writer,
            200,
            "OK",
            data,
            content_type=ctype,
            extra_headers={"Cache-Control": "no-cache"},
            head_only=head_only,
        )
        return True

    async def _handle_http(
        self,
        method: str,
        target: str,
        headers: Dict[str, str],
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        parsed = urlsplit(target)
        path = parsed.path or "/"
        query = parse_qs(parsed.query, keep_blank_values=True)
        head_only = method.upper() == "HEAD"

        if method.upper() == "OPTIONS":
            await self._send_http_response(writer, 204, "No Content", b"", content_type="text/plain")
            return

        body_bytes = b""
        if method.upper() == "POST":
            cl_str = next((v for k, v in headers.items() if k.lower() == "content-length"), "0")
            try:
                content_len = min(8 * 1024 * 1024, max(0, int(cl_str)))
            except ValueError:
                content_len = 0
            if content_len > 0:
                body_bytes = await reader.readexactly(content_len)

        # --- REST API endpoints ---
        if path == "/api/health":
            await self._send_json(
                writer,
                {
                    "ok": True,
                    "service": "khanhchos-demo-server",
                    "host": self.host,
                    "port": self.port,
                    "schema_version": self.schema.get("schema_version"),
                    "xiaozhi_sha": self.schema.get("xiaozhi_sha"),
                    "active_ws_sessions": len(self.sessions_by_id),
                    "current_state": self.last_state,
                    "uptime_sec": round(time.monotonic() - self.started_at, 3),
                },
                head_only=head_only,
            )
            return

        if path == "/api/status":
            await self._send_json(
                writer,
                {
                    "ok": True,
                    "host": self.host,
                    "port": self.port,
                    "uptime_sec": round(time.monotonic() - self.started_at, 3),
                    "active_ws_sessions": len(self.sessions_by_id),
                    "sessions": [s.to_status_dict() for s in self.sessions_by_id.values()],
                    "last_state": self.last_state,
                    "last_emotion": self.last_emotion,
                    "last_faces_02b": self.last_faces_02b,
                    "last_meme_02c": self.last_meme_02c,
                    "last_turn_id": self.last_turn_id,
                    "protocol_schema": self.schema,
                },
                head_only=head_only,
            )
            return

        if path == "/api/hardware":
            pinmap = _read_json_safe(HARDWARE_DIR / "pinmap.json")
            generated_reports: Dict[str, Any] = {}
            generated_files: List[str] = []
            if HARDWARE_GEN_DIR.exists():
                for fp in sorted(HARDWARE_GEN_DIR.iterdir()):
                    if fp.is_file():
                        generated_files.append(fp.name)
                        if fp.suffix.lower() == ".json":
                            generated_reports[fp.stem] = _read_json_safe(fp)
            await self._send_json(
                writer,
                {
                    "ok": pinmap is not None,
                    "pinmap": pinmap,
                    "generated_available": HARDWARE_GEN_DIR.exists(),
                    "generated_files": generated_files,
                    "generated_reports": generated_reports,
                },
                head_only=head_only,
            )
            return

        if path == "/api/mechanical":
            reports: Dict[str, Any] = {}
            files: List[str] = []
            if MECHANICAL_EXPORTS_DIR.exists():
                for fp in sorted(MECHANICAL_EXPORTS_DIR.iterdir()):
                    if fp.is_file():
                        files.append(fp.name)
                        if fp.suffix.lower() == ".json":
                            reports[fp.stem] = _read_json_safe(fp)
            await self._send_json(
                writer,
                {
                    "ok": True,
                    "exports_available": MECHANICAL_EXPORTS_DIR.exists(),
                    "files": files,
                    "reports": reports,
                },
                head_only=head_only,
            )
            return

        if path == "/api/samples":
            samples_manifest = _read_json_safe(SAMPLES_DIR / "samples_manifest.json")
            memes_manifest = _read_json_safe(SIM_ASSETS_DIR / "memes_manifest.json")
            teddyy_presets = _read_json_safe(SIM_ASSETS_DIR / "teddyy_v3_presets.json")
            await self._send_json(
                writer,
                {
                    "ok": samples_manifest is not None,
                    "samples_manifest": samples_manifest,
                    "memes_manifest": memes_manifest,
                    "teddyy_v3_presets": teddyy_presets,
                },
                head_only=head_only,
            )
            return

        if path == "/api/ai/probe":
            probe_report = await asyncio.to_thread(probe_local_ai)
            await self._send_json(writer, probe_report, head_only=head_only)
            return

        if path == "/api/vision/describe":
            payload: Dict[str, Any] = {}
            if body_bytes:
                try:
                    payload = json.loads(body_bytes.decode("utf-8"))
                except Exception:
                    await self._send_json(
                        writer,
                        {"ok": False, "error": "Invalid JSON body"},
                        status_code=400,
                        reason="Bad Request",
                    )
                    return

            scene_id = payload.get("scene_id") or query.get("scene_id", [None])[0]
            question = payload.get("question") or query.get("question", ["Bạn thấy gì?"])[0]
            mode = (payload.get("mode") or query.get("mode", ["mock"])[0] or "mock").lower()
            img_b64 = payload.get("image_b64")
            image_bytes: Optional[bytes] = None
            if img_b64:
                if "," in img_b64 and img_b64.startswith("data:"):
                    img_b64 = img_b64.split(",", 1)[1]
                try:
                    image_bytes = base64.b64decode(img_b64)
                except Exception:
                    await self._send_json(
                        writer,
                        {"ok": False, "error": "Invalid base64 image_b64"},
                        status_code=400,
                        reason="Bad Request",
                    )
                    return

            if mode == "real":
                res = await asyncio.to_thread(
                    self.real_adapter.describe_vision,
                    scene_id=scene_id,
                    image_bytes=image_bytes,
                    question=question,
                )
            else:
                res = self.mock_adapter.describe_vision(
                    scene_id=scene_id,
                    image_bytes=image_bytes,
                    question=question,
                )
            status = 200 if res.ok else 503
            await self._send_json(
                writer,
                res.to_dict(),
                status_code=status,
                reason="OK" if res.ok else "Service Unavailable",
                head_only=head_only,
            )
            return

        # --- Static asset mounts ---
        if path.startswith("/samples/"):
            rel = path[len("/samples/") :]
            if await self._serve_static(writer, SAMPLES_DIR, rel, head_only=head_only):
                return
        elif path.startswith("/hardware/"):
            rel = path[len("/hardware/") :]
            if await self._serve_static(writer, HARDWARE_GEN_DIR, rel, head_only=head_only):
                return
        elif path.startswith("/mechanical/"):
            rel = path[len("/mechanical/") :]
            if await self._serve_static(writer, MECHANICAL_EXPORTS_DIR, rel, head_only=head_only):
                return
        else:
            if path == "/":
                for idx_name in ("index.html", "KhanhChos_Studio.html"):
                    if await self._serve_static(writer, SIM_DIR, idx_name, head_only=head_only):
                        return
                await self._send_json(
                    writer,
                    {
                        "ok": True,
                        "service": "KhanhChos Xiaozhi Demo Server",
                        "note": "sim/index.html or sim/KhanhChos_Studio.html not found yet; REST & WS endpoints are active.",
                        "endpoints": [
                            "/ws",
                            "/api/health",
                            "/api/status",
                            "/api/hardware",
                            "/api/mechanical",
                            "/api/samples",
                            "/api/ai/probe",
                            "/api/vision/describe",
                        ],
                    },
                    head_only=head_only,
                )
                return
            if await self._serve_static(writer, SIM_DIR, path.lstrip("/"), head_only=head_only):
                return

        await self._send_json(
            writer,
            {"ok": False, "error": f"Not found: {path}"},
            status_code=404,
            reason="Not Found",
            head_only=head_only,
        )

    async def _handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            method, target, _ver, headers = await read_http_headers(reader)
        except (EOFError, WebSocketProtocolError, ConnectionResetError, OSError):
            if not writer.is_closing():
                writer.close()
            return

        lower_hdr = {k.lower(): v for k, v in headers.items()}
        is_ws_upgrade = lower_hdr.get("upgrade", "").lower() == "websocket"

        if is_ws_upgrade:
            parsed = urlsplit(target)
            path = parsed.path or "/"
            query = parse_qs(parsed.query, keep_blank_values=True)
            if path not in ("/ws", "/"):
                await self._send_json(
                    writer,
                    {"ok": False, "error": f"WebSocket only supported on /ws, got {path}"},
                    status_code=404,
                    reason="Not Found",
                )
                writer.close()
                return

            if query.get("strict_headers", ["0"])[0] == "1":
                missing = [h for h in REQUIRED_XIAOZHI_HEADERS if not lower_hdr.get(h.lower())]
                if missing:
                    await self._send_json(
                        writer,
                        {"ok": False, "error": "Missing required Xiaozhi headers", "missing": missing},
                        status_code=401,
                        reason="Unauthorized",
                    )
                    writer.close()
                    return

            try:
                ws = await accept_websocket(reader, writer, method, target, headers)
            except WebSocketProtocolError as exc:
                await self._send_json(
                    writer,
                    {"ok": False, "error": str(exc)},
                    status_code=400,
                    reason="Bad Request",
                )
                writer.close()
                return

            await self._handle_ws_session(ws, query)
            return

        try:
            await self._handle_http(method, target, headers, reader, writer)
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError, OSError):
            pass
        finally:
            if not writer.is_closing():
                writer.close()
                with suppress(Exception):
                    await writer.wait_closed()

    async def _handle_ws_session(
        self, ws: WebSocketConnection, query: Dict[str, List[str]]
    ) -> None:
        session = SessionContext(self, ws, query)
        await self._register_device_session(session)

        ht_str = query.get("hello_timeout", [str(self.hello_timeout_sec)])[0]
        try:
            hello_timeout = max(0.05, float(ht_str))
        except ValueError:
            hello_timeout = self.hello_timeout_sec

        try:
            # Step 1: Enforce hello handshake within hello_timeout
            while not session.hello_completed and not session.closed:
                try:
                    raw_msg = await asyncio.wait_for(ws.recv(), timeout=hello_timeout)
                except asyncio.TimeoutError:
                    await session.safe_send_json(
                        {
                            "type": "error",
                            "code": "HELLO_TIMEOUT",
                            "message": f"Did not receive hello within {hello_timeout}s",
                            "session_id": session.session_id,
                        }
                    )
                    await session.shutdown("HELLO_TIMEOUT", code=4000)
                    return

                if isinstance(raw_msg, bytes):
                    await session.safe_send_json(
                        {
                            "type": "error",
                            "code": "HELLO_REQUIRED",
                            "message": "Send JSON hello before binary frames.",
                        }
                    )
                    continue

                try:
                    msg = json.loads(raw_msg)
                except json.JSONDecodeError:
                    await session.safe_send_json(
                        {"type": "error", "code": "INVALID_JSON", "message": "Malformed JSON"}
                    )
                    continue

                mtype = msg.get("type")
                if mtype == "sim_fault":
                    self._apply_fault(session, msg)
                    await session.safe_send_json(
                        {
                            "type": "system",
                            "command": "sim_fault_ack",
                            "faults": dict(session.faults),
                        }
                    )
                    continue

                if mtype != "hello":
                    await session.safe_send_json(
                        {
                            "type": "error",
                            "code": "HELLO_REQUIRED",
                            "message": f"Expected hello first, got {mtype!r}",
                        }
                    )
                    continue

                # Negotiate protocol & device identity
                if not session.device_id and msg.get("device_id"):
                    session.device_id = str(msg["device_id"]).strip()
                    await self._register_device_session(session)

                req_proto = msg.get("protocol_version") or msg.get("binary_version")
                if req_proto in (1, 2, 3):
                    session.protocol_version = int(req_proto)

                if session.faults.get("hello_timeout"):
                    # Intentionally withhold server hello response so client detects hello timeout
                    await asyncio.sleep(hello_timeout + 1.0)
                    return

                boot_to_idle(session.sm)
                self.last_state = session.sm.get_state()
                session.hello_completed = True

                await session.safe_send_json(
                    {
                        "type": "hello",
                        "session_id": session.session_id,
                        "transport": "websocket",
                        "version": 1,
                        "protocol_version": session.protocol_version,
                        "state": session.sm.get_state(),
                        "turn_id": session.active_turn_id,
                        "device_id": session.device_id,
                        "client_id": session.client_id,
                        "headers_received": session.headers_received,
                        "missing_headers": session.missing_headers,
                        "audio_params": {
                            "format": "opus",
                            "sample_rate": 24000,
                            "channels": 1,
                            "frame_duration": 60,
                        },
                    }
                )

            # Step 2: Main session message loop
            while not session.closed and not ws.closed:
                raw_msg = await ws.recv()
                if isinstance(raw_msg, bytes):
                    try:
                        bframe = unpack_binary(session.protocol_version, raw_msg)
                        session.rx_audio_packets.append(bframe.payload)
                    except ValueError as exc:
                        await session.safe_send_json(
                            {"type": "error", "code": "BAD_BINARY_FRAME", "message": str(exc)}
                        )
                    continue

                try:
                    msg = json.loads(raw_msg)
                except json.JSONDecodeError:
                    await session.safe_send_json(
                        {"type": "error", "code": "INVALID_JSON", "message": "Malformed JSON"}
                    )
                    continue

                await self._dispatch_ws_message(session, msg)

        except WebSocketClosed:
            pass
        finally:
            await session.shutdown("ws_disconnected")
            self._unregister_session(session)

    def _apply_fault(self, session: SessionContext, msg: dict) -> None:
        fault = str(msg.get("fault", "")).strip()
        val = msg.get("value")
        if fault == "clear":
            session.faults = {
                "slow_ms": 0,
                "drop_mid_sentence": False,
                "no_amp": False,
                "camera_off": False,
                "hello_timeout": False,
            }
        elif fault == "slow_ms":
            session.faults["slow_ms"] = max(0, int(val if val is not None else 400))
        elif fault in ("drop_mid_sentence", "no_amp", "camera_off", "hello_timeout"):
            session.faults[fault] = True if val is None else bool(val)

    async def _dispatch_ws_message(self, session: SessionContext, msg: dict) -> None:
        mtype = msg.get("type")

        if mtype == "sim_fault":
            self._apply_fault(session, msg)
            await session.safe_send_json(
                {
                    "type": "system",
                    "command": "sim_fault_ack",
                    "session_id": session.session_id,
                    "faults": dict(session.faults),
                }
            )
            return

        if mtype == "abort":
            prev_tid = await session.cancel_active_turn("client_abort")
            cur_state = session.sm.get_state()
            if cur_state in ("speaking", "listening", "connecting"):
                session._transition_and_record("idle")
            await session.safe_send_json(
                {
                    "type": "tts",
                    "state": "stop",
                    "aborted": True,
                    "reason": msg.get("reason", "user_abort"),
                    "session_id": session.session_id,
                    "turn_id": prev_tid,
                }
            )
            await session.safe_send_json(
                {
                    "type": "system",
                    "command": "abort_ack",
                    "state": session.sm.get_state(),
                    "session_id": session.session_id,
                    "turn_id": prev_tid,
                }
            )
            return

        if mtype == "pc_text_query":
            text = str(msg.get("text", "")).strip()
            if not text:
                await session.safe_send_json(
                    {"type": "error", "code": "EMPTY_QUERY", "message": "pc_text_query requires non-empty text"}
                )
                return
            await session.cancel_active_turn("superseded_by_new_query")
            tid = session.next_turn_id()
            pace_ms = int(msg.get("pace_ms", 0) or 0)
            session.active_turn_task = asyncio.create_task(
                session.run_turn(
                    tid,
                    query_text=text,
                    mode=msg.get("mode"),
                    scene_id=msg.get("scene_id"),
                    is_vision=False,
                    pace_ms=pace_ms,
                )
            )
            return

        if mtype == "vision_request":
            scene_id = msg.get("scene_id") or "plant_window"
            question = str(msg.get("question") or "Bạn thấy gì?").strip()
            img_bytes: Optional[bytes] = None
            if msg.get("image_b64"):
                b64 = str(msg["image_b64"])
                if "," in b64 and b64.startswith("data:"):
                    b64 = b64.split(",", 1)[1]
                img_bytes = base64.b64decode(b64)
            await session.cancel_active_turn("superseded_by_vision")
            tid = session.next_turn_id()
            session.active_turn_task = asyncio.create_task(
                session.run_turn(
                    tid,
                    query_text=question,
                    mode=msg.get("mode"),
                    scene_id=scene_id,
                    image_bytes=img_bytes,
                    is_vision=True,
                    pace_ms=int(msg.get("pace_ms", 0) or 0),
                )
            )
            return

        if mtype == "listen":
            lstate = str(msg.get("state", "")).lower()
            if lstate == "start":
                await session.cancel_active_turn("barge_in_listen_start")
                session.rx_audio_packets.clear()
                session._transition_and_record("listening")
                await session.safe_send_json(
                    {
                        "type": "system",
                        "state": "listening",
                        "mode": msg.get("mode", "auto"),
                        "session_id": session.session_id,
                    }
                )
            elif lstate in ("detect", "stop"):
                text = str(msg.get("text") or "").strip()
                if not text:
                    # Deterministic sample fallback when simulated mic audio stops without explicit transcript
                    hint = str(msg.get("sample_hint") or "").lower()
                    if "ban_thay" in hint:
                        text = "Bạn thấy gì?"
                    elif "di_ngu" in hint:
                        text = "Đi ngủ"
                    elif "thuc_day" in hint:
                        text = "Thức dậy"
                    else:
                        text = "Xin chào"
                await session.cancel_active_turn(f"listen_{lstate}")
                tid = session.next_turn_id()
                session.active_turn_task = asyncio.create_task(
                    session.run_turn(
                        tid,
                        query_text=text,
                        mode=msg.get("mode"),
                        scene_id=msg.get("scene_id"),
                        pace_ms=int(msg.get("pace_ms", 0) or 0),
                    )
                )
            else:
                await session.safe_send_json(
                    {"type": "error", "code": "UNKNOWN_LISTEN_STATE", "message": f"Unknown listen.state={lstate!r}"}
                )
            return

        if mtype == "mcp":
            rpc = msg.get("payload") if isinstance(msg.get("payload"), dict) else msg
            rpc_id = rpc.get("id")
            method = str(rpc.get("method", "")).strip()
            result_obj: Any
            if method == "ping":
                result_obj = {"pong": True, "ts_monotonic": round(time.monotonic(), 4)}
            elif method in ("get_state", "device/get_state"):
                result_obj = session.to_status_dict()
            elif method == "initialize":
                result_obj = {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "khanhchos-xiaozhi-sim", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                }
            elif method == "tools/list":
                result_obj = {
                    "tools": [
                        {"name": "device.get_state", "description": "Get Xiaozhi DeviceStateMachine state"},
                        {"name": "self.camera.take_photo", "description": "Capture simulated OV2640 frame"},
                    ]
                }
            else:
                await session.safe_send_json(
                    {
                        "type": "mcp",
                        "payload": {
                            "jsonrpc": "2.0",
                            "id": rpc_id,
                            "error": {"code": -32601, "message": f"Method not found: {method}"},
                        },
                    }
                )
                return

            await session.safe_send_json(
                {
                    "type": "mcp",
                    "payload": {
                        "jsonrpc": "2.0",
                        "id": rpc_id,
                        "result": result_obj,
                    },
                }
            )
            return

        await session.safe_send_json(
            {
                "type": "error",
                "code": "UNKNOWN_MESSAGE_TYPE",
                "message": f"Unsupported message type: {mtype!r}",
            }
        )


async def run_server(host: str, port: int, hello_timeout: float) -> None:
    srv = KhanhChosDemoServer(host=host, port=port, hello_timeout_sec=hello_timeout)
    bound_port = await srv.start()
    print(f"READY http://{host}:{bound_port}", flush=True)
    try:
        while True:
            await asyncio.sleep(3600)
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        await srv.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="KhanhChos Xiaozhi simulation HTTP + WebSocket server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765, help="Port to bind (0 for ephemeral)")
    parser.add_argument("--hello-timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    try:
        asyncio.run(run_server(args.host, args.port, args.hello_timeout))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
