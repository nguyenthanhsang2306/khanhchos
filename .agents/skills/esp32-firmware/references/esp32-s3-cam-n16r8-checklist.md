# ESP32-S3 CAM N16R8 Verification Checklist

Never infer camera or microSD GPIO numbers solely from `"ESP32-S3 CAM N16R8"`: `N16R8` denotes 16 MB Quad/Octal Flash + 8 MB Octal PSRAM (OPI), **not** carrier PCB wiring. Keep pin macros symbolic (`BOARD_CAM_PIN_*`) until an exact schematic/board revision is provided.

| # | Area | Mandatory Check |
|---|---|---|
| 1 | **Exact board variant** | Distinguish DevKit carrier revision (Freenove S3-WROOM-CAM vs Goouuu vs custom PCB). |
| 2 | **Sensor model** | Identify OV2640 / OV5640 / OV3660, SCCB (I2C) 7-bit address, and clock requirement (`XCLK`). |
| 3 | **Pin mapping** | Refuse hardcoded `GPIOxx` unless board schematic / verified `sdkconfig` is present. |
| 4 | **Flash & PSRAM** | Verify Octal (`OPI`) PSRAM speed/mode, QIO/DIO flash mode, and partition app/data offsets. |
| 5 | **Heap & memory budget** | Separate internal SRAM (DMA/Wi-Fi/stacks) from external SPIRAM frame buffers (`MALLOC_CAP_SPIRAM`). |
| 6 | **Frame-buffer ownership** | Guarantee every `esp_camera_fb_get()` matches `esp_camera_fb_return()` on every error branch. |
| 7 | **Camera init** | Check `esp_camera_init()`, power-down (`PWDN`), reset timing, and SCCB probe return status. |
| 8 | **Wi-Fi reconnect** | Handle `WIFI_EVENT_STA_DISCONNECTED` backoff + retry without blocking camera/inference loops. |
| 9 | **FreeRTOS boundaries** | Isolate capture, inference, and network transport across bounded queues with core pinning notes. |
| 10 | **Watchdog behavior** | Ensure `IDLE` task starvation cannot occur (yield or event wait between heavy compute bursts). |
| 11 | **DMA buffers** | Place DMA descriptors and I2S/SPI buffers in DMA-capable internal DRAM (`MALLOC_CAP_DMA`), alignment-safe. |
| 12 | **Backpressure & drop policy** | Drop oldest or newest frame explicitly (`fb_count >= 2` / bounded ring buffer) when downstream stalls. |
| 13 | **Inference latency** | Report cold vs steady-state capture/preprocess/infer ms without extrapolating unmeasured cycles. |
| 14 | **Camera + audio concurrency** | Verify DMA channel/pin sharing between LCD_CAM/GDMA and I2S (e.g., INMP441 / MAX98357A). |
| 15 | **Power & brownout safety** | Account for Wi-Fi TX + camera peaks; inspect LDO 3.3V droop before adjusting brownout detector thresholds. |
