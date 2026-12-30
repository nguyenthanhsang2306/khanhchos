"""Reference async Xiaozhi WebSocket client, protocol verification suite, and 100-turn soak test.

100% Python stdlib transport via services.ws_protocol.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import statistics
import sys
import time
import tracemalloc
from contextlib import suppress
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.audio_fixtures import make_opus_frame, parse_opus_toc  # noqa: E402
from services.ws_protocol import (  # noqa: E402
    BINARY_TYPE_OPUS,
    WebSocketClosed,
    WebSocketConnection,
    connect_websocket,
    pack_binary,
    unpack_binary,
)


def default_xiaozhi_headers(
    *,
    protocol_version: int = 2,
    device_id: str = "AA:BB:CC:DD:EE:01",
    client_id: str = "khanhchos-pc-sim-01",
    token: str = "offline-sim-token",
) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Protocol-Version": str(protocol_version),
        "Device-Id": device_id,
        "Client-Id": client_id,
    }


class XiaozhiClient:
    """Async Xiaozhi WebSocket reference client."""

    def __init__(
        self,
        uri: str,
        *,
        protocol_version: int = 2,
        device_id: str = "AA:BB:CC:DD:EE:01",
        client_id: str = "khanhchos-pc-sim-01",
        token: str = "offline-sim-token",
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.uri = uri
        self.protocol_version = protocol_version
        self.device_id = device_id
        self.client_id = client_id
        self.headers = default_xiaozhi_headers(
            protocol_version=protocol_version,
            device_id=device_id,
            client_id=client_id,
            token=token,
        )
        if extra_headers:
            self.headers.update(extra_headers)
        self.ws: Optional[WebSocketConnection] = None
        self.session_id: Optional[str] = None
        self.hello_ack: Optional[dict] = None

    async def connect(self, timeout: float = 5.0) -> None:
        self.ws = await connect_websocket(self.uri, headers=self.headers, timeout=timeout)

    async def close(self) -> None:
        if self.ws is not None:
            await self.ws.close()
            self.ws = None

    async def handshake_hello(self, timeout: float = 5.0) -> dict:
        assert self.ws is not None
        await self.ws.send_json(
            {
                "type": "hello",
                "version": 1,
                "protocol_version": self.protocol_version,
                "transport": "websocket",
                "device_id": self.device_id,
                "client_id": self.client_id,
                "audio_params": {
                    "format": "opus",
                    "sample_rate": 16000,
                    "channels": 1,
                    "frame_duration": 60,
                },
            }
        )
        while True:
            msg = await asyncio.wait_for(self.ws.recv(), timeout=timeout)
            if isinstance(msg, str):
                data = json.loads(msg)
                if data.get("type") == "hello":
                    self.session_id = data.get("session_id")
                    self.hello_ack = data
                    return data

    async def send_json(self, obj: dict) -> None:
        assert self.ws is not None
        await self.ws.send_json(obj)

    async def send_binary_opus(self, payload: bytes, *, timestamp: int = 0) -> None:
        assert self.ws is not None
        framed = pack_binary(
            self.protocol_version,
            payload,
            msg_type=BINARY_TYPE_OPUS,
            timestamp=timestamp,
        )
        await self.ws.send_bytes(framed)

    async def run_text_turn(
        self,
        text: str,
        *,
        mode: str = "mock",
        scene_id: Optional[str] = None,
        timeout: float = 10.0,
    ) -> dict:
        assert self.ws is not None
        t0 = time.perf_counter()
        req: Dict[str, Any] = {"type": "pc_text_query", "text": text, "mode": mode}
        if scene_id:
            req["scene_id"] = scene_id
        await self.send_json(req)

        events: List[dict] = []
        binary_frames: List[dict] = []
        turn_id: Optional[int] = None
        llm_event: Optional[dict] = None
        audio_metas: List[dict] = []

        while True:
            raw = await asyncio.wait_for(self.ws.recv(), timeout=timeout)
            if isinstance(raw, bytes):
                bf = unpack_binary(self.protocol_version, raw)
                toc = parse_opus_toc(bf.payload)
                binary_frames.append(
                    {
                        "protocol_version": bf.protocol_version,
                        "msg_type": bf.msg_type,
                        "timestamp": bf.timestamp,
                        "payload_size": bf.payload_size,
                        "toc": toc,
                    }
                )
                continue

            evt = json.loads(raw)
            events.append(evt)
            if evt.get("turn_id"):
                turn_id = int(evt["turn_id"])
            if evt.get("type") == "llm":
                llm_event = evt
            elif evt.get("type") == "audio_meta":
                audio_metas.append(evt)
            elif evt.get("type") == "error":
                raise RuntimeError(f"Server error during turn: {evt}")
            elif evt.get("type") == "system" and evt.get("state") == "idle":
                break

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "turn_id": turn_id,
            "latency_ms": latency_ms,
            "events": events,
            "llm": llm_event,
            "audio_metas": audio_metas,
            "binary_frames": binary_frames,
        }


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


async def test_headers_and_binary_protocols(base_ws_url: str) -> dict:
    """Verify required headers and BinaryProtocol v1, v2, and v3 streaming + roundtrip."""
    results: Dict[str, Any] = {}
    for proto_ver in (1, 2, 3):
        client = XiaozhiClient(
            base_ws_url,
            protocol_version=proto_ver,
            device_id=f"DEV-PROTO-V{proto_ver}",
            client_id=f"CLI-PROTO-V{proto_ver}",
        )
        await client.connect()
        try:
            ack = await client.handshake_hello()
            assert ack["protocol_version"] == proto_ver, f"Expected v{proto_ver}, got {ack}"
            assert not ack.get("missing_headers"), f"Headers missing: {ack}"

            # Exercise client -> server binary audio upload in listening state
            await client.send_json({"type": "listen", "state": "start", "mode": "manual"})
            while True:
                ev = json.loads(await asyncio.wait_for(client.ws.recv(), timeout=3.0))  # type: ignore
                if ev.get("type") == "system" and ev.get("state") == "listening":
                    break
            await client.send_binary_opus(make_opus_frame(0, 0.4), timestamp=60)
            await client.send_json({"type": "abort", "reason": "test_cleanup"})
            while True:
                ev = json.loads(await asyncio.wait_for(client.ws.recv(), timeout=3.0))  # type: ignore
                if ev.get("type") == "system" and ev.get("command") == "abort_ack":
                    break

            turn = await client.run_text_turn("Xin chào")
            assert turn["binary_frames"], f"No binary Opus frames received for v{proto_ver}"
            assert all(bf["toc"]["toc_hex"] == "0xf8" for bf in turn["binary_frames"])
            assert all(bf["protocol_version"] == proto_ver for bf in turn["binary_frames"])
            results[f"v{proto_ver}"] = {
                "ok": True,
                "binary_frame_count": len(turn["binary_frames"]),
                "turn_id": turn["turn_id"],
                "latency_ms": round(turn["latency_ms"], 2),
            }
        finally:
            await client.close()
    return results


async def test_abort_mid_stream(base_ws_url: str) -> dict:
    """Verify mid-sentence abort cancels task cleanly and emits zero stale sentences."""
    client = XiaozhiClient(base_ws_url, protocol_version=2, device_id="DEV-ABORT-TEST")
    await client.connect()
    try:
        await client.handshake_hello()
        # Slow pacing so we reliably intercept sentence 0 mid-stream
        await client.send_json({"type": "sim_fault", "fault": "slow_ms", "value": 120})
        ack = json.loads(await asyncio.wait_for(client.ws.recv(), timeout=3.0))  # type: ignore
        assert ack.get("command") == "sim_fault_ack"

        await client.send_json({"type": "pc_text_query", "text": "Xin chào", "mode": "mock"})
        aborted_turn_id: Optional[int] = None
        seen_sentence_0 = False

        while True:
            raw = await asyncio.wait_for(client.ws.recv(), timeout=5.0)  # type: ignore
            if isinstance(raw, bytes):
                continue
            ev = json.loads(raw)
            if ev.get("turn_id"):
                aborted_turn_id = int(ev["turn_id"])
            if ev.get("type") == "tts" and ev.get("state") == "sentence_start":
                seen_sentence_0 = True
                await client.send_json({"type": "abort", "reason": "barge_in_test"})
                break

        assert seen_sentence_0 and aborted_turn_id is not None

        got_abort_ack = False
        while not got_abort_ack:
            raw = await asyncio.wait_for(client.ws.recv(), timeout=5.0)  # type: ignore
            if isinstance(raw, bytes):
                continue
            ev = json.loads(raw)
            if ev.get("type") == "system" and ev.get("command") == "abort_ack":
                assert ev.get("state") == "idle"
                got_abort_ack = True

        # Quiet window: verify ZERO stale frames from aborted_turn_id arrive!
        stale_msgs: List[Any] = []
        while True:
            try:
                raw = await asyncio.wait_for(client.ws.recv(), timeout=0.25)  # type: ignore
                stale_msgs.append(raw)
            except asyncio.TimeoutError:
                break
        assert not stale_msgs, f"Stale messages leaked after abort: {stale_msgs}"

        # Clear slow_ms and verify next turn gets strictly higher turn_id
        await client.send_json({"type": "sim_fault", "fault": "clear"})
        _ = await asyncio.wait_for(client.ws.recv(), timeout=3.0)  # type: ignore
        next_turn = await client.run_text_turn("Thức dậy")
        assert next_turn["turn_id"] > aborted_turn_id
        return {
            "ok": True,
            "aborted_turn_id": aborted_turn_id,
            "next_turn_id": next_turn["turn_id"],
            "stale_leaks": len(stale_msgs),
        }
    finally:
        await client.close()


async def test_hello_timeouts(base_ws_url: str) -> dict:
    """Verify both client-side hello timeout and server-side HELLO_TIMEOUT enforcement."""
    # A. Client-side timeout when server withholds hello
    sep = "&" if "?" in base_ws_url else "?"
    c_client = XiaozhiClient(
        f"{base_ws_url}{sep}fault=no_server_hello",
        protocol_version=2,
        device_id="DEV-HELLO-TO-CLIENT",
    )
    await c_client.connect()
    client_timed_out = False
    try:
        await c_client.handshake_hello(timeout=0.25)
    except asyncio.TimeoutError:
        client_timed_out = True
    finally:
        await c_client.close()
    assert client_timed_out, "Expected client handshake_hello to time out when server withholds hello"

    # B. Server-side timeout when client sends nothing
    ws = await connect_websocket(
        f"{base_ws_url}{sep}hello_timeout=0.2",
        headers=default_xiaozhi_headers(device_id="DEV-HELLO-TO-SERVER"),
    )
    server_error_code = None
    server_closed = False
    try:
        while True:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
                if isinstance(raw, str):
                    ev = json.loads(raw)
                    if ev.get("type") == "error":
                        server_error_code = ev.get("code")
            except WebSocketClosed:
                server_closed = True
                break
    finally:
        await ws.close()
    assert server_error_code == "HELLO_TIMEOUT" and server_closed
    return {"ok": True, "client_timeout_detected": True, "server_error_code": server_error_code}


async def test_mid_sentence_drop_and_reconnect(base_ws_url: str) -> dict:
    """Verify abrupt mid-sentence disconnect detection + clean reconnect recovery."""
    dev_id = "DEV-DROP-RECONNECT"
    c1 = XiaozhiClient(base_ws_url, protocol_version=3, device_id=dev_id)
    await c1.connect()
    dropped_mid_sentence = False
    saw_tts_stop = False
    try:
        await c1.handshake_hello()
        await c1.send_json({"type": "sim_fault", "fault": "drop_mid_sentence", "value": True})
        _ = await asyncio.wait_for(c1.ws.recv(), timeout=3.0)  # type: ignore
        await c1.send_json({"type": "pc_text_query", "text": "Xin chào", "mode": "mock"})
        while True:
            try:
                raw = await asyncio.wait_for(c1.ws.recv(), timeout=3.0)  # type: ignore
                if isinstance(raw, str):
                    ev = json.loads(raw)
                    if ev.get("type") == "tts" and ev.get("state") == "stop":
                        saw_tts_stop = True
            except WebSocketClosed:
                dropped_mid_sentence = True
                break
    finally:
        await c1.close()

    assert dropped_mid_sentence and not saw_tts_stop, "Expected mid-sentence EOF before tts stop"

    # Reconnect and verify clean recovery
    c2 = XiaozhiClient(base_ws_url, protocol_version=3, device_id=dev_id)
    await c2.connect()
    try:
        ack = await c2.handshake_hello()
        assert ack["state"] == "idle"
        res = await c2.run_text_turn("Bạn thấy gì?", scene_id="plant_window")
        assert "chậu cây" in res["llm"]["text"]
        return {
            "ok": True,
            "dropped_mid_sentence": True,
            "recovered_session_id": ack["session_id"],
            "recovered_turn_id": res["turn_id"],
        }
    finally:
        await c2.close()


async def test_duplicate_session_prevention(base_ws_url: str) -> dict:
    """Verify connecting a second session with same Device-Id supersedes the first."""
    dev_id = "DEV-NO-DUP"
    c1 = XiaozhiClient(base_ws_url, protocol_version=2, device_id=dev_id)
    await c1.connect()
    await c1.handshake_hello()

    c2 = XiaozhiClient(base_ws_url, protocol_version=2, device_id=dev_id)
    await c2.connect()
    ack2 = await c2.handshake_hello()

    c1_closed_code = None
    try:
        await asyncio.wait_for(c1.ws.recv(), timeout=2.0)  # type: ignore
    except WebSocketClosed as exc:
        c1_closed_code = exc.code
    finally:
        await c1.close()
        await c2.close()

    assert c1_closed_code == 4001, f"Expected duplicate close code 4001, got {c1_closed_code}"
    return {"ok": True, "superseded_close_code": c1_closed_code, "active_session": ack2["session_id"]}


async def run_soak_test(
    base_ws_url: str,
    *,
    turns: int = 100,
    protocol_version: int = 2,
) -> dict:
    """Run N sequential turns measuring [PC-Measured] latency quantiles & tracemalloc memory."""
    queries = [
        ("Xin chào", None),
        ("Bạn thấy gì?", "plant_window"),
        ("Đi ngủ", None),
        ("Thức dậy", None),
        ("Hôm nay hơi buồn và mệt", None),
    ]

    tracemalloc.start()
    snap_before = tracemalloc.take_snapshot()
    cur_before, _ = tracemalloc.get_traced_memory()

    client = XiaozhiClient(base_ws_url, protocol_version=protocol_version, device_id="DEV-SOAK-100")
    await client.connect()
    latencies: List[float] = []
    last_tid = 0
    total_binary_frames = 0

    t_all_0 = time.perf_counter()
    try:
        await client.handshake_hello()
        for idx in range(turns):
            q_text, sc_id = queries[idx % len(queries)]
            res = await client.run_text_turn(q_text, scene_id=sc_id, timeout=5.0)
            tid = int(res["turn_id"])
            assert tid > last_tid, f"Non-monotonic turn_id: {tid} <= {last_tid}"
            last_tid = tid
            latencies.append(float(res["latency_ms"]))
            total_binary_frames += len(res["binary_frames"])
    finally:
        await client.close()

    total_elapsed_ms = (time.perf_counter() - t_all_0) * 1000.0
    cur_after, peak_bytes = tracemalloc.get_traced_memory()
    snap_after = tracemalloc.take_snapshot()
    tracemalloc.stop()

    sorted_lat = sorted(latencies)
    top_diffs = snap_after.compare_to(snap_before, "lineno")[:3]
    diff_summary = [str(d) for d in top_diffs]

    return {
        "tag": "[PC-Measured]",
        "turns": turns,
        "protocol_version": protocol_version,
        "monotonic_turn_id_final": last_tid,
        "total_binary_frames": total_binary_frames,
        "total_elapsed_ms": round(total_elapsed_ms, 2),
        "latency_ms": {
            "min": round(min(sorted_lat), 3),
            "p50": round(_percentile(sorted_lat, 50.0), 3),
            "p95": round(_percentile(sorted_lat, 95.0), 3),
            "max": round(max(sorted_lat), 3),
            "mean": round(statistics.mean(sorted_lat), 3),
        },
        "tracemalloc_bytes": {
            "before_current": cur_before,
            "after_current": cur_after,
            "delta_current": cur_after - cur_before,
            "peak": peak_bytes,
            "peak_kb": round(peak_bytes / 1024.0, 2),
        },
        "top_alloc_diffs": diff_summary,
    }


async def run_verification_suite(base_ws_url: str, *, soak_turns: int = 100) -> dict:
    """Execute full protocol test suite + 100-turn soak test against base_ws_url."""
    proto_res = await test_headers_and_binary_protocols(base_ws_url)
    abort_res = await test_abort_mid_stream(base_ws_url)
    hello_res = await test_hello_timeouts(base_ws_url)
    drop_res = await test_mid_sentence_drop_and_reconnect(base_ws_url)
    dup_res = await test_duplicate_session_prevention(base_ws_url)
    soak_res = await run_soak_test(base_ws_url, turns=soak_turns, protocol_version=2)
    return {
        "ok": True,
        "binary_protocols_and_headers": proto_res,
        "abort_mid_stream": abort_res,
        "hello_timeouts": hello_res,
        "mid_sentence_drop_and_reconnect": drop_res,
        "duplicate_session_prevention": dup_res,
        "soak_test": soak_res,
    }


async def _run_cli(args: argparse.Namespace) -> int:
    srv = None
    ws_url = args.url
    if args.self_test or not ws_url:
        from services.demo_server import KhanhChosDemoServer

        srv = KhanhChosDemoServer(host="127.0.0.1", port=0, hello_timeout_sec=5.0)
        port = await srv.start()
        ws_url = f"ws://127.0.0.1:{port}/ws"

    try:
        if args.soak_only:
            report = await run_soak_test(ws_url, turns=args.soak, protocol_version=args.proto)
        else:
            report = await run_verification_suite(ws_url, soak_turns=args.soak)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    finally:
        if srv is not None:
            with suppress(Exception):
                await srv.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Xiaozhi WebSocket reference client & soak tester.")
    parser.add_argument("--url", default="", help="WebSocket URL e.g. ws://127.0.0.1:8765/ws")
    parser.add_argument("--self-test", action="store_true", help="Launch ephemeral demo_server and run full suite")
    parser.add_argument("--soak", type=int, default=100, help="Number of turns for soak test (default: 100)")
    parser.add_argument("--soak-only", action="store_true", help="Run only the soak test")
    parser.add_argument("--proto", type=int, default=2, choices=[1, 2, 3])
    args = parser.parse_args(argv)
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
