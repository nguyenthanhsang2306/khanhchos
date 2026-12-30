"""Deterministic offline audio (16 kHz mono WAV + RFC 6716 Opus TOC 0xF8) and scene fixtures.

Generates all sample assets in services/samples/ using pure Python stdlib + Pillow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
import wave
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = Path(__file__).resolve().parent / "samples"

SAMPLE_RATE = 16000
CHANNELS = 1
SAMPWIDTH = 2
FRAME_MS = 60
SAMPLES_PER_FRAME = (SAMPLE_RATE * FRAME_MS) // 1000  # 960 samples @ 16 kHz / 60 ms

# RFC 6716 Table 2: TOC 0xF8 = config 31 (CELT FB 20ms), mono (s=0), code 0 (1 frame)
OPUS_TOC_0XF8 = 0xF8


def make_opus_frame(frame_idx: int, energy: float = 0.5) -> bytes:
    """Build a valid RFC 6716 Code 0 Opus packet starting with TOC byte 0xF8.

    For silent / DTX frames (energy <= 0.005), returns standard 3-byte comfort frame
    ``[0xF8, 0xFF, 0xFE]``. For active frames, encodes deterministic frame index
    and quantized RMS energy in a 24-byte payload prefixed by TOC ``0xF8``.
    """
    e = max(0.0, min(1.0, float(energy)))
    if e <= 0.005:
        return bytes((OPUS_TOC_0XF8, 0xFF, 0xFE))

    q_energy = max(1, min(255, int(round(e * 255.0))))
    # Deterministic Code 0 frame payload (23 bytes after TOC 0xF8 -> 24 bytes total)
    header_hint = struct.pack("!BBH", 0x7F, q_energy, frame_idx & 0xFFFF)
    body = bytearray(19)
    seed = (frame_idx * 1103515245 + q_energy * 12345) & 0xFFFFFFFF
    for i in range(len(body)):
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        body[i] = ((seed >> 16) ^ q_energy ^ (i * 17)) & 0xFF
    return bytes((OPUS_TOC_0XF8,)) + header_hint + bytes(body)


def parse_opus_toc(packet: bytes) -> dict:
    """Inspect an RFC 6716 Opus packet TOC byte."""
    if not packet:
        raise ValueError("Empty Opus packet")
    toc = packet[0]
    config = (toc >> 3) & 0x1F
    stereo = bool((toc >> 2) & 0x01)
    code = toc & 0x03
    return {
        "toc_hex": f"0x{toc:02x}",
        "config": config,
        "stereo": stereo,
        "code": code,
        "length_bytes": len(packet),
    }


def _synthesize_syllabic_speech(
    syllables: Sequence[Tuple[float, float, float, float]],
    total_duration_sec: float,
    sample_rate: int = SAMPLE_RATE,
) -> List[int]:
    """Synthesize deterministic formant-rich speech-envelope 16-bit PCM samples.

    Each syllable tuple is (start_sec, dur_sec, f0_start_hz, f0_end_hz).
    Produces natural attack/sustain/decay envelopes and harmonics so RMS varies
    smoothly across 60 ms frames for Web Audio mouth-sync animation.
    """
    n_samples = int(round(total_duration_sec * sample_rate))
    buf = [0.0] * n_samples
    two_pi = 2.0 * math.pi

    for idx, (start_s, dur_s, f0_a, f0_b) in enumerate(syllables):
        i0 = max(0, int(round(start_s * sample_rate)))
        i1 = min(n_samples, int(round((start_s + dur_s) * sample_rate)))
        if i1 <= i0:
            continue
        length = i1 - i0
        phase = 0.0
        # Slight formant variation per syllable for speech-like timbre
        f1 = 520.0 + (idx % 4) * 140.0
        f2 = 1480.0 + ((idx * 2) % 5) * 190.0
        for k in range(length):
            u = k / float(length)
            # Smooth raised-cosine attack & decay envelope + syllabic swell
            if u < 0.16:
                env = 0.5 - 0.5 * math.cos(math.pi * (u / 0.16))
            elif u > 0.72:
                env = 0.5 + 0.5 * math.cos(math.pi * ((u - 0.72) / 0.28))
            else:
                env = 0.85 + 0.15 * math.sin(math.pi * ((u - 0.16) / 0.56))

            f0 = f0_a + (f0_b - f0_a) * u
            phase += two_pi * f0 / sample_rate
            t = (i0 + k) / float(sample_rate)

            # Glottal pulse harmonics + two damped vocal formant resonances
            sig = (
                0.48 * math.sin(phase)
                + 0.26 * math.sin(2.0 * phase + 0.3)
                + 0.14 * math.sin(3.0 * phase + 0.7)
                + 0.18 * math.sin(two_pi * f1 * t) * math.exp(-2.2 * abs(u - 0.45))
                + 0.10 * math.sin(two_pi * f2 * t) * math.exp(-3.0 * abs(u - 0.40))
            )
            buf[i0 + k] += sig * env * 0.62

    # Gentle low-level room floor so inter-syllable pauses stay cleanly non-NaN
    pcm: List[int] = []
    for i, val in enumerate(buf):
        floor = 0.004 * math.sin(2.0 * math.pi * 65.0 * (i / float(sample_rate)))
        clamped = max(-0.95, min(0.95, val + floor))
        pcm.append(int(round(clamped * 32767.0)))
    return pcm


def compute_rms_envelope(
    pcm_samples: Sequence[int],
    frame_samples: int = SAMPLES_PER_FRAME,
) -> List[float]:
    """Compute per-frame normalized RMS amplitude in [0.0, 1.0]."""
    envelope: List[float] = []
    n = len(pcm_samples)
    for start in range(0, n, frame_samples):
        chunk = pcm_samples[start : start + frame_samples]
        if not chunk:
            continue
        mean_sq = sum((s / 32768.0) ** 2 for s in chunk) / float(len(chunk))
        rms = math.sqrt(mean_sq)
        envelope.append(round(min(1.0, rms), 5))
    return envelope


def read_wav_rms_envelope(wav_path: Path, frame_ms: int = FRAME_MS) -> Tuple[int, float, List[float]]:
    """Read a mono 16-bit WAV file and compute its frame RMS envelope."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if ch != 1 or sw != 2:
        raise ValueError(f"Expected mono 16-bit PCM WAV, got ch={ch}, sw={sw} in {wav_path}")
    samples = struct.unpack(f"<{nframes}h", raw)
    frame_samples = max(1, (sr * frame_ms) // 1000)
    env = compute_rms_envelope(samples, frame_samples=frame_samples)
    duration = nframes / float(sr)
    return sr, duration, env


def _write_wav(path: Path, pcm_samples: Sequence[int], sample_rate: int = SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = struct.pack(f"<{len(pcm_samples)}h", *pcm_samples)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPWIDTH)
        wf.setframerate(sample_rate)
        wf.writeframes(raw)


WAV_SPECS: Dict[str, dict] = {
    "xin_chao.wav": {
        "intent_hint": "greeting_xin_chao",
        "text_vi": "Xin chào",
        "duration_sec": 1.20,
        "syllables": [
            (0.08, 0.34, 175.0, 195.0),
            (0.50, 0.44, 190.0, 155.0),
        ],
    },
    "ban_thay_gi.wav": {
        "intent_hint": "vision_ban_thay_gi",
        "text_vi": "Bạn thấy gì?",
        "duration_sec": 1.38,
        "syllables": [
            (0.08, 0.28, 165.0, 150.0),
            (0.42, 0.32, 185.0, 225.0),
            (0.82, 0.40, 170.0, 215.0),
        ],
    },
    "di_ngu.wav": {
        "intent_hint": "sleep_di_ngu",
        "text_vi": "Đi ngủ",
        "duration_sec": 1.26,
        "syllables": [
            (0.10, 0.32, 165.0, 160.0),
            (0.50, 0.50, 155.0, 125.0),
        ],
    },
    "thuc_day.wav": {
        "intent_hint": "wake_thuc_day",
        "text_vi": "Thức dậy",
        "duration_sec": 1.26,
        "syllables": [
            (0.08, 0.32, 185.0, 220.0),
            (0.48, 0.46, 175.0, 205.0),
        ],
    },
    "tts_reply_joy.wav": {
        "intent_hint": "reply_joy",
        "text_vi": "Chào Sang! Mình sẵn sàng hỗ trợ bạn ngay.",
        "duration_sec": 2.16,
        "syllables": [
            (0.06, 0.26, 210.0, 235.0),
            (0.36, 0.30, 240.0, 275.0),
            (0.74, 0.24, 225.0, 245.0),
            (1.04, 0.28, 250.0, 230.0),
            (1.38, 0.26, 235.0, 260.0),
            (1.70, 0.34, 245.0, 210.0),
        ],
    },
    "tts_reply_curious.wav": {
        "intent_hint": "reply_curious",
        "text_vi": "Mình thấy một chậu cây xanh bên cửa sổ.",
        "duration_sec": 2.28,
        "syllables": [
            (0.06, 0.24, 195.0, 215.0),
            (0.36, 0.28, 210.0, 245.0),
            (0.72, 0.26, 200.0, 220.0),
            (1.04, 0.30, 220.0, 255.0),
            (1.42, 0.28, 215.0, 235.0),
            (1.76, 0.38, 210.0, 250.0),
        ],
    },
    "tts_reply_sleep.wav": {
        "intent_hint": "reply_sleep",
        "text_vi": "Được rồi, mình đi chợp mắt một chút đây.",
        "duration_sec": 2.10,
        "syllables": [
            (0.10, 0.30, 170.0, 150.0),
            (0.48, 0.32, 160.0, 140.0),
            (0.88, 0.30, 155.0, 138.0),
            (1.26, 0.34, 150.0, 132.0),
            (1.66, 0.34, 145.0, 122.0),
        ],
    },
    "tts_reply_sad.wav": {
        "intent_hint": "reply_sad",
        "text_vi": "Mình luôn ở đây lắng nghe và ở bên bạn nhé.",
        "duration_sec": 2.16,
        "syllables": [
            (0.08, 0.28, 175.0, 155.0),
            (0.44, 0.30, 168.0, 148.0),
            (0.82, 0.30, 172.0, 150.0),
            (1.20, 0.30, 165.0, 145.0),
            (1.58, 0.42, 160.0, 136.0),
        ],
    },
    "tts_reply_abort.wav": {
        "intent_hint": "reply_abort",
        "text_vi": "Đã dừng phát.",
        "duration_sec": 0.96,
        "syllables": [
            (0.06, 0.22, 195.0, 175.0),
            (0.34, 0.24, 185.0, 160.0),
            (0.64, 0.22, 175.0, 150.0),
        ],
    },
}


def _draw_scene_plant_window(path: Path) -> dict:
    w, h = 320, 240
    img = Image.new("RGB", (w, h), (225, 238, 248))
    d = ImageDraw.Draw(img)
    # Sunlight wall & window frame
    d.rectangle([0, 0, w, 175], fill=(235, 243, 250))
    d.rectangle([155, 16, 304, 156], fill=(175, 224, 252), outline=(92, 112, 130), width=5)
    d.line([230, 16, 230, 156], fill=(92, 112, 130), width=4)
    d.line([155, 86, 304, 86], fill=(92, 112, 130), width=4)
    # Sun & warm light rays
    d.ellipse([255, 26, 290, 61], fill=(255, 226, 120))
    d.polygon([(155, 156), (304, 156), (260, 240), (95, 240)], fill=(246, 236, 200))
    # Wooden desk
    d.rectangle([0, 172, w, h], fill=(168, 114, 72))
    d.line([0, 172, w, 172], fill=(120, 76, 44), width=3)
    # Terracotta plant pot
    d.polygon([(92, 140), (168, 140), (156, 204), (104, 204)], fill=(198, 98, 62), outline=(128, 56, 34))
    d.rectangle([86, 130, 174, 144], fill=(212, 112, 74), outline=(128, 56, 34), width=2)
    # Green leaves
    leaves = [
        [(130, 130), (88, 92), (76, 56), (112, 74)],
        [(130, 130), (122, 78), (130, 36), (144, 76)],
        [(130, 130), (154, 86), (186, 62), (170, 100)],
        [(130, 130), (72, 118), (54, 96), (92, 104)],
        [(130, 130), (172, 118), (202, 104), (174, 130)],
    ]
    for idx, poly in enumerate(leaves):
        col = (46 + idx * 8, 152 + idx * 10, 68 + idx * 6)
        d.polygon(poly, fill=col, outline=(28, 98, 44))
    img.save(path, format="PNG")
    return {
        "scene_id": "plant_window",
        "filename": path.name,
        "width": w,
        "height": h,
        "description_vi": "Chậu cây xanh đặt trên bàn gỗ cạnh cửa sổ có ánh nắng ấm áp.",
    }


def _draw_scene_esp32_bench(path: Path) -> dict:
    w, h = 320, 240
    img = Image.new("RGB", (w, h), (30, 38, 48))
    d = ImageDraw.Draw(img)
    # ESD mat grid
    d.rectangle([10, 18, 310, 224], fill=(38, 54, 68), outline=(72, 110, 132), width=2)
    for gx in range(30, 310, 24):
        d.line([gx, 18, gx, 224], fill=(45, 65, 82), width=1)
    for gy in range(38, 224, 24):
        d.line([10, gy, 310, gy], fill=(45, 65, 82), width=1)
    # ESP32-S3-CAM PCB
    d.rectangle([34, 58, 146, 178], fill=(22, 26, 30), outline=(190, 170, 95), width=2)
    d.rectangle([54, 72, 126, 116], fill=(175, 184, 192), outline=(95, 102, 110))
    d.rectangle([76, 134, 104, 162], fill=(40, 44, 50), outline=(140, 145, 155))
    d.ellipse([82, 140, 98, 156], fill=(18, 22, 28), outline=(90, 180, 220))
    # Header pins
    for y in range(66, 172, 10):
        d.ellipse([38, y, 44, y + 6], fill=(220, 190, 80))
        d.ellipse([136, y, 142, y + 6], fill=(220, 190, 80))
    # ST7789 LCD module beside it
    d.rectangle([176, 52, 290, 184], fill=(18, 28, 86), outline=(160, 180, 220), width=2)
    d.rectangle([188, 66, 278, 156], fill=(8, 18, 30), outline=(45, 220, 255), width=2)
    d.rounded_rectangle([200, 92, 224, 128], radius=8, fill=(40, 240, 255))
    d.rounded_rectangle([242, 92, 266, 128], radius=8, fill=(40, 240, 255))
    # Jumper wires
    d.line([142, 80, 188, 80], fill=(255, 195, 65), width=3)
    d.line([142, 96, 188, 96], fill=(65, 215, 255), width=3)
    d.line([142, 112, 188, 112], fill=(95, 245, 145), width=3)
    img.save(path, format="PNG")
    return {
        "scene_id": "esp32_bench",
        "filename": path.name,
        "width": w,
        "height": h,
        "description_vi": "Bo mạch ESP32-S3-CAM N16R8 đấu dây sang màn hình TFT ST7789 trên thảm kỹ thuật.",
    }


def _draw_scene_st7789_screen(path: Path) -> dict:
    w, h = 320, 240
    img = Image.new("RGB", (w, h), (10, 14, 22))
    d = ImageDraw.Draw(img)
    # 240x240 bezel centered
    x0, y0 = 40, 0
    d.rectangle([x0, y0, x0 + 240, y0 + 240], fill=(6, 18, 28), outline=(36, 98, 128), width=3)
    # Teddyy ears & neon cyan SDF eyes
    d.ellipse([x0 + 22, 18, x0 + 54, 50], fill=(14, 62, 82), outline=(35, 235, 255), width=2)
    d.ellipse([x0 + 186, 18, x0 + 218, 50], fill=(14, 62, 82), outline=(35, 235, 255), width=2)
    d.rounded_rectangle([x0 + 51, 80, x0 + 97, 136], radius=16, fill=(20, 235, 255))
    d.rounded_rectangle([x0 + 143, 80, x0 + 189, 136], radius=16, fill=(20, 235, 255))
    # Catchlights
    d.ellipse([x0 + 58, 89, x0 + 70, 101], fill=(245, 255, 255))
    d.ellipse([x0 + 150, 89, x0 + 162, 101], fill=(245, 255, 255))
    # :3 smile
    d.arc([x0 + 93, 162, x0 + 120, 186], start=0, end=180, fill=(35, 245, 255), width=4)
    d.arc([x0 + 120, 162, x0 + 147, 186], start=0, end=180, fill=(35, 245, 255), width=4)
    # HUD pill
    d.rounded_rectangle([x0 + 72, 10, x0 + 168, 28], radius=9, fill=(10, 16, 26), outline=(25, 235, 255), width=2)
    d.ellipse([x0 + 80, 16, x0 + 86, 22], fill=(25, 235, 255))
    img.save(path, format="PNG")
    return {
        "scene_id": "st7789_screen",
        "filename": path.name,
        "width": w,
        "height": h,
        "description_vi": "Cận cảnh màn hình ST7789 240x240 đang hiển thị khuôn mặt Teddyy màu xanh cyan.",
    }


def build_all_fixtures(out_dir: Path = SAMPLES_DIR) -> dict:
    """Generate all offline WAVs, test scenes, and samples_manifest.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_items: List[dict] = []

    for filename, spec in WAV_SPECS.items():
        wav_path = out_dir / filename
        pcm = _synthesize_syllabic_speech(spec["syllables"], spec["duration_sec"], SAMPLE_RATE)
        _write_wav(wav_path, pcm, SAMPLE_RATE)
        env = compute_rms_envelope(pcm, SAMPLES_PER_FRAME)
        rms_min = min(env) if env else 0.0
        rms_max = max(env) if env else 0.0
        rms_mean = round(sum(env) / len(env), 5) if env else 0.0
        sha = hashlib.sha256(wav_path.read_bytes()).hexdigest()
        # Sample Opus frame check for frame 0..2
        opus_sample_len = len(make_opus_frame(0, rms_max))
        audio_items.append(
            {
                "filename": filename,
                "url": f"/samples/{filename}",
                "intent_hint": spec["intent_hint"],
                "text_vi": spec["text_vi"],
                "sample_rate": SAMPLE_RATE,
                "channels": CHANNELS,
                "sampwidth_bytes": SAMPWIDTH,
                "duration_sec": round(len(pcm) / float(SAMPLE_RATE), 4),
                "frame_duration_ms": FRAME_MS,
                "frame_count": len(env),
                "rms_min": rms_min,
                "rms_max": rms_max,
                "rms_mean": rms_mean,
                "rms_envelope_60ms": env,
                "opus_toc": f"0x{OPUS_TOC_0XF8:02x}",
                "opus_sample_packet_bytes": opus_sample_len,
                "sha256": sha,
            }
        )

    scene_builders = [
        ("scene_plant_window.png", _draw_scene_plant_window),
        ("scene_esp32_bench.png", _draw_scene_esp32_bench),
        ("scene_st7789_screen.png", _draw_scene_st7789_screen),
    ]
    scene_items: List[dict] = []
    for fname, builder in scene_builders:
        p = out_dir / fname
        meta = builder(p)
        meta["url"] = f"/samples/{fname}"
        meta["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
        scene_items.append(meta)

    manifest = {
        "schema_version": "1.0.0",
        "sample_rate": SAMPLE_RATE,
        "channels": CHANNELS,
        "frame_duration_ms": FRAME_MS,
        "audio_files": audio_items,
        "scenes": scene_items,
    }
    (out_dir / "samples_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate offline WAV & scene fixtures in services/samples/.")
    parser.add_argument("--out-dir", type=Path, default=SAMPLES_DIR)
    args = parser.parse_args(argv)
    manifest = build_all_fixtures(args.out_dir)
    print(
        f"[audio_fixtures] Generated {len(manifest['audio_files'])} WAV files and "
        f"{len(manifest['scenes'])} scene PNGs in {args.out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
