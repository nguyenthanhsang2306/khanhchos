---
name: esp32-firmware
description: "Use when developing ESP32, ESP32-S3, or ESP32-CAM firmware (ESP-IDF, Arduino-ESP32, PlatformIO, FreeRTOS, PSRAM/partitions, camera, I2S, Wi-Fi/BLE/MQTT, backtraces). Supporting inside end-to-end TinyML/edge-AI system evaluations (use sim-to-real-edge-ai). Not for STM32 or wiring triage."
license: MIT-Custom
---

# ESP32 firmware

## Hardware safety gate

Never guess GPIO pinouts. Require the exact chip and board datasheet,
revision schematic, module markings and user approval before assigning pins
or driving hardware. Keep unknown nets symbolic. A memory SKU is insufficient.
Never run `espefuse`, `erase_flash` or `write_flash` without those checks
and explicit user approval for the exact device and operation.
Exclude fuse and erase workflows. Treat IDE upload, OTA, partition writes
and combined build/flash targets as device mutations. Default to build only.
Stop electrical uncertainty before power-on and use `embedded-bringup`.

## Establish the target

1. Identify ESP32, ESP32-S3, ESP32-CAM or ESP32-S3 CAM board and sensor.
   Compare flash/PSRAM mode and size with the manifest and boot evidence.
2. Read `sdkconfig`, defaults, CMake files, component lock and board headers.
   For Arduino-ESP32 capture core version, FQBN, variant and USB options.
   For PlatformIO resolve the active environment and inherited overrides.
3. Check the pin ownership table against straps, flash, PSRAM, native USB,
   UART console, default I2C/SPI pins, camera and audio. Flag collisions.
4. When revision or target is unclear, continue offline with a conditional
   design and list the precise missing artifacts. Avoid target resets.

## Build and diagnose

Use [build and crash checks](references/build-and-crash.md) for `partitions.csv`,
size analysis, QEMU, backtrace decoding and saved coredumps.
Pin SDK, toolchain, config, source revision and ELF identity together.
Compare image size with each intended app slot and preserve stored data.
A new partition layout requires a migration decision before deployment.
Separate static allocation from measured heap, fragmentation and stack peaks.

## Design for concurrency

- Give each peripheral one owner. Specify task priority, stack units,
  queue depth, timeout, cancellation, drop policy and recovery.
- Use short ISRs with ISR-safe notification. Move logging, decoding,
  allocation and networking to tasks. Bound every wait and feed watchdogs
  on genuine progress. Test overload and reconnect with synthetic data.
- Reserve compatible internal memory for DMA and critical paths. Move
  eligible bulk buffers to PSRAM only after capability and latency checks.
- Use [peripheral and voice tests](references/peripherals-and-voice.md)
  for bus selection, camera/audio isolation and offline-first TinyML.
  Route exported model parity to `sim-to-real-edge-ai`.

5. Add concurrency cleanly across tasks/queues/PSRAM; for ESP32-S3 CAM N16R8 see [esp32-s3-cam-n16r8-checklist.md](./references/esp32-s3-cam-n16r8-checklist.md).

## Completion evidence

Record target, pin conflicts, memory margins, build command and exit,
image and symbols, reset cause, test workload and missing measurements.
Classify every claim across the seven tiers (`DESIGN_ONLY` -> `STATIC_ANALYSIS` -> `BUILD_VERIFIED` -> `UNIT_TEST_VERIFIED` -> `SIMULATION_VERIFIED` -> `SYNTHESIS_VERIFIED` -> `HARDWARE_VERIFIED`) using `../embedded-bringup/scripts/hardware_evidence.py`.
Never claim hardware execution or peripheral behavior without a physical board.
Keep keys, network identifiers, raw dumps, private audio and frames local.
Return only sanitized logs and aggregates.
