/*
 * KhanhChos ESP32-S3-CAM N16R8 — Minimal ESP-IDF Diagnostic Firmware (PCB V1695)
 *
 * Default boot behavior:
 *   ONLY prints chip, 16 MiB Flash, 8 MiB OPI PSRAM, internal/PSRAM heap,
 *   and esp_reset_reason(). Never drives unverified peripheral GPIOs on boot.
 *
 * Peripheral diagnostics are explicitly gated by Kconfig flags OR interactive
 * UART0 console commands (`info`, `lcd`, `mic`, `amp`, `cam`, `help`).
 */

#include <ctype.h>
#include <inttypes.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sdkconfig.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"

#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "driver/spi_master.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_heap_caps.h"
#include "esp_idf_version.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_vendor.h"
#include "esp_log.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "esp_timer.h"

#ifdef CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA
#include "esp_camera.h"
#endif

static const char *TAG = "khanhchos_diag";

// --- Locked PCB V1695 Pin Definitions (Native USB GPIO19/20 untouched) ---
#define DIAG_LCD_HOST           SPI2_HOST
#define DIAG_LCD_SCL_GPIO       GPIO_NUM_21
#define DIAG_LCD_SDA_GPIO       GPIO_NUM_47
#define DIAG_LCD_DC_GPIO        GPIO_NUM_14
#define DIAG_LCD_RST_GPIO       GPIO_NUM_2
#define DIAG_LCD_CS_GPIO        GPIO_NUM_38
#define DIAG_LCD_W              240
#define DIAG_LCD_H              240

#define DIAG_MIC_I2S_PORT       I2S_NUM_0
#define DIAG_MIC_SCK_GPIO       GPIO_NUM_41
#define DIAG_MIC_WS_GPIO        GPIO_NUM_42
#define DIAG_MIC_SD_GPIO        GPIO_NUM_1
#define DIAG_MIC_SAMPLE_RATE    16000

#ifdef CONFIG_KHANHCHOS_DIAG_ENABLE_AMP
#define DIAG_AMP_I2S_PORT       I2S_NUM_1
#define DIAG_AMP_BCLK_GPIO      GPIO_NUM_39
#define DIAG_AMP_LRC_GPIO       GPIO_NUM_40
#define DIAG_AMP_DIN_GPIO       GPIO_NUM_48
#define DIAG_AMP_SAMPLE_RATE    24000
#endif

#ifdef CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA
// PROVISIONAL_UNVERIFIED D0-D7 order (ESP32S3-EYE convention, GAP-02)
#define DIAG_CAM_SIOD_GPIO      GPIO_NUM_4
#define DIAG_CAM_SIOC_GPIO      GPIO_NUM_5
#define DIAG_CAM_VSYNC_GPIO     GPIO_NUM_6
#define DIAG_CAM_HREF_GPIO      GPIO_NUM_7
#define DIAG_CAM_PCLK_GPIO      GPIO_NUM_13
#define DIAG_CAM_XCLK_GPIO      GPIO_NUM_15
#define DIAG_CAM_D0_GPIO        GPIO_NUM_11
#define DIAG_CAM_D1_GPIO        GPIO_NUM_9
#define DIAG_CAM_D2_GPIO        GPIO_NUM_8
#define DIAG_CAM_D3_GPIO        GPIO_NUM_10
#define DIAG_CAM_D4_GPIO        GPIO_NUM_12
#define DIAG_CAM_D5_GPIO        GPIO_NUM_18
#define DIAG_CAM_D6_GPIO        GPIO_NUM_17
#define DIAG_CAM_D7_GPIO        GPIO_NUM_16
#endif

