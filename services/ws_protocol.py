"""100% Python stdlib RFC 6455 WebSocket client/server + Xiaozhi BinaryProtocol v1/v2/v3.

Zero third-party dependencies: uses only asyncio, base64, hashlib, os, ssl, struct, urllib.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
import hashlib
import json
import os
import ssl
import struct
from collections import deque
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional, Tuple, Union
from urllib.parse import urlsplit

WS_MAGIC_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

OP_CONTINUATION = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA

BINARY_PROTO_V2_STRUCT = struct.Struct("!HHIII")  # 16 bytes
BINARY_PROTO_V3_STRUCT = struct.Struct("!BBH")    # 4 bytes

BINARY_TYPE_OPUS = 0
BINARY_TYPE_JSON = 1

REQUIRED_XIAOZHI_HEADERS = (
    "Authorization",
    "Protocol-Version",
    "Device-Id",
    "Client-Id",
)


class WebSocketError(Exception):
    """Base WebSocket error."""


class WebSocketProtocolError(WebSocketError):
    """Raised on malformed RFC 6455 frames or handshake errors."""


class WebSocketClosed(WebSocketError):
    """Raised when a WebSocket connection closes."""

    def __init__(self, code: int = 1000, reason: str = "") -> None:
        self.code = code
        self.reason = reason
        super().__init__(f"WebSocket closed ({code}: {reason})")


@dataclass(frozen=True)
class BinaryFrame:
    """Decoded Xiaozhi binary protocol frame (v1, v2, or v3)."""

    protocol_version: int
    msg_type: int
    payload: bytes
    version: int = 1
    reserved: int = 0
    timestamp: int = 0
    payload_size: int = 0


def pack_binary_v1(payload: bytes) -> bytes:
    """Pack Xiaozhi BinaryProtocol v1 (raw Opus payload, 0-byte header)."""
    return bytes(payload)


def unpack_binary_v1(frame: bytes) -> BinaryFrame:
    """Unpack Xiaozhi BinaryProtocol v1."""
    data = bytes(frame)
    return BinaryFrame(
        protocol_version=1,
        msg_type=BINARY_TYPE_OPUS,
        payload=data,
        version=1,
        reserved=0,
        timestamp=0,
        payload_size=len(data),
    )


def pack_binary_v2(
    payload: bytes,
    *,
    msg_type: int = BINARY_TYPE_OPUS,
    timestamp: int = 0,
    version: int = 2,
    reserved: int = 0,
) -> bytes:
    """Pack Xiaozhi BinaryProtocol v2 (!HHIII header + payload)."""
    data = bytes(payload)
    header = BINARY_PROTO_V2_STRUCT.pack(
        version & 0xFFFF,
        msg_type & 0xFFFF,
        reserved & 0xFFFFFFFF,
        timestamp & 0xFFFFFFFF,
        len(data) & 0xFFFFFFFF,
    )
    return header + data


def unpack_binary_v2(frame: bytes) -> BinaryFrame:
    """Unpack Xiaozhi BinaryProtocol v2 (!HHIII)."""
    if len(frame) < BINARY_PROTO_V2_STRUCT.size:
        raise ValueError(
            f"BinaryProtocol2 frame too short ({len(frame)} < {BINARY_PROTO_V2_STRUCT.size})"
        )
    version, msg_type, reserved, timestamp, payload_size = BINARY_PROTO_V2_STRUCT.unpack_from(
        frame, 0
    )
    payload = bytes(frame[BINARY_PROTO_V2_STRUCT.size :])
    if len(payload) != payload_size:
        raise ValueError(
            f"BinaryProtocol2 payload size mismatch: header={payload_size}, actual={len(payload)}"
        )
    return BinaryFrame(
        protocol_version=2,
        msg_type=msg_type,
        payload=payload,
        version=version,
        reserved=reserved,
        timestamp=timestamp,
        payload_size=payload_size,
    )


def pack_binary_v3(
    payload: bytes,
    *,
    msg_type: int = BINARY_TYPE_OPUS,
    reserved: int = 0,
) -> bytes:
    """Pack Xiaozhi BinaryProtocol v3 (!BBH header + payload)."""
    data = bytes(payload)
    if len(data) > 0xFFFF:
        raise ValueError(f"BinaryProtocol3 payload exceeds uint16 max ({len(data)} > 65535)")
    header = BINARY_PROTO_V3_STRUCT.pack(
        msg_type & 0xFF,
        reserved & 0xFF,
        len(data) & 0xFFFF,
    )
    return header + data


def unpack_binary_v3(frame: bytes) -> BinaryFrame:
    """Unpack Xiaozhi BinaryProtocol v3 (!BBH)."""
    if len(frame) < BINARY_PROTO_V3_STRUCT.size:
        raise ValueError(
            f"BinaryProtocol3 frame too short ({len(frame)} < {BINARY_PROTO_V3_STRUCT.size})"
        )
    msg_type, reserved, payload_size = BINARY_PROTO_V3_STRUCT.unpack_from(frame, 0)
    payload = bytes(frame[BINARY_PROTO_V3_STRUCT.size :])
    if len(payload) != payload_size:
        raise ValueError(
            f"BinaryProtocol3 payload size mismatch: header={payload_size}, actual={len(payload)}"
        )
    return BinaryFrame(
        protocol_version=3,
        msg_type=msg_type,
        payload=payload,
        version=3,
        reserved=reserved,
        timestamp=0,
        payload_size=payload_size,
    )


def pack_binary(
    protocol_version: int,
    payload: bytes,
    *,
    msg_type: int = BINARY_TYPE_OPUS,
    timestamp: int = 0,
    reserved: int = 0,
) -> bytes:
    """Pack payload for Xiaozhi BinaryProtocol v1, v2, or v3."""
    if protocol_version == 1:
        return pack_binary_v1(payload)
    if protocol_version == 2:
        return pack_binary_v2(
            payload,
            msg_type=msg_type,
            timestamp=timestamp,
            version=2,
            reserved=reserved,
        )
    if protocol_version == 3:
        return pack_binary_v3(payload, msg_type=msg_type, reserved=reserved)
    raise ValueError(f"Unsupported Xiaozhi binary protocol version: {protocol_version}")


def unpack_binary(protocol_version: int, frame: bytes) -> BinaryFrame:
    """Unpack frame for Xiaozhi BinaryProtocol v1, v2, or v3."""
    if protocol_version == 1:
        return unpack_binary_v1(frame)
    if protocol_version == 2:
        return unpack_binary_v2(frame)
    if protocol_version == 3:
        return unpack_binary_v3(frame)
    raise ValueError(f"Unsupported Xiaozhi binary protocol version: {protocol_version}")


def build_client_ssl_context(cafile: Optional[str] = None) -> ssl.SSLContext:
    """Create strict TLS context for wss:// with certificate & hostname verification."""
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=cafile)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def compute_accept_key(sec_websocket_key: str) -> str:
    """Compute RFC 6455 Sec-WebSocket-Accept header value."""
    digest = hashlib.sha1((sec_websocket_key.strip() + WS_MAGIC_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def _xor_mask(payload: bytes, mask_key: bytes) -> bytes:
    """Fast RFC 6455 4-byte XOR masking/unmasking using pure stdlib."""
    n = len(payload)
    if n == 0:
        return b""
    if len(mask_key) != 4:
        raise ValueError("Mask key must be 4 bytes")
    reps = (n + 3) // 4
    full_mask = (mask_key * reps)[:n]
    masked_int = int.from_bytes(payload, "big") ^ int.from_bytes(full_mask, "big")
    return masked_int.to_bytes(n, "big")


def encode_ws_frame(
    opcode: int,
    payload: bytes = b"",
    *,
    fin: bool = True,
    mask: bool = False,
) -> bytes:
    """Encode a single RFC 6455 WebSocket frame."""
    b1 = (0x80 if fin else 0x00) | (opcode & 0x0F)
    mask_bit = 0x80 if mask else 0x00
    length = len(payload)

    header = bytearray()
    header.append(b1)
    if length < 126:
        header.append(mask_bit | length)
    elif length <= 0xFFFF:
        header.append(mask_bit | 126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(mask_bit | 127)
        header.extend(struct.pack("!Q", length))

    if mask:
        mask_key = os.urandom(4)
        header.extend(mask_key)
        return bytes(header) + _xor_mask(payload, mask_key)
    return bytes(header) + payload


async def read_ws_frame(
    reader: asyncio.StreamReader,
    *,
    expect_masked: bool,
    max_payload: int = 16 * 1024 * 1024,
) -> Tuple[bool, int, bytes]:
    """Read and validate one RFC 6455 WebSocket frame."""
    try:
        hdr = await reader.readexactly(2)
    except asyncio.IncompleteReadError as exc:
        raise WebSocketClosed(1006, "EOF while reading frame header") from exc

    b1, b2 = hdr[0], hdr[1]
    fin = bool(b1 & 0x80)
    rsv = (b1 >> 4) & 0x07
    if rsv != 0:
        raise WebSocketProtocolError(f"Non-zero RSV bits ({rsv}) not supported")
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    if masked != expect_masked:
        raise WebSocketProtocolError(
            f"Invalid mask bit: expected={expect_masked}, actual={masked}"
        )

    length = b2 & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
        if length < 126:
            raise WebSocketProtocolError(f"Non-canonical 16-bit payload length {length} (< 126)")
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
        if length >> 63:
            raise WebSocketProtocolError("64-bit payload length has MSB set")
        if length < 65536:
            raise WebSocketProtocolError(f"Non-canonical 64-bit payload length {length} (< 65536)")

    if opcode >= 0x8 and (not fin or length > 125):
        raise WebSocketProtocolError("Control frame must not be fragmented or > 125 bytes")

    if length > max_payload:
        raise WebSocketProtocolError(f"Frame payload {length} exceeds max_payload {max_payload}")

    mask_key = await reader.readexactly(4) if masked else b""
    payload = await reader.readexactly(length) if length > 0 else b""
    if masked and length > 0:
        payload = _xor_mask(payload, mask_key)
    return fin, opcode, payload


class WebSocketConnection:
    """Async RFC 6455 WebSocket connection (client or server side)."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        is_server: bool,
        path: str = "/",
        headers: Optional[Mapping[str, str]] = None,
        max_message_bytes: int = 16 * 1024 * 1024,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self.is_server = is_server
        self.path = path
        self.headers: Dict[str, str] = {k.lower(): v for k, v in (headers or {}).items()}
        self.raw_headers: Dict[str, str] = dict(headers or {})
        self.max_message_bytes = max_message_bytes
        self._write_lock = asyncio.Lock()
        self._reader_active = False
        self._reader_idle = asyncio.Event()
        self._reader_idle.set()
        self._in_flight_read: Optional[asyncio.Task[Tuple[bool, int, bytes]]] = None
        self._closed = False
        self._close_sent = False
        self._transport_closed = False
        self._close_lock = asyncio.Lock()
        self.close_code: Optional[int] = None
        self.close_reason: str = ""
        self.last_pong_payload: Optional[bytes] = None
        self._pong_waiters: Dict[bytes, List[asyncio.Event]] = {}
        self._buffered_messages: deque[Union[str, bytes]] = deque()
        self._frag_opcode: Optional[int] = None
        self._frag_buf = bytearray()

    @property
    def closed(self) -> bool:
        return self._closed or self._writer.is_closing()

    def get_header(self, name: str, default: Optional[str] = None) -> Optional[str]:
        return self.headers.get(name.lower(), default)

    async def _send_raw_frame(self, opcode: int, payload: bytes = b"", *, fin: bool = True) -> None:
        if self._closed:
            raise WebSocketClosed(self.close_code or 1000, self.close_reason)
        frame = encode_ws_frame(opcode, payload, fin=fin, mask=(not self.is_server))
        async with self._write_lock:
            if self._writer.is_closing():
                self._closed = True
                raise WebSocketClosed(1006, "Transport closing")
            self._writer.write(frame)
            await self._writer.drain()

    async def send_text(self, text: str) -> None:
        await self._send_raw_frame(OP_TEXT, text.encode("utf-8"), fin=True)

    async def send_bytes(self, data: bytes) -> None:
        await self._send_raw_frame(OP_BINARY, bytes(data), fin=True)

    async def send_json(self, obj: Any) -> None:
        await self.send_text(json.dumps(obj, ensure_ascii=False))

    async def send_fragmented(
        self, data: Union[str, bytes], *, chunk_size: int = 16
    ) -> None:
        """Send a text or binary message split across RFC 6455 continuation frames."""
        if isinstance(data, str):
            opcode = OP_TEXT
            raw = data.encode("utf-8")
        else:
            opcode = OP_BINARY
            raw = bytes(data)
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if len(raw) <= chunk_size:
            await self._send_raw_frame(opcode, raw, fin=True)
            return
        offset = 0
        first = True
        while offset < len(raw):
            part = raw[offset : offset + chunk_size]
            offset += chunk_size
            is_last = offset >= len(raw)
            await self._send_raw_frame(
                opcode if first else OP_CONTINUATION,
                part,
                fin=is_last,
            )
            first = False

    async def ping(self, payload: bytes = b"ping", timeout: float = 5.0) -> float:
        """Send Ping frame and await matching Pong latency in seconds without concurrent StreamReader access."""
        import time

        expected = bytes(payload[:125])
        ev = asyncio.Event()
        self._pong_waiters.setdefault(expected, []).append(ev)
        t0 = time.monotonic()
        deadline = t0 + timeout
        try:
            await self._send_raw_frame(OP_PING, expected, fin=True)
            while not ev.is_set():
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise asyncio.TimeoutError()
                if not self._reader_active:
                    self._reader_active = True
                    self._reader_idle.clear()
                    try:
                        if not ev.is_set():
                            await asyncio.wait_for(self._read_until(stop_event=ev), timeout=rem)
                    finally:
                        self._reader_active = False
                        self._reader_idle.set()
                else:
                    ev_task = asyncio.create_task(ev.wait())
                    idle_task = asyncio.create_task(self._reader_idle.wait())
                    try:
                        done, pending = await asyncio.wait(
                            {ev_task, idle_task},
                            timeout=rem,
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                    finally:
                        for t in (ev_task, idle_task):
                            if not t.done():
                                t.cancel()
                                with suppress(asyncio.CancelledError):
                                    await t
                    if not done:
                        raise asyncio.TimeoutError()
            return time.monotonic() - t0
        finally:
            waiters = self._pong_waiters.get(expected)
            if waiters and ev in waiters:
                waiters.remove(ev)
                if not waiters:
                    del self._pong_waiters[expected]

    async def send_ping(self, payload: bytes = b"ping") -> None:
        """Send Ping frame without blocking on Pong (for concurrent reader loops)."""
        await self._send_raw_frame(OP_PING, payload[:125], fin=True)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        async with self._close_lock:
            await self._close_once(code, reason)

    async def _close_once(self, code: int, reason: str) -> None:
        if self._closed:
            return
        payload = struct.pack("!H", code) + reason.encode("utf-8")[:123]
        try:
            if not self._close_sent and not self._writer.is_closing():
                self._close_sent = True
                frame = encode_ws_frame(OP_CLOSE, payload, fin=True, mask=(not self.is_server))
                async with self._write_lock:
                    if not self._closed and not self._writer.is_closing():
                        self._writer.write(frame)
                        if self.close_code is None:
                            self.close_code = code
                            self.close_reason = reason
                        await self._writer.drain()
        except OSError:
            pass
        finally:
            await self._finish_close(code, reason)

    async def _finish_close(self, code: int, reason: str) -> None:
        """Release the transport once even when the peer vanished before a close frame."""
        if not self._closed:
            self._closed = True
            if self.close_code is None:
                self.close_code = code
                self.close_reason = reason
        if self._in_flight_read is not None and not self._in_flight_read.done():
            self._in_flight_read.cancel()
            with suppress(BaseException):
                await self._in_flight_read
        self._in_flight_read = None
        if self._transport_closed:
            return
        self._transport_closed = True
        try:
            self._writer.close()
            await self._writer.wait_closed()
        except Exception:
            pass

    async def _read_until(self, *, stop_event: Optional[asyncio.Event]) -> Optional[Union[str, bytes]]:
        """Read frames under single-reader ownership, shielding in-flight reads from timeout cancellation."""
        while True:
            if stop_event is not None and stop_event.is_set():
                return None
            if self._in_flight_read is None or self._in_flight_read.done():
                self._in_flight_read = asyncio.create_task(
                    read_ws_frame(
                        self._reader,
                        expect_masked=self.is_server,
                        max_payload=self.max_message_bytes,
                    )
                )
            task = self._in_flight_read
            try:
                fin, opcode, payload = await asyncio.shield(task)
                self._in_flight_read = None
            except asyncio.CancelledError:
                # Outer wait_for (e.g. ping timeout) timed out: preserve _in_flight_read intact for next reader!
                raise
            except WebSocketClosed as exc:
                await self._finish_close(exc.code, exc.reason)
                raise
            except (asyncio.IncompleteReadError, OSError) as exc:
                await self._finish_close(1006, str(exc))
                raise WebSocketClosed(1006, str(exc)) from exc
            except WebSocketProtocolError:
                self._in_flight_read = None
                await self.close(1002, "Protocol error")
                raise

            if opcode == OP_PING:
                if not self._closed:
                    await self._send_raw_frame(OP_PONG, payload, fin=True)
                continue

            if opcode == OP_PONG:
                self.last_pong_payload = payload
                waiters = self._pong_waiters.get(payload)
                if waiters:
                    for w in waiters:
                        if not w.is_set():
                            w.set()
                            break
                if stop_event is not None and stop_event.is_set():
                    return None
                continue

            if opcode == OP_CLOSE:
                code = 1000
                reason = ""
                if len(payload) >= 2:
                    code = struct.unpack("!H", payload[:2])[0]
                    reason = payload[2:].decode("utf-8", errors="replace")
                self.close_code = code
                self.close_reason = reason
                if not self._close_sent:
                    await self.close(code, reason)
                else:
                    await self._finish_close(code, reason)
                raise WebSocketClosed(code, reason)

            completed: Optional[Union[str, bytes]] = None
            if opcode in (OP_TEXT, OP_BINARY):
                if self._frag_opcode is not None:
                    await self.close(1002, "Expected continuation frame")
                    raise WebSocketProtocolError("Unexpected data frame during fragmented message")
                if fin:
                    completed = payload.decode("utf-8") if opcode == OP_TEXT else payload
                else:
                    self._frag_opcode = opcode
                    self._frag_buf.clear()
                    self._frag_buf.extend(payload)
                    continue
            elif opcode == OP_CONTINUATION:
                if self._frag_opcode is None:
                    await self.close(1002, "Unexpected continuation frame")
                    raise WebSocketProtocolError("Continuation frame without initial frame")
                if len(self._frag_buf) + len(payload) > self.max_message_bytes:
                    await self.close(1009, "Message too big")
                    raise WebSocketProtocolError("Fragmented message exceeds max_message_bytes")
                self._frag_buf.extend(payload)
                if fin:
                    data = bytes(self._frag_buf)
                    orig_op = self._frag_opcode
                    self._frag_opcode = None
                    self._frag_buf.clear()
                    completed = data.decode("utf-8") if orig_op == OP_TEXT else data
                else:
                    continue
            else:
                await self.close(1002, f"Unsupported opcode {opcode}")
                raise WebSocketProtocolError(f"Unsupported opcode: 0x{opcode:x}")

            if stop_event is not None:
                self._buffered_messages.append(completed)
                if stop_event.is_set():
                    return None
            else:
                return completed

    async def recv(self) -> Union[str, bytes]:
        """Receive next complete text (str) or binary (bytes) WebSocket message."""
        while self._reader_active:
            await self._reader_idle.wait()
        self._reader_active = True
        self._reader_idle.clear()
        try:
            if self._buffered_messages:
                return self._buffered_messages.popleft()
            msg = await self._read_until(stop_event=None)
            assert msg is not None
            return msg
        finally:
            self._reader_active = False
            self._reader_idle.set()

    async def recv_json(self) -> Any:
        msg = await self.recv()
        if not isinstance(msg, str):
            raise WebSocketProtocolError("Expected text JSON frame, received binary")
        return json.loads(msg)


async def read_http_headers(
    reader: asyncio.StreamReader, max_bytes: int = 65536
) -> Tuple[str, str, str, Dict[str, str]]:
    """Read HTTP/1.1 request line and headers from an asyncio StreamReader."""
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
    except asyncio.LimitOverrunError as exc:
        raise WebSocketProtocolError("HTTP header block too large") from exc
    except asyncio.IncompleteReadError as exc:
        raise EOFError("Connection closed before HTTP headers completed") from exc

    if len(raw) > max_bytes:
        raise WebSocketProtocolError("HTTP header block exceeded limit")

    lines = raw.decode("iso-8859-1").split("\r\n")
    req_line = lines[0]
    parts = req_line.split(" ")
    if len(parts) != 3:
        raise WebSocketProtocolError(f"Malformed HTTP request line: {req_line!r}")
    method, target, version = parts

    headers: Dict[str, str] = {}
    for line in lines[1:]:
        if not line:
            continue
        if ":" not in line:
            raise WebSocketProtocolError(f"Malformed HTTP header line: {line!r}")
        k, v = line.split(":", 1)
        key = k.strip()
        val = v.strip()
        # Combine repeated headers if needed
        existing_key = next((ek for ek in headers if ek.lower() == key.lower()), None)
        if existing_key is not None:
            headers[existing_key] = f"{headers[existing_key]}, {val}"
        else:
            headers[key] = val
    return method, target, version, headers


async def accept_websocket(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    method: str,
    target: str,
    headers: Mapping[str, str],
    *,
    extra_response_headers: Optional[Mapping[str, str]] = None,
) -> WebSocketConnection:
    """Validate an incoming HTTP Upgrade request and complete RFC 6455 handshake."""
    lower = {k.lower(): v for k, v in headers.items()}
    if method.upper() != "GET":
        raise WebSocketProtocolError(f"WebSocket upgrade requires GET, got {method}")
    if lower.get("upgrade", "").lower() != "websocket":
        raise WebSocketProtocolError("Missing Upgrade: websocket header")
    if "upgrade" not in lower.get("connection", "").lower():
        raise WebSocketProtocolError("Missing Connection: Upgrade header")
    if lower.get("sec-websocket-version", "").strip() != "13":
        raise WebSocketProtocolError("Unsupported Sec-WebSocket-Version")

    ws_key = lower.get("sec-websocket-key", "").strip()
    if not ws_key:
        raise WebSocketProtocolError("Missing Sec-WebSocket-Key")
    try:
        decoded_key = base64.b64decode(ws_key, validate=True)
    except Exception as exc:
        raise WebSocketProtocolError("Invalid base64 Sec-WebSocket-Key") from exc
    if len(decoded_key) != 16:
        raise WebSocketProtocolError("Sec-WebSocket-Key must decode to 16 bytes")

    accept_val = compute_accept_key(ws_key)
    resp_lines = [
        "HTTP/1.1 101 Switching Protocols",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Accept: {accept_val}",
    ]
    for hk, hv in (extra_response_headers or {}).items():
        resp_lines.append(f"{hk}: {hv}")
    resp_lines.append("")
    resp_lines.append("")
    writer.write("\r\n".join(resp_lines).encode("ascii"))
    await writer.drain()

    return WebSocketConnection(reader, writer, is_server=True, path=target, headers=headers)


async def connect_websocket(
    uri: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    ssl_context: Optional[ssl.SSLContext] = None,
    timeout: float = 10.0,
) -> WebSocketConnection:
    """Connect to a ws:// or wss:// endpoint and perform RFC 6455 handshake."""
    parsed = urlsplit(uri)
    scheme = parsed.scheme.lower()
    if scheme not in ("ws", "wss"):
        raise ValueError(f"Unsupported WebSocket URI scheme: {parsed.scheme!r}")
    host = parsed.hostname
    if not host:
        raise ValueError(f"Missing host in WebSocket URI: {uri!r}")
    port = parsed.port or (443 if scheme == "wss" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    ssl_arg: Optional[ssl.SSLContext] = None
    server_hostname: Optional[str] = None
    if scheme == "wss":
        ssl_arg = ssl_context or build_client_ssl_context()
        server_hostname = host

    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(host, port, ssl=ssl_arg, server_hostname=server_hostname),
        timeout=timeout,
    )

    try:
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        host_hdr = f"{host}:{port}" if parsed.port else host
        req_headers: Dict[str, str] = {
            "Host": host_hdr,
            "Upgrade": "websocket",
            "Connection": "Upgrade",
            "Sec-WebSocket-Key": ws_key,
            "Sec-WebSocket-Version": "13",
        }
        for hk, hv in (headers or {}).items():
            # Preserve exact caller header casing while avoiding duplicates
            dup = next((k for k in req_headers if k.lower() == hk.lower()), None)
            if dup is not None:
                del req_headers[dup]
            req_headers[hk] = hv

        lines = [f"GET {path} HTTP/1.1"]
        for hk, hv in req_headers.items():
            lines.append(f"{hk}: {hv}")
        lines.append("")
        lines.append("")
        writer.write("\r\n".join(lines).encode("iso-8859-1"))
        await asyncio.wait_for(writer.drain(), timeout=timeout)

        raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=timeout)
        resp_lines = raw.decode("iso-8859-1").split("\r\n")
        status_line = resp_lines[0]
        status_parts = status_line.split(" ", 2)
        if len(status_parts) < 2 or status_parts[1] != "101":
            raise WebSocketProtocolError(f"WebSocket handshake failed: {status_line!r}")

        resp_headers: Dict[str, str] = {}
        for line in resp_lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                resp_headers[k.strip().lower()] = v.strip()

        expected_accept = compute_accept_key(ws_key)
        actual_accept = resp_headers.get("sec-websocket-accept", "")
        if actual_accept != expected_accept:
            raise WebSocketProtocolError(
                f"Invalid Sec-WebSocket-Accept: expected={expected_accept}, actual={actual_accept}"
            )
        if resp_headers.get("upgrade", "").lower() != "websocket":
            raise WebSocketProtocolError(
                f"Invalid or missing Upgrade: websocket header ({resp_headers.get('upgrade')!r})"
            )
        conn_tokens = {tok.strip().lower() for tok in resp_headers.get("connection", "").split(",") if tok.strip()}
        if "upgrade" not in conn_tokens:
            raise WebSocketProtocolError(
                f"Invalid or missing Connection: Upgrade header ({resp_headers.get('connection')!r})"
            )

        return WebSocketConnection(reader, writer, is_server=False, path=path, headers=resp_headers)
    except Exception:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        raise


class WebSocketServer:
    """Lightweight asyncio RFC 6455 WebSocket server."""

    def __init__(
        self,
        handler: Callable[[WebSocketConnection], Awaitable[None]],
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> None:
        self._handler = handler
        self.host = host
        self.requested_port = port
        self._server: Optional[asyncio.AbstractServer] = None
        self.port: int = port

    async def start(self) -> int:
        self._server = await asyncio.start_server(
            self._handle_client, self.host, self.requested_port
        )
        sock = self._server.sockets[0]
        self.port = int(sock.getsockname()[1])
        return self.port

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        ws: Optional[WebSocketConnection] = None
        try:
            method, target, _ver, headers = await read_http_headers(reader)
            ws = await accept_websocket(reader, writer, method, target, headers)
            await self._handler(ws)
        except (EOFError, WebSocketClosed):
            pass
        except WebSocketProtocolError as exc:
            if not writer.is_closing():
                body = str(exc).encode("utf-8")
                writer.write(
                    f"HTTP/1.1 400 Bad Request\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode(
                        "ascii"
                    )
                    + body
                )
                await writer.drain()
        finally:
            if ws is not None:
                await ws.close()
            elif not writer.is_closing():
                writer.close()

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
