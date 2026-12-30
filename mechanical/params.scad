// =============================================================================
// KhanhChos Xiaozhi AI Desktop Robot (ESP32-S3-CAM N16R8) - Rev A (USB-Only)
// View controls, render quality, and KhanhChos_Studio aesthetic parameters.
// Dimension constants are auto-generated in generated_params.scad by cad_engine.py.
// =============================================================================

// View mode selector: "assembled" | "exploded" | "front" | "rear" | "section"
VIEW_MODE = "assembled";

// Toggle internal electronics mockups (P05..P10) and keep-out volumes
SHOW_ELECTRONICS = true;
SHOW_KEEPOUT_ZONES = true;

// Exploded view spacing (mm)
EXPLODE_STEP_Y = 36.0;
EXPLODE_STEP_Z = 22.0;

// Curve tessellation
$fn = 48;

// KhanhChos_Studio Cream & Sage Aesthetic Colors
COL_CREAM       = [0.953, 0.918, 0.847, 1.0];   // #F3EAD8 Cream shell & front bezel
COL_BEZEL_TRIM  = [0.165, 0.180, 0.208, 1.0];   // #2A2E35 Matte charcoal bezel trim
COL_SAGE        = [0.498, 0.651, 0.541, 1.0];   // #7FA68A Sage green rear lid
COL_GRAPHITE    = [0.227, 0.247, 0.278, 1.0];   // #3A3F47 Weighted anti-tip desk stand
COL_BALLAST     = [0.550, 0.570, 0.600, 1.0];   // Steel weight ring inside P04

// Internal Electronics Mockup Colors
COL_LCD_PCB     = [0.106, 0.424, 0.659, 1.0];   // #1B6CA8 ST7789 carrier PCB
COL_LCD_ACTIVE  = [0.060, 0.080, 0.110, 1.0];   // Active 240x240 TFT glass
COL_ESP32_PCB   = [0.122, 0.141, 0.169, 1.0];   // #1F242B ESP32-S3-CAM V1695 PCB
COL_SHIELD_CAN  = [0.750, 0.770, 0.800, 1.0];   // WROOM-1 RF shield can
COL_CAMERA      = [0.180, 0.204, 0.251, 1.0];   // #2E3440 OV2640 lens/module
COL_FPC_RIBBON  = [0.850, 0.520, 0.150, 1.0];   // Amber polyimide FPC
COL_MIC_PCB     = [0.369, 0.208, 0.694, 1.0];   // #5E35B1 INMP441 purple PCB
COL_SPEAKER     = [0.271, 0.302, 0.349, 1.0];   // #454D59 3525 8 Ohm 2W speaker
COL_AMP_POCKET  = [0.494, 0.341, 0.761, 0.55];  // #7E57C2 MAX98357A reserved pocket
COL_WIRE_DUCT   = [0.800, 0.350, 0.250, 0.35];  // 22-24 AWG wiring harness corridor

// Translucent Engineering Keep-Out Volumes
COL_KEEPOUT_WIFI = [0.95, 0.25, 0.20, 0.22];    // Wi-Fi PCB antenna keep-out zone
COL_KEEPOUT_FOV  = [0.15, 0.70, 0.90, 0.18];    // OV2640 68 deg optical FOV cone
COL_KEEPOUT_FPC  = [0.95, 0.65, 0.10, 0.22];    // FPC bend corridor (R >= 6 mm)
