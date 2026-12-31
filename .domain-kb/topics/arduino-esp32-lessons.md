<!-- source_role: PRIMARY_USER_MATERIAL -->
# Arduino-ESP32 Toolchain, FQBN & Verified Build Settings

[PRIMARY MATERIAL] (`SRC-01` Section 4 Step 1–2 & Section 5):

## Verified Toolchain & FQBN (`CH343P USB-UART` Port)

- **IDE / Core:** `Arduino IDE 2.3.7`, `esp32:esp32 3.3.12`, `Espressif SDK v5.5.5`.
- **Exact CLI FQBN (`arduino-cli compile`):**
  `esp32:esp32:esp32s3:FlashMode=qio,FlashSize=16M,PSRAM=opi,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,UploadMode=default,CDCOnBoot=default`
- **IDE Menu Equivalents:**
  - `Board`: `ESP32S3 Dev Module`
  - `Flash Mode`: `QIO 80MHz` (Flash is QIO; only PSRAM is OPI)
  - `Flash Size`: `16MB (128Mb)`
  - `PSRAM`: `OPI PSRAM`
  - `Partition Scheme`: `16M Flash (3MB APP/9.9MB FATFS)`
  - `USB Mode`: `Hardware CDC and JTAG`
  - `Upload Mode`: `UART0 / Hardware CDC`
  - `USB CDC On Boot`: `Disabled` (keeps `Serial` on `CH343P USB-UART` at `115200 baud`)

## Verified Build Output (`02_st7789_test.ino`, `BUILD_VERIFIED`)
- Zero external libraries (`Arduino.h`, `SPI.h`, ESP-IDF headers only).
- `arduino-cli compile` exited `0`: Sketch `314548 bytes` (`9%` of `3145728 bytes`), Global variables `23208 bytes` (`7%` of `327680 bytes`).
