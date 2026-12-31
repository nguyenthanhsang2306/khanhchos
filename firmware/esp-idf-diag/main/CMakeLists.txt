set(DIAG_REQUIRES
    driver
    esp_lcd
    esp_psram
    spi_flash
    esp_timer
    esp_system
)

# Note: espressif/esp32-camera is declared in main/idf_component.yml so IDF resolves
# component dependencies cleanly prior to Kconfig evaluation, while
# CONFIG_KHANHCHOS_DIAG_ENABLE_CAMERA gates header/runtime initialization in C source.

idf_component_register(
    SRCS "diag_main.c"
    INCLUDE_DIRS "."
    REQUIRES ${DIAG_REQUIRES}
)
