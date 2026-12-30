"""Offline asset bridge extracting 02c meme RGB565 RLE bitmaps and 02b Teddyy v3 presets/fonts.

Read-only against tests/arduino/: never modifies firmware test sketches or headers.
Outputs PNGs and JSON manifests into sim/assets/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MEME_HEADER = REPO_ROOT / "tests" / "arduino" / "02c_teddyy_meme" / "meme_assets.h"
DEFAULT_FACES_INO = REPO_ROOT / "tests" / "arduino" / "02b_st7789_faces" / "02b_st7789_faces.ino"
DEFAULT_SIM_ASSETS = REPO_ROOT / "sim" / "assets"

MEME_WIDTH = 240
MEME_HEIGHT = 240
MEME_PIXELS = MEME_WIDTH * MEME_HEIGHT

FNV1A_64_OFFSET_BASIS = 0xCBF29CE484222325
FNV1A_64_PRIME = 0x100000001B3


def fnv1a_64_bytes(data: bytes) -> int:
    """Compute standard 64-bit FNV-1a hash over a byte buffer."""
    h = FNV1A_64_OFFSET_BASIS
    for b in data:
        h ^= b
        h = (h * FNV1A_64_PRIME) & 0xFFFFFFFFFFFFFFFF
    return h


def fnv1a_64_words(words: List[int]) -> int:
    """Compute 64-bit FNV-1a hash directly over uint16 words."""
    h = FNV1A_64_OFFSET_BASIS
    for w in words:
        h ^= (w & 0xFFFF)
        h = (h * FNV1A_64_PRIME) & 0xFFFFFFFFFFFFFFFF
    return h


def decode_rle16(rle_words: List[int], expected_pixels: int = MEME_PIXELS) -> List[int]:
    """Exact Python mirror of decodeRle16() in 02c_teddyy_meme.ino."""
    idx = 0
    rle_len = len(rle_words)
    out: List[int] = []
    while idx < rle_len and len(out) < expected_pixels:
        hdr = rle_words[idx] & 0xFFFF
        idx += 1
        if hdr & 0x8000:
            cnt = (hdr & 0x7FFF) + 1
            if idx >= rle_len:
                raise ValueError(f"Truncated RLE run at word index {idx - 1}")
            val = rle_words[idx] & 0xFFFF
            idx += 1
            remaining = expected_pixels - len(out)
            take = cnt if cnt < remaining else remaining
            out.extend([val] * take)
        else:
            cnt = hdr + 1
            remaining = expected_pixels - len(out)
            take = cnt if cnt < remaining else remaining
            if idx + take > rle_len:
                raise ValueError(f"Truncated RLE literal run at word index {idx}")
            out.extend(w & 0xFFFF for w in rle_words[idx : idx + take])
            idx += take
    if len(out) != expected_pixels:
        raise ValueError(f"Decoded {len(out)} pixels, expected {expected_pixels}")
    return out


def rgb565_to_rgb888_bytes(pixels: List[int]) -> bytes:
    """Convert host-endian RGB565 uint16 values to packed RGB888 bytes."""
    buf = bytearray(len(pixels) * 3)
    pos = 0
    for v in pixels:
        r5 = (v >> 11) & 0x1F
        g6 = (v >> 5) & 0x3F
        b5 = v & 0x1F
        buf[pos] = (r5 << 3) | (r5 >> 2)
        buf[pos + 1] = (g6 << 2) | (g6 >> 4)
        buf[pos + 2] = (b5 << 3) | (b5 >> 2)
        pos += 3
    return bytes(buf)


def parse_meme_assets_header(header_path: Path) -> Tuple[int, int, List[dict]]:
    """Parse MEME_ASSETS metadata and RLE uint16 arrays from meme_assets.h."""
    text = header_path.read_text(encoding="utf-8")

    w_m = re.search(r"MEME_WIDTH\s*=\s*(\d+)", text)
    h_m = re.search(r"MEME_HEIGHT\s*=\s*(\d+)", text)
    width = int(w_m.group(1)) if w_m else MEME_WIDTH
    height = int(h_m.group(1)) if h_m else MEME_HEIGHT

    arr_pattern = re.compile(
        r"static\s+const\s+uint16_t\s+(\w+)\s*\[\s*(\d+)\s*\]\s*PROGMEM\s*=\s*\{(.*?)\}\s*;",
        re.DOTALL,
    )
    arrays: Dict[str, Tuple[int, List[int]]] = {}
    for m in arr_pattern.finditer(text):
        arr_name = m.group(1)
        declared_len = int(m.group(2))
        body = m.group(3)
        words = [int(tok, 16) for tok in re.findall(r"0x[0-9A-Fa-f]+", body)]
        if len(words) != declared_len:
            raise ValueError(
                f"Array {arr_name} declared length {declared_len}, parsed {len(words)} words"
            )
        arrays[arr_name] = (declared_len, words)

    assets_block_m = re.search(
        r"MEME_ASSETS\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;",
        text,
        re.DOTALL,
    )
    if not assets_block_m:
        raise ValueError(f"Could not find MEME_ASSETS table in {header_path}")

    entry_pattern = re.compile(
        r'\{\s*"([^"]+)"\s*,\s*(\w+)\s*,\s*(\d+)U?\s*,\s*(\d+)U?\s*\}'
    )
    entries: List[dict] = []
    for idx, em in enumerate(entry_pattern.finditer(assets_block_m.group(1))):
        name = em.group(1)
        arr_name = em.group(2)
        rle_len = int(em.group(3))
        motion_mode = int(em.group(4))
        if arr_name not in arrays:
            raise ValueError(f"Missing RLE array {arr_name} referenced by MEME_ASSETS[{idx}]")
        declared_len, words = arrays[arr_name]
        if declared_len != rle_len:
            raise ValueError(
                f"Length mismatch for {name}: table={rle_len}, array={declared_len}"
            )
        entries.append(
            {
                "index": idx,
                "name": name,
                "array_name": arr_name,
                "rleLen": rle_len,
                "motionMode": motion_mode,
                "rle_words": words,
            }
        )

    if not entries:
        raise ValueError(f"No MEME_ASSETS entries parsed from {header_path}")
    return width, height, entries


def build_memes(
    header_path: Path = DEFAULT_MEME_HEADER,
    out_dir: Path = DEFAULT_SIM_ASSETS,
    write_files: bool = True,
) -> dict:
    """Decode all memes from meme_assets.h, optionally write PNGs & manifest, return report."""
    width, height, entries = parse_meme_assets_header(header_path)
    expected_pixels = width * height
    memes_dir = out_dir / "memes"
    if write_files:
        memes_dir.mkdir(parents=True, exist_ok=True)

    manifest_items: List[dict] = []
    for item in entries:
        idx = item["index"]
        name = item["name"]
        rle_words = item["rle_words"]
        rle_len = item["rleLen"]
        pixels = decode_rle16(rle_words, expected_pixels=expected_pixels)
        if len(pixels) != expected_pixels:
            raise AssertionError(f"Meme {name} pixel count {len(pixels)} != {expected_pixels}")

        raw_le_bytes = struct.pack(f"<{len(pixels)}H", *pixels)
        raw_sha256 = hashlib.sha256(raw_le_bytes).hexdigest()
        fnv_bytes = fnv1a_64_bytes(raw_le_bytes)
        fnv_words = fnv1a_64_words(pixels)

        rgb888 = rgb565_to_rgb888_bytes(pixels)
        img = Image.frombytes("RGB", (width, height), rgb888)

        png_name = f"{idx:02d}_{name}.png"
        png_path = memes_dir / png_name
        if write_files:
            img.save(png_path, format="PNG", optimize=False)
            png_sha256 = hashlib.sha256(png_path.read_bytes()).hexdigest()
        else:
            import io

            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=False)
            png_sha256 = hashlib.sha256(buf.getvalue()).hexdigest()

        manifest_items.append(
            {
                "index": idx,
                "name": name,
                "array_name": item["array_name"],
                "motionMode": item["motionMode"],
                "width": width,
                "height": height,
                "pixel_count": len(pixels),
                "rleLen": rle_len,
                "rle_bytes": rle_len * 2,
                "raw_bytes": len(raw_le_bytes),
                "compression_ratio": round(len(pixels) / rle_len, 6),
                "endianness": "little-endian-rgb565",
                "raw_rgb565_sha256": raw_sha256,
                "raw_rgb565_fnv1a64": f"0x{fnv_bytes:016x}",
                "raw_rgb565_fnv1a64_u16": f"0x{fnv_words:016x}",
                "png_file": f"memes/{png_name}",
                "png_sha256": png_sha256,
            }
        )

    manifest = {
        "schema_version": "1.0.0",
        "source_header": str(header_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "width": width,
        "height": height,
        "pixels": expected_pixels,
        "count": len(manifest_items),
        "endianness": "little-endian-rgb565",
        "memes": manifest_items,
    }
    if write_files:
        (out_dir / "memes_manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return manifest


def _strip_c_comments(text: str) -> str:
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return text


def parse_teddyy_v3_ino(ino_path: Path) -> dict:
    """Parse FaceParams schema, EXPR_NAMES, EXPR_HUD, EXPR_PRESETS, and 5x7 glyphs."""
    raw = ino_path.read_text(encoding="utf-8")

    # 1. Struct FaceParams fields
    struct_m = re.search(r"struct\s+FaceParams\s*\{(.*?)\}\s*;", raw, re.DOTALL)
    if not struct_m:
        raise ValueError(f"Could not find struct FaceParams in {ino_path}")
    fields = re.findall(r"float\s+(\w+)\s*;", _strip_c_comments(struct_m.group(1)))
    if len(fields) != 25:
        raise ValueError(f"Expected 25 FaceParams fields, found {len(fields)}: {fields}")

    # 2. EXPR_NAMES
    names_m = re.search(r"EXPR_NAMES\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;", raw, re.DOTALL)
    if not names_m:
        raise ValueError("Missing EXPR_NAMES")
    expr_names = re.findall(r'"([^"]+)"', names_m.group(1))

    # 3. EXPR_HUD
    hud_m = re.search(r"EXPR_HUD\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;", raw, re.DOTALL)
    if not hud_m:
        raise ValueError("Missing EXPR_HUD")
    expr_hud = re.findall(r'"([^"]+)"', hud_m.group(1))

    if len(expr_names) != len(expr_hud):
        raise ValueError("EXPR_NAMES / EXPR_HUD count mismatch")

    # 4. EXPR_PRESETS
    presets_m = re.search(
        r"EXPR_PRESETS\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;", raw, re.DOTALL
    )
    if not presets_m:
        raise ValueError("Missing EXPR_PRESETS")
    cleaned_presets = _strip_c_comments(presets_m.group(1))
    rows = re.findall(r"\{([^{}]+)\}", cleaned_presets)
    if len(rows) != len(expr_names):
        raise ValueError(
            f"EXPR_PRESETS count {len(rows)} != EXPR_NAMES count {len(expr_names)}"
        )

    firmware_presets: Dict[str, dict] = {}
    for idx, (name, hud, row_str) in enumerate(zip(expr_names, expr_hud, rows)):
        vals = [
            float(tok.rstrip("fF"))
            for tok in re.split(r"\s*,\s*", row_str.strip())
            if tok.strip()
        ]
        if len(vals) != len(fields):
            raise ValueError(f"Preset {name} has {len(vals)} values, expected {len(fields)}")
        params = dict(zip(fields, vals))
        firmware_presets[name] = {
            "index": idx,
            "name": name,
            "hud": hud,
            "source": "02b_st7789_faces.ino",
            "is_firmware_exact": True,
            "params": params,
        }

    # Extended presets aligned with KhanhChos_Studio.html & protocol_schema.json
    # while keeping all 9 firmware presets 100% untouched.
    extended_presets: Dict[str, dict] = {
        "CURIOUS": {
            "index": 9,
            "name": "CURIOUS",
            "hud": "Teddyy*CURIOUS",
            "source": "studio_extended",
            "is_firmware_exact": False,
            "note": "Extended preset for Studio UI & golden_io_cases (curious/vision)",
            "params": {
                "eyeW": 46.0,
                "eyeH": 58.0,
                "eyeR": 16.0,
                "leftScaleY": 0.72,
                "rightScaleY": 1.06,
                "gazeX": 9.0,
                "gazeY": -6.0,
                "topLidL": 0.08,
                "topLidR": 0.0,
                "topTiltL": 0.20,
                "topTiltR": -0.10,
                "botArchL": 2.0,
                "botArchR": 0.0,
                "browLiftL": 3.0,
                "browLiftR": -6.0,
                "browTiltL": 0.22,
                "browTiltR": -0.18,
                "earLift": -1.0,
                "smileArch": 3.0,
                "blushAlpha": 0.10,
                "noseAlpha": 0.70,
                "pupilAlpha": 1.0,
                "themeR": 175.0,
                "themeG": 125.0,
                "themeB": 255.0,
            },
        },
        "SAD": {
            "index": 10,
            "name": "SAD",
            "hud": "Teddyy*SAD",
            "source": "studio_extended",
            "is_firmware_exact": False,
            "note": "Extended preset for Studio UI & golden_io_cases (sad empathy)",
            "params": {
                "eyeW": 46.0,
                "eyeH": 50.0,
                "eyeR": 15.0,
                "leftScaleY": 0.88,
                "rightScaleY": 0.88,
                "gazeX": 0.0,
                "gazeY": 6.0,
                "topLidL": 0.34,
                "topLidR": 0.34,
                "topTiltL": -0.26,
                "topTiltR": 0.26,
                "botArchL": 3.0,
                "botArchR": 3.0,
                "browLiftL": 4.0,
                "browLiftR": 4.0,
                "browTiltL": -0.28,
                "browTiltR": 0.28,
                "earLift": 5.5,
                "smileArch": -5.0,
                "blushAlpha": 0.05,
                "noseAlpha": 0.65,
                "pupilAlpha": 0.9,
                "themeR": 80.0,
                "themeG": 130.0,
                "themeB": 235.0,
            },
        },
    }

    # 5. Parse 5x7 Glyphs
    glyphs: Dict[str, List[int]] = {}
    single_glyph_pat = re.compile(
        r"static\s+const\s+uint8_t\s+(GLYPH_(?:SPACE|DOT|D_LOW|E_LOW|Y_LOW))\s*\[\s*5\s*\]\s*=\s*\{([^}]+)\}\s*;"
    )
    single_key_map = {
        "GLYPH_SPACE": " ",
        "GLYPH_DOT": "*",
        "GLYPH_D_LOW": "d",
        "GLYPH_E_LOW": "e",
        "GLYPH_Y_LOW": "y",
    }
    for gm in single_glyph_pat.finditer(raw):
        gname = gm.group(1)
        cols = [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", gm.group(2))]
        if len(cols) != 5:
            raise ValueError(f"Glyph {gname} expected 5 columns, got {len(cols)}")
        glyphs[single_key_map[gname]] = cols

    az_m = re.search(
        r"static\s+const\s+uint8_t\s+GLYPH_AZ\s*\[\s*26\s*\]\s*\[\s*5\s*\]\s*=\s*\{(.*?)\}\s*;",
        raw,
        re.DOTALL,
    )
    if not az_m:
        raise ValueError("Missing GLYPH_AZ[26][5]")
    az_rows = re.findall(r"\{([^}]+)\}", _strip_c_comments(az_m.group(1)))
    if len(az_rows) != 26:
        raise ValueError(f"Expected 26 GLYPH_AZ entries, found {len(az_rows)}")
    for i, row_s in enumerate(az_rows):
        cols = [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]+", row_s)]
        if len(cols) != 5:
            raise ValueError(f"GLYPH_AZ[{i}] expected 5 columns, got {len(cols)}")
        glyphs[chr(ord("A") + i)] = cols

    all_presets = dict(firmware_presets)
    all_presets.update(extended_presets)

    return {
        "schema_version": "1.0.0",
        "source_sketch": str(ino_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "display": {"width": 240, "height": 240},
        "param_fields": fields,
        "firmware_expr_names": expr_names,
        "firmware_expr_hud": expr_hud,
        "firmware_presets": firmware_presets,
        "extended_presets": extended_presets,
        "presets": all_presets,
        "font_5x7": {
            "width": 5,
            "height": 7,
            "advance_px": 6,
            "bit_order": "lsb_top_column_major",
            "glyphs": glyphs,
        },
    }


def build_presets(
    ino_path: Path = DEFAULT_FACES_INO,
    out_dir: Path = DEFAULT_SIM_ASSETS,
    write_files: bool = True,
) -> dict:
    """Parse 02b_st7789_faces.ino and write sim/assets/teddyy_v3_presets.json."""
    data = parse_teddyy_v3_ino(ino_path)
    if write_files:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "teddyy_v3_presets.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return data


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build offline PNG memes & Teddyy v3 presets from firmware test assets."
    )
    parser.add_argument(
        "--meme-header",
        type=Path,
        default=DEFAULT_MEME_HEADER,
        help="Path to tests/arduino/02c_teddyy_meme/meme_assets.h",
    )
    parser.add_argument(
        "--faces-ino",
        type=Path,
        default=DEFAULT_FACES_INO,
        help="Path to tests/arduino/02b_st7789_faces/02b_st7789_faces.ino",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_SIM_ASSETS,
        help="Destination directory for generated assets (default: sim/assets)",
    )
    parser.add_argument(
        "--verify-json",
        action="store_true",
        help="Output raw RGB565 FNV1a-64 + SHA256 verification JSON to stdout for C++ parity checks",
    )
    args = parser.parse_args(argv)

    memes_manifest = build_memes(
        header_path=args.meme_header,
        out_dir=args.out_dir,
        write_files=not args.verify_json,
    )
    presets_data = build_presets(
        ino_path=args.faces_ino,
        out_dir=args.out_dir,
        write_files=not args.verify_json,
    )

    if args.verify_json:
        report = {
            "width": memes_manifest["width"],
            "height": memes_manifest["height"],
            "pixels": memes_manifest["pixels"],
            "count": memes_manifest["count"],
            "endianness": memes_manifest["endianness"],
            "memes": [
                {
                    "index": m["index"],
                    "name": m["name"],
                    "array_name": m["array_name"],
                    "rleLen": m["rleLen"],
                    "pixel_count": m["pixel_count"],
                    "raw_rgb565_sha256": m["raw_rgb565_sha256"],
                    "raw_rgb565_fnv1a64": m["raw_rgb565_fnv1a64"],
                    "raw_rgb565_fnv1a64_u16": m["raw_rgb565_fnv1a64_u16"],
                    "png_sha256": m["png_sha256"],
                }
                for m in memes_manifest["memes"]
            ],
            "firmware_preset_count": len(presets_data["firmware_presets"]),
            "total_preset_count": len(presets_data["presets"]),
            "glyph_count": len(presets_data["font_5x7"]["glyphs"]),
        }
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(
            f"[asset_bridge] Wrote {memes_manifest['count']} memes to {args.out_dir / 'memes'} "
            f"and {len(presets_data['presets'])} Teddyy presets ({len(presets_data['font_5x7']['glyphs'])} glyphs) "
            f"to {args.out_dir}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
