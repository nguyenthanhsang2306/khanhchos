# Hardware & Multidisciplinary Mode (Modes E & J)

Use when building a project-local knowledge base and specialized engineering skills for embedded systems, electronics, FPGA/HDL, FreeRTOS, Edge AI (Mode E), or cross-domain systems combining multiple disciplines (Mode J). Pair with **[research-depth.md](./research-depth.md)** and **[evidence-model.md](./evidence-model.md)**.

## 1. Safety & Evidence Gate (Hard Stop — Electrical Safety Overrides Unsafe Local Notes)

- **Respect actual board revision, never follow unsafe local notes blindly:** Keep the user's real hardware configuration (`authority_scope="HARDWARE_CONFIGURATION"`) central, **except** when a local note violates electrical limits, absolute maximum ratings, or reserved package pins (e.g., applying 5V TTL to 3.3V-only GPIOs, or using Octal PSRAM GPIO33–37 on ESP32-S3-N16R8). Flag the local instruction with `conflict_status="SAFETY_OVERRIDE_REQUIRED"` (`[CONFLICT]` / `[SAFETY WARNING]`), prioritize `SUPPLEMENTARY_OFFICIAL` datasheets/errata (`authority_scope="SAFETY_CONSTRAINT"`), and block unsafe claims from `VERIFIED_FACT` or `DOCUMENTED_REQUIREMENT`.
- **Never flash, erase, fuse, or program hardware** (`espefuse`, `erase_flash`, `write_flash`, STM32 Option Bytes, `program_hw_devices`, OTA) without explicit user approval for the exact board and command. Default to offline analysis/build plans only.
- **Never guess pinouts, voltages, or clocks** across board/silicon revisions, and keep **datasheet requirements** (`[DOCUMENTED REQUIREMENT]` / `DATASHEET VERIFIED`) strictly separate from **design suggestions** (`[INFERENCE]` / `[PROJECT-SPECIFIC]`). Keep unverified nets symbolic and request the exact schematic, module marking, `.ioc`, or datasheet.
- **7-Tier Engineering Evidence Ladder** (canonical V5.2 contract + datasheet/STA gates):
  1. `DESIGN_ONLY` — architecture/design premise awaiting build or simulation.
  2. `STATIC_ANALYSIS` — code/config/HDL/constraints linted/read cleanly (plus `[DATASHEET_VERIFIED]` provenance prerequisite).
  3. `BUILD_VERIFIED` — compiled/elaborated cleanly with pinned toolchain version (exact exit code logged).
  4. `UNIT_TEST_VERIFIED` — host unit tests passed (`C99`/`pytest`/golden parity).
  5. `SIMULATION_VERIFIED` — self-checking behavioral simulation passed (`ModelSim`/`Icarus`/`Verilator`/`QEMU`).
  6. `SYNTHESIS_VERIFIED` — post-synthesis/P&R STA timing closed (`WNS >= 0`, `WHS >= 0`, all clocks constrained).
  7. `HARDWARE_VERIFIED` — observed on physical board (`HARDWARE_NOT_TESTED` otherwise).
  (Legacy 6-tier aliases map as: `ASSUMPTION`->`DESIGN_ONLY`, `DATASHEET VERIFIED`->`STATIC_ANALYSIS`+provenance, `COMPILED`->`BUILD_VERIFIED`, `SIMULATED`->`SIMULATION_VERIFIED`, `HARDWARE VERIFIED`->`HARDWARE_VERIFIED`.)

## 2. Mode E — Hardware Project Knowledge Checklist