// --- RGB565 helpers (byte-swapped for SPI LCD big-endian stream) ---
static inline uint16_t rgb565_be(uint8_t r, uint8_t g, uint8_t b) {
    uint16_t c = (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
    return (uint16_t)((c >> 8) | (c << 8));
}

static const char *reset_reason_name(esp_reset_reason_t reason) {
    switch (reason) {
        case ESP_RST_POWERON: return "ESP_RST_POWERON";
        case ESP_RST_EXT: return "ESP_RST_EXT";
        case ESP_RST_SW: return "ESP_RST_SW";
        case ESP_RST_PANIC: return "ESP_RST_PANIC";
        case ESP_RST_INT_WDT: return "ESP_RST_INT_WDT";
        case ESP_RST_TASK_WDT: return "ESP_RST_TASK_WDT";
        case ESP_RST_WDT: return "ESP_RST_WDT";
        case ESP_RST_BROWNOUT: return "ESP_RST_BROWNOUT";
        default: return "OTHER";
    }
}

static void print_board_info(void) {
    esp_chip_info_t chip = {0};
    esp_chip_info(&chip);

    uint32_t flash_bytes = 0;
    esp_err_t flash_err = esp_flash_get_size(NULL, &flash_bytes);
    bool psram_ready = esp_psram_is_initialized();
    size_t psram_bytes = psram_ready ? esp_psram_get_size() : 0;
    size_t internal_free = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    size_t psram_free = psram_ready ? heap_caps_get_free_size(MALLOC_CAP_SPIRAM) : 0;
    esp_reset_reason_t rst = esp_reset_reason();

    ESP_LOGI(TAG, "=== KHANHCHOS ESP32-S3-CAM N16R8 DIAGNOSTIC ===");
    ESP_LOGI(TAG, "IDF=%s | Chip=ESP32-S3 rev=%u.%u cores=%d",
             esp_get_idf_version(),
             (unsigned)(chip.revision / 100),
             (unsigned)(chip.revision % 100),
             chip.cores);
    ESP_LOGI(TAG, "Reset reason=%d (%s) | Uptime=%" PRId64 " ms",
             (int)rst, reset_reason_name(rst), esp_timer_get_time() / 1000);
    if (flash_err == ESP_OK) {
        ESP_LOGI(TAG, "Flash=%" PRIu32 " bytes (%.2f MiB)", flash_bytes, flash_bytes / 1048576.0);
    } else {
        ESP_LOGW(TAG, "Flash size query failed: %s", esp_err_to_name(flash_err));
    }
    ESP_LOGI(TAG, "PSRAM initialized=%s | total=%u bytes (%.2f MiB) | free=%u bytes",
             psram_ready ? "YES" : "NO",
             (unsigned)psram_bytes, psram_bytes / 1048576.0,
             (unsigned)psram_free);
    ESP_LOGI(TAG, "Internal 8-bit heap free=%u bytes (largest block=%u)",
             (unsigned)internal_free,
             (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    ESP_LOGI(TAG, "Native USB GPIO19/20 untouched; MicroSD slot MUST stay empty (GPIO38-40).");
}

// =============================================================================
// 1. ST7789 240x240 SPI2 Diagnostic (Hardware-verified pins)
// =============================================================================
static esp_lcd_panel_io_handle_t s_lcd_io = NULL;
static esp_lcd_panel_handle_t s_lcd_panel = NULL;
static uint32_t s_lcd_clk_hz = 40 * 1000 * 1000;
static bool s_lcd_invert = true;
static int s_lcd_off_x = 0;
static int s_lcd_off_y = 0;

typedef struct {
    char code;
    uint8_t cols[5];
} glyph5x7_t;

// Compact 5x7 bitmap glyphs for the Vietnamese status banner: "KHANHCHOS TIẾNG VIỆT"
static const glyph5x7_t DIAG_FONT[] = {
    {' ', {0x00, 0x00, 0x00, 0x00, 0x00}},
    {'-', {0x08, 0x08, 0x08, 0x08, 0x08}},
    {'0', {0x3E, 0x51, 0x49, 0x45, 0x3E}},
    {'1', {0x00, 0x42, 0x7F, 0x40, 0x00}},
    {'5', {0x27, 0x45, 0x45, 0x45, 0x39}},
    {'6', {0x3C, 0x4A, 0x49, 0x49, 0x30}},
    {'9', {0x06, 0x49, 0x49, 0x29, 0x1E}},
    {'A', {0x7E, 0x11, 0x11, 0x11, 0x7E}},
    {'C', {0x3E, 0x41, 0x41, 0x41, 0x22}},
    {'E', {0x7F, 0x49, 0x49, 0x49, 0x41}},
    {'G', {0x3E, 0x41, 0x49, 0x49, 0x7A}},
    {'H', {0x7F, 0x08, 0x08, 0x08, 0x7F}},
    {'I', {0x00, 0x41, 0x7F, 0x41, 0x00}},
    {'K', {0x7F, 0x08, 0x14, 0x22, 0x41}},
    {'N', {0x7F, 0x04, 0x08, 0x10, 0x7F}},
    {'O', {0x3E, 0x41, 0x41, 0x41, 0x3E}},
    {'S', {0x46, 0x49, 0x49, 0x49, 0x31}},
    {'T', {0x01, 0x01, 0x7F, 0x01, 0x01}},
    {'V', {0x1F, 0x20, 0x40, 0x20, 0x1F}},
    {'\x01', {0x7C, 0x56, 0x55, 0x56, 0x44}}, // 'Ế' stylized (E + circumflex + acute)
    {'\x02', {0x7E, 0x54, 0x57, 0x54, 0x46}}, // 'Ệ' stylized (E + circumflex + underdot)
};

static const uint8_t *find_glyph(char code) {
    for (size_t i = 0; i < sizeof(DIAG_FONT) / sizeof(DIAG_FONT[0]); ++i) {
        if (DIAG_FONT[i].code == code) {
            return DIAG_FONT[i].cols;
        }
    }
    return DIAG_FONT[0].cols;
}

static SemaphoreHandle_t s_lcd_trans_done_sem = NULL;
static uint16_t *s_lcd_line_buf = NULL;

static bool IRAM_ATTR lcd_on_color_trans_done(
    esp_lcd_panel_io_handle_t panel_io,
    esp_lcd_panel_io_event_data_t *edata,
    void *user_ctx) {
    (void)panel_io;
    (void)edata;
    BaseType_t high_task_awoken = pdFALSE;
    SemaphoreHandle_t sem = (SemaphoreHandle_t)user_ctx;
    if (sem != NULL) {
        xSemaphoreGiveFromISR(sem, &high_task_awoken);
    }
    return high_task_awoken == pdTRUE;
}

static esp_err_t lcd_fill_rect(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t color_be) {
    if (s_lcd_line_buf == NULL || s_lcd_trans_done_sem == NULL) {
        return ESP_ERR_INVALID_STATE;
    }
    if (w > DIAG_LCD_W) {
        w = DIAG_LCD_W;
    }
    if (w == 0 || h == 0) {
        return ESP_OK;
    }
    for (uint16_t i = 0; i < w; ++i) {
        s_lcd_line_buf[i] = color_be;
    }
    for (uint16_t row = 0; row < h; ++row) {
        // Clear any leftover signal before launching asynchronous SPI DMA draw
        xSemaphoreTake(s_lcd_trans_done_sem, 0);
        esp_err_t err = esp_lcd_panel_draw_bitmap(s_lcd_panel, x, y + row, x + w, y + row + 1, s_lcd_line_buf);
        if (err != ESP_OK) {
            return err;
        }
        if (xSemaphoreTake(s_lcd_trans_done_sem, pdMS_TO_TICKS(500)) != pdTRUE) {
            ESP_LOGE(TAG, "Timed out waiting for ST7789 SPI DMA color transfer completion");
            return ESP_ERR_TIMEOUT;
        }
    }
    return ESP_OK;
}

static esp_err_t lcd_draw_banner(uint16_t x0, uint16_t y0, const char *encoded_text,
                                 uint8_t scale, uint16_t fg_be, uint16_t bg_be) {
    size_t len = strlen(encoded_text);
    for (size_t idx = 0; idx < len; ++idx) {
        const uint8_t *cols = find_glyph(encoded_text[idx]);
        uint16_t cx = (uint16_t)(x0 + idx * (6 * scale));
        for (int col = 0; col < 5; ++col) {
            for (int row = 0; row < 7; ++row) {
                uint16_t color = (cols[col] & (1U << row)) ? fg_be : bg_be;
                esp_err_t err = lcd_fill_rect((uint16_t)(cx + col * scale), (uint16_t)(y0 + row * scale),
                                              scale, scale, color);
                if (err != ESP_OK) {
                    return err;
                }
            }
        }
    }
    return ESP_OK;
}

static esp_err_t lcd_ensure_init(void) {
    if (s_lcd_panel != NULL) {
        return ESP_OK;
    }
    if (s_lcd_trans_done_sem == NULL) {
        s_lcd_trans_done_sem = xSemaphoreCreateBinary();
        if (s_lcd_trans_done_sem == NULL) {
            return ESP_ERR_NO_MEM;
        }
    }
    if (s_lcd_line_buf == NULL) {
        s_lcd_line_buf = (uint16_t *)heap_caps_malloc(
            DIAG_LCD_W * sizeof(uint16_t), MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
        if (s_lcd_line_buf == NULL) {
            return ESP_ERR_NO_MEM;
        }
    }
    spi_bus_config_t buscfg = {
        .mosi_io_num = DIAG_LCD_SDA_GPIO,
        .miso_io_num = GPIO_NUM_NC,
        .sclk_io_num = DIAG_LCD_SCL_GPIO,
        .quadwp_io_num = GPIO_NUM_NC,
        .quadhd_io_num = GPIO_NUM_NC,
        .max_transfer_sz = DIAG_LCD_W * 40 * sizeof(uint16_t),
    };
    esp_err_t err = spi_bus_initialize(DIAG_LCD_HOST, &buscfg, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) {
        return err;
    }

    esp_lcd_panel_io_spi_config_t io_cfg = {
        .cs_gpio_num = DIAG_LCD_CS_GPIO,
        .dc_gpio_num = DIAG_LCD_DC_GPIO,
        .spi_mode = 0,
        .pclk_hz = s_lcd_clk_hz,
        .trans_queue_depth = 10,
        .on_color_trans_done = lcd_on_color_trans_done,
        .user_ctx = s_lcd_trans_done_sem,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
    };
    err = esp_lcd_new_panel_io_spi(DIAG_LCD_HOST, &io_cfg, &s_lcd_io);
    if (err != ESP_OK) {
        return err;
    }

    esp_lcd_panel_dev_config_t panel_cfg = {
        .reset_gpio_num = DIAG_LCD_RST_GPIO,
        .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB,
        .bits_per_pixel = 16,
    };
    err = esp_lcd_new_panel_st7789(s_lcd_io, &panel_cfg, &s_lcd_panel);
    if (err != ESP_OK) {
        return err;
    }

    ESP_ERROR_CHECK(esp_lcd_panel_reset(s_lcd_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_init(s_lcd_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_set_gap(s_lcd_panel, s_lcd_off_x, s_lcd_off_y));
    ESP_ERROR_CHECK(esp_lcd_panel_invert_color(s_lcd_panel, s_lcd_invert));
    ESP_ERROR_CHECK(esp_lcd_panel_disp_on_off(s_lcd_panel, true));
    return ESP_OK;
}

static void run_lcd_test(void) {
    if (lcd_ensure_init() != ESP_OK) {
        ESP_LOGE(TAG, "ST7789 init failed");
        return;
    }
    const uint16_t colors[5] = {
        rgb565_be(0, 0, 0),
        rgb565_be(255, 0, 0),
        rgb565_be(0, 255, 0),
        rgb565_be(0, 0, 255),
        rgb565_be(255, 255, 255),
    };
    const char *names[5] = {"BLACK", "RED", "GREEN", "BLUE", "WHITE"};

    for (int i = 0; i < 5; ++i) {
        int64_t t0 = esp_timer_get_time();
        esp_err_t err = lcd_fill_rect(0, 0, DIAG_LCD_W, DIAG_LCD_H, colors[i]);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "LCD fill %s failed: %s", names[i], esp_err_to_name(err));
            return;
        }
        int64_t dt_ms = (esp_timer_get_time() - t0) / 1000;
        ESP_LOGI(TAG, "LCD fill %s @ %" PRIu32 " Hz -> %" PRId64 " ms (inv=%d, off=%d,%d)",
                 names[i], s_lcd_clk_hz, dt_ms, s_lcd_invert ? 1 : 0, s_lcd_off_x, s_lcd_off_y);
        vTaskDelay(pdMS_TO_TICKS(180));
    }

    // 4-corner border + corner markers + Vietnamese banner
    uint16_t black = rgb565_be(0, 0, 0);
    uint16_t white = rgb565_be(255, 255, 255);
    uint16_t cyan = rgb565_be(0, 230, 255);
    esp_err_t b_err = lcd_fill_rect(0, 0, DIAG_LCD_W, DIAG_LCD_H, black);
    if (b_err == ESP_OK) b_err = lcd_fill_rect(0, 0, DIAG_LCD_W, 2, white);
    if (b_err == ESP_OK) b_err = lcd_fill_rect(0, DIAG_LCD_H - 2, DIAG_LCD_W, 2, white);
    if (b_err == ESP_OK) b_err = lcd_fill_rect(0, 0, 2, DIAG_LCD_H, white);
    if (b_err == ESP_OK) b_err = lcd_fill_rect(DIAG_LCD_W - 2, 0, 2, DIAG_LCD_H, white);
    if (b_err == ESP_OK) b_err = lcd_fill_rect(4, 4, 24, 24, rgb565_be(255, 0, 0));       // TL Red
    if (b_err == ESP_OK) b_err = lcd_fill_rect(DIAG_LCD_W - 28, 4, 24, 24, rgb565_be(0, 255, 0));    // TR Green
    if (b_err == ESP_OK) b_err = lcd_fill_rect(4, DIAG_LCD_H - 28, 24, 24, rgb565_be(0, 0, 255));    // BL Blue
    if (b_err == ESP_OK) b_err = lcd_fill_rect(DIAG_LCD_W - 28, DIAG_LCD_H - 28, 24, 24, rgb565_be(255, 255, 0)); // BR Yellow
    if (b_err == ESP_OK) b_err = lcd_draw_banner(30, 86, "KHANHCHOS V1695", 2, white, black);
    if (b_err == ESP_OK) b_err = lcd_draw_banner(60, 118, "TI\x01NG VI\x02T", 2, cyan, black);
    if (b_err != ESP_OK) {
        ESP_LOGE(TAG, "LCD corner/banner draw failed: %s", esp_err_to_name(b_err));
        return;
    }
    ESP_LOGI(TAG, "LCD 4-corner border + Vietnamese banner rendered.");
}

// =============================================================================
// 2. INMP441 I2S0 Simplex RX Diagnostic (SCK=41, WS=42, SD=1, VDD=3.3V only)
// =============================================================================
static void run_mic_test(bool use_right_slot) {
    ESP_LOGI(TAG, "Starting INMP441 I2S0 RX probe: SCK=%d WS=%d SD=%d @ %d Hz (%s slot)",
             (int)DIAG_MIC_SCK_GPIO, (int)DIAG_MIC_WS_GPIO, (int)DIAG_MIC_SD_GPIO,
             DIAG_MIC_SAMPLE_RATE, use_right_slot ? "RIGHT" : "LEFT");

    i2s_chan_handle_t rx_chan = NULL;
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(DIAG_MIC_I2S_PORT, I2S_ROLE_MASTER);
    if (i2s_new_channel(&chan_cfg, NULL, &rx_chan) != ESP_OK) {
        ESP_LOGE(TAG, "i2s_new_channel RX failed");
        return;
    }

    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(DIAG_MIC_SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = DIAG_MIC_SCK_GPIO,
            .ws = DIAG_MIC_WS_GPIO,
            .dout = I2S_GPIO_UNUSED,
            .din = DIAG_MIC_SD_GPIO,
            .invert_flags = {.mclk_inv = false, .bclk_inv = false, .ws_inv = false},
        },
    };
    std_cfg.slot_cfg.slot_mask = use_right_slot ? I2S_STD_SLOT_RIGHT : I2S_STD_SLOT_LEFT;

    if (i2s_channel_init_std_mode(rx_chan, &std_cfg) != ESP_OK ||
        i2s_channel_enable(rx_chan) != ESP_OK) {
        ESP_LOGE(TAG, "INMP441 I2S init/enable failed");
        i2s_del_channel(rx_chan);
        return;
    }

    int32_t buf[256];
    const int target_samples = DIAG_MIC_SAMPLE_RATE; // 1 second window
    int total = 0;
    int zero_count = 0;
    int clip_count = 0;
    int32_t peak = 0;
    double sum_sq = 0.0;
    double sum_val = 0.0;

    while (total < target_samples) {
        size_t bytes_read = 0;
        // ESP-IDF i2s_channel_read takes timeout in milliseconds directly (not FreeRTOS ticks).
        esp_err_t err = i2s_channel_read(rx_chan, buf, sizeof(buf), &bytes_read, 500);
        if (err != ESP_OK || bytes_read == 0) {
            ESP_LOGW(TAG, "i2s_channel_read timeout/err: %s", esp_err_to_name(err));
            break;
        }
        int n = (int)(bytes_read / sizeof(int32_t));
        for (int i = 0; i < n && total < target_samples; ++i) {
            int32_t s16 = buf[i] >> 16; // 24-bit MSB-aligned in 32-bit slot -> 16-bit full-scale
            int32_t abs_s = s16 < 0 ? -s16 : s16;
            if (s16 == 0) {
                zero_count++;
            }
            if (abs_s >= 32700) {
                clip_count++;
            }
            if (abs_s > peak) {
                peak = abs_s;
            }
            sum_val += (double)s16;
            sum_sq += (double)s16 * (double)s16;
            total++;
        }
    }

    i2s_channel_disable(rx_chan);
    i2s_del_channel(rx_chan);

    if (total > 0) {
        double mean = sum_val / total;
        double rms = sqrt(sum_sq / total);
        double zero_pct = (100.0 * zero_count) / total;
        const char *verdict = (zero_pct > 99.0) ? "DEAD_OR_WRONG_SLOT"
                              : (rms < 5.0) ? "SILENCE_OR_FLOATING"
                              : (clip_count > 50) ? "CLIPPING" : "SIGNAL_OK";
        ESP_LOGI(TAG, "INMP441 stats: samples=%d rms=%.1f peak=%" PRId32 " dc=%.1f zeros=%.1f%% clips=%d verdict=%s",
                 total, rms, peak, mean, zero_pct, clip_count, verdict);
    }
}

// =============================================================================
// 3. MAX98357A I2S1 Simplex TX Diagnostic (Safe-gated)
// =============================================================================
static void run_amp_test(void) {
#ifdef CONFIG_KHANHCHOS_DIAG_ENABLE_AMP
    ESP_LOGW(TAG, "MAX98357A test: BCLK=%d LRC=%d DIN=%d @ %d Hz (-18 dBFS 1kHz for 400 ms)",
             (int)DIAG_AMP_BCLK_GPIO, (int)DIAG_AMP_LRC_GPIO,
             (int)DIAG_AMP_DIN_GPIO, DIAG_AMP_SAMPLE_RATE);

    i2s_chan_handle_t tx_chan = NULL;
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(DIAG_AMP_I2S_PORT, I2S_ROLE_MASTER);
    if (i2s_new_channel(&chan_cfg, &tx_chan, NULL) != ESP_OK) {
        ESP_LOGE(TAG, "i2s_new_channel TX failed");
        return;
    }

    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(DIAG_AMP_SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = DIAG_AMP_BCLK_GPIO,
            .ws = DIAG_AMP_LRC_GPIO,
            .dout = DIAG_AMP_DIN_GPIO,
            .din = I2S_GPIO_UNUSED,
            .invert_flags = {.mclk_inv = false, .bclk_inv = false, .ws_inv = false},
        },
    };

    if (i2s_channel_init_std_mode(tx_chan, &std_cfg) != ESP_OK ||
        i2s_channel_enable(tx_chan) != ESP_OK) {
        ESP_LOGE(TAG, "MAX98357A I2S init/enable failed");
        i2s_del_channel(tx_chan);
        return;
    }

    int16_t chunk[240];
    const float amp = 4125.0f; // -18 dBFS (0.1259 * 32767)
    const float two_pi_f_over_fs = 2.0f * 3.14159265f * 1000.0f / (float)DIAG_AMP_SAMPLE_RATE;
    uint32_t sample_idx = 0;

    // 40 chunks * 240 samples = 9600 samples = 400 ms
    bool tx_ok = true;
    for (int c = 0; c < 40; ++c) {
        for (int i = 0; i < 240; ++i) {
            chunk[i] = (int16_t)(amp * sinf(two_pi_f_over_fs * (float)sample_idx++));
        }
        size_t written = 0;
        // ESP-IDF i2s_channel_write takes timeout_ms directly in milliseconds.
        esp_err_t w_err = i2s_channel_write(tx_chan, chunk, sizeof(chunk), &written, 200);
        if (w_err != ESP_OK || written != sizeof(chunk)) {
            ESP_LOGW(TAG, "MAX98357A I2S write error/short write chunk=%d err=%s written=%u/%u",
                     c, esp_err_to_name(w_err), (unsigned)written, (unsigned)sizeof(chunk));
            tx_ok = false;
            break;
        }
    }

    memset(chunk, 0, sizeof(chunk));
    for (int tail = 0; tail < 6; ++tail) {
        size_t written = 0;
        esp_err_t s_err = i2s_channel_write(tx_chan, chunk, sizeof(chunk), &written, 100);
        if (s_err != ESP_OK || written != sizeof(chunk)) {
            tx_ok = false;
            break;
        }
    }
    // Wait >= 100 ms so queued TX DMA descriptors drain completely before disabling I2S1.
    vTaskDelay(pdMS_TO_TICKS(100));
    i2s_channel_disable(tx_chan);
    i2s_del_channel(tx_chan);
    if (tx_ok) {
        ESP_LOGI(TAG, "MAX98357A tone finished & drained; TX channel disabled cleanly.");
    } else {
        ESP_LOGW(TAG, "MAX98357A tone ended with incomplete TX write; TX channel disabled.");
    }
#else
    ESP_LOGI(TAG, "[NO-AMP SUBTITLE] Speaker TX disabled (CONFIG_KHANHCHOS_DIAG_ENABLE_AMP=n; GPIO39/40/48 untouched).");
#endif
}

// =============================================================================
// 4. OV2640 On-Demand Capture Diagnostic (Gated + Guaranteed fb_return)
// =============================================================================
static void run_cam_test(void) {
#ifdef CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA
    ESP_LOGW(TAG, "OV2640 lab capture (PROVISIONAL_UNVERIFIED D0-D7 per GAP-02)");
    camera_config_t cfg = {
        .pin_pwdn = -1,
        .pin_reset = -1,
        .pin_xclk = DIAG_CAM_XCLK_GPIO,
        .pin_sccb_sda = DIAG_CAM_SIOD_GPIO,
        .pin_sccb_scl = DIAG_CAM_SIOC_GPIO,
        .pin_d7 = DIAG_CAM_D7_GPIO,
        .pin_d6 = DIAG_CAM_D6_GPIO,
        .pin_d5 = DIAG_CAM_D5_GPIO,
        .pin_d4 = DIAG_CAM_D4_GPIO,
        .pin_d3 = DIAG_CAM_D3_GPIO,
        .pin_d2 = DIAG_CAM_D2_GPIO,
        .pin_d1 = DIAG_CAM_D1_GPIO,
        .pin_d0 = DIAG_CAM_D0_GPIO,
        .pin_vsync = DIAG_CAM_VSYNC_GPIO,
        .pin_href = DIAG_CAM_HREF_GPIO,
        .pin_pclk = DIAG_CAM_PCLK_GPIO,
        .xclk_freq_hz = 20000000,
        .ledc_timer = LEDC_TIMER_0,
        .ledc_channel = LEDC_CHANNEL_0,
        .pixel_format = PIXFORMAT_JPEG,
        .frame_size = FRAMESIZE_QVGA,
        .jpeg_quality = 12,
        .fb_count = 1,
        .fb_location = CAMERA_FB_IN_PSRAM,
        .grab_mode = CAMERA_GRAB_WHEN_EMPTY,
    };

    esp_err_t err = esp_camera_init(&cfg);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_camera_init failed: %s (0x%x)", esp_err_to_name(err), (unsigned)err);
        return;
    }

    camera_fb_t *fb = esp_camera_fb_get();
    if (fb == NULL) {
        ESP_LOGE(TAG, "esp_camera_fb_get returned NULL");
        esp_camera_deinit();
        return;
    }

    bool valid_soi = (fb->len >= 4 && fb->buf[0] == 0xFF && fb->buf[1] == 0xD8);
    bool valid_eoi = (fb->len >= 4 && fb->buf[fb->len - 2] == 0xFF && fb->buf[fb->len - 1] == 0xD9);
    ESP_LOGI(TAG, "OV2640 frame: %ux%u JPEG len=%u bytes SOI=%s EOI=%s",
             (unsigned)fb->width, (unsigned)fb->height, (unsigned)fb->len,
             valid_soi ? "OK" : "BAD", valid_eoi ? "OK" : "BAD");

    // Guarantee frame buffer return on every exit path.
    esp_camera_fb_return(fb);
    esp_camera_deinit();
#else
    ESP_LOGI(TAG, "[CAM DISABLED] CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA=n (DVP GPIO4-13,15-18 untouched).");
#endif
}

static void print_console_help(void) {
    printf("\nCommands: info | lcd | lcd clk <10|20|40> | lcd inv | lcd off <x> <y> | mic | mic right | amp | cam | help\n");
}

static void handle_console_line(char *line) {
    while (*line && isspace((unsigned char)*line)) {
        line++;
    }
    size_t n = strlen(line);
    while (n > 0 && isspace((unsigned char)line[n - 1])) {
        line[--n] = '\0';
    }
    if (n == 0) {
        return;
    }

    if (strcmp(line, "info") == 0) {
        print_board_info();
    } else if (strcmp(line, "help") == 0) {
        print_console_help();
    } else if (strcmp(line, "lcd") == 0) {
        run_lcd_test();
    } else if (strncmp(line, "lcd clk ", 8) == 0) {
        int mhz = atoi(line + 8);
        if (mhz == 10 || mhz == 20 || mhz == 40) {
            s_lcd_clk_hz = (uint32_t)mhz * 1000000U;
            if (s_lcd_panel != NULL) {
                esp_lcd_panel_del(s_lcd_panel);
                esp_lcd_panel_io_del(s_lcd_io);
                spi_bus_free(DIAG_LCD_HOST);
                s_lcd_panel = NULL;
                s_lcd_io = NULL;
            }
            run_lcd_test();
        } else {
            ESP_LOGW(TAG, "Supported SPI clocks: 10, 20, or 40 MHz");
        }
    } else if (strcmp(line, "lcd inv") == 0) {
        s_lcd_invert = !s_lcd_invert;
        run_lcd_test();
    } else if (strncmp(line, "lcd off ", 8) == 0) {
        int ox = 0, oy = 0;
        if (sscanf(line + 8, "%d %d", &ox, &oy) == 2) {
            s_lcd_off_x = ox;
            s_lcd_off_y = oy;
            if (s_lcd_panel != NULL) {
                esp_lcd_panel_set_gap(s_lcd_panel, s_lcd_off_x, s_lcd_off_y);
            }
            run_lcd_test();
        }
    } else if (strcmp(line, "mic") == 0) {
        run_mic_test(false);
    } else if (strcmp(line, "mic right") == 0) {
        run_mic_test(true);
    } else if (strcmp(line, "amp") == 0) {
        run_amp_test();
    } else if (strcmp(line, "cam") == 0) {
        run_cam_test();
    } else {
        ESP_LOGW(TAG, "Unknown command '%s'", line);
        print_console_help();
    }
}

void app_main(void) {
    print_board_info();

#ifdef CONFIG_KHANHCHOS_DIAG_RUN_LCD_TEST
    run_lcd_test();
#endif
#ifdef CONFIG_KHANHCHOS_DIAG_RUN_MIC_TEST
    run_mic_test(false);
#endif
#ifdef CONFIG_KHANHCHOS_DIAG_RUN_AMP_TEST
    run_amp_test();
#endif
#ifdef CONFIG_KHANHCHOS_DIAG_RUN_CAM_TEST
    run_cam_test();
#endif

#ifdef CONFIG_KHANHCHOS_DIAG_ENABLE_CONSOLE
    print_console_help();
    char line[96];
    size_t pos = 0;
    while (true) {
        int ch = getchar();
        if (ch == EOF) {
            vTaskDelay(pdMS_TO_TICKS(40));
            continue;
        }
        if (ch == '\r' || ch == '\n') {
            line[pos] = '\0';
            handle_console_line(line);
            pos = 0;
        } else if (pos + 1 < sizeof(line)) {
            line[pos++] = (char)ch;
        }
    }
#else
    while (true) {
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
#endif
}
