/*
 * AUTO-GENERATED FILE — DO NOT HAND-EDIT.
 * Source   : hardware/pinmap.json
 * Profile  : pcb_v1695_locked
 * Status   : PARTIAL_VERIFIED_ST7789_ONLY (PARTIAL_VERIFIED_USB_ONLY)
 * Board    : ESP32-S3-CAM-N16R8 | ESP32-S3 WROOM / V1695 127294G_Y1127_231016
 * Upstream : https://github.com/78/xiaozhi-esp32 @ e954b6b32bab1eb660df8a96919494d849d1dcba
 *
 * WARNING — PARTIAL_VERIFIED_ST7789_ONLY:
 *   - can_export_formal_solder_diagram = false
 *   - can_emit_peripheral_flash_cmd    = false
 *   - ST7789 1.54" Ver:1.1 is HARDWARE_VERIFIED (Step 3 PASS up to 40 MHz SPI2).
 *   - INMP441 (Step 4) and MAX98357A (Step 5, GAP-03) are DESIGN_ONLY.
 *   - OV2640 D0-D7 permutation is PROVISIONAL_UNVERIFIED (GAP-02).
 *   - 16340 battery / 5V2A module is under SAFETY HOLD (GAP-01): USB power ONLY.
 */

#pragma once
#ifndef KHANHCHOS_PINS_H
#define KHANHCHOS_PINS_H

#define KHANHCHOS_PINMAP_SCHEMA_VERSION "1.0.0"
#define KHANHCHOS_PINMAP_PROFILE        "pcb_v1695_locked"
#define KHANHCHOS_HW_STATUS             "PARTIAL_VERIFIED_ST7789_ONLY"
#define KHANHCHOS_PCB_MARKING           "ESP32-S3 WROOM / V1695 127294G_Y1127_231016"
#define KHANHCHOS_XIAOZHI_UPSTREAM_SHA  "e954b6b32bab1eb660df8a96919494d849d1dcba"

#define KHANHCHOS_CAN_EXPORT_FORMAL_SOLDER  0
#define KHANHCHOS_CAN_EMIT_PERIPHERAL_FLASH 0
#define KHANHCHOS_USB_ONLY_POWER_HOLD       1
#define KHANHCHOS_MICROSD_MUST_STAY_EMPTY   1

/* -------------------------------------------------------------------------- */
/* Fixed Carrier / Silicon-Reserved Pins (DO NOT REASSIGN)                    */
/* Note: Physical carrier pads are separate from usable firmware macros.      */
/* -------------------------------------------------------------------------- */
#define PIN_BOOT_BUTTON               0
#define KHANHCHOS_PCB_LED_IO2_GPIO    2   /* Physical carrier pad: shared with ST7789_RST */
#define KHANHCHOS_PCB_RGB_LED_GPIO    48  /* Physical carrier pad: shared with MAX98357A_DIN */
#define PIN_USB_OTG_DM                19
#define PIN_USB_OTG_DP                20
#define PIN_UART0_TX                  43
#define PIN_UART0_RX                  44

/* -------------------------------------------------------------------------- */
/* Display: 1.54" ST7789 240x240 SPI2 [HARDWARE_VERIFIED — Step 3 PASS]       */
/* Real hardware power: VCC -> 5V (via U7 W206-3.3), BL -> 3V3, GND -> GND    */
/* -------------------------------------------------------------------------- */
#define PIN_ST7789_SCL       21
#define PIN_ST7789_SDA       47
#define PIN_ST7789_DC        14
#define PIN_ST7789_RST       2   /* Shares onboard LED IO2 */
#define PIN_ST7789_CS        38  /* Reuses SD_CMD; MicroSD slot MUST stay empty */
#define ST7789_WIDTH         240
#define ST7789_HEIGHT        240
#define ST7789_SPI_FREQ_HZ   40000000UL
#define ST7789_SPI_FALLBACK_HZ 20000000UL
#define ST7789_MADCTL_ROT0   0x00
#define ST7789_INVERT_COLORS 1
#define ST7789_RGB_ORDER     1

