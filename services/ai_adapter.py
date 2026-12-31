"""Offline MockAdapter, RealAIAdapter, and honest local PC AI capability probe.

Rules:
- Never downloads AI model weights.
- Never calls paid cloud APIs without explicit local config.
- Never disguises deterministic mock rules as real AI.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import importlib.metadata
import importlib.util
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SERVICES_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = REPO_ROOT / "shared" / "protocol_schema.json"
GOLDEN_CASES_PATH = REPO_ROOT / "shared" / "golden_io_cases.json"
SAMPLES_MANIFEST_PATH = SERVICES_DIR / "samples" / "samples_manifest.json"
EXAMPLE_CONFIG_PATH = SERVICES_DIR / "ai_config.example.json"
LOCAL_CONFIG_PATH = SERVICES_DIR / "ai_config.local.json"


class RealAIUnavailableError(RuntimeError):
    """Raised when RealAIAdapter is requested but no configured local AI backend is reachable."""

    def __init__(self, message: str, code: str = "REAL_AI_UNAVAILABLE", details: Optional[dict] = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or {}


@dataclass
class AdapterResult:
    """Unified output from MockAdapter or RealAIAdapter."""

    ok: bool
    mode: str                 # "mock" | "real"
    mode_label: str           # "Mô phỏng (Offline)" | "AI thật (Adapter)"
    input_text: str
    reply: str
    sentences: List[str]
    emotion: str
    faces_02b: str
    meme_02c: str
    audio_sample: str
    scene_id: Optional[str] = None
    case_id: Optional[str] = None
    latency_ms: float = 0.0
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)
    stt_source: str = "mock_rule"
    llm_source: str = "mock_rule"
    tts_source: str = "mock_sample"

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "mode": self.mode,
            "mode_label": self.mode_label,
            "input_text": self.input_text,
            "reply": self.reply,
            "sentences": self.sentences,
            "emotion": self.emotion,
            "faces_02b": self.faces_02b,
            "meme_02c": self.meme_02c,
            "audio_sample": self.audio_sample,
            "scene_id": self.scene_id,
            "case_id": self.case_id,
            "latency_ms": round(self.latency_ms, 2),
            "error_code": self.error_code,
            "error_message": self.error_message,
            "meta": self.meta,
            "stt_source": self.stt_source,
            "llm_source": self.llm_source,
            "tts_source": self.tts_source,
        }


def normalize_vi(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics for resilient deterministic matching."""
    s = (text or "").strip().lower()
    s = s.replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", s)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip()


