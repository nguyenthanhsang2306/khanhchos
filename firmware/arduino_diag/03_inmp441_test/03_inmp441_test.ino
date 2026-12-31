// Standalone ESP32-S3 INMP441 MEMS I2S Microphone Diagnostic (Step 4)
// Locked PCB V1695 pins: SCK=41, WS=42, SD=1, L/R=GND, VDD=3.3V ONLY (NEVER 5V!).
// Safety gate: DOES NOT drive I2S pins at boot; press 'g' over Serial (115200) to start.

#include <Arduino.h>
#include <driver/i2s_std.h>
#include <esp_heap_caps.h>
#include <esp_system.h>
#include <math.h>

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

static const int MIC_SCK_PIN = 41;  // I2S0 BCLK
static const int MIC_WS_PIN  = 42;  // I2S0 LRCLK
static const int MIC_SD_PIN  = 1;   // I2S0 DIN
static const uint32_t MIC_SAMPLE_RATE = 16000;

static i2s_chan_handle_t rxChan = nullptr;
static bool micRunning = false;
static bool useRightSlot = false;

static void printMenu() {
  Serial.println("\n--- KHANHCHOS / 03 INMP441 I2S0 RX DIAGNOSTIC ---");
  Serial.printf("Pins (LOCKED DESIGN_ONLY): SCK=GPIO%d, WS=GPIO%d, SD=GPIO%d, L/R=GND, VDD=3.3V ONLY\n",
                MIC_SCK_PIN, MIC_WS_PIN, MIC_SD_PIN);
  Serial.printf("Format: Philips I2S, %lu Hz, 32-bit slot mono (%s slot)\n",
                (unsigned long)MIC_SAMPLE_RATE, useRightSlot ? "RIGHT" : "LEFT");
  Serial.println("Commands: 'g'=Start I2S RX | 'x'=Stop/Delete I2S RX | 'l'=Left slot | 'r'=Right slot | 'h'=Help");
  Serial.println("IDLE AT BOOT: Waiting for explicit 'g' command before touching GPIO41/42/1.");
}

static void stopMic() {
  if (rxChan != nullptr) {
    if (micRunning) {
      i2s_channel_disable(rxChan);
    }
    i2s_del_channel(rxChan);
    rxChan = nullptr;
  }
  micRunning = false;
  Serial.println("[INMP441] I2S0 RX stopped & channel deleted.");
}

static bool startMic() {
  if (micRunning) {
    return true;
  }
  i2s_chan_config_t chanCfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  chanCfg.dma_desc_num = 6;
  chanCfg.dma_frame_num = 256;
  chanCfg.auto_clear = true;

  esp_err_t err = i2s_new_channel(&chanCfg, nullptr, &rxChan);
  if (err != ESP_OK) {
    Serial.printf("[INMP441] i2s_new_channel failed: %s\n", esp_err_to_name(err));
    rxChan = nullptr;
    return false;
  }

  i2s_std_config_t stdCfg = {};
  stdCfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(MIC_SAMPLE_RATE);
  stdCfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
  stdCfg.slot_cfg.slot_mask = useRightSlot ? I2S_STD_SLOT_RIGHT : I2S_STD_SLOT_LEFT;
  stdCfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  stdCfg.gpio_cfg.bclk = (gpio_num_t)MIC_SCK_PIN;
  stdCfg.gpio_cfg.ws   = (gpio_num_t)MIC_WS_PIN;
  stdCfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
  stdCfg.gpio_cfg.din  = (gpio_num_t)MIC_SD_PIN;

  err = i2s_channel_init_std_mode(rxChan, &stdCfg);
  if (err != ESP_OK) {
    Serial.printf("[INMP441] i2s_channel_init_std_mode failed: %s\n", esp_err_to_name(err));
    i2s_del_channel(rxChan);
    rxChan = nullptr;
    return false;
  }

  err = i2s_channel_enable(rxChan);
  if (err != ESP_OK) {
    Serial.printf("[INMP441] i2s_channel_enable failed: %s\n", esp_err_to_name(err));
    i2s_del_channel(rxChan);
    rxChan = nullptr;
    return false;
  }

  micRunning = true;
  Serial.printf("[INMP441] I2S0 RX STARTED (%s slot @ %lu Hz). Send 'x' to stop.\n",
                useRightSlot ? "RIGHT" : "LEFT", (unsigned long)MIC_SAMPLE_RATE);
  return true;
}

static void captureAndReportWindow() {
  static int32_t rawBuf[512];
  const int targetSamples = 8000;  // 500 ms window @ 16 kHz
  int total = 0;
  int zeroCount = 0;
  int clipCount = 0;
  int32_t peak = 0;
  double sumVal = 0.0;
  double sumSq = 0.0;

  while (total < targetSamples) {
    size_t bytesRead = 0;
    // ESP-IDF i2s_channel_read takes timeout_ms in milliseconds directly.
    esp_err_t err = i2s_channel_read(rxChan, rawBuf, sizeof(rawBuf), &bytesRead, 250);
    if (err != ESP_OK || bytesRead == 0) {
      Serial.printf("[INMP441] Read timeout/error: %s\n", esp_err_to_name(err));
      break;
    }
    const int n = (int)(bytesRead / sizeof(int32_t));
    for (int i = 0; i < n && total < targetSamples; ++i) {
      // INMP441 puts 24-bit signed sample in upper 24 bits of 32-bit Philips slot.
      int32_t s16 = rawBuf[i] >> 16;
      int32_t absVal = s16 < 0 ? -s16 : s16;
      if (s16 == 0) {
        zeroCount++;
      }
      if (absVal >= 32700) {
        clipCount++;
      }
      if (absVal > peak) {
        peak = absVal;
      }
      sumVal += (double)s16;
      sumSq += (double)s16 * (double)s16;
      total++;
    }
  }

  if (total == 0) {
    return;
  }
  const double mean = sumVal / total;
  const double rms = sqrt(sumSq / total);
  const double zeroPct = (100.0 * zeroCount) / total;
  const char *verdict = "SIGNAL_OK";
  if (zeroPct > 99.0) {
    verdict = "ALL_ZERO_CHECK_WIRING_OR_LR";
  } else if (rms < 4.0) {
    verdict = "SILENCE_OR_FLOATING";
  } else if (clipCount > 40) {
    verdict = "CLIPPING_DETECTED";
  }

  Serial.printf("MIC slot=%s n=%d rms=%.1f peak=%ld dc=%.1f zero=%.1f%% clip=%d verdict=%s heap=%u\n",
                useRightSlot ? "R" : "L",
                total,
                rms,
                (long)peak,
                mean,
                zeroPct,
                clipCount,
                verdict,
                (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
}

void setup() {
  Serial.begin(115200);
  delay(750);
  printMenu();
}

void loop() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == 'g' || cmd == 'G') {
      startMic();
    } else if (cmd == 'x' || cmd == 'X') {
      stopMic();
    } else if (cmd == 'l' || cmd == 'L') {
      useRightSlot = false;
      Serial.println("[INMP441] Slot set to LEFT (L/R=GND). Restarting if active...");
      if (micRunning) {
        stopMic();
        startMic();
      }
    } else if (cmd == 'r' || cmd == 'R') {
      useRightSlot = true;
      Serial.println("[INMP441] Slot set to RIGHT (L/R=3V3 check). Restarting if active...");
      if (micRunning) {
        stopMic();
        startMic();
      }
    } else if (cmd == 'h' || cmd == 'H' || cmd == '?') {
      printMenu();
    }
  }

  if (micRunning && rxChan != nullptr) {
    captureAndReportWindow();
  } else {
    delay(50);
  }
}
