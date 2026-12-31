# Manual Dry-Run Trace Protocol

Use tiny concrete inputs (`batch = 2`, 8-bit values, 2 clock cycles) and explicit trace tables whenever tracing unfamiliar code by hand.

## 1. PyTorch / Deep Learning Trace Table

Scale inputs down to `B = 2`, `C = 3`, `4x4` images or `d = 4` vectors, recording tensor **shapes** and **sample values** at every operation.

**Example -- `count_parameters` on `Linear(4, 3) -> Linear(3, 2)`:**
- Layer 1: `weight` `(3, 4)` = 12 params; `bias` `(3,)` = 3 params.
- Layer 2: `weight` `(2, 3)` = 6 params; `bias` `(2,)` = 2 params.
- All `requires_grad=True`: `sum` = $12 + 3 + 6 + 2 = 23$.
- With Layer 1 frozen (`requires_grad=False`): filter skips Layer 1 -> returns $6 + 2 = 8$.

### Remove-One-Line Mastery Table (PyTorch)

| Line | True Mechanism | What Breaks If Deleted or Changed? |
| :--- | :--- | :--- |
| `set_seed(seed)` | Locks Python, NumPy, PyTorch CPU/GPU & cuDNN RNGs | Data splits and weight initializations drift across runs |
| `optimizer.zero_grad()` | Clears `.grad` buffers before next backward pass | Gradients accumulate across batches causing divergence (unless intentional grad accumulation) |
| `model.eval()` + `torch.no_grad()` | Freezes BatchNorm running stats & Dropout; disables autograd graph | Missing `eval()` corrupts test BN stats & keeps Dropout active; missing `no_grad()` wastes VRAM |
| `loss.item() * batch_size` | Weights mean batch loss by actual sample count | Averaging raw batch losses misweights a smaller final remainder batch |

---

## 2. Embedded C / STM32 Trace Table (Registers & Control Loop)

| Step / Tick | Register / Variable | Before (Bin/Hex/Unit) | Operation | After | Hardware Effect |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Init | `GPIOA->MODER` | `0x0000_0000` | `&= ~(3U << 10); |= (1U << 10)` | Bits `[11:10] = 01` | Configures `PA5` as push-pull Output |
| Tick 1 (`5 ms`) | `tim6_pending`, `enc_delta` | `1`, `+14` counts | `v = (enc_delta / 1400.0f) * 2*pi*r / 0.005` | `v = ... m/s` | Clears flag `tim6_pending = 0` after read |

**Embedded Remove-One-Line Checks:**
- What happens if `HAL_Delay()` or blocking UART TX runs inside a `200 Hz` (`5 ms`) timer ISR?
- What happens if a flag shared between `UART_IRQHandler` and `main()` lacks `volatile`?

---

## 3. SystemVerilog / RTL Cycle Trace Table

| `posedge clk` | `rst_n` | `en` | Input `d` | Pre-edge Next Value | Post-edge `q` (`<=`) | Notes |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `T0` | `0` | `0` | `4'h5` | Reset active | `4'h0` | Initializes state |
| `T1` | `1` | `1` | `4'h5` | `d` stable before setup window | `4'h5` | Non-blocking `<=` updates simultaneously at timestep end |

**RTL Remove-One-Line Checks:**
- What happens if an `if` branch or `default` case is omitted in `always_comb`? *(Synthesizes an unintended **Latch**.)*
- What happens if blocking `=` replaces non-blocking `<=` across two pipeline registers in `always_ff`? *(Race condition / stage collapse.)*
