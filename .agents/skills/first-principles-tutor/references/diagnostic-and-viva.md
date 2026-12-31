# Entry Diagnostics, Socratic Error Correction & Progress Tracking

## 1. Entry Diagnostic Templates (3-5 Short Questions)

Administer 3-5 targeted questions before starting a multi-session topic to calibrate starting depth:

- **Embedded C & Microcontrollers:**
  1. *Bitwise masking:* Given `uint8_t x = 0b11001010;`, what is `x & ~(1 << 3)` in binary?
  2. *Pointers & Memory-Mapped I/O:* What does `uint32_t *p = (uint32_t *)0x40020014; *p = 0x20;` physically do?
  3. *`volatile`:* Why do variables shared between `main()` and an ISR require `volatile`?
  4. *GPIO modes:* Contrast Input vs Output mode and Pull-up vs Pull-down resistors.
  5. *Bare-metal loop:* Why does MCU firmware need `while (1)` in `main()`?
  6. *I²S Audio Framing:* For a `16 kHz` stereo Philips I²S microphone (`24-bit` signed payload inside `32-bit` slots), distinguish payload width from slot width and compute `BCLK` (`16,000 * 2 * 32 = 1.024 MHz`).
- **ML / Deep Learning / Math Foundations:**
  1. *Shapes & Linear Algebra:* Given tensor `(B, C, H, W)` or matrix $W \in \mathbb{R}^{d_{\text{out}} \times d_{\text{in}}}$, state output dimensions after projection/flattening.
  2. *Gradients:* Derive $\nabla_W \frac{1}{2}\|y - Wx\|_2^2$.
  3. *Conditional Probability:* Distinguish marginal density $p(x)$ from conditional density $p(x \mid z)$ and conditional expectation $\mathbb{E}[Y \mid X=x]$.
  4. *PyTorch Loop:* Explain the exact role of `model.train()`/`eval()`, `optimizer.zero_grad()`, `loss.backward()`, and `optimizer.step()`.

---

## 2. Socratic Error-Pinpointing Rubric

When reviewing a learner's answer:
1. **Never nod along to an error:** Acknowledge any valid intuition first, then isolate the **exact first broken step**.
2. **Classify the error into one of 3 buckets:**
   - *Convention / Indexing error:* e.g., numbering bits MSB-to-LSB instead of bit 0 at LSB; reversing $t=0$ and $t=1$.
   - *Conceptual / Mechanism error:* e.g., thinking `~` flips only 1 bit, or equating sample-pair velocity $x_1 - x_0$ with the unique vector field at $x$.
   - *Boundary / Edge-case omission:* e.g., forgetting BatchNorm state behavior under `model.eval()` or missing integer overflow checks.
3. **Pivot representations on follow-up questions:** Never repeat the same algebraic explanation at greater length. Switch immediately to a smaller or concrete representation:
   - *Probability / Bayes confusion:* Replace symbolic conditioning with concrete headcounts in a $2 \times 2$ group (e.g., `8` positives out of `8 + 12 = 20` total = `40%` vs `8` out of `10` in one subgroup = `80%`).
   - *Bitwise / 32-bit hex overflow confusion:* Scale down to a 4-bit table (`0111 + 1 = 1000` where carry-out `C = 0` but signed overflow `V = 1` because two positives wrapped into the sign bit), then map bit `3` back to bit `31` (`0x80000000`).
   - *Calculus / PyTorch shape confusion:* Draw a tiny `batch = 2` tensor trace or 10-line runnable script.

---

## 3. Learner Progress & Weak-Spot Tracker

**Evidence-Gated Logging Rule:** Record a weak spot in `progress.md` (e.g., *"confuses carry `C` with signed overflow `V`"*) **only** when the learner's own written work or calculation demonstrates that error. Asking a clarifying question about `NZCV` flags or a concept definition is normal inquiry, not evidence of a misconception—include the concrete evidence and a suggested re-test prompt alongside any logged gap.

| Session / Topic | Status | Solidly Understood (Verified) | Weak Spots (With Learner Work Evidence) | Re-Test Prompt / Next Target |
| :--- | :--- | :--- | :--- | :--- |
| Session 1: ... | In Progress / Passed | ... | ... | ... |
