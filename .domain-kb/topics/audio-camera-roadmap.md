<!-- source_role: PRIMARY_USER_MATERIAL -->
# Audio, Camera, Firmware & Edge AI Roadmap (Steps 4–9)

All stages below are **`DESIGN_ONLY`** / **`HARDWARE_NOT_TESTED`** pending incremental bench bring-up (`SRC-01` Section 3 & Section 4 Step 2).

## Step 4 — INMP441 MEMS I2S Microphone (Next Priority)
- **Locked PCB V1695 Pins (`SRC-01` Step 2):** `SCK=GPIO41` (I2S0 BCLK), `WS=GPIO42` (I2S0 LRCLK), `SD=GPIO1` (I2S0 DIN), `L/R=GND` (left channel), `Vdd=3V3` (**never 5 V**).
- **Mode:** I2S0 simplex RX at `16 kHz` (`driver/i2s_std.h`, continuous `SCK` `0.5–3.2 MHz` per `SRC-02` Section 2).

## Step 5 — MAX98357A I2S Amplifier + `8 Ω 2 W` Speaker (`GAP-03`)
- **Hardware Status:** `MAX98357A` module not yet confirmed/purchased (`SRC-01` Section 2 #5).
- **Locked PCB V1695 Pins (`SRC-01` Step 2):** `BCLK=GPIO39`, `LRC=GPIO40`, `DIN=GPIO48` (or `GPIO38` if `TFT_CS` is tied to `GND`), `VIN=5V` (when external supply verified), speaker wired with `22–24 AWG` (`8 Ω 2 W`, never grounded BTL output).
- **Mode:** I2S1 simplex TX (`1 kHz` sine test first).

## Step 6 — Camera `TY-OV2640-V1.0`
- **Pins:** `GPIO4–13, 15–18` (`DVP`, 14 pins).
- **Pre-check:** Verify exact `CAMERA_MODEL` pin mapping against PCB `V1695` silkscreen/schematic (`GAP-02`) and test standalone `CameraWebServer` / capture before combining with SPI2/I2S.

## Step 7–9 — `xiaozhi-esp32`, Edge AI & Battery Upgrade
- **Step 7 (`GAP-04`):** Integrate [`78/xiaozhi-esp32`](https://github.com/78/xiaozhi-esp32) (`ESP-IDF 6.0.1+` in `SRC-01` vs `5.x` in `SRC-02`) on USB power, adapting display/audio board pins to PCB `V1695`.
- **Step 8:** Vision-on-demand (`OV2640`), Vietnamese voice interaction, authorized study memory, and Edge AI / TinyML (`sim-to-real-edge-ai`).
- **Step 9 (`GAP-01`):** Hardware & `16340` battery power upgrade strictly blocked until safety datasheets and `R_PROG`/BMS verification close `GAP-01`.
