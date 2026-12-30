set(DIAG_REQUIRES
    driver
    esp_lcd
    esp_psram
    spi_flash
    esp_timer
    esp_system
)

if(CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA)
    list(APPEND DIAG_REQUIRES esp32-camera)
endif()

idf_component_register(
    SRCS "diag_main.c"
    INCLUDE_DIRS "."
    REQUIRES ${DIAG_REQUIRES}
)
