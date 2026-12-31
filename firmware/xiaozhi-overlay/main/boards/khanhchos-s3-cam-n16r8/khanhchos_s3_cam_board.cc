#include "wifi_board.h"
#include "audio/audio_codec.h"
#include "audio/codecs/no_audio_codec.h"
#include "application.h"
#include "button.h"
#include "config.h"
#include "display/lcd_display.h"
#include "led/single_led.h"

#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA
#include "esp32_camera.h"
#include <esp_camera.h>
#endif

#include <driver/gpio.h>
#include <driver/i2s_std.h>
#include <driver/spi_common.h>
#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lcd_panel_vendor.h>
#include <esp_log.h>
#include <esp_timer.h>
#include <wifi_station.h>

#include <algorithm>
#include <cstdint>
#include <limits>

#define TAG "KhanhChosS3CamBoard"

namespace {

constexpr bool IsReservedOrUsbPin(gpio_num_t pin) {
    if (pin == GPIO_NUM_NC) {
        return false;
    }
    const int p = static_cast<int>(pin);
    // Keep Native USB OTG (19, 20), Flash SPI (26..32), Octal PSRAM (33..37), UART0 (43, 44) untouched.
    if (p == 19 || p == 20) {
        return true;
    }
    if (p >= 26 && p <= 37) {
        return true;
    }
    if (p == 43 || p == 44) {
        return true;
    }
    return false;
}

// Compile-time safety enforcement for PCB V1695 locked pins.
static_assert(!IsReservedOrUsbPin(DISPLAY_SCLK_PIN), "DISPLAY_SCLK_PIN collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(DISPLAY_MOSI_PIN), "DISPLAY_MOSI_PIN collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(DISPLAY_DC_PIN), "DISPLAY_DC_PIN collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(DISPLAY_RST_PIN), "DISPLAY_RST_PIN collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(DISPLAY_CS_PIN), "DISPLAY_CS_PIN collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(AUDIO_I2S_MIC_GPIO_SCK), "INMP441 SCK collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(AUDIO_I2S_MIC_GPIO_WS), "INMP441 WS collides with reserved USB/Flash/PSRAM/UART pin");
static_assert(!IsReservedOrUsbPin(AUDIO_I2S_MIC_GPIO_DIN), "INMP441 DIN collides with reserved USB/Flash/PSRAM/UART pin");

#ifdef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP
static_assert(BUILTIN_LED_GPIO == GPIO_NUM_NC,
              "GPIO48 single-owner violation: BUILTIN_LED_GPIO must be GPIO_NUM_NC when MAX98357A is enabled");
static_assert(AUDIO_I2S_SPK_GPIO_DOUT == GPIO_NUM_48,
              "MAX98357A DOUT must be GPIO_NUM_48 on PCB V1695");
static_assert(!IsReservedOrUsbPin(AUDIO_I2S_SPK_GPIO_BCLK), "MAX98357A BCLK collides with reserved pin");
static_assert(!IsReservedOrUsbPin(AUDIO_I2S_SPK_GPIO_LRCK), "MAX98357A LRCK collides with reserved pin");
static_assert(!IsReservedOrUsbPin(AUDIO_I2S_SPK_GPIO_DOUT), "MAX98357A DOUT collides with reserved pin");
#else
static_assert(AUDIO_I2S_SPK_GPIO_BCLK == GPIO_NUM_NC &&
              AUDIO_I2S_SPK_GPIO_LRCK == GPIO_NUM_NC &&
              AUDIO_I2S_SPK_GPIO_DOUT == GPIO_NUM_NC,
              "Speaker TX pins must be GPIO_NUM_NC when speaker amp is disabled");
#endif

#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA
static_assert(!IsReservedOrUsbPin(CAM_PIN_XCLK) && !IsReservedOrUsbPin(CAM_PIN_SIOD) &&
              !IsReservedOrUsbPin(CAM_PIN_SIOC) && !IsReservedOrUsbPin(CAM_PIN_VSYNC) &&
              !IsReservedOrUsbPin(CAM_PIN_HREF) && !IsReservedOrUsbPin(CAM_PIN_PCLK) &&
              !IsReservedOrUsbPin(CAM_PIN_D0) && !IsReservedOrUsbPin(CAM_PIN_D1) &&
              !IsReservedOrUsbPin(CAM_PIN_D2) && !IsReservedOrUsbPin(CAM_PIN_D3) &&
              !IsReservedOrUsbPin(CAM_PIN_D4) && !IsReservedOrUsbPin(CAM_PIN_D5) &&
              !IsReservedOrUsbPin(CAM_PIN_D6) && !IsReservedOrUsbPin(CAM_PIN_D7),
              "Camera pins must not collide with Native USB (19/20), Flash, PSRAM, or UART0");
#endif

// Safe RX-only audio codec when MAX98357A hardware is absent (GAP-03).
// Never allocates an I2S TX channel and never drives GPIO39/GPIO40/GPIO48.
// Downlink TTS audio chunks are acknowledged cleanly while surfacing subtitle
// status logs / notifications on the ST7789 display.
class NoSpeakerRxOnlyCodec : public AudioCodec {
public:
    NoSpeakerRxOnlyCodec(int input_sample_rate,
                         int output_sample_rate,
                         gpio_num_t mic_bclk,
                         gpio_num_t mic_ws,
                         gpio_num_t mic_din,
                         Display** display_ref)
        : mic_bclk_(mic_bclk),
          mic_ws_(mic_ws),
          mic_din_(mic_din),
          display_ref_(display_ref) {
        duplex_ = false;
        input_reference_ = false;
        input_sample_rate_ = input_sample_rate;
        output_sample_rate_ = output_sample_rate;
        input_channels_ = 1;
        output_channels_ = 1;
        tx_handle_ = nullptr;
        rx_handle_ = nullptr;
    }

