# Recorded Conflicts & Safety Overrides (`.domain-kb/conflicts.md`)

All conflicts below are preserved visibly per Local-First and Safety-First policies.

## 1. Battery Pairing & Charging Safety (`SAFETY_OVERRIDE_REQUIRED`)

- **Conflict Status:** `SAFETY_OVERRIDE_REQUIRED` (`GAP-01`, `CLM-006`)
- **Conflicting Sources:**
  - `SRC-02` (`README.md`, Section 3): States that 2× `16340 CR123A 3.7 V 1300 mAh` cells can be wired in parallel (1S) into the `5 V 2 A` Type-C charge/discharge module after measuring a voltage delta `< 0.1 V`.
  - `SRC-01` (`NHAT_KY_TIEN_DO.md`, Section 1.2 & Section 2 #6): Places a **hard USB-only safety hold** on both `16340` cells and the `5 V 2 A` charge/discharge module until cell chemistry (avoiding 3.0 V primary CR123A), BMS protection, charger IC `R_PROG` current limit, and USB/boost back-feed protection are verified from datasheets.
- **Resolution Policy:** `SRC-01` safety hold strictly overrides `SRC-02` Section 3. Do NOT connect battery or boost hardware (`Step 9`) until `GAP-01` is resolved with verified datasheets.

## 2. GPIO Pinout: Initial Proposal vs. Locked PCB V1695 Mapping

- **Conflict Status:** `VERSION_OR_SCOPE_DIFF` (`GAP-05`, `CLM-001`, `CLM-003`, `CLM-004`, `CLM-006`)
- **Conflicting Sources:**
  - `SRC-02` (`README.md`, Section 4.2): Proposes unverified initial GPIOs (`ST7789 RES=GPIO48, CS=GND`; `INMP441 SCK=41, WS=42, SD=40`; `MAX98357A BCLK=39, LRC=38, DIN=1`). Also notes in Section 4.2 table `VCC=3V3` (or `5V` via U7).
  - `SRC-01` (`NHAT_KY_TIEN_DO.md`, Section 4, Steps 2–3) + `SRC-04` (`02_st7789_test.ino`): Verified PCB `V1695` silkscreen shows `GPIO48` is onboard RGB LED, `GPIO2` is onboard LED `IO2`, and MicroSD slot occupies `GPIO38–40`. With MicroSD slot kept empty, `SRC-01` locks:
    - **ST7789 (Hardware-Verified PASS):** `SCL=21`, `SDA=47`, `DC=14`, `RST=2`, `CS=38`, `VCC=5V` (via `U7`), `BL=3V3`. *(Note: `02_st7789_test.ino` prints `"VCC=3V3"` as a static Serial string in `printStatus()`, while real hardware wiring documented in `SRC-01` Step 3 and `SRC-05`/`SRC-06` header comments uses `VCC=5V`, `BL=3V3`.)*
    - **INMP441 (Locked `DESIGN_ONLY`, Step 4):** `SCK=41`, `WS=42`, `SD=1`, `L/R=GND`, `Vdd=3V3`.
    - **MAX98357A (Locked `DESIGN_ONLY`, Step 5):** `BCLK=39`, `LRC=40`, `DIN=48` (or `GPIO38` if `TFT_CS=GND`).
- **Resolution Policy:** `SRC-01` PCB `V1695` mapping and `SRC-04` measured wiring govern all firmware and tests; `SRC-02` Section 4.2 is superseded.

## 3. Firmware SDK / ESP-IDF Version Target

- **Conflict Status:** `VERSION_OR_SCOPE_DIFF` (`GAP-05`)
- **Conflicting Sources:**
  - `SRC-02` (`README.md`, Section 5): Mentions `ESP-IDF 5.x` for `78/xiaozhi-esp32`.
  - `SRC-01` (`NHAT_KY_TIEN_DO.md`, Section 3 Step 7): Specifies `ESP-IDF 6.0.1+` for `xiaozhi-esp32` integration, while `Arduino IDE 2.3.7` (`esp32:esp32 3.3.12`) verified tests in Steps 1 and 3 run on `SDK = v5.5.5`.
- **Resolution Policy:** Keep `Arduino-ESP32 3.3.12` (`SDK v5.5.5`) for standalone Steps 1–6 diagnostics; pin the exact `ESP-IDF` version from `78/xiaozhi-esp32` repository manifest when Step 7 begins (`GAP-04`).