def split_sentences(text: str) -> List[str]:
    """Split Vietnamese reply into natural TTS sentences while preserving punctuation."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    sentences = [p.strip() for p in parts if p.strip()]
    return sentences if sentences else [cleaned]


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _emotion_lookup_map() -> Dict[str, dict]:
    schema = _load_json(SCHEMA_PATH)
    mapping: Dict[str, dict] = {}
    for item in schema.get("emotions", []):
        mapping[item["id"]] = item
        for alias in item.get("xiaozhi_aliases", []):
            mapping.setdefault(alias, item)
    return mapping


def _get_memory_status_windows() -> Tuple[Optional[int], Optional[int]]:
    """Query physical RAM via Windows GlobalMemoryStatusEx without third-party deps."""
    if os.name != "nt":
        return None, None

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    if not ok:
        return None, None
    total_mb = int(stat.ullTotalPhys // (1024 * 1024))
    avail_mb = int(stat.ullAvailPhys // (1024 * 1024))
    return total_mb, avail_mb


def load_ai_config(override: Optional[dict] = None) -> dict:
    """Merge example config, optional gitignored ai_config.local.json, env vars, and overrides."""
    cfg = _load_json(EXAMPLE_CONFIG_PATH)
    if LOCAL_CONFIG_PATH.exists():
        local_cfg = _load_json(LOCAL_CONFIG_PATH)
        for k, v in local_cfg.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v

    llm = cfg.setdefault("llm", {})
    stt = cfg.setdefault("stt", {})
    tts = cfg.setdefault("tts", {})

    env_map = {
        "KHANHCHOS_AI_PROVIDER": (llm, "provider"),
        "KHANHCHOS_OLLAMA_URL": (llm, "ollama_url"),
        "KHANHCHOS_OPENAI_BASE_URL": (llm, "openai_base_url"),
        "KHANHCHOS_LLM_MODEL": (llm, "model"),
        "KHANHCHOS_VISION_MODEL": (llm, "vision_model"),
        "KHANHCHOS_STT_BACKEND": (stt, "backend"),
        "KHANHCHOS_STT_MODEL_PATH": (stt, "model_path"),
        "KHANHCHOS_TTS_BACKEND": (tts, "backend"),
        "KHANHCHOS_PIPER_MODEL_PATH": (tts, "piper_model_path"),
    }
    for env_key, (section, field_name) in env_map.items():
        val = os.environ.get(env_key)
        if val:
            section[field_name] = val

    if override:
        for k, v in override.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def _is_local_or_lan_url(url: str) -> bool:
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme or "").lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(ip.is_loopback or ip.is_private or ip.is_link_local)


class _RedirectBlockedError(urllib.error.URLError):
    """Raised when an HTTP redirect violates local/LAN or same-origin inference policy."""


def _normalized_origin(url: str) -> Tuple[str, str, int]:
    p = urllib.parse.urlsplit(url)
    scheme = (p.scheme or "").lower()
    host = (p.hostname or "").lower()
    port = p.port or (443 if scheme == "https" else 80)
    return scheme, host, port


class _SafeInferenceRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Prevent HTTP redirects from leaving origin/local policy or leaking Authorization."""

    def __init__(self, initial_url: str, allow_external: bool) -> None:
        self._orig_origin = _normalized_origin(initial_url)
        self._allow_external = allow_external

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        dest_origin = _normalized_origin(resolved)
        if dest_origin[0] not in ("http", "https"):
            raise _RedirectBlockedError(f"Blocked non-HTTP redirect to {resolved}")
        if not self._allow_external and not _is_local_or_lan_url(resolved):
            raise _RedirectBlockedError(
                f"Blocked external redirect from {self._orig_origin[1]} to {resolved}"
            )
        if dest_origin != self._orig_origin:
            raise _RedirectBlockedError(
                f"Blocked cross-origin inference redirect {self._orig_origin} -> {dest_origin} ({resolved})"
            )
        nxt_req = super().redirect_request(req, fp, code, msg, headers, resolved)
        if nxt_req is not None and dest_origin != self._orig_origin:
            nxt_req.remove_header("Authorization")
        return nxt_req


