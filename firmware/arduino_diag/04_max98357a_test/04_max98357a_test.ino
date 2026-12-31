// Standalone ESP32-S3 MAX98357A I2S1 TX Speaker Diagnostic (Step 5)
// Locked PCB V1695 pins: BCLK=39, LRC=40, DIN=48 (24 kHz, 8 Ohm 2W speaker across OUT+/OUT-).
// SAFETY RULES:
//   1. Default KHANHCHOS_HAS_AMP=0 compiles with TX completely DISABLED and prints subtitles.
//   2. GPIO48 shares onboard RGB LED -> NEVER drive RGB LED while MAX98357A is enabled.
//   3. MicroSD slot MUST stay empty (GPIO39/40 reuse SD_CLK / SD_D0).
//   4. NEVER connect 8 Ohm speaker directly to any GPIO; use MAX98357A with 22-24 AWG wire.

#include <Arduino.h>
#include <esp_heap_caps.h>
#include <esp_system.h>
#include <math.h>

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

// Set to 1 ONLY after MAX98357A module is physically wired and verified (GAP-03).
#define KHANHCHOS_HAS_AMP 0

#if KHANHCHOS_HAS_AMP
#include <driver/i2s_std.h>
static const int AMP_BCLK_PIN = 39;
static const int AMP_LRC_PIN  = 40;
static const int AMP_DIN_PIN  = 48;  // Disables onboard RGB LED on GPIO48
static const uint32_t AMP_SAMPLE_RATE = 24000;
#endif

static void printBanner() {
  Serial.println("\n--- KHANHCHOS / 04 MAX98357A I2S1 TX DIAGNOSTIC ---");
#if KHANHCHOS_HAS_AMP
  Serial.printf("Mode: AMP ENABLED (BCLK=GPIO%d, LRC=GPIO%d, DIN=GPIO%d @ %lu Hz)\n",
                AMP_BCLK_PIN, AMP_LRC_PIN, AMP_DIN_PIN, (unsigned long)AMP_SAMPLE_RATE);
  Serial.println("WARNING: Onboard RGB LED (GPIO48) must NOT be driven; MicroSD slot MUST be empty.");
  Serial.println("Commands: 'p'=Play soft -18 dBFS 1 kHz tone (500 ms) | 's'=Subtitle check | 'h'=Help");
#else
  Serial.println("Mode: NO-AMP SAFE SUBTITLE MODE (KHANHCHOS_HAS_AMP=0; GPIO39/40/48 untouched)");
  Serial.println("Commands: 'p' or 's'=Simulate TTS subtitle output safely | 'h'=Help");
#endif
}

static void printSubtitleFallback(const char *msg) {
  Serial.printf("[SUBTITLE / TX DISABLED] %s (heap=%u, uptime=%lu ms)\n",
                msg,
                (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT),
                (unsigned long)millis());
}

#if KHANHCHOS_HAS_AMP
static void playSoftTestTone() {
  Serial.println("[MAX98357A] Starting 500 ms soft -18 dBFS 1 kHz tone...");
  i2s_chan_handle_t txChan = nullptr;
  i2s_chan_config_t chanCfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
  chanCfg.auto_clear = true;

  esp_err_t err = i2s_new_channel(&chanCfg, &txChan, nullptr);
  if (err != ESP_OK) {
    Serial.printf("[MAX98357A] i2s_new_channel failed: %s\n", esp_err_to_name(err));
    return;
  }

  i2s_std_config_t stdCfg = {};
  stdCfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(AMP_SAMPLE_RATE);
  stdCfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
  stdCfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  stdCfg.gpio_cfg.bclk = (gpio_num_t)AMP_BCLK_PIN;
  stdCfg.gpio_cfg.ws   = (gpio_num_t)AMP_LRC_PIN;
  stdCfg.gpio_cfg.dout = (gpio_num_t)AMP_DIN_PIN;
  stdCfg.gpio_cfg.din  = I2S_GPIO_UNUSED;

  if (i2s_channel_init_std_mode(txChan, &stdCfg) != ESP_OK ||
      i2s_channel_enable(txChan) != ESP_OK) {
    Serial.println("[MAX98357A] I2S1 TX init/enable failed.");
    i2s_del_channel(txChan);
    return;
  }

  static int16_t pcm[240];
  const float amplitude = 4125.0f;  // -18 dBFS (0.1259 * 32767)
  const float step = 2.0f * 3.14159265f * 1000.0f / (float)AMP_SAMPLE_RATE;
  uint32_t sampleIdx = 0;

  // 50 chunks * 240 samples = 12000 samples = 500 ms
  bool aborted = false;
  bool toneOk = true;
  for (int c = 0; c < 50; ++c) {
    if (Serial.available() > 0 && Serial.peek() == 's') {
      Serial.read();
      Serial.println("[MAX98357A] Tone aborted early by user.");
      aborted = true;
      break;
    }
    for (int i = 0; i < 240; ++i) {
      pcm[i] = (int16_t)(amplitude * sinf(step * (float)sampleIdx++));
    }
    size_t written = 0;
    // ESP-IDF i2s_channel_write takes timeout_ms in milliseconds directly.
    esp_err_t wErr = i2s_channel_write(txChan, pcm, sizeof(pcm), &written, 200);
    if (wErr != ESP_OK || written != sizeof(pcm)) {
      Serial.printf("[MAX98357A] Write warn/short chunk=%d err=%s written=%u/%u\n",
                    c, esp_err_to_name(wErr), (unsigned)written, (unsigned)sizeof(pcm));
      toneOk = false;
      break;
    }
  }

  memset(pcm, 0, sizeof(pcm));
  bool drainOk = true;
  for (int tail = 0; tail < 6; ++tail) {
    size_t written = 0;
    esp_err_t sErr = i2s_channel_write(txChan, pcm, sizeof(pcm), &written, 100);
    if (sErr != ESP_OK || written != sizeof(pcm)) {
      drainOk = false;
      break;
    }
  }
  delay(100);
  i2s_channel_disable(txChan);
  i2s_del_channel(txChan);
  if (aborted) {
    Serial.println("[MAX98357A] Tone aborted & drained; I2S1 TX disabled & deleted.");
  } else if (toneOk && drainOk) {
    Serial.println("[MAX98357A] Tone finished & drained; I2S1 TX disabled & deleted.");
  } else {
    Serial.println("[MAX98357A] Tone ended with partial/short TX write; I2S1 TX disabled & deleted.");
  }
}
#endif

void setup() {
  Serial.begin(115200);
  delay(750);
  printBanner();
}

void loop() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == 'p' || cmd == 'P') {
#if KHANHCHOS_HAS_AMP
      playSoftTestTone();
#else
      printSubtitleFallback("Xin chao! Che do khong co loa dang hoat dong an toan.");
#endif
    } else if (cmd == 's' || cmd == 'S') {
      printSubtitleFallback("Trang thai: Cho lenh hoi thoai tiep theo.");
    } else if (cmd == 'h' || cmd == 'H' || cmd == '?') {
      printBanner();
    }
  }
  delay(50);
}