    ~NoSpeakerRxOnlyCodec() override {
        if (rx_handle_ != nullptr) {
            if (input_enabled_) {
                i2s_channel_disable(rx_handle_);
            }
            i2s_del_channel(rx_handle_);
            rx_handle_ = nullptr;
        }
    }

    void Start() override {
        if (rx_handle_ == nullptr) {
            i2s_chan_config_t rx_chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
            rx_chan_cfg.dma_desc_num = 6;
            rx_chan_cfg.dma_frame_num = 240;
            rx_chan_cfg.auto_clear = true;
            ESP_ERROR_CHECK(i2s_new_channel(&rx_chan_cfg, nullptr, &rx_handle_));

            i2s_std_config_t rx_std_cfg = {};
            rx_std_cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(static_cast<uint32_t>(input_sample_rate_));
            rx_std_cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
            rx_std_cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;  // INMP441 L/R tied to GND
            rx_std_cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
            rx_std_cfg.gpio_cfg.bclk = mic_bclk_;
            rx_std_cfg.gpio_cfg.ws = mic_ws_;
            rx_std_cfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
            rx_std_cfg.gpio_cfg.din = mic_din_;
            ESP_ERROR_CHECK(i2s_channel_init_std_mode(rx_handle_, &rx_std_cfg));
            ESP_LOGI(TAG, "NoSpeakerRxOnlyCodec started: INMP441 RX SCK=%d WS=%d SD=%d @ %d Hz; TX DISABLED",
                     static_cast<int>(mic_bclk_), static_cast<int>(mic_ws_),
                     static_cast<int>(mic_din_), input_sample_rate_);
        }
        EnableInput(true);
        EnableOutput(false);
    }

    void SetOutputVolume(int volume) override {
        output_volume_ = std::clamp(volume, 0, 100);
        ESP_LOGI(TAG, "[NO-AMP] Requested output volume %d%% (subtitle-only mode, TX disabled)", output_volume_);
    }

