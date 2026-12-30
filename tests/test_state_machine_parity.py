"""Cross-language state machine, Vietnamese intent, RLE16, and 02b SDF preset parity tests."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services import asset_bridge  # noqa: E402
from services.ai_adapter import MockAdapter  # noqa: E402
from shared.state_machine import DeviceStateMachine, load_protocol_schema  # noqa: E402

GOLDEN_CASES_PATH = REPO_ROOT / "shared" / "golden_io_cases.json"
SIM_STATE_MACHINE_JS = REPO_ROOT / "sim" / "js" / "state_machine.js"
MEMES_MANIFEST_PATH = REPO_ROOT / "sim" / "assets" / "memes_manifest.json"
TEDDYY_PRESETS_PATH = REPO_ROOT / "sim" / "assets" / "teddyy_v3_presets.json"
MEME_HEADER_PATH = REPO_ROOT / "tests" / "arduino" / "02c_teddyy_meme" / "meme_assets.h"
FACES_INO_PATH = REPO_ROOT / "tests" / "arduino" / "02b_st7789_faces" / "02b_st7789_faces.ino"
HOST_DIR = REPO_ROOT / "tests" / "host"
SAMPLES_DIR = REPO_ROOT / "services" / "samples"


def _compile_and_run_host_cpp(cpp_path: Path, exe_name: str, extra_args: list[str] | None = None) -> tuple[str, dict | str]:
    """Compile and execute a host C++17 parity binary, returning ('OK', json) or ('BLOCKED', reason)."""
    gpp = shutil.which("g++")
    if not gpp:
        return "BLOCKED", "g++ not found on PATH"

    with tempfile.TemporaryDirectory(prefix="khanhchos_cpp_") as tmp:
        exe_path = Path(tmp) / exe_name
        cmd = [gpp, "-std=c++17", "-O2", "-Wall", "-Wextra", *(extra_args or []), str(cpp_path), "-o", str(exe_path)]
        try:
            cproc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        except OSError as exc:
            return "BLOCKED", f"g++ blocked by environment/sandbox: {exc}"

        combined = (cproc.stdout + "\n" + cproc.stderr).strip()
        if cproc.returncode != 0:
            if "Illegal System DLL Relocation" in combined or "Access is denied" in combined or cproc.returncode < 0 or cproc.returncode > 1:
                return "BLOCKED", f"g++ blocked in current environment (exit={cproc.returncode}): {combined}"
            raise AssertionError(f"C++ compile failed for {cpp_path.name} (exit={cproc.returncode}):\n{combined}")

        try:
            rproc = subprocess.run([str(exe_path)], cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        except OSError as exc:
            return "BLOCKED", f"Compiled binary blocked by environment/sandbox: {exc}"

        if rproc.returncode != 0:
            raise AssertionError(
                f"{exe_name} exited with {rproc.returncode}:\nstdout={rproc.stdout}\nstderr={rproc.stderr}"
            )
        return "OK", json.loads(rproc.stdout)


class TestStateMachineParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = load_protocol_schema()
        cls.golden = json.loads(GOLDEN_CASES_PATH.read_text(encoding="utf-8"))

    def test_python_state_machine_golden_transitions(self) -> None:
        for case in self.golden["state_transition_cases"]:
            with self.subTest(case=case["name"]):
                sm = DeviceStateMachine(case["start"], schema=self.schema)
                for target, expected in case["steps"]:
                    prev = sm.get_state()
                    actual = sm.transition_to(target)
                    self.assertEqual(
                        actual,
                        expected,
                        f"{case['name']}: transition {prev} -> {target} expected {expected}, got {actual}",
                    )
                    if expected:
                        self.assertEqual(sm.get_state(), target)
                    else:
                        self.assertEqual(sm.get_state(), prev)

    def test_node_js_state_machine_exact_parity(self) -> None:
        if not SIM_STATE_MACHINE_JS.is_file():
            self.skipTest(f"{SIM_STATE_MACHINE_JS} not present yet (awaiting Role D)")

        node = shutil.which("node")
        if not node:
            self.skipTest("node executable not found on PATH")

        js_script = r"""
const fs = require('fs');
const path = require('path');
const { pathToFileURL } = require('url');

