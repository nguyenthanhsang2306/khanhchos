# Sim-to-Real, Model Export & Hardware Fault Isolation Checklist

Reference protocols for bridging Python RL/Control training to STM32, ESP32, AVR, and edge targets across clearly separated verification stages.

## 1. Domain Randomization & System Identification Matrix

| Physical Factor | Simulation Setup | Real-Hardware Trap Avoided |
| :--- | :--- | :--- |
| **Actuator Deadband & Friction** | Sample true physical `deadband_range` separately from firmware `DEAD` compensation; model smooth Stribeck transitions | Prevents RL from memorizing exact static-friction cancellation; avoids synthetic 20 ms stick-slip oscillation |
| **Motor Gain & Back-EMF** | Measure $K_m$, inertia $J$, time constant $\tau$ from high-rate logs; randomize `km_scale_range` & include speed-dependent damping | Matches real motor torque ceiling under battery voltage sag |
| **Latency & IMU Bias** | Randomize `latency_steps_range` (1–2 ticks), `imu_bias_std`, and floor `slope`; test long 10–30 s episodes | Catches slow steady-state drift missed in short 2 s rollouts |
| **Static Zero Drift** | Augment observations with bounded integral position error (anti-windup clamp + freeze above tilt threshold) | Keeps balance centered even under mechanical CG offset |

---

## 2. Model Export Parity & Chip-Matched Loop Profiling

1. **Parity & Provenance Check (For Model-Bearing Exports):**
   - Assert header macros match training YAML flags (symmetry, activation, normalization constants).
   - Record source `.npz`/`.pt` **SHA256** in header comments.
   - Run `verify_export.py` across randomized input vectors and fail build on any numerical mismatch.
   - Keep classical vs. neural roles accurately documented (e.g., state clearly if real hardware runs Cascade PID while PPO was verified only for in-place simulation balancing).
2. **Chip-Specific Execution Budget Profiling:**
   - **ARM Cortex-M3/M4/M7/M33 (`DWT->CYCCNT`):**
     ```c
     CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk; DWT->CYCCNT = 0U; DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
     uint32_t t0 = DWT->CYCCNT;
     Policy_Step(&ctrl, state);
     volatile uint32_t cycles = DWT->CYCCNT - t0;
     ```
   - **ARM Cortex-M0/M0+ & AVR (Arduino UNO, no `DWT`):** Read a free-running hardware timer (`TIMx->CNT` / `TCNT1`) or toggle a debug GPIO around the step and measure pulse width on a logic analyzer/oscilloscope.
   - **ESP32 / ESP32-S3 (Xtensa) & ESP32-C3/C6 (RISC-V):** Use `esp_cpu_get_cycle_count()` for tight math kernels or `esp_timer_get_time()` (`us`) for full FreeRTOS control-task duration, isolating Wi-Fi/BLE task preemption.
   - **Cross-Board Rule:** Never extrapolate timing, SPI reliability, or electrical stability from one MCU (e.g., Arduino UNO 5V) to another (e.g., ESP32-S3 3.3V at 40 MHz) without direct on-target runs.
   - **Embedded C Guardrails:** With `--specs=nano.specs`, avoid `snprintf("%f")`—use scaled integer logging (`lroundf`); edit CubeMX files only inside `USER CODE` blocks; enforce hard I2C/bus timeouts against motor EMI lockups.

---

## 3. Staged Hardware Verification & 6-Layer Fault Isolation

Keep stages explicitly separated (`1. Sim -> 2. Compile -> 3. Flash -> 4. Per-Block Test -> 5. System Run`) and isolate faults bottom-up:

1. **Power & Common Ground:** Measure rail/battery voltage under load; verify shared `GND` across MCU, wireless bridge, and motor driver; verify power jumper mode.
2. **Physical Wiring & Buses:** Verify crossed UART (`TX -> RX`, `RX -> TX`), check Nucleo solder bridges if pins float, verify I2C pull-ups, SPI CS polarity, and digital noise filtering.
3. **Sensor & Encoder Polarity:** Tilt robot forward by hand (motors off) for 30 s — `gyro_rate` and `d(acc_angle)/dt` must share the **exact same sign**; roll wheels forward manually to confirm matching left/right encoder signs. Never flip encoder sign dynamically mid-balance.
4. **Open-Loop Actuator Check:** Lift wheels off the ground and send incremental manual PWM commands per wheel/direction to verify deadband and rule out seized gears or half-dead H-bridge channels.
5. **ISR Timing & Concurrency:** Verify `tim_pending` flag safety, zero `5 ms` loop overruns, `volatile` qualifiers on ISR-shared state, and non-blocking telemetry ring buffers.
6. **Safety State Machine:** Verify arming thresholds tolerate hand-release jitter, confirm motor standby cuts power immediately beyond fall angle, and reset braking integrators cleanly on state transitions.