    void EnableInput(bool enable) override {
        if (enable == input_enabled_) {
            return;
        }
        if (rx_handle_ != nullptr) {
            esp_err_t err = enable ? i2s_channel_enable(rx_handle_) : i2s_channel_disable(rx_handle_);
            if (err != ESP_OK) {
                ESP_LOGE(TAG, "INMP441 I2S RX enable(%d) failed: %s", enable ? 1 : 0, esp_err_to_name(err));
                return;
            }
        }
        input_enabled_ = enable;
        ESP_LOGI(TAG, "INMP441 RX %s", enable ? "enabled" : "disabled");
    }

    void EnableOutput(bool enable) override {
        if (enable == output_enabled_) {
            return;
        }
        output_enabled_ = enable;
        if (enable) {
            ESP_LOGI(TAG, "[NO-AMP] AI speaking (TX GPIO disabled; using subtitle mode)");
            if (display_ref_ != nullptr && *display_ref_ != nullptr) {
                (*display_ref_)->ShowNotification("Khong co loa - che do phu de");
            }
        } else {
            ESP_LOGI(TAG, "[NO-AMP] Output muted/idle");
        }
    }

    int Read(int16_t* dest, int samples) override {
        if (!input_enabled_ || rx_handle_ == nullptr || dest == nullptr || samples <= 0) {
            return 0;
        }
        constexpr int kChunkSamples = 256;
        int32_t raw_buf[kChunkSamples];
        int collected = 0;

        while (collected < samples) {
            const int want = std::min(samples - collected, kChunkSamples);
            size_t bytes_read = 0;
            const esp_err_t err = i2s_channel_read(
                rx_handle_,
                raw_buf,
                static_cast<size_t>(want) * sizeof(int32_t),
                &bytes_read,
                pdMS_TO_TICKS(200));
            if (err != ESP_OK) {
                ESP_LOGW(TAG, "INMP441 i2s_channel_read failed: %s", esp_err_to_name(err));
                break;
            }
            const int got = static_cast<int>(bytes_read / sizeof(int32_t));
            if (got <= 0) {
                break;
            }
            for (int i = 0; i < got; ++i) {
                // INMP441 outputs 24-bit signed MSB-aligned inside 32-bit slot; shift by 16 preserves full-scale int16 range without premature clipping.
                const int32_t scaled = raw_buf[i] >> 16;
                dest[collected + i] = static_cast<int16_t>(
                    std::clamp<int32_t>(scaled, std::numeric_limits<int16_t>::min(),
                                        std::numeric_limits<int16_t>::max()));
            }
            collected += got;
        }
        return collected;
    }

    int Write(const int16_t* data, int samples) override {
        (void)data;
        if (samples <= 0) {
            return 0;
        }
        suppressed_samples_ += static_cast<uint64_t>(samples);
        const int64_t now_us = esp_timer_get_time();
        if (now_us - last_subtitle_log_us_ >= 3000000LL) {
            last_subtitle_log_us_ = now_us;
            ESP_LOGI(TAG, "[NO-AMP SUBTITLE] Dropped %d TX PCM samples safely (total=%llu; no MAX98357A)",
                     samples, static_cast<unsigned long long>(suppressed_samples_));
        }
        // Return samples so upstream AudioService advances cleanly without I2S TX stalls.
        return samples;
    }

private:
    gpio_num_t mic_bclk_;
    gpio_num_t mic_ws_;
    gpio_num_t mic_din_;
    Display** display_ref_;
    int64_t last_subtitle_log_us_ = 0;
    uint64_t suppressed_samples_ = 0;
};

}  // namespace

class KhanhChosS3CamBoard : public WifiBoard {
private:
    Button boot_button_;
    LcdDisplay* display_ = nullptr;
#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA
    Esp32Camera* camera_ = nullptr;
    bool camera_init_failed_ = false;
#endif