(async () => {
  const jsFile = process.argv[1];
  const goldenPath = process.argv[2];
  const schemaPath = process.argv[3];
  const golden = JSON.parse(fs.readFileSync(goldenPath, 'utf8'));
  const schema = JSON.parse(fs.readFileSync(schemaPath, 'utf8'));

  let mod;
  try {
    mod = require(jsFile);
  } catch (err) {
    mod = await import(pathToFileURL(jsFile).href);
  }
  const Ctor = mod.DeviceStateMachine || (mod.default && mod.default.DeviceStateMachine) || mod.default;
  if (!Ctor) {
    throw new Error('Could not find DeviceStateMachine export in ' + jsFile);
  }

  const out = [];
  for (const tc of golden.state_transition_cases) {
    let sm;
    try {
      sm = new Ctor(tc.start, schema);
    } catch (_) {
      sm = new Ctor({ initialState: tc.start, schema });
    }
    const steps = [];
    for (const [target, _expected] of tc.steps) {
      const ok = typeof sm.transitionTo === 'function' ? sm.transitionTo(target) : sm.transition_to(target);
      const st = typeof sm.getState === 'function' ? sm.getState() : (typeof sm.get_state === 'function' ? sm.get_state() : sm.state);
      steps.push([target, Boolean(ok), st]);
    }
    out.push({ name: tc.name, steps });
  }
  process.stdout.write(JSON.stringify(out));
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        proc = subprocess.run(
            [node, "-e", js_script, str(SIM_STATE_MACHINE_JS), str(GOLDEN_CASES_PATH), str(REPO_ROOT / "shared" / "protocol_schema.json")],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node parity run failed:\n{proc.stderr}\n{proc.stdout}")
        js_results = json.loads(proc.stdout)

        py_results = []
        for tc in self.golden["state_transition_cases"]:
            sm = DeviceStateMachine(tc["start"], schema=self.schema)
            steps = []
            for target, _expected in tc["steps"]:
                ok = sm.transition_to(target)
                steps.append([target, bool(ok), sm.get_state()])
            py_results.append({"name": tc["name"], "steps": steps})

        self.assertEqual(js_results, py_results)

    def test_vietnamese_intent_cases_via_mock_adapter(self) -> None:
        adapter = MockAdapter()
        cases = self.golden["intent_cases"]
        self.assertEqual(len(cases), 6)

        for case in cases:
            with self.subTest(case=case["id"]):
                res = adapter.process_text(case["input"], scene_id=case.get("scene_id"))
                self.assertTrue(res.ok)
                self.assertEqual(res.emotion, case["expected_emotion"])
                self.assertEqual(res.faces_02b, case["expected_faces_02b"])
                self.assertEqual(res.meme_02c, case["expected_meme_02c"])
                self.assertEqual(res.audio_sample, case["audio_sample"])
                self.assertIn(case["reply_contains"].lower(), res.reply.lower())
                self.assertTrue((SAMPLES_DIR / res.audio_sample).is_file())

                # Verify device state cycle ends in expected_final_state ('idle')
                sm = DeviceStateMachine("idle", schema=self.schema)
                self.assertTrue(sm.transition_to("listening"))
                self.assertTrue(sm.transition_to("speaking"))
                self.assertTrue(sm.transition_to("idle"))
                self.assertEqual(sm.get_state(), case["expected_final_state"])

    def test_asset_bridge_memes_pngs_and_fnv1a_parity(self) -> None:
        self.assertTrue(MEMES_MANIFEST_PATH.is_file(), f"Missing {MEMES_MANIFEST_PATH}")
        manifest = json.loads(MEMES_MANIFEST_PATH.read_text(encoding="utf-8"))
        self.assertEqual(manifest["width"], 240)
        self.assertEqual(manifest["height"], 240)
        self.assertEqual(manifest["pixels"], 57600)
        self.assertEqual(manifest["count"], 8)
        self.assertEqual(len(manifest["memes"]), 8)

        recomputed = asset_bridge.build_memes(MEME_HEADER_PATH, write_files=False)
        for m_disk, m_live in zip(manifest["memes"], recomputed["memes"]):
            self.assertEqual(m_disk["name"], m_live["name"])
            self.assertEqual(m_disk["rleLen"], m_live["rleLen"])
            self.assertEqual(m_disk["raw_rgb565_fnv1a64"], m_live["raw_rgb565_fnv1a64"])
            self.assertEqual(m_disk["raw_rgb565_fnv1a64_u16"], m_live["raw_rgb565_fnv1a64_u16"])
            self.assertEqual(m_disk["raw_rgb565_sha256"], m_live["raw_rgb565_sha256"])

            png_path = REPO_ROOT / "sim" / "assets" / m_disk["png_file"]
            self.assertTrue(png_path.is_file(), f"Missing decoded meme PNG {png_path}")
            with Image.open(png_path) as im:
                self.assertEqual(im.size, (240, 240))
                self.assertEqual(im.mode, "RGB")

    def test_teddyy_v3_presets_match_02b_ino(self) -> None:
        self.assertTrue(TEDDYY_PRESETS_PATH.is_file(), f"Missing {TEDDYY_PRESETS_PATH}")
        disk_presets = json.loads(TEDDYY_PRESETS_PATH.read_text(encoding="utf-8"))
        parsed_ino = asset_bridge.parse_teddyy_v3_ino(FACES_INO_PATH)

        expected_names = ["IDLE", "HAPPY", "LISTEN", "THINK", "SPEAK", "WINK", "WOW", "LOVE", "SLEEP"]
        self.assertEqual(disk_presets["firmware_expr_names"], expected_names)
        self.assertEqual(parsed_ino["firmware_expr_names"], expected_names)

        for name in expected_names:
            self.assertEqual(
                disk_presets["firmware_presets"][name]["params"],
                parsed_ino["firmware_presets"][name]["params"],
                f"Preset {name} mismatch between teddyy_v3_presets.json and 02b_st7789_faces.ino",
            )
        self.assertGreaterEqual(len(disk_presets["font_5x7"]["glyphs"]), 31)

    def test_js_renderer_modules_syntax_and_constants(self) -> None:
        face_js = REPO_ROOT / "sim" / "js" / "teddyy_face.js"
        meme_js = REPO_ROOT / "sim" / "js" / "teddyy_meme.js"
        if not face_js.is_file() or not meme_js.is_file():
            self.skipTest("sim/js/teddyy_face.js or teddyy_meme.js not present yet")

        node = shutil.which("node")
        if not node:
            self.skipTest("node executable not found on PATH")

        for js_file in (SIM_STATE_MACHINE_JS, face_js, meme_js):
            if js_file.is_file():
                chk = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True, check=False)
                self.assertEqual(chk.returncode, 0, f"JS syntax check failed for {js_file.name}: {chk.stderr}")

        face_src = face_js.read_text(encoding="utf-8")
        for expr in ("IDLE", "HAPPY", "LISTEN", "THINK", "SPEAK", "WINK", "WOW", "LOVE", "SLEEP", "CURIOUS", "SAD"):
            self.assertIn(f"{expr}:", face_src)

        meme_src = meme_js.read_text(encoding="utf-8")
        for mname in ("SLEEP", "JUDGE", "BEP", "CUTE", "HELLO", "ANGRY", "CHILL", "CHAD"):
            self.assertIn(f"'{mname}'", meme_src)

    def test_cpp_host_verify_rle16_parity(self) -> None:
        cpp_path = HOST_DIR / "verify_rle16.cpp"
        self.assertTrue(cpp_path.is_file())
        status, payload = _compile_and_run_host_cpp(
            cpp_path,
            "verify_rle16.exe",
            extra_args=["-I" + str(HOST_DIR / "shim")],
        )
        if status == "BLOCKED":
            self.skipTest(str(payload))

        assert isinstance(payload, dict)
        self.assertTrue(payload["all_ok"])
        self.assertEqual(payload["count"], 8)
        self.assertEqual(payload["pixels"], 57600)

        manifest = json.loads(MEMES_MANIFEST_PATH.read_text(encoding="utf-8"))
        for cpp_m, disk_m in zip(payload["memes"], manifest["memes"]):
            self.assertEqual(cpp_m["outPos"], 57600)
            self.assertTrue(cpp_m["ok"])
            self.assertEqual(cpp_m["name"], disk_m["name"])
            self.assertEqual(cpp_m["rleLen"], disk_m["rleLen"])
            self.assertEqual(cpp_m["raw_rgb565_fnv1a64"], disk_m["raw_rgb565_fnv1a64"])
            self.assertEqual(cpp_m["raw_rgb565_fnv1a64_u16"], disk_m["raw_rgb565_fnv1a64_u16"])

    def test_cpp_host_verify_02b_sdf_parity(self) -> None:
        cpp_path = HOST_DIR / "verify_02b_sdf.cpp"
        self.assertTrue(cpp_path.is_file())
        status, payload = _compile_and_run_host_cpp(cpp_path, "verify_02b_sdf.exe")
        if status == "BLOCKED":
            self.skipTest(str(payload))

        assert isinstance(payload, dict)
        self.assertTrue(payload["all_ok"])
        self.assertTrue(payload["source_ino_checked"])
        self.assertTrue(payload["rgb565_checks"]["math_ok"])
        self.assertEqual(payload["rgb565_checks"]["idle_theme_rgb565"], "0x175f")

        disk_presets = json.loads(TEDDYY_PRESETS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(payload["expr_count"], 9)
        for cpp_p in payload["presets"]:
            name = cpp_p["name"]
            self.assertIn(name, disk_presets["firmware_presets"])
            disk_params = disk_presets["firmware_presets"][name]["params"]
            for k, v in disk_params.items():
                self.assertAlmostEqual(
                    float(cpp_p["params"][k]),
                    float(v),
                    places=4,
                    msg=f"02b C++ vs JSON mismatch on {name}.{k}",
                )


if __name__ == "__main__":
    unittest.main()