def _urlopen_direct(req_or_url: Any, url_str: str, timeout: float, *, allow_external: bool = False):
    """Bypass HTTP(S)_PROXY env vars for local/LAN addresses and block unsafe inference redirects."""
    handlers: List[urllib.request.BaseHandler] = [_SafeInferenceRedirectHandler(url_str, allow_external)]
    if _is_local_or_lan_url(url_str):
        handlers.insert(0, urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    return opener.open(req_or_url, timeout=timeout)


class MockAdapter:
    """Deterministic offline Vietnamese assistant + vision simulator backed by golden_io_cases.json."""

    mode = "mock"
    mode_label = "Mô phỏng (Offline)"

    SCENE_DESCRIPTIONS: Dict[str, dict] = {
        "plant_window": {
            "reply": "Mình đang nhìn thấy một chậu cây xanh đặt trên bàn gỗ cạnh cửa sổ có ánh nắng ấm áp.",
            "emotion": "curious",
            "faces_02b": "CURIOUS",
            "meme_02c": "JUDGE",
            "audio_sample": "tts_reply_curious.wav",
        },
        "esp32_bench": {
            "reply": "Mình đang thấy bo mạch ESP32-S3-CAM N16R8 đấu dây sang màn hình TFT ST7789 trên bàn thí nghiệm.",
            "emotion": "curious",
            "faces_02b": "CURIOUS",
            "meme_02c": "JUDGE",
            "audio_sample": "tts_reply_curious.wav",
        },
        "st7789_screen": {
            "reply": "Mình thấy màn hình ST7789 240x240 đang hiển thị khuôn mặt Teddyy màu xanh cyan rất sắc nét.",
            "emotion": "joy",
            "faces_02b": "HAPPY",
            "meme_02c": "CUTE",
            "audio_sample": "tts_reply_joy.wav",
        },
    }

    def __init__(self) -> None:
        self.golden_cases = _load_json(GOLDEN_CASES_PATH).get("intent_cases", [])
        self.samples_manifest = _load_json(SAMPLES_MANIFEST_PATH)

    def _scene_hash_lookup(self, image_bytes: bytes) -> Optional[str]:
        sha = hashlib.sha256(image_bytes).hexdigest()
        for sc in self.samples_manifest.get("scenes", []):
            if sc.get("sha256") == sha:
                return sc.get("scene_id")
        return None

    def describe_vision(
        self,
        *,
        scene_id: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        question: str = "Bạn thấy gì?",
    ) -> AdapterResult:
        t0 = time.perf_counter()
        resolved_scene = scene_id
        if not resolved_scene and image_bytes:
            resolved_scene = self._scene_hash_lookup(image_bytes)

        if resolved_scene and resolved_scene in self.SCENE_DESCRIPTIONS:
            sc = self.SCENE_DESCRIPTIONS[resolved_scene]
            reply = sc["reply"]
            emotion = sc["emotion"]
            faces = sc["faces_02b"]
            meme = sc["meme_02c"]
            audio = sc["audio_sample"]
        elif image_bytes:
            # Summarize uploaded image deterministically without claiming VLM object detection
            try:
                img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                w, h = img.size
                small = img.resize((16, 16))
                pixels = list(small.getdata())
                r_avg = sum(p[0] for p in pixels) // len(pixels)
                g_avg = sum(p[1] for p in pixels) // len(pixels)
                b_avg = sum(p[2] for p in pixels) // len(pixels)
                reply = (
                    f"Đây là phân tích cơ bản offline cho ảnh kích thước {w}x{h} px "
                    f"(màu trung bình RGB {r_avg},{g_avg},{b_avg}). Để nhận diện ngữ nghĩa chi tiết, hãy bật AI thật (Adapter)."
                )
            except Exception:
                reply = "Không đọc được dữ liệu ảnh gửi lên ở chế độ mô phỏng offline."
            resolved_scene = resolved_scene or "custom_upload"
            emotion = "curious"
            faces = "CURIOUS"
            meme = "JUDGE"
            audio = "tts_reply_curious.wav"
        else:
            resolved_scene = "plant_window"
            sc = self.SCENE_DESCRIPTIONS[resolved_scene]
            reply = sc["reply"]
            emotion = sc["emotion"]
            faces = sc["faces_02b"]
            meme = sc["meme_02c"]
            audio = sc["audio_sample"]

        dt_ms = (time.perf_counter() - t0) * 1000.0
        return AdapterResult(
            ok=True,
            mode=self.mode,
            mode_label=self.mode_label,
            input_text=question,
            reply=reply,
            sentences=split_sentences(reply),
            emotion=emotion,
            faces_02b=faces,
            meme_02c=meme,
            audio_sample=audio,
            scene_id=resolved_scene,
            case_id="vision_ban_thay_gi",
            latency_ms=dt_ms,
        )

    def process_text(
        self,
        text: str,
        *,
        scene_id: Optional[str] = None,
    ) -> AdapterResult:
        t0 = time.perf_counter()
        norm = normalize_vi(text)

        # 1. Greeting ("Xin chào") -> golden case greeting_xin_chao
        if any(k in norm for k in ("xin chao", "chao ban", "chao teddy", "hello", "hi ")) or norm in ("chao", "hi"):
            reply = (
                "Chào Sang! Mình là Teddyy Xiaozhi đang chạy ở chế độ mô phỏng offline. "
                "Mình sẵn sàng hỗ trợ bạn ngay!"
            )
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="joy",
                faces_02b="HAPPY",
                meme_02c="HELLO",
                audio_sample="tts_reply_joy.wav",
                case_id="greeting_xin_chao",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # 2. Vision ("Bạn thấy gì?") -> golden case vision_ban_thay_gi
        if any(k in norm for k in ("ban thay gi", "thay gi", "nhin thay gi", "nhin gi", "camera", "quan sat", "xem anh")):
            return self.describe_vision(scene_id=scene_id or "plant_window", question=text)

        # 3. Sleep ("Đi ngủ") -> golden case sleep_di_ngu
        if any(k in norm for k in ("di ngu", "chuc ngu ngon", "chop mat", "tam nghi")) or norm in ("ngu", "sleep"):
            reply = (
                "Được rồi, mình đi chợp mắt một chút đây. "
                "Khi nào cần bạn chỉ cần gọi mình thức dậy nhé!"
            )
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="sleep",
                faces_02b="SLEEP",
                meme_02c="SLEEP",
                audio_sample="tts_reply_sleep.wav",
                case_id="sleep_di_ngu",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # 4. Wake ("Thức dậy") -> golden case wake_thuc_day
        if any(k in norm for k in ("thuc day", "day di", "bat dau lam viec", "wake up")) or norm in ("day", "wake"):
            reply = (
                "Mình dậy rồi đây! Màn hình và giọng nói đã sẵn sàng đồng hành cùng bạn."
            )
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="joy",
                faces_02b="HAPPY",
                meme_02c="CUTE",
                audio_sample="tts_reply_joy.wav",
                case_id="wake_thuc_day",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # 5. Sad empathy ("Hôm nay hơi buồn và mệt") -> golden case sad_empathy
        if any(k in norm for k in ("buon", "met moi", "hoi met", "chan nan", "ap luc", "stress")) or " met" in f" {norm}":
            reply = (
                "Nghe có vẻ bạn đã trải qua một ngày khá vất vả. "
                "Đừng lo lắng quá nhé, mình luôn ở đây với bạn."
            )
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="sad",
                faces_02b="SAD",
                meme_02c="SLEEP",
                audio_sample="tts_reply_sad.wav",
                case_id="sad_empathy",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # Optional extra emotion keywords for interactive Studio testing
        if any(k in norm for k in ("yeu quy", "cam on", "dang yeu", "thuong")):
            reply = "Cảm ơn bạn nhiều lắm! Mình cũng rất thích được trò chuyện cùng bạn."
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="love",
                faces_02b="LOVE",
                meme_02c="CUTE",
                audio_sample="tts_reply_joy.wav",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if any(k in norm for k in ("ngac nhien", "bat ngo", "wow", "tuyet voi")):
            reply = "Ồ, thật bất ngờ luôn đó! Nghe thú vị quá đi mất."
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="wow",
                faces_02b="WOW",
                meme_02c="BEP",
                audio_sample="tts_reply_joy.wav",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if any(k in norm for k in ("nhay mat", "wink", "ngau", "chad")):
            reply = "Nháy mắt một cái cho lên tinh thần nè! Nhìn mình ngầu chưa?"
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="wink",
                faces_02b="WINK",
                meme_02c="CHAD",
                audio_sample="tts_reply_joy.wav",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if any(k in norm for k in ("tuc gian", "noi cau", "buc minh", "angry")):
            reply = "Hừm, mình đang hơi nhíu mày suy nghĩ một chút đây. Bình tĩnh xử lý từng bước nhé!"
            return AdapterResult(
                ok=True,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply=reply,
                sentences=split_sentences(reply),
                emotion="angry",
                faces_02b="THINK",
                meme_02c="ANGRY",
                audio_sample="tts_reply_sad.wav",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # 6. Unknown fallback -> golden case unknown_fallback
        reply = (
            f"Đây là câu mẫu mô phỏng offline cho yêu cầu '{text}'. "
            "Để trò chuyện tự do với mô hình ngôn ngữ lớn, bạn có thể chuyển sang AI thật (Adapter)."
        )
        return AdapterResult(
            ok=True,
            mode=self.mode,
            mode_label=self.mode_label,
            input_text=text,
            reply=reply,
            sentences=split_sentences(reply),
            emotion="curious",
            faces_02b="CURIOUS",
            meme_02c="CHILL",
            audio_sample="tts_reply_curious.wav",
            case_id="unknown_fallback",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )


class RealAIAdapter:
    """Adapter for genuine local/LAN AI backends (Ollama, OpenAI-compatible, faster-whisper, piper).

    Never downloads weights and never fakes deterministic rules as real AI.
    """

    mode = "real"
    mode_label = "AI thật (Adapter)"

    def __init__(self, config: Optional[dict] = None) -> None:
        self.config = load_ai_config(config)
        self._emotions = _emotion_lookup_map()

    def _infer_emotion(self, reply: str) -> Tuple[str, str, str, str]:
        norm = normalize_vi(reply)
        if any(k in norm for k in ("xin chao", "vui", "tuyet", "san sang", "chao ")):
            return "joy", "HAPPY", "CUTE", "tts_reply_joy.wav"
        if any(k in norm for k in ("buon", "chia buon", "rat tiec", "met")):
            return "sad", "SAD", "SLEEP", "tts_reply_sad.wav"
        if any(k in norm for k in ("ngu ngon", "chuc ngu", "nghi ngoi")):
            return "sleep", "SLEEP", "SLEEP", "tts_reply_sleep.wav"
        return "curious", "CURIOUS", "JUDGE", "tts_reply_curious.wav"

    def _call_ollama(
        self,
        prompt: str,
        *,
        image_bytes: Optional[bytes] = None,
    ) -> Tuple[str, dict]:
        llm_cfg = self.config.get("llm", {})
        base_url = str(llm_cfg.get("ollama_url", "http://127.0.0.1:11434")).rstrip("/")
        if not _is_local_or_lan_url(base_url) and not llm_cfg.get("allow_external_endpoint", False):
            raise RealAIUnavailableError(
                f"External Ollama endpoint blocked by safety policy: {base_url}",
                code="EXTERNAL_ENDPOINT_BLOCKED",
            )
        model = str(
            llm_cfg.get("vision_model") if image_bytes else llm_cfg.get("model", "qwen2.5:3b")
        )
        timeout = float(llm_cfg.get("timeout_sec", 15.0))
        system_prompt = str(
            llm_cfg.get(
                "system_prompt",
                "Bạn là Teddyy Xiaozhi, robot trợ lý nói tiếng Việt ngắn gọn, tự nhiên.",
            )
        )
        user_msg: Dict[str, Any] = {"role": "user", "content": prompt}
        if image_bytes:
            user_msg["images"] = [base64.b64encode(image_bytes).decode("ascii")]

        payload = json.dumps(
            {
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    user_msg,
                ],
            }
        ).encode("utf-8")
        chat_url = f"{base_url}/api/chat"
        req = urllib.request.Request(
            chat_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        allow_ext = bool(llm_cfg.get("allow_external_endpoint", False))
        try:
            with _urlopen_direct(req, chat_url, timeout=timeout, allow_external=allow_ext) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
        except _RedirectBlockedError as exc:
            raise RealAIUnavailableError(
                f"Chuyển hướng Ollama bị chặn bởi chính sách an toàn endpoint: {exc.reason}",
                code="REDIRECT_BLOCKED",
                details={"url": base_url, "model": model},
            ) from exc
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RealAIUnavailableError(
                f"Ollama trả lỗi HTTP {exc.code}: {body[:200]}",
                code="OLLAMA_HTTP_ERROR",
                details={"status": exc.code, "model": model},
            ) from exc
        except urllib.error.URLError as exc:
            raise RealAIUnavailableError(
                f"Không kết nối được Ollama tại {base_url}: {exc.reason}",
                code="OLLAMA_UNREACHABLE",
                details={"url": base_url, "model": model},
            ) from exc
        except OSError as exc:
            raise RealAIUnavailableError(
                f"Lỗi kết nối Ollama tại {base_url}: {exc}",
                code="OLLAMA_UNREACHABLE",
                details={"url": base_url, "model": model},
            ) from exc

        msg = raw.get("message", {})
        content = str(msg.get("content") or raw.get("response") or "").strip()
        if not content:
            raise RealAIUnavailableError(
                "Ollama trả về phản hồi rỗng.",
                code="OLLAMA_EMPTY_RESPONSE",
            )
        return content, {"provider": "ollama", "model": model, "url": base_url}

    def _call_openai_compat(
        self,
        prompt: str,
        *,
        image_bytes: Optional[bytes] = None,
    ) -> Tuple[str, dict]:
        llm_cfg = self.config.get("llm", {})
        base_url = str(llm_cfg.get("openai_base_url", "http://127.0.0.1:8080/v1")).rstrip("/")
        if not _is_local_or_lan_url(base_url) and not llm_cfg.get("allow_external_endpoint", False):
            raise RealAIUnavailableError(
                f"External OpenAI-compatible endpoint blocked (set allow_external_endpoint=true in ai_config.local.json): {base_url}",
                code="EXTERNAL_ENDPOINT_BLOCKED",
            )
        model = str(llm_cfg.get("model", "local-model"))
        timeout = float(llm_cfg.get("timeout_sec", 15.0))
        system_prompt = str(llm_cfg.get("system_prompt", "Bạn là trợ lý tiếng Việt ngắn gọn."))

        api_key = llm_cfg.get("api_key") or os.environ.get(
            str(llm_cfg.get("api_key_env", "KHANHCHOS_AI_API_KEY")), ""
        )
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        if image_bytes:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            user_content: Any = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            ]
        else:
            user_content = prompt

        payload = json.dumps(
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.6,
            }
        ).encode("utf-8")
        comp_url = f"{base_url}/chat/completions"
        req = urllib.request.Request(
            comp_url,
            data=payload,
            headers=headers,
            method="POST",
        )
        allow_ext = bool(llm_cfg.get("allow_external_endpoint", False))
        try:
            with _urlopen_direct(req, comp_url, timeout=timeout, allow_external=allow_ext) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
        except _RedirectBlockedError as exc:
            raise RealAIUnavailableError(
                f"Chuyển hướng OpenAI-compatible bị chặn bởi chính sách an toàn endpoint: {exc.reason}",
                code="REDIRECT_BLOCKED",
                details={"url": base_url, "model": model},
            ) from exc
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RealAIUnavailableError(
                f"Endpoint {base_url} trả lỗi HTTP {exc.code}: {body[:200]}",
                code="OPENAI_COMPAT_HTTP_ERROR",
            ) from exc
        except urllib.error.URLError as exc:
            raise RealAIUnavailableError(
                f"Không kết nối được OpenAI-compatible endpoint tại {base_url}: {exc.reason}",
                code="OPENAI_COMPAT_UNREACHABLE",
                details={"url": base_url, "model": model},
            ) from exc
        except OSError as exc:
            raise RealAIUnavailableError(
                f"Lỗi kết nối endpoint {base_url}: {exc}",
                code="OPENAI_COMPAT_UNREACHABLE",
                details={"url": base_url, "model": model},
            ) from exc

        choices = raw.get("choices") or []
        content = ""
        if choices:
            content = str(choices[0].get("message", {}).get("content", "")).strip()
        if not content:
            raise RealAIUnavailableError(
                "Endpoint OpenAI-compatible trả về choices rỗng.",
                code="OPENAI_COMPAT_EMPTY",
            )
        return content, {"provider": "openai_compat", "model": model, "url": base_url}

    def process_text(
        self,
        text: str,
        *,
        scene_id: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
    ) -> AdapterResult:
        t0 = time.perf_counter()
        provider = str(self.config.get("llm", {}).get("provider", "ollama")).lower()
        try:
            if provider == "ollama":
                reply, meta = self._call_ollama(text, image_bytes=image_bytes)
            elif provider in ("openai", "openai_compat", "llamacpp"):
                reply, meta = self._call_openai_compat(text, image_bytes=image_bytes)
            else:
                raise RealAIUnavailableError(
                    f"Unsupported local AI provider: {provider}",
                    code="UNSUPPORTED_PROVIDER",
                )
        except RealAIUnavailableError as exc:
            return AdapterResult(
                ok=False,
                mode=self.mode,
                mode_label=self.mode_label,
                input_text=text,
                reply="",
                sentences=[],
                emotion="sad",
                faces_02b="SAD",
                meme_02c="SLEEP",
                audio_sample="tts_reply_sad.wav",
                scene_id=scene_id,
                latency_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=exc.code,
                error_message=str(exc),
                meta=exc.details,
                stt_source="text_input",
                llm_source="unavailable",
                tts_source="text_only_unavailable",
            )

        emotion, faces, meme, audio = self._infer_emotion(reply)
        return AdapterResult(
            ok=True,
            mode=self.mode,
            mode_label=self.mode_label,
            input_text=text,
            reply=reply,
            sentences=split_sentences(reply),
            emotion=emotion,
            faces_02b=faces,
            meme_02c=meme,
            audio_sample=audio,
            scene_id=scene_id,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            meta=meta,
            stt_source="text_input",
            llm_source=str(meta.get("provider", "local_llm")),
            tts_source="text_only_unavailable",
        )

    def describe_vision(
        self,
        *,
        scene_id: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        question: str = "Hãy mô tả ngắn gọn bức ảnh này bằng tiếng Việt.",
    ) -> AdapterResult:
        if not image_bytes and scene_id:
            scene_file = {
                "plant_window": "scene_plant_window.png",
                "esp32_bench": "scene_esp32_bench.png",
                "st7789_screen": "scene_st7789_screen.png",
            }.get(scene_id)
            if scene_file:
                p = SERVICES_DIR / "samples" / scene_file
                if p.exists():
                    image_bytes = p.read_bytes()
        return self.process_text(question, scene_id=scene_id, image_bytes=image_bytes)

    def transcribe_wav(self, wav_path: Path) -> str:
        """Transcribe a WAV file using local faster-whisper ONLY if installed & local model exists."""
        if importlib.util.find_spec("faster_whisper") is None:
            raise RealAIUnavailableError(
                "faster_whisper chưa được cài đặt trong môi trường Python.",
                code="FASTER_WHISPER_NOT_INSTALLED",
            )
        stt_cfg = self.config.get("stt", {})
        model_path = str(stt_cfg.get("model_path", "")).strip()
        if not model_path or not Path(model_path).exists():
            raise RealAIUnavailableError(
                "Chưa cấu hình đường dẫn model cục bộ stt.model_path (không tự tải weights).",
                code="STT_MODEL_PATH_MISSING",
            )
        from faster_whisper import WhisperModel  # type: ignore

        model = WhisperModel(model_path, device="cpu", compute_type="int8", local_files_only=True)
        segments, _ = model.transcribe(str(wav_path), language=stt_cfg.get("language", "vi"))
        return " ".join(seg.text.strip() for seg in segments).strip()

    def synthesize_tts_wav(self, text: str, out_wav: Path) -> Tuple[bool, str]:
        """Attempt local TTS via piper CLI or opt-in Windows SAPI. Never downloads models."""
        tts_cfg = self.config.get("tts", {})
        backend = str(tts_cfg.get("backend", "piper")).lower()

        if backend == "piper":
            piper_bin = shutil.which(str(tts_cfg.get("piper_bin", "piper")))
            model_path = str(tts_cfg.get("piper_model_path", "")).strip()
            if piper_bin and model_path and Path(model_path).exists():
                proc = subprocess.run(
                    [piper_bin, "--model", model_path, "--output_file", str(out_wav)],
                    input=text.encode("utf-8"),
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
                if proc.returncode == 0 and out_wav.exists():
                    return True, "piper"
                return False, f"piper failed (exit {proc.returncode})"
            if not tts_cfg.get("use_windows_sapi_fallback", False):
                return False, "piper binary or piper_model_path unavailable"

        if (backend == "sapi" or tts_cfg.get("use_windows_sapi_fallback", False)) and os.name == "nt":
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.SetOutputToWaveFile('{str(out_wav)}'); "
                f"$s.Speak('{text.replace(chr(39), chr(39)*2)}'); "
                "$s.Dispose()"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                timeout=15,
                check=False,
            )
            if proc.returncode == 0 and out_wav.exists():
                return True, "windows_sapi"
            return False, f"Windows SAPI error: {proc.stderr.decode('utf-8', errors='replace')[:120]}"

        return False, f"Local TTS backend {backend!r} unavailable"


