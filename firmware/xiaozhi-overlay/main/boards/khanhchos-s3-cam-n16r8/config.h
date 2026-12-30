#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

#include <driver/gpio.h>
#include <driver/spi_master.h>
#include <esp_lcd_types.h>

#if defined(__has_include)
#if __has_include("sdkconfig.h")
#include "sdkconfig.h"
#endif
#endif

// =============================================================================
// KhanhChos ESP32-S3-CAM N16R8 — PCB V1695 Locked Pin Profile (pcb_v1695_locked)
// Hardware Source: hardware/pinmap.json + NHAT_KY_TIEN_DO.md (PCB V1695)
//
// RESERVED MCU / BOARD RAILS (DO NOT ASSIGN TO PERIPHERALS):
//   - Native USB OTG (D-/D+) : GPIO19, GPIO20  (KEPT UNTOUCHED)
//   - SPI Flash (16 MB QIO)  : GPIO26..GPIO32
//   - Octal PSRAM (8 MB OPI) : GPIO33..GPIO37  (silkscreen dot: GPIO35..37)
//   - UART0 (CH343P console) : GPIO43 (TX), GPIO44 (RX)
//   - MicroSD Slot (~)       : GPIO38, GPIO39, GPIO40 -> KEEP SLOT EMPTY!
// =============================================================================

// --- Audio Sample Rates (Hz) ---
#define AUDIO_INPUT_SAMPLE_RATE   16000
#define AUDIO_OUTPUT_SAMPLE_RATE  24000

// Simplex I2S architecture: INMP441 RX on I2S0; optional MAX98357A TX on I2S1.
#define AUDIO_I2S_METHOD_SIMPLEX

// --- INMP441 MEMS I2S Microphone (I2S0 Simplex RX, L/R tied to GND -> Left) ---
// Power note: INMP441 VDD is STRICTLY 3.3V (max 3.6V). NEVER connect to 5V.
#define AUDIO_I2S_MIC_GPIO_SCK    GPIO_NUM_41
#define AUDIO_I2S_MIC_GPIO_WS     GPIO_NUM_42
#define AUDIO_I2S_MIC_GPIO_DIN    GPIO_NUM_1

// --- MAX98357A I2S Amplifier (I2S1 Simplex TX) & GPIO48 Single-Owner Rule ---
// On PCB V1695, GPIO48 drives the onboard RGB LED. When CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP
// is enabled, MAX98357A DIN takes exclusive ownership of GPIO48 and BUILTIN_LED_GPIO
// MUST be GPIO_NUM_NC so GPIO48 never has two owners.
#ifdef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP
#define AUDIO_I2S_SPK_GPIO_BCLK   GPIO_NUM_39  // Reuses empty MicroSD CLK (~)
#define AUDIO_I2S_SPK_GPIO_LRCK   GPIO_NUM_40  // Reuses empty MicroSD D0 (~)
#define AUDIO_I2S_SPK_GPIO_DOUT   GPIO_NUM_48  // Exclusive owner of GPIO48
#define BUILTIN_LED_GPIO          GPIO_NUM_NC  // Disabled to prevent GPIO48 collision
#else
#define AUDIO_I2S_SPK_GPIO_BCLK   GPIO_NUM_NC
#define AUDIO_I2S_SPK_GPIO_LRCK   GPIO_NUM_NC
#define AUDIO_I2S_SPK_GPIO_DOUT   GPIO_NUM_NC
#define BUILTIN_LED_GPIO          GPIO_NUM_48
#endif

// --- Board Controls ---
#define BOOT_BUTTON_GPIO          GPIO_NUM_0
#define VOLUME_UP_BUTTON_GPIO     GPIO_NUM_NC
#define VOLUME_DOWN_BUTTON_GPIO   GPIO_NUM_NC

// --- ST7789 1.54" 240x240 SPI Display (HARDWARE_VERIFIED Step 3) ---
// Wiring: VCC=5V (via LCD U7 LDO), BL=3V3 (hardwired; do not confuse with EN),
//         SCL=21, SDA=47, DC=14, RST=2 (shares IO2 LED), CS=38 (empty MicroSD CMD)
#define DISPLAY_SPI_HOST          SPI2_HOST
#define DISPLAY_SPI_CLOCK_HZ      (40 * 1000 * 1000)
#define DISPLAY_SPI_MODE          0

#define DISPLAY_SCLK_PIN          GPIO_NUM_21
#define DISPLAY_MOSI_PIN          GPIO_NUM_47
#define DISPLAY_MISO_PIN          GPIO_NUM_NC
#define DISPLAY_DC_PIN            GPIO_NUM_14
#define DISPLAY_RST_PIN           GPIO_NUM_2
#define DISPLAY_CS_PIN            GPIO_NUM_38
#define DISPLAY_BACKLIGHT_PIN     GPIO_NUM_NC
#define DISPLAY_BACKLIGHT_OUTPUT_INVERT false

#define DISPLAY_WIDTH             240
#define DISPLAY_HEIGHT            240
#define DISPLAY_MIRROR_X          false
#define DISPLAY_MIRROR_Y          false
#define DISPLAY_SWAP_XY           false
#define DISPLAY_INVERT_COLOR      true
#define DISPLAY_RGB_ORDER         LCD_RGB_ELEMENT_ORDER_RGB
#define DISPLAY_OFFSET_X          0
#define DISPLAY_OFFSET_Y          0

// --- OV2640 DVP Camera (Gated behind CONFIG_KHANHCHOS_ENABLE_CAMERA) ---
// WARNING [PROVISIONAL_UNVERIFIED D0-D7]:
//   Board group GPIO4-13, 15-18 matches PCB V1695 rear silkscreen ('-'),
//   but the exact D0-D7 bit permutation below follows the ESP32S3-EYE
//   convention and is UNVERIFIED against PCB V1695 schematic/continuity (GAP-02).
//   Do NOT enable in production until continuity / lab capture is verified.
#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA
#define CAM_PIN_PWDN              GPIO_NUM_NC
#define CAM_PIN_RESET             GPIO_NUM_NC
#define CAM_PIN_XCLK              GPIO_NUM_15
#define CAM_PIN_SIOD              GPIO_NUM_4
#define CAM_PIN_SIOC              GPIO_NUM_5
#define CAM_PIN_VSYNC             GPIO_NUM_6
#define CAM_PIN_HREF              GPIO_NUM_7
#define CAM_PIN_PCLK              GPIO_NUM_13
// PROVISIONAL_UNVERIFIED D0-D7 mapping (GAP-02):
#define CAM_PIN_D0                GPIO_NUM_11
#define CAM_PIN_D1                GPIO_NUM_9
#define CAM_PIN_D2                GPIO_NUM_8
#define CAM_PIN_D3                GPIO_NUM_10
#define CAM_PIN_D4                GPIO_NUM_12
#define CAM_PIN_D5                GPIO_NUM_18
#define CAM_PIN_D6                GPIO_NUM_17
#define CAM_PIN_D7                GPIO_NUM_16
#define CAM_XCLK_FREQ_HZ          20000000
#endif  // CONFIG_KHANHCHOS_ENABLE_CAMERA

#endif  // _BOARD_CONFIG_H_
