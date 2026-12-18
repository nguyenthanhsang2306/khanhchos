// ESP32-S3 board identification only. No LED, display, camera, audio or Wi-Fi.
#include <Arduino.h>
#include <esp_system.h>
#include <esp_heap_caps.h>
#include <esp_psram.h>
#include <esp_flash.h>

#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error Select an ESP32-S3 board before compiling.
#endif

static void printSize(const char *label, uint32_t bytes) {
  Serial.printf("%s = %lu bytes (%.2f MiB)\n", label,
                (unsigned long)bytes, bytes / 1048576.0);
}

static void reportBoard() {
  Serial.println("\n--- XIAOZHI / 01 BOARD INFO ---");
  Serial.printf("Chip = %s, revision = %u, cores = %u\n", ESP.getChipModel(),
                (unsigned)ESP.getChipRevision(), (unsigned)ESP.getChipCores());
  Serial.printf("SDK = %s, reset reason (esp_reset_reason_t) = %d\n",
                ESP.getSdkVersion(), (int)esp_reset_reason());
  uint32_t flashBytes = 0;
  const esp_err_t err = esp_flash_get_physical_size(nullptr, &flashBytes);
  if (err == ESP_OK) {
    printSize("Flash physical", flashBytes);
  } else {
    Serial.printf("Flash query failed = %s\n", esp_err_to_name(err));
  }
  const bool ramReady = esp_psram_is_initialized();
  Serial.printf("PSRAM initialized = %s\n", ramReady ? "YES" : "NO");
  if (ramReady) {
    printSize("PSRAM detected", esp_psram_get_size());
    printSize("PSRAM heap total", ESP.getPsramSize());
    printSize("PSRAM heap free", ESP.getFreePsram());
  } else {
    Serial.println("Check board variant and PSRAM menu setting.");
  }
  printSize("Internal 8-bit heap free",
            heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
  Serial.printf("Uptime = %lu ms\n", (unsigned long)millis());
  Serial.println("--- END ---");
}

void setup() {
  Serial.begin(115200);
  delay(750);
}

void loop() {
  reportBoard();
  delay(5000);
}
