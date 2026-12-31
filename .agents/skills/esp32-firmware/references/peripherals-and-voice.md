# Peripheral ownership and offline voice

Record one row per net and resource before assigning a driver.

```text
PCB rev | schematic net | approved pad | boot role | runtime owner
controller/channel | clock | DMA memory | queue limit | test oracle
```

Audit variant defaults and implicit `Wire.begin()` or `SPI.begin()` calls.
A default bus can silently take camera lines. Keep camera SCCB ownership
explicit. Check S3 native USB GPIO19/20 and octal-memory reservations
against this module. Never transfer a pin map between CAM boards.

| Block | Single-owner check and failure injection |
|---|---|
| GPIO / PWM | Confirm safe reset level, input/output capability, LEDC timer frequency and duty resolution. Check shared camera XCLK timer before changing PWM. |
| UART / USB | Identify external bridge versus native console and reset behavior. Test framed loopback, partial messages, disconnect and overflow. |
| I2C / SPI | Check address width, pull-ups, bus timeout and lock scope. For SPI set mode, CS timing and frequency per device. Inject a missing response. |
| ADC | Verify unit/channel, attenuation, calibration and target-specific Wi-Fi contention. Compare known inputs before RF load. |
| I2S / DMA | Pin slot width, channel mask and clock owner. Check alignment and descriptor lifetime. Count underruns and overruns separately. |

## Vision and audio

1. Confirm OV2640/OV5640 ID, format and driver support. Check XCLK, SCCB,
   VSYNC, HREF and pixel bus order. Start one QVGA JPEG buffer. Count 100
   captures, successful decodes, bytes, p95 latency and heap low water.
   Return each borrowed frame exactly once on success, timeout or drop.
2. Compare internal RAM and PSRAM by capability. Example RGB565 QVGA
   needs 320 × 240 × 2 = 153,600 bytes per frame before alignment.
   Budget JPEG variability, decode scratch, DMA rings, model arena, stacks
   and TLS peak together. Check largest contiguous block under load.
3. Start mic RX and speaker TX separately. A 16 kHz mono PCM16 consumer
   needs 640 bytes per 20 ms. Two 32-bit slots on the wire need 2,560 bytes
   for that interval. Verify slot extraction, sign and sample rate conversion
   for 24 kHz TTS. Check shared clocks before duplex. Test echo suppression.
4. Run camera plus audio before radio. Log frame drops, audio gaps, queue
   high water and watchdogs. Reduce frame rate or depth one variable at a time.

## Offline-first assistant

Use local I2S capture → VAD/wake-word → bounded command window → TinyML
intent → local response/TTS → idle. Cancel and discard stale windows on
timeout. Pause recognition during playback or validate echo cancellation.
Keep a local stop command available during outages.

Default Gemini integration to a mock with synthetic prompts. Only an explicitly
authorized online mode may send approved nonprivate input. Never send private
recordings, credentials or camera frames. Keep provider secrets off the device
and out of logs. Validate server certificates and deadlines for HTTPS/WSS.
Use HTTP only for insensitive isolated fixtures. Bound WebSocket frame size,
MQTT queues, duplicate handling and reconnect backoff. Check BLE and Wi-Fi
coexistence under load. Test revoked access, DNS failure and offline restart
without stalling audio or replaying expired commands.

Board review concepts from REPO-17 ESP32 family (MIT).