    void InitializeSpi() {
        spi_bus_config_t buscfg = {};
        buscfg.sclk_io_num = DISPLAY_SCLK_PIN;
        buscfg.mosi_io_num = DISPLAY_MOSI_PIN;
        buscfg.miso_io_num = DISPLAY_MISO_PIN;
        buscfg.quadwp_io_num = GPIO_NUM_NC;
        buscfg.quadhd_io_num = GPIO_NUM_NC;
        buscfg.max_transfer_sz = DISPLAY_WIDTH * DISPLAY_HEIGHT * sizeof(uint16_t);
        ESP_ERROR_CHECK(spi_bus_initialize(DISPLAY_SPI_HOST, &buscfg, SPI_DMA_CH_AUTO));
    }

    void InitializeDisplay() {
        esp_lcd_panel_io_handle_t panel_io = nullptr;
        esp_lcd_panel_handle_t panel = nullptr;

        esp_lcd_panel_io_spi_config_t io_config = {};
        io_config.cs_gpio_num = DISPLAY_CS_PIN;
        io_config.dc_gpio_num = DISPLAY_DC_PIN;
        io_config.spi_mode = DISPLAY_SPI_MODE;
        io_config.pclk_hz = DISPLAY_SPI_CLOCK_HZ;
        io_config.trans_queue_depth = 10;
        io_config.lcd_cmd_bits = 8;
        io_config.lcd_param_bits = 8;
        ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi(DISPLAY_SPI_HOST, &io_config, &panel_io));

        esp_lcd_panel_dev_config_t panel_config = {};
        panel_config.reset_gpio_num = DISPLAY_RST_PIN;
        panel_config.rgb_ele_order = DISPLAY_RGB_ORDER;
        panel_config.bits_per_pixel = 16;
        ESP_ERROR_CHECK(esp_lcd_new_panel_st7789(panel_io, &panel_config, &panel));

        ESP_ERROR_CHECK(esp_lcd_panel_reset(panel));
        ESP_ERROR_CHECK(esp_lcd_panel_init(panel));
        ESP_ERROR_CHECK(esp_lcd_panel_invert_color(panel, DISPLAY_INVERT_COLOR));
        ESP_ERROR_CHECK(esp_lcd_panel_swap_xy(panel, DISPLAY_SWAP_XY));
        ESP_ERROR_CHECK(esp_lcd_panel_mirror(panel, DISPLAY_MIRROR_X, DISPLAY_MIRROR_Y));

        display_ = new SpiLcdDisplay(
            panel_io,
            panel,
            DISPLAY_WIDTH,
            DISPLAY_HEIGHT,
            DISPLAY_OFFSET_X,
            DISPLAY_OFFSET_Y,
            DISPLAY_MIRROR_X,
            DISPLAY_MIRROR_Y,
            DISPLAY_SWAP_XY);
    }

    void InitializeButtons() {
        boot_button_.OnClick([this]() {
            auto& app = Application::GetInstance();
            if (app.GetDeviceState() == kDeviceStateStarting) {
                EnterWifiConfigMode();
                return;
            }
            app.ToggleChatState();
        });

        boot_button_.OnLongPress([this]() {
            ESP_LOGI(TAG, "BOOT long-press: entering Wi-Fi config mode");
            EnterWifiConfigMode();
        });
    }

