// Standalone ESP32-S3 OV2640 Camera Lab Diagnostic (Step 6)
// Safety gate:
//   KHANHCHOS_CAMERA_PINS_VERIFIED defaults to 0 (safe stub; touches ZERO camera pins).
//   WARNING: D0-D7 permutation below follows ESP32S3-EYE convention and is
//   PROVISIONAL_UNVERIFIED against PCB V1695 schematic/continuity (GAP-02).

#include <Arduino.h>
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_system.h>
#include <esp_timer.h>

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

// Keep 0 until PCB V1695 OV2640 D0-D7 continuity is verified (GAP-02).
#define KHANHCHOS_CAMERA_PINS_VERIFIED 0

#if KHANHCHOS_CAMERA_PINS_VERIFIED
#include <esp_camera.h>

// PCB V1695 silkscreen group ('-'): GPIO4-13, 15-18 (D0-D7 order PROVISIONAL_UNVERIFIED)
static const int CAM_SIOD_PIN  = 4;
static const int CAM_SIOC_PIN  = 5;
static const int CAM_VSYNC_PIN = 6;
static const int CAM_HREF_PIN  = 7;
static const int CAM_PCLK_PIN  = 13;
static const int CAM_XCLK_PIN  = 15;
static const int CAM_D0_PIN    = 11;  // PROVISIONAL_UNVERIFIED
static const int CAM_D1_PIN    = 9;   // PROVISIONAL_UNVERIFIED
static const int CAM_D2_PIN    = 8;   // PROVISIONAL_UNVERIFIED
static const int CAM_D3_PIN    = 10;  // PROVISIONAL_UNVERIFIED
static const int CAM_D4_PIN    = 12;  // PROVISIONAL_UNVERIFIED
static const int CAM_D5_PIN    = 18;  // PROVISIONAL_UNVERIFIED
static const int CAM_D6_PIN    = 17;  // PROVISIONAL_UNVERIFIED
static const int CAM_D7_PIN    = 16;  // PROVISIONAL_UNVERIFIED

static bool camInitialized = false;

static bool ensureCameraInit() {
  if (camInitialized) {
    return true;
  }
  if (!esp_psram_is_initialized()) {
    Serial.println("[OV2640] ERROR: OPI PSRAM not initialized. Enable Tools > PSRAM: OPI PSRAM.");
    return false;
  }

  camera_config_t cfg = {};
  cfg.ledc_channel = LEDC_CHANNEL_0;
  cfg.ledc_timer = LEDC_TIMER_0;
  cfg.pin_d0 = CAM_D0_PIN;
  cfg.pin_d1 = CAM_D1_PIN;
  cfg.pin_d2 = CAM_D2_PIN;
  cfg.pin_d3 = CAM_D3_PIN;
  cfg.pin_d4 = CAM_D4_PIN;
  cfg.pin_d5 = CAM_D5_PIN;
  cfg.pin_d6 = CAM_D6_PIN;
  cfg.pin_d7 = CAM_D7_PIN;
  cfg.pin_xclk = CAM_XCLK_PIN;
  cfg.pin_pclk = CAM_PCLK_PIN;
  cfg.pin_vsync = CAM_VSYNC_PIN;
  cfg.pin_href = CAM_HREF_PIN;
  cfg.pin_sccb_sda = CAM_SIOD_PIN;
  cfg.pin_sccb_scl = CAM_SIOC_PIN;
  cfg.pin_pwdn = -1;
  cfg.pin_reset = -1;
  cfg.xclk_freq_hz = 20000000;
  cfg.pixel_format = PIXFORMAT_JPEG;
  cfg.frame_size = FRAMESIZE_QVGA;
  cfg.jpeg_quality = 12;
  cfg.fb_count = 1;
  cfg.fb_location = CAMERA_FB_IN_PSRAM;
  cfg.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

  esp_err_t err = esp_camera_init(&cfg);
  if (err != ESP_OK) {
    Serial.printf("[OV2640] esp_camera_init FAILED: 0x%x (%s)\n", (unsigned)err, esp_err_to_name(err));
    return false;
  }
  camInitialized = true;
  Serial.println("[OV2640] Camera initialized (QVGA JPEG, fb_count=1, PSRAM).");
  return true;
}

static void captureSingleJpeg() {
  if (!ensureCameraInit()) {
    return;
  }
  const size_t psramBefore = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
  const int64_t t0 = esp_timer_get_time();

  camera_fb_t *fb = esp_camera_fb_get();
  if (fb == nullptr) {
    Serial.println("[OV2640] esp_camera_fb_get returned NULL.");
    return;
  }

  const int64_t dtMs = (esp_timer_get_time() - t0) / 1000;
  const bool validSoi = (fb->len >= 4 && fb->buf[0] == 0xFF && fb->buf[1] == 0xD8);
  const bool validEoi = (fb->len >= 4 && fb->buf[fb->len - 2] == 0xFF && fb->buf[fb->len - 1] == 0xD9);

  Serial.printf("[OV2640] Captured %ux%u JPEG len=%u bytes latency=%lld ms SOI=%s EOI=%s psram_before=%u\n",
                (unsigned)fb->width,
                (unsigned)fb->height,
                (unsigned)fb->len,
                (long long)dtMs,
                validSoi ? "OK" : "BAD",
                validEoi ? "OK" : "BAD",
                (unsigned)psramBefore);

  // Mandatory: always return frame buffer on every branch.
  esp_camera_fb_return(fb);
  Serial.printf("[OV2640] Frame buffer returned. psram_after=%u\n",
                (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
}

static void deinitCamera() {
  if (camInitialized) {
    esp_camera_deinit();
    camInitialized = false;
    Serial.println("[OV2640] Camera deinitialized.");
  }
}
#endif

static void printMenu() {
  Serial.println("\n--- KHANHCHOS / 05 OV2640 CAMERA DIAGNOSTIC ---");
#if KHANHCHOS_CAMERA_PINS_VERIFIED
  Serial.println("Mode: LAB CAPTURE ENABLED (D0-D7 PROVISIONAL_UNVERIFIED per GAP-02)");
  Serial.println("Commands: 'c'=Capture single QVGA JPEG | 'd'=Deinit camera | 'h'=Help");
#else
  Serial.println("Mode: SAFE STUB (KHANHCHOS_CAMERA_PINS_VERIFIED=0; DVP GPIO4-13,15-18 untouched)");
  Serial.println("Verify PCB V1695 D0-D7 continuity (GAP-02) before setting KHANHCHOS_CAMERA_PINS_VERIFIED=1.");
  Serial.println("Commands: 'c'=Status report | 'h'=Help");
#endif
}

void setup() {
  Serial.begin(115200);
  delay(750);
  printMenu();
}

void loop() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == 'c' || cmd == 'C') {
#if KHANHCHOS_CAMERA_PINS_VERIFIED
      captureSingleJpeg();
#else
      Serial.println("[OV2640 STUB] Camera driver disabled (KHANHCHOS_CAMERA_PINS_VERIFIED=0). No GPIO driven.");
#endif
    } else if (cmd == 'd' || cmd == 'D') {
#if KHANHCHOS_CAMERA_PINS_VERIFIED
      deinitCamera();
#else
      Serial.println("[OV2640 STUB] Already idle.");
#endif
    } else if (cmd == 'h' || cmd == 'H' || cmd == '?') {
      printMenu();
    }
  }
  delay(50);
}