Record in `.domain-kb/` with exact `source_id` and `version`:
1. **Exact Chip & Board Revision:** Full order code, silicon stepping, package, module (Flash/PSRAM mode & size), board schematic revision.
2. **Primary Documents:** Datasheet, Technical Reference Manual (TRM), Errata sheet, Hardware Design Guidelines, sensor/IC datasheets.
3. **Pinout & Electrical Constraints:** Pin ownership table (strapping pins, boot, debug UART/SWD, Flash/PSRAM, native USB, camera/audio/sensors), logic voltage (`1.8V`/`3.3V`/5V tolerance), max current, pull-ups/pull-downs.
4. **Clock Tree & Timing:** Crystal/oscillator, PLL dividers, bus clocks, Wait States, voltage scaling, setup/hold/CDC constraints, propagation skew.
5. **Peripherals & Protocols:** DMA channels/rings, interrupts/NVIC priorities (`configMAX_SYSCALL_INTERRUPT_PRIORITY`), I2C/SCCB/SPI/UART/I2S/CAN/DVP/AXI-Stream, error recovery.
6. **Memory & Power Budget:** Internal SRAM vs PSRAM vs Flash/BRAM/DSP limits, partition table, DMA-capable memory placement, peak current/brownout thresholds, sleep/wake budgets.
7. **Toolchain & SDK Pinning:** ESP-IDF / Arduino-ESP32 / PlatformIO / STM32CubeMX / ARM-GCC / Vivado / Quartus / Icarus / Verilator exact versions and official maintainer examples.
8. **Debugging & Bring-Up Procedures:** Safe power-rail check before energizing, reset-cause decoding, coredump/backtrace decode, self-checking RTL testbenches (distinguishing `FAIL` / `INCOMPLETE` / `PASS`).

### Platform-Specific Focus Notes
- **ESP32 / ESP32-S3:** `sdkconfig`, `partitions.csv`, native USB vs UART0, Octal PSRAM GPIO conflicts (e.g., GPIO33–37 on Octal variants), `LCD_CAM` 8-bit DVP signals, FreeRTOS watchdog & task stacks, DMA buffers in internal SRAM vs `CAMERA_FB_IN_PSRAM`.
- **STM32 (Cortex-M):** Active `.ioc` audit, preserving `/* USER CODE BEGIN */ ... /* USER CODE END */`, DMA idle-line RX, M4/M7 cache coherency (`SCB_Clean/InvalidateDCache`), Option Bytes safety.
- **FPGA (`Verilog` / `SystemVerilog` / `VHDL`):** Synthesizable subset (`always_ff`/`always_comb`, zero latches), two-block FSMs, Gray-code async FIFO for multi-bit CDC, exact `$readmemh`/CWD path checks, `0 LSB` mismatch vs Python golden model for fixed-point Qm.n accelerators, STA setup/hold closure.
- **FreeRTOS / Embedded AI / CV:** Deterministic scheduling, queue depths, ISR-safe notifications, INT8/INT4 quantization parity between PyTorch/ONNX and MCU/FPGA runtime, peak SRAM/arena estimation.

## 3. Candidate Hardware Skills (Select Minimum Necessary)

- `domain-<proj>-hardware-engineer` — pinout, electrical limits, power/clock budgets, datasheet verification.
- `domain-<proj>-firmware-developer` — SDK-specific drivers, concurrency, memory/partition discipline.
- `domain-<proj>-bringup` — power-on safety stops, wiring checks, smoke tests, fault triage.
- `domain-<proj>-verification` — self-checking testbenches, golden parity, HIL/SIL evidence matrix.
- `domain-<proj>-technical-report` — structured hardware report tied strictly to verified evidence tiers.

## 4. Mode J — Multidisciplinary Builder

For cross-domain systems (e.g., **Embedded + CV**, **FPGA + ML**, **Software + Android**, **Electronics + DSP**, **Research + Academic Writing**):
1. Identify each sub-domain and its **interface contract** (data format, quantization scale, latency/throughput budget, coordinate/sign conventions, timing, API schema, error codes).
2. Store shared contracts in `.domain-kb/topics/interface-contracts.md` as the single source of truth.
3. Generate one skill per distinct workflow **only** when their triggers and failure modes differ sharply; otherwise use a single coordinator skill with per-domain `references/`.
4. Keep each sub-domain's verification rules intact (e.g., ML dataset leakage checks + FPGA `0 LSB` parity + hardware 6-tier ladder must ALL apply on FPGA+ML!).
