---
name: sim-to-real-edge-ai
description: >-
  Bridge trained AI/RL policies (PPO/SAC), classical controllers, and quantized
  neural networks from Python simulation to real-time microcontrollers and edge
  hardware (ARM Cortex-M, ESP32/S3, AVR, IMUs, encoders, motor drivers). Use when
  configuring domain randomization, system identification, exported-model parity
  checks, chip-matched loop profiling, or staged Sim-to-Real fault isolation. Do NOT
  use for cloud-only ML experiments, bare-board peripheral bring-up without control/AI,
  or FPGA RTL synthesis.
---

# Sim-to-Real & Edge AI Deployment

Deploy neural policies and real-time control loops onto resource-constrained MCUs safely, separating simulation bounds from real-hardware evidence across every stage.

> [!IMPORTANT]
> Never reuse firmware compensation constants inside simulated plant randomization, never claim real-robot results from simulation rollouts (keep hybrid roles distinct—e.g., Cascade PID locomotion vs. simulated PPO balancing), and for model-bearing exports never flash without `verify_export.py` parity.

## 5-Stage Verification Separation & Controller Roles

| Stage | Proven Scope | Strict Boundary Rule |
| :--- | :--- | :--- |
| **1. Simulation** | MuJoCo/Gym/Python rollout behavior | Never claim physical stability, real battery sag, or hardware timing from sim alone. |
| **2. Compile** | Clean target build (`-Wall -Wextra -Werror`) | Build success is not boot, pinout, or real-time loop success. |
| **3. Flash** | Binary programmed & boot banner observed | Verify port, board revision, and active controller mode before enabling motors. |
| **4. Per-Block Test** | Single sensor polarity, manual PWM, or `verify_export.py` | **Never extrapolate across boards** (e.g., Arduino UNO 5V pass != ESP32-S3 40 MHz pass). |
| **5. System Run** | Closed-loop hardware run with measured telemetry | Tag all metrics `[Simulated]` vs. `[Real-Measured]` separately. |

## Sim-to-Real Modeling & System Identification

1. **Decouple Plant Physics from Firmware Compensation:** Randomize physical parameters in simulation (`deadband_range`, `km_scale_range`, `latency_steps_range`, `imu_bias_std`) **independently** from fixed firmware offsets (`DEADBAND`, `RAMP`).
2. **Empirical System-ID & Long Rollouts:** Measure actuator deadband, motor gain $K_m$, and voltage sag via manual PWM sweeps; evaluate over long horizons (10–30 s) to catch slow drift.
3. **Static Offset Rejection:** Augment state observations with a bounded anti-windup integral term (frozen during large tilt angles).

## Model Export Parity & Chip-Matched Loop Profiling

- **Model-Bearing Tasks Only (`verify_export.py` + SHA256):** Whenever exporting a trained RL/NN checkpoint to C/fixed-point, pin the checkpoint **SHA256**, match training flags, and assert `< 1e-5` FP32 or `0 LSB` fixed-point parity. (Classical PID-only firmware skips neural export checks while keeping sensor/timing checks.)
- **Select Profiling Method by Target MCU Architecture** (see [sim-to-real-and-export-checklist.md](./references/sim-to-real-and-export-checklist.md)):
  - **ARM Cortex-M3/M4/M7/M33:** `DWT->CYCCNT` stored in `volatile uint32_t` with explicit `-O2`/`-O3`.
  - **Cortex-M0/M0+ & AVR (e.g., Arduino UNO):** Hardware timer (`TIMx->CNT` / `TCNT1`) + GPIO toggle on logic analyzer.
  - **ESP32 / ESP32-S3 (Xtensa) & ESP32-C3/C6 (RISC-V):** `esp_cpu_get_cycle_count()` or `esp_timer_get_time()` (`us`) isolating task vs. ISR jitter.

## 6-Layer Physical-to-Algorithm Fault Isolation

Isolate failures bottom-up: `1. Power/GND -> 2. Bus/Wiring -> 3. Sensor/Encoder Sign -> 4. Open-Loop Actuator PWM -> 5. ISR Timing/Race Safety -> 6. State Machine & Control Law`. (For bare-board power/battery safety or SPI/I2S display/camera/audio bring-up before control loops, use `embedded-bringup`.)
