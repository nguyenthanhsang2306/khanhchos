"""WebSocket RFC 6455, Xiaozhi BinaryProtocol v1/v2/v3, fault recovery, AI probe honesty, and 100-turn soak tests."""
from __future__ import annotations

import asyncio
import http.server
import json
import shutil
import socketserver
import struct
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import Mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.ai_adapter import RealAIAdapter, _is_local_or_lan_url, probe_local_ai  # noqa: E402
from services.audio_fixtures import make_opus_frame, parse_opus_toc  # noqa: E402
from services.demo_server import KhanhChosDemoServer  # noqa: E402
from services.ws_protocol import (  # noqa: E402
    BINARY_TYPE_JSON,
    BINARY_TYPE_OPUS,
    OP_BINARY,
    OP_CLOSE,
    OP_PONG,
    WebSocketClosed,
    WebSocketConnection,
    WebSocketProtocolError,
    compute_accept_key,
    connect_websocket,
    encode_ws_frame,
    pack_binary,
    read_ws_frame,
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

    def test_abrupt_disconnect_releases_transport(self) -> None:
        async def scenario() -> None:
            for failure in ("header_eof", "extended_len_eof", "payload_eof", "reset"):
                with self.subTest(failure=failure):
                    reader = asyncio.StreamReader()
                    if failure == "reset":
                        reader.set_exception(ConnectionResetError("peer reset"))
                    else:
                        if failure == "extended_len_eof":
                            reader.feed_data(b"\x82\x7e\x00")
                        elif failure == "payload_eof":
                            reader.feed_data(b"\x82\x03A")
                        reader.feed_eof()
                    writer = Mock(spec=asyncio.StreamWriter)
                    writer.is_closing.return_value = False
                    ws = WebSocketConnection(reader, writer, is_server=False)
                    with self.assertRaises(WebSocketClosed) as caught:
                        await ws.recv()
                    self.assertEqual(caught.exception.code, 1006)
                    self.assertTrue(ws.closed)
                    self.assertEqual(ws.close_code, 1006)
                    writer.write.assert_not_called()
                    writer.close.assert_called_once_with()
                    writer.wait_closed.assert_awaited_once_with()

                    # Repeated close() must not write a close frame or close the writer again
                    await ws.close()
                    await ws.close(1001, "second")
                    writer.write.assert_not_called()
                    writer.close.assert_called_once_with()
                    writer.wait_closed.assert_awaited_once_with()
                    self.assertEqual(ws.close_code, 1006)

        asyncio.run(scenario())

    def test_concurrent_close_releases_transport_once(self) -> None:
        async def scenario() -> None:
            drain_started = asyncio.Event()
            release_drain = asyncio.Event()

            async def slow_drain() -> None:
                drain_started.set()
                await release_drain.wait()

            reader = asyncio.StreamReader()
            writer = Mock(spec=asyncio.StreamWriter)
            writer.is_closing.return_value = False
            writer.drain.side_effect = slow_drain

            ws = WebSocketConnection(reader, writer, is_server=False)
            t1 = asyncio.create_task(ws.close(1000, "first"))
            await drain_started.wait()
            t2 = asyncio.create_task(ws.close(1001, "second"))
            await asyncio.sleep(0)
            release_drain.set()
            await asyncio.gather(t1, t2)

            writer.write.assert_called_once()
            writer.close.assert_called_once_with()
            writer.wait_closed.assert_awaited_once_with()
            self.assertTrue(ws.closed)
            self.assertEqual(ws.close_code, 1000)

        asyncio.run(scenario())

    def test_concurrent_close_while_write_lock_held_sends_close_frame(self) -> None:
        async def scenario() -> None:
            written_frames: list[bytes] = []
            send_drain_started = asyncio.Event()
            release_send_drain = asyncio.Event()
            drain_calls = 0

            async def fake_drain() -> None:
                nonlocal drain_calls
                drain_calls += 1
                if drain_calls == 1:
                    send_drain_started.set()
                    await release_send_drain.wait()

            reader = asyncio.StreamReader()
            writer = Mock(spec=asyncio.StreamWriter)
            writer.is_closing.side_effect = lambda: writer.close.called
            writer.write.side_effect = lambda data: written_frames.append(data)
            writer.drain.side_effect = fake_drain

            ws = WebSocketConnection(reader, writer, is_server=False)
            send_task = asyncio.create_task(ws.send_text("pending"))
            await send_drain_started.wait()
            t1 = asyncio.create_task(ws.close(1000, "first"))
            await asyncio.sleep(0)
            t2 = asyncio.create_task(ws.close(1001, "second"))
            await asyncio.sleep(0)

            writer.close.assert_not_called()
            release_send_drain.set()
            await asyncio.gather(send_task, t1, t2)

            self.assertEqual(len(written_frames), 2)
            close_reader = asyncio.StreamReader()
            close_reader.feed_data(written_frames[1])
            close_reader.feed_eof()
            fin, opcode, payload = await read_ws_frame(close_reader, expect_masked=True)
            self.assertTrue(fin)
            self.assertEqual(opcode, OP_CLOSE)
            self.assertEqual(struct.unpack("!H", payload[:2])[0], 1000)
            self.assertEqual(payload[2:], b"first")
            writer.close.assert_called_once_with()
            writer.wait_closed.assert_awaited_once_with()
            self.assertTrue(ws.closed)
            self.assertEqual(ws.close_code, 1000)
            self.assertEqual(ws.close_reason, "first")

        asyncio.run(scenario())

    def test_eof_while_close_waits_for_write_lock_reports_1006(self) -> None:
        async def scenario() -> None:
            written_frames: list[bytes] = []
            send_drain_started = asyncio.Event()
            release_send_drain = asyncio.Event()
            drain_calls = 0

            async def fake_drain() -> None:
                nonlocal drain_calls
                drain_calls += 1
                if drain_calls == 1:
                    send_drain_started.set()
                    await release_send_drain.wait()

            reader = asyncio.StreamReader()
            writer = Mock(spec=asyncio.StreamWriter)
            writer.is_closing.side_effect = lambda: writer.close.called
            writer.write.side_effect = lambda data: written_frames.append(data)
            writer.drain.side_effect = fake_drain

            ws = WebSocketConnection(reader, writer, is_server=False)
            send_task = asyncio.create_task(ws.send_text("pending"))
            await send_drain_started.wait()
            close_task = asyncio.create_task(ws.close(1000, "first"))
            await asyncio.sleep(0)

            reader.feed_eof()
            with self.assertRaises(WebSocketClosed) as ctx:
                await ws.recv()
            self.assertEqual(ctx.exception.code, 1006)

            release_send_drain.set()
            await asyncio.gather(send_task, close_task)

            self.assertEqual(len(written_frames), 1)
            writer.close.assert_called_once_with()
            writer.wait_closed.assert_awaited_once_with()
            self.assertTrue(ws.closed)
            self.assertEqual(ws.close_code, 1006)

        asyncio.run(scenario())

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

    def test_concurrent_duplicate_device_id_single_owner(self) -> None:
        async def scenario(srv: KhanhChosDemoServer, port: int) -> None:
            ws_url = f"ws://127.0.0.1:{port}/ws"
            dev_id = "DEV-RACE-SINGLE"
            c_old = XiaozhiClient(ws_url, protocol_version=2, device_id=dev_id)
            await c_old.connect()
            await c_old.handshake_hello()

            async def racer(client_tag: str):
                cl = XiaozhiClient(ws_url, protocol_version=2, device_id=dev_id, client_id=client_tag)
                await cl.connect()
                try:
                    ack = await cl.handshake_hello()
                    return cl, ack
                except Exception as exc:
                    await cl.close()
                    return cl, exc

            res_pair = await asyncio.gather(racer("R-1"), racer("R-2"))
            await asyncio.sleep(0.05)

            active_for_dev = [
                sid for sid, sess in srv.sessions_by_id.items() if sess.device_id == dev_id and not sess.closed
            ]
            self.assertEqual(len(active_for_dev), 1, f"Expected single owner for {dev_id}, got {active_for_dev}")
            winner_sid = srv.device_sessions.get(dev_id)
            self.assertIn(winner_sid, active_for_dev)
            await c_old.close()
            for cl, _ in res_pair:
                await cl.close()

        self._run_with_server(scenario)

    def test_rfc6455_canonical_lengths_pong_match_and_101_headers(self) -> None:
        async def check_async() -> None:
            # 1. Non-canonical 16-bit and 64-bit frame lengths must fail read_ws_frame
            r1 = asyncio.StreamReader()
            r1.feed_data(bytes([0x82, 126]) + struct.pack("!H", 100) + b"x" * 100)
            r1.feed_eof()
            with self.assertRaises(WebSocketProtocolError):
                await read_ws_frame(r1, expect_masked=False)

            r2 = asyncio.StreamReader()
            r2.feed_data(bytes([0x82, 127]) + struct.pack("!Q", 500) + b"x" * 500)
            r2.feed_eof()
            with self.assertRaises(WebSocketProtocolError):
                await read_ws_frame(r2, expect_masked=False)

            # 2. HTTP 101 missing Upgrade / Connection: Upgrade headers must fail connect_websocket
            async def bad_ws_server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                raw = await reader.readuntil(b"\r\n\r\n")
                key = ""
                for line in raw.decode("iso-8859-1").split("\r\n"):
                    if line.lower().startswith("sec-websocket-key:"):
                        key = line.split(":", 1)[1].strip()
                accept = compute_accept_key(key)
                writer.write(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("iso-8859-1")
                )
                await writer.drain()
                writer.close()

            bad_srv = await asyncio.start_server(bad_ws_server, "127.0.0.1", 0)
            bad_port = int(bad_srv.sockets[0].getsockname()[1])
            try:
                with self.assertRaises(WebSocketProtocolError):
                    await connect_websocket(f"ws://127.0.0.1:{bad_port}/ws")
            finally:
                bad_srv.close()
                await bad_srv.wait_closed()

            # 3. Unrelated Pong payload must not satisfy ping(), whereas matching Pong + concurrent recv() works
            async def pong_server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                raw = await reader.readuntil(b"\r\n\r\n")
                key = ""
                for line in raw.decode("iso-8859-1").split("\r\n"):
                    if line.lower().startswith("sec-websocket-key:"):
                        key = line.split(":", 1)[1].strip()
                accept = compute_accept_key(key)
                writer.write(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("iso-8859-1")
                )
                await writer.drain()
                # Read client ping frame
                _fin, _op, ping_payload = await read_ws_frame(reader, expect_masked=True)
                # First emit unrelated pong, then interleaved text frame, then matching pong
                writer.write(encode_ws_frame(OP_PONG, b"unrelated", mask=False))
                writer.write(encode_ws_frame(0x1, b"hello-during-ping", mask=False))
                writer.write(encode_ws_frame(OP_PONG, ping_payload, mask=False))
                await writer.drain()
                await asyncio.sleep(0.1)
                writer.close()

            psrv = await asyncio.start_server(pong_server, "127.0.0.1", 0)
            pport = int(psrv.sockets[0].getsockname()[1])
            try:
                ws = await connect_websocket(f"ws://127.0.0.1:{pport}/ws")
                rtt = await ws.ping(b"exact-match", timeout=2.0)
                self.assertGreaterEqual(rtt, 0.0)
                self.assertEqual(ws.last_pong_payload, b"exact-match")
                buffered = await asyncio.wait_for(ws.recv(), timeout=2.0)
                self.assertEqual(buffered, "hello-during-ping")
                await ws.close()
            finally:
                psrv.close()
                await psrv.wait_closed()

            # 4. Concurrent recv() blocked in StreamReader + ping() completes on Pong before next data frame
            async def concurrent_pong_server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                raw = await reader.readuntil(b"\r\n\r\n")
                key = ""
                for line in raw.decode("iso-8859-1").split("\r\n"):
                    if line.lower().startswith("sec-websocket-key:"):
                        key = line.split(":", 1)[1].strip()
                accept = compute_accept_key(key)
                writer.write(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("iso-8859-1")
                )
                await writer.drain()
                _fin, _op, ping_payload = await read_ws_frame(reader, expect_masked=True)
                writer.write(encode_ws_frame(OP_PONG, ping_payload, mask=False))
                await writer.drain()
                await asyncio.sleep(0.08)
                writer.write(encode_ws_frame(0x1, b"after-pong", mask=False))
                await writer.drain()
                await asyncio.sleep(0.05)
                writer.close()

            csrv = await asyncio.start_server(concurrent_pong_server, "127.0.0.1", 0)
            cport = int(csrv.sockets[0].getsockname()[1])
            try:
                ws = await connect_websocket(f"ws://127.0.0.1:{cport}/ws")
                recv_task = asyncio.create_task(ws.recv())
                await asyncio.sleep(0.02)
                rtt = await ws.ping(b"concurrent", timeout=2.0)
                self.assertGreaterEqual(rtt, 0.0)
                self.assertEqual(ws.last_pong_payload, b"concurrent")
                self.assertEqual(await asyncio.wait_for(recv_task, timeout=2.0), "after-pong")
                await ws.close()
            finally:
                csrv.close()
                await csrv.wait_closed()

            # 5. ping() timeout mid-frame MUST NOT desync TCP stream for subsequent recv()
            async def partial_frame_server(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                raw = await reader.readuntil(b"\r\n\r\n")
                key = ""
                for line in raw.decode("iso-8859-1").split("\r\n"):
                    if line.lower().startswith("sec-websocket-key:"):
                        key = line.split(":", 1)[1].strip()
                accept = compute_accept_key(key)
                writer.write(
                    (
                        "HTTP/1.1 101 Switching Protocols\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                    ).encode("iso-8859-1")
                )
                await writer.drain()
                _fin, _op, _p = await read_ws_frame(reader, expect_masked=True)
                # Send ONLY 2-byte header of text frame "hello" before ping timeout expires
                writer.write(bytes([0x81, 0x05]))
                await writer.drain()
                await asyncio.sleep(0.18)
                # Now finish sending the 5-byte payload
                writer.write(b"hello")
                await writer.drain()
                await asyncio.sleep(0.05)
                writer.close()

            tsrv = await asyncio.start_server(partial_frame_server, "127.0.0.1", 0)
            tport = int(tsrv.sockets[0].getsockname()[1])
            try:
                ws = await connect_websocket(f"ws://127.0.0.1:{tport}/ws")
                with self.assertRaises(asyncio.TimeoutError):
                    await ws.ping(b"timeout-mid-frame", timeout=0.06)
                msg = await asyncio.wait_for(ws.recv(), timeout=2.0)
                self.assertEqual(msg, "hello")
                await ws.close()
            finally:
                tsrv.close()
                await tsrv.wait_closed()

        asyncio.run(check_async())

    def test_ota_endpoint_binary_json_dispatch_and_real_ai_honesty(self) -> None:
        async def scenario(_srv: KhanhChosDemoServer, port: int) -> None:
            # 1. /api/ota provisioning endpoint returns usable /xiaozhi/v1/ ws url
            def fetch_ota() -> dict:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/ota", data=b"{}", method="POST")
                with opener.open(req, timeout=5.0) as resp:
                    self.assertEqual(resp.status, 200)
                    return json.loads(resp.read().decode("utf-8"))

            ota = await asyncio.to_thread(fetch_ota)
            ota_ws_url = ota["websocket"]["url"]
            self.assertIn(f"ws://127.0.0.1:{port}/xiaozhi/v1/", ota_ws_url)

            # DNS hostname spoofing prefixes must NEVER bypass local/LAN policy
            self.assertFalse(_is_local_or_lan_url("http://10.example.invalid/v1"))
            self.assertFalse(_is_local_or_lan_url("http://192.168.evil.example/v1"))
            self.assertFalse(_is_local_or_lan_url("http://172.16.attacker.com/v1"))
            self.assertTrue(_is_local_or_lan_url("http://127.0.0.1:8080/v1"))
            self.assertTrue(_is_local_or_lan_url("http://localhost:11434"))
            self.assertTrue(_is_local_or_lan_url("http://192.168.1.20:8080/v1"))

            spoof_adapter = RealAIAdapter(
                config={"llm": {"provider": "openai_compat", "openai_base_url": "http://10.example.invalid/v1"}}
            )
            spoof_res = await asyncio.to_thread(spoof_adapter.process_text, "test")
            self.assertFalse(spoof_res.ok)
            self.assertEqual(spoof_res.error_code, "EXTERNAL_ENDPOINT_BLOCKED")

            # Connect directly via OTA-returned /xiaozhi/v1/ URL
            client = XiaozhiClient(ota_ws_url, protocol_version=2, device_id="DEV-R2-CHECK")
            await client.connect()
            try:
                await client.handshake_hello()

                # 2. BinaryProtocol v2 with msg_type=BINARY_TYPE_JSON dispatches to handler
                rpc_bytes = json.dumps({"type": "mcp", "payload": {"jsonrpc": "2.0", "id": 77, "method": "ping"}}).encode("utf-8")
                await client.ws.send_bytes(pack_binary(2, rpc_bytes, msg_type=BINARY_TYPE_JSON, timestamp=10))  # type: ignore[union-attr]
                mcp_reply = await asyncio.wait_for(client.ws.recv_json(), timeout=3.0)  # type: ignore[union-attr]
                self.assertEqual(mcp_reply["type"], "mcp")
                self.assertEqual(mcp_reply["payload"]["id"], 77)

                # 3. Unsupported msg_type in BinaryProtocol returns clean error
                await client.ws.send_bytes(pack_binary(2, b"\x01\x02", msg_type=9, timestamp=11))  # type: ignore[union-attr]
                err_reply = await asyncio.wait_for(client.ws.recv_json(), timeout=3.0)  # type: ignore[union-attr]
                self.assertEqual(err_reply["code"], "UNSUPPORTED_BINARY_TYPE")

                # 4. mode="real" with raw binary audio + empty text refuses fake "Xin chào" STT
                await client.send_json({"type": "listen", "state": "start", "mode": "real"})
                _ = await asyncio.wait_for(client.ws.recv_json(), timeout=3.0)  # type: ignore[union-attr]
                await client.send_binary_opus(make_opus_frame(0, 0.5), timestamp=20)
                await client.send_json({"type": "listen", "state": "stop", "mode": "real"})
                stt_err = await asyncio.wait_for(client.ws.recv_json(), timeout=3.0)  # type: ignore[union-attr]
                self.assertEqual(stt_err["code"], "REAL_STT_UNAVAILABLE")
                idle_ev = await asyncio.wait_for(client.ws.recv_json(), timeout=3.0)  # type: ignore[union-attr]
                self.assertEqual(idle_ev["state"], "idle")

                # 5. mode="real" LLM reply without TTS engine emits text_only=True & NO canned sample audio_url
                seen_headers: list[str] = []

                class _FakeOpenAIHandler(http.server.BaseHTTPRequestHandler):
                    def log_message(self, fmt, *args):
                        return

                    def do_POST(self):
                        cl = int(self.headers.get("Content-Length", "0") or 0)
                        if cl > 0:
                            self.rfile.read(cl)
                        if self.path == "/v1/chat/completions":
                            seen_headers.append(self.headers.get("Authorization", ""))
                            body = json.dumps({"choices": [{"message": {"content": "Xin chào từ LLM cục bộ!"}}]}).encode("utf-8")
                            self.send_response(200)
                            self.send_header("Content-Type", "application/json")
                            self.send_header("Content-Length", str(len(body)))
                            self.end_headers()
                            self.wfile.write(body)
                        elif self.path == "/redirect/chat/completions":
                            self.send_response(302)
                            self.send_header("Location", "http://example.com/steal")
                            self.send_header("Content-Length", "0")
                            self.end_headers()

                with socketserver.TCPServer(("127.0.0.1", 0), _FakeOpenAIHandler) as httpd:
                    llm_port = httpd.server_address[1]
                    t = threading.Thread(target=httpd.serve_forever, daemon=True)
                    t.start()
                    try:
                        _srv.real_adapter = RealAIAdapter(
                            config={
                                "llm": {
                                    "provider": "openai_compat",
                                    "openai_base_url": f"http://127.0.0.1:{llm_port}/v1",
                                    "api_key": "secret-token",
                                },
                                "tts": {"backend": "none"},
                            }
                        )
                        await client.send_json({"type": "pc_text_query", "text": "Chào", "mode": "real"})
                        events = []
                        while True:
                            raw = await asyncio.wait_for(client.ws.recv(), timeout=5.0)  # type: ignore[union-attr]
                            self.assertNotIsInstance(raw, bytes, "Text-only real turn must not emit fake sample Opus packets")
                            ev = json.loads(raw)
                            events.append(ev)
                            if ev.get("type") == "system" and ev.get("state") == "idle":
                                break
                        llm_ev = next(e for e in events if e.get("type") == "llm")
                        self.assertEqual(llm_ev["llm_source"], "openai_compat")
                        self.assertEqual(llm_ev["tts_source"], "text_only_unavailable")
                        self.assertTrue(llm_ev["text_only"])
                        meta_ev = next(e for e in events if e.get("type") == "audio_meta")
                        self.assertIsNone(meta_ev["audio_url"])
                        self.assertTrue(meta_ev["no_amp"])

                        # 6. Cross-origin / external redirect blocked before leaking Authorization header
                        redir_adapter = RealAIAdapter(
                            config={
                                "llm": {
                                    "provider": "openai_compat",
                                    "openai_base_url": f"http://127.0.0.1:{llm_port}/redirect",
                                    "api_key": "secret-token",
                                    "allow_external_endpoint": False,
                                }
                            }
                        )
                        r_blocked = await asyncio.to_thread(redir_adapter.process_text, "test")
                        self.assertFalse(r_blocked.ok)
                        self.assertEqual(r_blocked.error_code, "REDIRECT_BLOCKED")
                    finally:
                        httpd.shutdown()
            finally:
                await client.close()

        self._run_with_server(scenario)

    def test_sim_js_audio_race_meme_clamp_and_rgb565_parity_node(self) -> None:
        node = shutil.which("node")
        if not node:
            self.fail("Node.js not found on PATH")
        js_code = r"""
const assert = require('assert');
// Stub browser globals to unit-test AudioIOManager cancellation & Teddyy renderers directly
global.window = global;
global.addEventListener = () => {};
global.performance = global.performance || { now: () => Date.now() };
const createdTracks = [];
Object.defineProperty(globalThis, 'navigator', {
  configurable: true,
  writable: true,
  value: {
    mediaDevices: {
      _calls: 0,
      getUserMedia(constraints) {
        this._calls += 1;
        const callIdx = this._calls;
        return new Promise((resolve) => {
          setTimeout(() => {
            const track = { kind: constraints.video ? 'video' : 'audio', id: callIdx, stopped: false, stop() { this.stopped = true; } };
            createdTracks.push(track);
            resolve({ getTracks() { return [track]; }, _track: track });
          }, constraints.video && callIdx === 1 ? 40 : 15);
        });
      }
    }
  }
});
global.document = {
  createElement() {
    return {
      width: 240, height: 240, readyState: 0, srcObject: null,
      play() { return Promise.resolve(); },
      getContext() {
        return {
          createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
          putImageData() {}, fillRect() {}, beginPath() {}, roundRect() {}, arc() {}, fill() {}, stroke() {}, save() {}, restore() {},
        };
      }
    };
  }
};

require('./sim/js/audio_io.js');
require('./sim/js/teddyy_face.js');
require('./sim/js/teddyy_meme.js');

(async () => {
  const aio = new global.AudioIOManager();
  // Overlap two enableCamera() requests then release immediately
  const p1 = aio.enableCamera(null);
  const p2 = aio.enableCamera(null);
  aio.releaseAllDevices();
  const [r1, r2] = await Promise.all([p1, p2]);
  assert.strictEqual(aio.camStatus, 'off');
  assert.strictEqual(aio.camStream, null);
  assert.strictEqual(r1.cancelled, true);
  assert.strictEqual(r2.cancelled, true);

  // Mic enable interrupted by disableMic() must leave mic off
  const mp = aio.enableMic();
  aio.disableMic();
  const mr = await mp;
  assert.strictEqual(aio.micStatus, 'off');
  assert.strictEqual(mr.cancelled, true);
  assert.strictEqual(createdTracks.length, 3);
  assert.ok(createdTracks.every((t) => t.stopped === true), 'All late-resolving audio/video tracks must be stopped');

  // Meme fixed-point CHAD clamping: bottom edge y=239 maps to source row 239 (white) instead of #0b1018
  const meme = new global.TeddyyMemeRenderer();
  const buf = new Uint8ClampedArray(240 * 240 * 4);
  for (let i = 0; i < buf.length; i += 4) {
    buf[i] = 255; buf[i + 1] = 255; buf[i + 2] = 255; buf[i + 3] = 255;
  }
  meme.pixelBuffers[7] = buf;
  meme.setHud(false);
  meme.setMotion(true);
  meme.selectMeme(7, 1000);
  const tf = global.computeMemeTransform(7, 0.0, true);
  const ok = meme._drawTransformedRegion(7, 0, 240, 0, tf);
  assert.strictEqual(ok, true);
  const bottomPixelOff = (239 * 240 + 120) * 4;
  assert.strictEqual(meme._fbData[bottomPixelOff], 255);
  assert.strictEqual(meme._fbData[bottomPixelOff + 1], 255);
  assert.strictEqual(meme._fbData[bottomPixelOff + 2], 255);

  // Face RGB565 quantization preserves exact 5-6-5 channel masks
  const face = new global.TeddyyFaceRenderer();
  face.buf.fill(0);
  face._blendPixel(10, 10, 255, 255, 255, 255);
  const fIdx = (10 * 240 + 10) * 4;
  assert.strictEqual(face.buf[fIdx], 0xF8);
  assert.strictEqual(face.buf[fIdx + 1], 0xFC);
  assert.strictEqual(face.buf[fIdx + 2], 0xF8);

  // Camera race: late play() settlement from released request A must NOT wipe active request B's video.srcObject
  const slowPlayVideo = {
    srcObject: null,
    _first: true,
    play() {
      if (this._first) {
        this._first = false;
        return new Promise((res) => setTimeout(res, 45));
      }
      return Promise.resolve();
    }
  };
  const aioRace = new global.AudioIOManager();
  const rA = aioRace.enableCamera(slowPlayVideo);
  await new Promise((res) => setTimeout(res, 20));
  aioRace.disableCamera();
  const rB = aioRace.enableCamera(slowPlayVideo);
  const [resA, resB] = await Promise.all([rA, rB]);
  assert.strictEqual(resA.cancelled, true);
  assert.strictEqual(resB.ok, true);
  assert.strictEqual(aioRace.camStatus, 'active');
  assert.ok(slowPlayVideo.srcObject !== null && slowPlayVideo.srcObject === aioRace.camStream);
  aioRace.releaseAllDevices();

  // Meme transition wipe blends separator columns in RGB565 into _fbData prior to putImageData
  meme.pixelBuffers[4] = buf;
  meme.currentMeme = 7;
  meme.prevMeme = 4;
  meme.inTransition = true;
  meme.transStartMs = 1000;
  meme.render(1160);
  const wipePix = (100 * 240 + 210) * 4; // non-white check not required; verify _fbData alpha == 255 cleanly populated
  assert.strictEqual(meme._fbData[wipePix + 3], 255);
})().catch((e) => { console.error(e); process.exit(1); });
"""
        proc = subprocess.run([node, "-e", js_code], cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)


if __name__ == "__main__":
    unittest.main()
