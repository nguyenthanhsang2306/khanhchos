"""WebSocket RFC 6455, Xiaozhi BinaryProtocol v1/v2/v3, fault recovery, AI probe honesty, and 100-turn soak tests."""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.ai_adapter import RealAIAdapter, probe_local_ai  # noqa: E402
from services.audio_fixtures import make_opus_frame, parse_opus_toc  # noqa: E402
from services.demo_server import KhanhChosDemoServer  # noqa: E402
from services.ws_protocol import (  # noqa: E402
    BINARY_TYPE_OPUS,
    connect_websocket,
    pack_binary,
    unpack_binary,
)
from services.xiaozhi_client import (  # noqa: E402
    XiaozhiClient,
    run_soak_test,
    test_abort_mid_stream,
    test_duplicate_session_prevention,
    test_headers_and_binary_protocols,
    test_hello_timeouts,
    test_mid_sentence_drop_and_reconnect,
)

SOAK_REPORT_PATH = REPO_ROOT / "tests" / "reports" / "soak_100_turns.json"


class TestWsProtocol(unittest.TestCase):
    def _run_with_server(self, coro_fn):
        async def runner():
            srv = KhanhChosDemoServer(host="127.0.0.1", port=0, hello_timeout_sec=5.0)
            port = await srv.start()
            try:
                return await coro_fn(srv, port)
            finally:
                await asyncio.sleep(0.05)
                await srv.close()

        return asyncio.run(runner())

    def test_binary_protocol_v1_v2_v3_codec_roundtrip(self) -> None:
        sample = make_opus_frame(7, 0.55)
        self.assertEqual(parse_opus_toc(sample)["toc_hex"], "0xf8")

        for pv in (1, 2, 3):
            with self.subTest(protocol_version=pv):
                framed = pack_binary(pv, sample, msg_type=BINARY_TYPE_OPUS, timestamp=420)
                decoded = unpack_binary(pv, framed)
                self.assertEqual(decoded.protocol_version, pv)
                self.assertEqual(decoded.payload, sample)
                if pv == 2:
                    self.assertEqual(decoded.timestamp, 420)
                    self.assertEqual(len(framed), 16 + len(sample))
                elif pv == 3:
                    self.assertEqual(len(framed), 4 + len(sample))
                else:
                    self.assertEqual(len(framed), len(sample))

    def test_headers_strict_rejection_and_binary_protocols_live(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            res = await test_headers_and_binary_protocols(ws_url)
            self.assertTrue(res["v1"]["ok"])
            self.assertTrue(res["v2"]["ok"])
            self.assertTrue(res["v3"]["ok"])

            # Verify strict_headers=1 rejects handshake missing required Xiaozhi headers
            with self.assertRaises(Exception):
                await connect_websocket(f"{ws_url}?strict_headers=1", headers={"Authorization": "Bearer x"})

        self._run_with_server(scenario)

    def test_full_listen_stt_llm_tts_stop_lifecycle_and_mcp(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            client = XiaozhiClient(ws_url, protocol_version=2, device_id="DEV-LIFECYCLE")
            await client.connect()
            try:
                ack = await client.handshake_hello()
                self.assertEqual(ack["state"], "idle")

                # Full listen -> stt -> llm -> tts -> stop -> idle
                await client.send_json({"type": "listen", "state": "start", "mode": "manual"})
                ev = await client.ws.recv_json()  # type: ignore[union-attr]
                self.assertEqual(ev["type"], "system")
                self.assertEqual(ev["state"], "listening")

                await client.send_binary_opus(make_opus_frame(1, 0.35), timestamp=60)
                await client.send_json({"type": "listen", "state": "stop", "text": "Xin chào"})

                seen_types = []
                tts_states = []
                while True:
                    raw = await asyncio.wait_for(client.ws.recv(), timeout=5.0)  # type: ignore[union-attr]
                    if isinstance(raw, bytes):
                        bf = unpack_binary(2, raw)
                        self.assertEqual(parse_opus_toc(bf.payload)["toc_hex"], "0xf8")
                        seen_types.append("binary")
                        continue
                    msg = json.loads(raw)
                    seen_types.append(msg["type"])
                    if msg["type"] == "tts":
                        tts_states.append(msg["state"])
                    if msg["type"] == "system" and msg["state"] == "idle":
                        break

                self.assertIn("stt", seen_types)
                self.assertIn("llm", seen_types)
                self.assertIn("audio_meta", seen_types)
                self.assertIn("binary", seen_types)
                self.assertIn("start", tts_states)
                self.assertIn("sentence_start", tts_states)
                self.assertIn("sentence_end", tts_states)
                self.assertEqual(tts_states[-1], "stop")

                # Exercise MCP RPC
                await client.send_json({"type": "mcp", "payload": {"jsonrpc": "2.0", "id": 1, "method": "ping"}})
                mcp_reply = await client.ws.recv_json()  # type: ignore[union-attr]
                self.assertEqual(mcp_reply["type"], "mcp")
                self.assertTrue(mcp_reply["payload"]["result"]["pong"])
            finally:
                await client.close()

        self._run_with_server(scenario)

    def test_abort_mid_stream_and_hello_timeout(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            abort_res = await test_abort_mid_stream(ws_url)
            self.assertTrue(abort_res["ok"])
            self.assertEqual(abort_res["stale_leaks"], 0)
            self.assertGreater(abort_res["next_turn_id"], abort_res["aborted_turn_id"])

            hello_res = await test_hello_timeouts(ws_url)
            self.assertTrue(hello_res["ok"])
            self.assertEqual(hello_res["server_error_code"], "HELLO_TIMEOUT")

        self._run_with_server(scenario)

    def test_mid_sentence_drop_reconnect_and_zero_duplicate_sessions(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            drop_res = await test_mid_sentence_drop_and_reconnect(ws_url)
            self.assertTrue(drop_res["ok"])
            self.assertTrue(drop_res["dropped_mid_sentence"])

            dup_res = await test_duplicate_session_prevention(ws_url)
            self.assertTrue(dup_res["ok"])
            self.assertEqual(dup_res["superseded_close_code"], 4001)

        self._run_with_server(scenario)

    def test_slow_server_no_amp_and_camera_off_faults(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            client = XiaozhiClient(ws_url, protocol_version=2, device_id="DEV-FAULTS")
            await client.connect()
            try:
                await client.handshake_hello()

                # 1. Slow server + no_amp subtitle-only mode
                await client.send_json({"type": "sim_fault", "fault": "slow_ms", "value": 40})
                _ = await client.ws.recv_json()  # type: ignore[union-attr]
                await client.send_json({"type": "sim_fault", "fault": "no_amp", "value": True})
                _ = await client.ws.recv_json()  # type: ignore[union-attr]

                turn = await client.run_text_turn("Xin chào", timeout=10.0)
                self.assertIn("Chào Sang", turn["llm"]["text"])
                self.assertTrue(turn["audio_metas"])
                for am in turn["audio_metas"]:
                    self.assertTrue(am["no_amp"])
                    self.assertEqual(am["rms_envelope"], [])

                # 2. camera_off blocks vision_request cleanly without crashing session
                await client.send_json({"type": "sim_fault", "fault": "clear"})
                _ = await client.ws.recv_json()  # type: ignore[union-attr]
                await client.send_json({"type": "sim_fault", "fault": "camera_off", "value": True})
                _ = await client.ws.recv_json()  # type: ignore[union-attr]

                await client.send_json({"type": "vision_request", "scene_id": "plant_window", "question": "Bạn thấy gì?"})
                saw_cam_err = False
                while True:
                    raw = await asyncio.wait_for(client.ws.recv(), timeout=5.0)  # type: ignore[union-attr]
                    if isinstance(raw, bytes):
                        continue
                    ev = json.loads(raw)
                    if ev.get("type") == "error" and ev.get("code") == "CAMERA_OFF":
                        saw_cam_err = True
                    if ev.get("type") == "system" and ev.get("state") == "idle":
                        break
                self.assertTrue(saw_cam_err)
            finally:
                await client.close()

        self._run_with_server(scenario)

    def test_local_ai_probe_honesty_and_http_api(self) -> None:
        # 1. RealAIAdapter pointing to closed local port MUST fail honestly, never fake AI
        adapter = RealAIAdapter(
            config={
                "llm": {
                    "provider": "ollama",
                    "ollama_url": "http://127.0.0.1:59997",
                    "timeout_sec": 0.4,
                }
            }
        )
        res = adapter.process_text("Xin chào")
        self.assertFalse(res.ok)
        self.assertEqual(res.error_code, "OLLAMA_UNREACHABLE")
        self.assertEqual(res.reply, "")

        # 2. Probe against dead Ollama port honestly marks ollama UNAVAILABLE
        probe = probe_local_ai(
            config={"llm": {"provider": "ollama", "ollama_url": "http://127.0.0.1:59997"}},
            timeout_sec=0.3,
        )
        comps = {c["id"]: c for c in probe["components"]}
        self.assertEqual(comps["ollama"]["status"], "UNAVAILABLE")
        self.assertFalse(probe["summary"]["real_llm_available"])
        self.assertEqual(probe["summary"]["recommended_mode"], "mock")

        # 3. Live HTTP /api/health and /api/ai/probe endpoints
        async def http_scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            def fetch(path: str) -> dict:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f"http://127.0.0.1:{port}{path}", timeout=5.0) as resp:
                    self.assertEqual(resp.status, 200)
                    return json.loads(resp.read().decode("utf-8"))

            health = await asyncio.to_thread(fetch, "/api/health")
            self.assertTrue(health["ok"])
            ai_probe = await asyncio.to_thread(fetch, "/api/ai/probe")
            self.assertIn("components", ai_probe)
            self.assertIn("summary", ai_probe)

        self._run_with_server(http_scenario)

    def test_100_turn_soak_writes_pc_measured_report(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> dict:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            return await run_soak_test(ws_url, turns=100, protocol_version=2)

        report = self._run_with_server(scenario)
        self.assertEqual(report["tag"], "[PC-Measured]")
        self.assertEqual(report["turns"], 100)
        self.assertGreaterEqual(report["monotonic_turn_id_final"], 100)
        self.assertGreater(report["total_binary_frames"], 100)
        self.assertIn("p95", report["latency_ms"])
        self.assertIn("peak", report["tracemalloc_bytes"])

        SOAK_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        SOAK_REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.assertTrue(SOAK_REPORT_PATH.is_file())


if __name__ == "__main__":
    unittest.main()