/* -------------------------------------------------------------------------- */
/* Microphone: INMP441 I2S0 Simplex RX [DESIGN_ONLY — Step 4 Pending]         */
/* STRICTLY 3.3V VDD (max 3.6V). NEVER connect to 5V. L/R tied to GND (Left). */
/* -------------------------------------------------------------------------- */
#define PIN_INMP441_SCK      41
#define PIN_INMP441_WS       42
#define PIN_INMP441_SD       1
#define INMP441_I2S_PORT     0
#define INMP441_SAMPLE_RATE_HZ 16000
#define INMP441_VDD_MV       3300

/* -------------------------------------------------------------------------- */
/* Speaker Amp: MAX98357A I2S1 Simplex TX [DESIGN_ONLY / MISSING — GAP-03]    */
/* Speaker 8 Ohm 2 W MUST connect across OUT+/OUT- only (never GPIO or GND).  */
/* -------------------------------------------------------------------------- */
#if defined(CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP) && (CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP)
  /* GPIO48 is reassigned to MAX98357A_DIN; onboard RGB LED MUST be disabled. */
  #ifdef BUILTIN_LED_GPIO
    #undef BUILTIN_LED_GPIO
  #endif
  #define BUILTIN_LED_GPIO             (-1)
  #define KHANHCHOS_BUILTIN_LED_DISABLED 1
  #define PIN_MAX98357A_BCLK           39  /* Reuses SD_CLK; keep SD slot empty */
  #define PIN_MAX98357A_LRC            40  /* Reuses SD_D0; keep SD slot empty */
  #define PIN_MAX98357A_DIN            48  /* Shares onboard RGB LED pin */
  #define MAX98357A_I2S_PORT           1
  #define MAX98357A_SAMPLE_RATE_HZ     24000
#else
  /* Profile keeps onboard RGB LED disabled by default on V1695; opt in via CONFIG_KHANHCHOS_USE_RGB_LED=1 */
  #ifndef BUILTIN_LED_GPIO
    #if defined(CONFIG_KHANHCHOS_USE_RGB_LED) && (CONFIG_KHANHCHOS_USE_RGB_LED)
      #define BUILTIN_LED_GPIO KHANHCHOS_PCB_RGB_LED_GPIO
    #else
      #define BUILTIN_LED_GPIO (-1)
    #endif
  #endif
  #define KHANHCHOS_BUILTIN_LED_DISABLED 1
  #define PIN_MAX98357A_BCLK_PLANNED   39
  #define PIN_MAX98357A_LRC_PLANNED    40
  #define PIN_MAX98357A_DIN_PLANNED    48
#endif

/* -------------------------------------------------------------------------- */
/* Camera: TY-OV2640-V1.0 DVP [D0-D7 PROVISIONAL_UNVERIFIED — GAP-02]         */
/* Verify D0-D7 continuity/schematic against PCB V1695 before production use. */
/* -------------------------------------------------------------------------- */
#if defined(CONFIG_KHANHCHOS_ENABLE_CAMERA) && (CONFIG_KHANHCHOS_ENABLE_CAMERA)
  #define PIN_CAM_SIOD       4
  #define PIN_CAM_SIOC       5
  #define PIN_CAM_VSYNC      6
  #define PIN_CAM_HREF       7
  #define PIN_CAM_PCLK       13
  #define PIN_CAM_XCLK       15
  #define PIN_CAM_D0         11
  #define PIN_CAM_D1         9
  #define PIN_CAM_D2         8
  #define PIN_CAM_D3         10
  #define PIN_CAM_D4         12
  #define PIN_CAM_D5         18
  #define PIN_CAM_D6         17
  #define PIN_CAM_D7         16
  #define PIN_CAM_PWDN       (-1)
  #define PIN_CAM_RESET      (-1)
  #define KHANHCHOS_CAM_D0_D7_VERIFIED 0
#endif

#endif /* KHANHCHOS_PINS_H */