#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA
    void InitializeCamera() {
        if (camera_ != nullptr || camera_init_failed_) {
            return;
        }
        ESP_LOGW(TAG, "Initializing OV2640 camera in LAB mode (D0-D7 mapping is PROVISIONAL_UNVERIFIED per GAP-02)");
        camera_config_t config = {};
        config.pin_pwdn = CAM_PIN_PWDN;
        config.pin_reset = CAM_PIN_RESET;
        config.pin_xclk = CAM_PIN_XCLK;
        config.pin_sccb_sda = CAM_PIN_SIOD;
        config.pin_sccb_scl = CAM_PIN_SIOC;
        config.pin_d7 = CAM_PIN_D7;
        config.pin_d6 = CAM_PIN_D6;
        config.pin_d5 = CAM_PIN_D5;
        config.pin_d4 = CAM_PIN_D4;
        config.pin_d3 = CAM_PIN_D3;
        config.pin_d2 = CAM_PIN_D2;
        config.pin_d1 = CAM_PIN_D1;
        config.pin_d0 = CAM_PIN_D0;
        config.pin_vsync = CAM_PIN_VSYNC;
        config.pin_href = CAM_PIN_HREF;
        config.pin_pclk = CAM_PIN_PCLK;
        config.xclk_freq_hz = CAM_XCLK_FREQ_HZ;
        config.ledc_timer = LEDC_TIMER_0;
        config.ledc_channel = LEDC_CHANNEL_0;
        config.pixel_format = PIXFORMAT_JPEG;
        config.frame_size = FRAMESIZE_QVGA;
        config.jpeg_quality = 12;
        config.fb_count = 1;
        config.fb_location = CAMERA_FB_IN_PSRAM;
        config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

        camera_ = new Esp32Camera(config);
        // Verify OV2640 driver actually probed sensor; Application::Initialize() queries GetCamera()
        // at boot for MCP tool registration, so do not expose a failed driver pointer.
        if (esp_camera_sensor_get() == nullptr) {
            ESP_LOGE(TAG, "OV2640 esp_camera_sensor_get() is null after init (check GAP-02 D0-D7 / FPC); disabling camera");
            camera_ = nullptr;
            camera_init_failed_ = true;
        }
    }
#endif

public:
    KhanhChosS3CamBoard() : boot_button_(BOOT_BUTTON_GPIO) {
        InitializeSpi();
        InitializeDisplay();
        InitializeButtons();
        ESP_LOGI(TAG, "KhanhChosS3CamBoard initialized (PCB V1695; Native USB GPIO19/20 untouched)");
    }

    AudioCodec* GetAudioCodec() override {
#ifdef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP
        static NoAudioCodecSimplex audio_codec(
            AUDIO_INPUT_SAMPLE_RATE,
            AUDIO_OUTPUT_SAMPLE_RATE,
            AUDIO_I2S_SPK_GPIO_BCLK,
            AUDIO_I2S_SPK_GPIO_LRCK,
            AUDIO_I2S_SPK_GPIO_DOUT,
            AUDIO_I2S_MIC_GPIO_SCK,
            AUDIO_I2S_MIC_GPIO_WS,
            AUDIO_I2S_MIC_GPIO_DIN);
#else
        static NoSpeakerRxOnlyCodec audio_codec(
            AUDIO_INPUT_SAMPLE_RATE,
            AUDIO_OUTPUT_SAMPLE_RATE,
            AUDIO_I2S_MIC_GPIO_SCK,
            AUDIO_I2S_MIC_GPIO_WS,
            AUDIO_I2S_MIC_GPIO_DIN,
            reinterpret_cast<Display**>(&display_));
#endif
        return &audio_codec;
    }

    Display* GetDisplay() override {
        return display_;
    }

    Backlight* GetBacklight() override {
        // ST7789 BL is hardwired to 3V3 on PCB V1695; no PWM backlight GPIO assigned.
        return nullptr;
    }

#ifndef CONFIG_KHANHCHOS_ENABLE_SPEAKER_AMP
    Led* GetLed() override {
        // SingleLed is ONLY constructed when BUILTIN_LED_GPIO != GPIO_NUM_NC (no-amp builds).
        // When MAX98357A is enabled, GPIO48 is owned by I2S DOUT and Board::GetLed() returns NoLed.
        static SingleLed led(BUILTIN_LED_GPIO);
        return &led;
    }
#endif

#ifdef CONFIG_KHANHCHOS_ENABLE_CAMERA
    Camera* GetCamera() override {
        if (camera_ == nullptr && !camera_init_failed_) {
            InitializeCamera();
        }
        return camera_;
    }
#endif
};

DECLARE_BOARD(KhanhChosS3CamBoard);