def _pkg_version(dist_name: str) -> Optional[str]:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def probe_local_ai(config: Optional[dict] = None, timeout_sec: float = 0.6) -> dict:
    """Inspect genuine local AI capabilities on this PC without downloading models."""
    cfg = load_ai_config(config)
    ram_total_mb, ram_avail_mb = _get_memory_status_windows()
    components: List[dict] = []

    # 1. Ollama at configured / default 127.0.0.1:11434
    ollama_url = str(cfg.get("llm", {}).get("ollama_url", "http://127.0.0.1:11434")).rstrip("/")
    tags_url = f"{ollama_url}/api/tags"
    t0 = time.perf_counter()
    try:
        with _urlopen_direct(tags_url, tags_url, timeout=timeout_sec) as resp:
            tags_data = json.loads(resp.read().decode("utf-8"))
        models = [m.get("name") for m in tags_data.get("models", []) if m.get("name")]
        components.append(
            {
                "id": "ollama",
                "name": "Ollama Local LLM/VLM",
                "category": "llm",
                "status": "AVAILABLE",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "reason": f"Đang chạy tại {ollama_url} ({len(models)} model cục bộ).",
                "license": "MIT",
                "details": {"url": ollama_url, "models": models},
            }
        )
        ollama_ok = True
    except Exception as exc:
        components.append(
            {
                "id": "ollama",
                "name": "Ollama Local LLM/VLM",
                "category": "llm",
                "status": "UNAVAILABLE",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "reason": f"Không phát hiện dịch vụ Ollama tại {ollama_url} ({exc}).",
                "license": "MIT",
                "details": {"url": ollama_url, "models": []},
            }
        )
        ollama_ok = False

    # 2. onnxruntime
    t0 = time.perf_counter()
    ort_spec = importlib.util.find_spec("onnxruntime")
    if ort_spec is not None:
        ort_ver = _pkg_version("onnxruntime") or "installed"
        providers: List[str] = []
        try:
            import onnxruntime as ort  # type: ignore

            providers = list(ort.get_available_providers())
        except Exception:
            pass
        components.append(
            {
                "id": "onnxruntime",
                "name": "ONNX Runtime (Local Inference Engine)",
                "category": "runtime",
                "status": "AVAILABLE",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "reason": f"Đã cài đặt phiên bản {ort_ver} (sẵn sàng chạy model ONNX cục bộ nếu cung cấp file .onnx).",
                "license": "MIT",
                "details": {"version": ort_ver, "providers": providers},
            }
        )
    else:
        components.append(
            {
                "id": "onnxruntime",
                "name": "ONNX Runtime (Local Inference Engine)",
                "category": "runtime",
                "status": "UNAVAILABLE",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "reason": "Chưa cài đặt gói Python onnxruntime.",
                "license": "MIT",
                "details": {},
            }
        )

    # 3. faster_whisper
    t0 = time.perf_counter()
    fw_spec = importlib.util.find_spec("faster_whisper")
    fw_ok = fw_spec is not None
    components.append(
        {
            "id": "faster_whisper",
            "name": "Faster-Whisper (Local STT)",
            "category": "stt",
            "status": "AVAILABLE" if fw_ok else "UNAVAILABLE",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "reason": (
                f"Đã cài đặt ({_pkg_version('faster-whisper') or 'installed'})."
                if fw_ok
                else "Chưa cài đặt faster-whisper trong Python 3.12 (không tự tải về)."
            ),
            "license": "MIT",
            "details": {"version": _pkg_version("faster-whisper")},
        }
    )

    # 4. piper TTS
    t0 = time.perf_counter()
    piper_bin = shutil.which(str(cfg.get("tts", {}).get("piper_bin", "piper")))
    piper_pkg = importlib.util.find_spec("piper") is not None
    piper_model = str(cfg.get("tts", {}).get("piper_model_path", "")).strip()
    piper_model_ok = bool(piper_model and Path(piper_model).exists())
    piper_status = "AVAILABLE" if ((piper_bin or piper_pkg) and piper_model_ok) else "UNAVAILABLE"
    if not piper_bin and not piper_pkg:
        piper_reason = "Chưa cài đặt piper TTS CLI/package trên máy."
    elif not piper_model_ok:
        piper_reason = "Đã có piper nhưng chưa cấu hình file voice model cục bộ (.onnx)."
    else:
        piper_reason = f"Sẵn sàng với model {piper_model}."
    components.append(
        {
            "id": "piper",
            "name": "Piper Neural TTS (Local)",
            "category": "tts",
            "status": piper_status,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "reason": piper_reason,
            "license": "MIT",
            "details": {"binary": piper_bin, "python_pkg": piper_pkg, "model_configured": piper_model_ok},
        }
    )

    # 5. Windows Built-in SAPI (optional check without invoking heavy speech synth)
    if os.name == "nt":
        t0 = time.perf_counter()
        ps_bin = shutil.which("powershell")
        sapi_ok = False
        sapi_reason = "PowerShell không tìm thấy."
        if ps_bin:
            try:
                proc = subprocess.run(
                    [
                        ps_bin,
                        "-NoProfile",
                        "-Command",
                        "Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.GetInstalledVoices().Count; $s.Dispose()",
                    ],
                    capture_output=True,
                    timeout=3.0,
                    check=False,
                )
                out_str = proc.stdout.decode("utf-8", errors="replace").strip()
                err_str = proc.stderr.decode("utf-8", errors="replace").strip()
                if proc.returncode == 0 and out_str.isdigit() and int(out_str) > 0:
                    sapi_ok = True
                    sapi_reason = f"Windows System.Speech khả dụng ({out_str} giọng cài sẵn trên Windows)."
                else:
                    detail = err_str or out_str or f"exit {proc.returncode}"
                    sapi_reason = f"System.Speech không có giọng hoặc bị chặn ({detail[:160]})."
            except Exception as exc:
                sapi_reason = f"Không kiểm tra được System.Speech ({exc})."
        components.append(
            {
                "id": "windows_sapi",
                "name": "Windows System.Speech SAPI",
                "category": "tts",
                "status": "AVAILABLE" if sapi_ok else "UNAVAILABLE",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "reason": sapi_reason,
                "license": "Windows Built-in OS API",
                "details": {},
            }
        )

    return {
        "schema_version": "1.0.0",
        "probed_at_utc": datetime.now(timezone.utc).isoformat(),
        "system": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "cpu_cores": os.cpu_count(),
            "ram_total_mb": ram_total_mb,
            "ram_available_mb": ram_avail_mb,
        },
        "components": components,
        "summary": {
            "real_llm_available": ollama_ok,
            "real_stt_available": fw_ok,
            "real_tts_available": piper_status == "AVAILABLE",
            "recommended_mode": "real" if ollama_ok else "mock",
            "recommended_mode_label": "AI thật (Adapter)" if ollama_ok else "Mô phỏng (Offline)",
        },
    }


def get_adapter(mode: str = "mock", config: Optional[dict] = None) -> Any:
    """Return MockAdapter or RealAIAdapter explicitly based on mode."""
    m = (mode or "mock").strip().lower()
    if m == "real":
        return RealAIAdapter(config=config)
    return MockAdapter()


if __name__ == "__main__":
    print(json.dumps(probe_local_ai(), indent=2, ensure_ascii=False))
