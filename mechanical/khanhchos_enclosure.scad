// =============================================================================
// KhanhChos Xiaozhi AI Desktop Robot (ESP32-S3-CAM N16R8) - Mechanical CAD
// REV A: USB-POWERED ONLY (CH343P / USB-OTG).
// REV B NOTE: 2x 16340 battery cradle is DEFERRED outside Rev A cavity (GAP-01).
//
// BOM PARTS MODELED:
//   [P01] Front Cream Bezel (rounded LCD window, OV2640 aperture, INMP441 port)
//   [P02] Cream Rounded Main Body (2.2 mm wall, bosses, BOOT/RST pinholes, keep-out)
//   [P03] Sage Green Rear Lid (speaker grille, dual USB-C cutout, strain relief)
//   [P04] Weighted Anti-Tip Desk Stand (ballast chamber, low CG)
//   [P05] ST7789 1.54" Ver:1.1 TFT Module (PCB != 27.72x27.72mm active area!)
//   [P06] ESP32-S3-CAM N16R8 (PCB V1695, WROOM-1 Wi-Fi antenna, dual USB-C)
//   [P07] OV2640 Camera Module + FPC Bend Corridor (R >= 6.0 mm) + FOV Cone
//   [P08] INMP441 MEMS I2S Mic + Front-Top Acoustic Tunnel (>= 45 mm from P09)
//   [P09] 3525 8 Ohm 2W Speaker Rear Cavity
//   [P10] Reserved MAX98357A Pocket + 22-24 AWG Wire Harness Duct
// =============================================================================

include <generated_params.scad>;
include <params.scad>;

// -----------------------------------------------------------------------------
// Geometry Helpers
// -----------------------------------------------------------------------------

// Rounded rectangle in X-Z plane extruded along +Y from y=0..depth_y
module rounded_xz_prism(width_x, depth_y, height_z, corner_r) {
    r = min(corner_r, min(width_x, height_z) / 2 - 0.1);
    translate([0, depth_y / 2, height_z / 2])
    rotate([90, 0, 0])
    linear_extrude(height = depth_y, center = true)
    offset(r = r)
    square([width_x - 2 * r, height_z - 2 * r], center = true);
}

// Centered rounded box in X-Z plane extruded along Y
module centered_rounded_xz_plate(width_x, depth_y, height_z, corner_r) {
    r = min(corner_r, min(width_x, height_z) / 2 - 0.05);
    rotate([90, 0, 0])
    linear_extrude(height = depth_y, center = true)
    offset(r = r)
    square([width_x - 2 * r, height_z - 2 * r], center = true);
}

// -----------------------------------------------------------------------------
// [P01] Nắp trước — Front Cream Bezel
// -----------------------------------------------------------------------------
module part_P01_front_bezel() {
    color(COL_CREAM)
    difference() {
        union() {
            // Outer front bezel plate: Y in [P01_Y_FRONT .. P01_Y_POCKET]
            translate([0, P01_Y_FRONT, P02_Z_BOT])
                rounded_xz_prism(BODY_WIDTH_X, P01_PLATE_T, BODY_HEIGHT_Z, CORNER_RADIUS_XZ);

            // Stepped inner locating flange into P02: Y in [P01_Y_POCKET .. P01_Y_FLANGE_BACK]
            flange_w = BODY_WIDTH_X - 2 * WALL_THICKNESS - 2 * FIT_CLEARANCE;
            flange_h = BODY_HEIGHT_Z - 2 * WALL_THICKNESS - 2 * FIT_CLEARANCE;
            flange_r = CORNER_RADIUS_XZ - WALL_THICKNESS;
            flange_d = P01_Y_FLANGE_BACK - P01_Y_POCKET;
            translate([0, P01_Y_POCKET, P02_Z_BOT + WALL_THICKNESS + FIT_CLEARANCE])
            difference() {
                rounded_xz_prism(flange_w, flange_d, flange_h, flange_r);
                translate([0, -0.1, WALL_THICKNESS])
                    rounded_xz_prism(flange_w - 4.0, flange_d + 0.2, flange_h - 2 * WALL_THICKNESS, max(2.0, flange_r - 2.0));
            }

            // Internal retaining cradle tabs around P05 LCD carrier PCB
            translate([0, P01_Y_POCKET + 1.2, P05_CZ]) {
                translate([-(P05_PCB_W / 2 + 1.6), 0, 0])
                    cube([2.2, 2.4, P05_PCB_H - 6.0], center = true);
                translate([(P05_PCB_W / 2 + 1.6), 0, 0])
                    cube([2.2, 2.4, P05_PCB_H - 6.0], center = true);
            }
        }

        // Rounded LCD active window cutout + 45-deg viewing bevel
        translate([0, (P01_Y_FRONT + P01_Y_POCKET) / 2, P01_LCD_WIN_Z])
            centered_rounded_xz_plate(P01_LCD_WIN_W, P01_PLATE_T + 1.0, P01_LCD_WIN_H, P01_LCD_WIN_R);
        translate([0, P01_Y_FRONT + 0.4, P01_LCD_WIN_Z])
            centered_rounded_xz_plate(P01_LCD_WIN_W + 2.0, 1.0, P01_LCD_WIN_H + 2.0, P01_LCD_WIN_R + 0.5);

        // [P07] Forehead OV2640 camera optical bore + 68 deg FOV clearance chamfer
        translate([0, (P01_Y_FRONT + P01_Y_POCKET) / 2, P01_CAM_Z])
        rotate([90, 0, 0])
            cylinder(h = P01_PLATE_T + 1.2, d1 = P01_CAM_DIA_IN, d2 = P01_CAM_DIA_OUT, center = true);

        // [P08] Top-front INMP441 acoustic port aperture
        translate([0, (P01_Y_FRONT + P01_Y_POCKET) / 2, P01_MIC_Z])
        rotate([90, 0, 0])
            cylinder(h = P01_PLATE_T + 1.2, d = P01_MIC_DIA, center = true);
    }

    // Dark accent trim ring around LCD window (visual bezel insert)
    color(COL_BEZEL_TRIM)
    translate([0, P01_Y_FRONT - 0.15, P01_LCD_WIN_Z])
    difference() {
        centered_rounded_xz_plate(P01_LCD_WIN_W + 3.6, 0.4, P01_LCD_WIN_H + 3.6, P01_LCD_WIN_R + 1.2);
        centered_rounded_xz_plate(P01_LCD_WIN_W, 0.6, P01_LCD_WIN_H, P01_LCD_WIN_R);
    }
}

// -----------------------------------------------------------------------------
// [P02] Thân vỏ chính — Cream Rounded Main Body
// -----------------------------------------------------------------------------
module part_P02_main_body() {
    body_len_y = P02_Y_REAR - P02_Y_FRONT;
    inner_w = BODY_WIDTH_X - 2 * WALL_THICKNESS;
    inner_h = BODY_HEIGHT_Z - 2 * WALL_THICKNESS;
    inner_r = max(2.0, CORNER_RADIUS_XZ - WALL_THICKNESS);

    color(COL_CREAM)
    difference() {
        union() {
            // Hollow rounded cream enclosure shell
            translate([0, P02_Y_FRONT, P02_Z_BOT])
            difference() {
                rounded_xz_prism(BODY_WIDTH_X, body_len_y, BODY_HEIGHT_Z, CORNER_RADIUS_XZ);
                translate([0, -0.2, WALL_THICKNESS])
                    rounded_xz_prism(inner_w, body_len_y + 0.4, inner_h, inner_r);
            }

            // 4x Rear corner M3 screw bosses + 4x Front bezel bosses
            boss_positions = [
                [-P02_BOSS_X, P02_BOSS_Z_TOP],
                [ P02_BOSS_X, P02_BOSS_Z_TOP],
                [-P02_BOSS_X, P02_BOSS_Z_BOT],
                [ P02_BOSS_X, P02_BOSS_Z_BOT]
            ];
            for (pos = boss_positions) {
                // Rear boss
                translate([pos[0], P02_Y_REAR - 5.0, pos[1]])
                rotate([90, 0, 0])
                    cylinder(h = 10.0, r = P02_BOSS_R, center = true);
                // Front boss
                translate([pos[0], P02_Y_FRONT + 3.5, pos[1]])
                rotate([90, 0, 0])
                    cylinder(h = 7.0, r = P02_BOSS_R, center = true);
            }

            // Internal ESP32-S3-CAM [P06] horizontal guide rails (left & right)
            for (sx = [-1, 1]) {
                translate([sx * (P06_PCB_W / 2 + 1.4), P06_CY + 4.0, P06_CZ - 3.5])
                    cube([2.4, P06_PCB_L - 10.0, 3.0], center = true);
            }

            // Internal [P08] INMP441 ceiling acoustic cradle & sealed tunnel collar
            translate([P08_CX, P08_CY, P08_CZ + P08_H / 2 + 1.2])
            difference() {
                cube([P08_W + 3.0, P08_D + 3.0, 2.4], center = true);
                cube([P08_W + 0.5, P08_D + 0.5, 2.6], center = true);
            }

            // Internal [P09] 3525 speaker acoustic baffle rim
            translate([P09_CX, P09_CY, P09_CZ])
            difference() {
                cube([P09_W + 3.6, P09_D, P09_H + 3.6], center = true);
                cube([P09_W + 0.6, P09_D + 0.4, P09_H + 0.6], center = true);
            }

            // Internal [P10] MAX98357A pocket divider cradle (left lower bay)
            translate([P10_CX, P10_CY, P10_CZ - P10_POCKET_H / 2 - 1.2])
                cube([P10_POCKET_W + 2.0, P10_POCKET_D + 2.0, 2.0], center = true);

            // BOOT & RESET pinhole alignment guide chimneys from top ceiling
            for (bx = [P02_BOOT_X, P02_RESET_X]) {
                translate([bx, P02_BTN_Y, P02_Z_TOP - 8.5])
                    cylinder(h = 17.0, d = P02_PINHOLE_DIA + 3.0, center = true);
            }
        }

        // M3 pilot holes in rear & front bosses
        boss_holes = [
            [-P02_BOSS_X, P02_BOSS_Z_TOP],
            [ P02_BOSS_X, P02_BOSS_Z_TOP],
            [-P02_BOSS_X, P02_BOSS_Z_BOT],
            [ P02_BOSS_X, P02_BOSS_Z_BOT]
        ];
        for (pos = boss_holes) {
            translate([pos[0], P02_Y_REAR - 5.0, pos[1]])
            rotate([90, 0, 0])
                cylinder(h = 10.6, d = 2.8, center = true);
            translate([pos[0], P02_Y_FRONT + 3.5, pos[1]])
            rotate([90, 0, 0])
                cylinder(h = 7.6, d = 2.8, center = true);
        }

        // BOOT (IO0) and RESET (EN) pinhole bores through top roof & chimneys
        for (bx = [P02_BOOT_X, P02_RESET_X]) {
            translate([bx, P02_BTN_Y, P02_Z_TOP - 8.5])
                cylinder(h = 18.0, d = P02_PINHOLE_DIA, center = true);
        }

        // Pedestal P04 M3 mounting holes in bottom floor
        for (sx = [-1, 1]) {
            for (sy = [-1, 1]) {
                translate([sx * 24.0, sy * 18.0, P02_Z_BOT + WALL_THICKNESS / 2])
                    cylinder(h = WALL_THICKNESS + 1.0, d = 3.4, center = true);
            }
        }
    }
}

// -----------------------------------------------------------------------------
// [P03] Nắp sau — Sage Green Rear Lid
// -----------------------------------------------------------------------------
module part_P03_rear_lid() {
    color(COL_SAGE)
    difference() {
        union() {
            // Outer sage rear lid plate: Y in [P03_Y_INNER .. P03_Y_REAR]
            translate([0, P03_Y_INNER, P02_Z_BOT])
                rounded_xz_prism(BODY_WIDTH_X, P03_PLATE_T, BODY_HEIGHT_Z, CORNER_RADIUS_XZ);

            // Stepped locating flange engaging P02 rear rim: Y in [P03_Y_FLANGE_FRONT .. P03_Y_INNER]
            flange_w = BODY_WIDTH_X - 2 * WALL_THICKNESS - 2 * FIT_CLEARANCE;
            flange_h = BODY_HEIGHT_Z - 2 * WALL_THICKNESS - 2 * FIT_CLEARANCE;
            flange_r = CORNER_RADIUS_XZ - WALL_THICKNESS;
            flange_d = P03_Y_INNER - P03_Y_FLANGE_FRONT;
            translate([0, P03_Y_FLANGE_FRONT, P02_Z_BOT + WALL_THICKNESS + FIT_CLEARANCE])
            difference() {
                rounded_xz_prism(flange_w, flange_d, flange_h, flange_r);
                translate([0, -0.1, WALL_THICKNESS])
                    rounded_xz_prism(flange_w - 4.0, flange_d + 0.2, flange_h - 2 * WALL_THICKNESS, max(2.0, flange_r - 2.0));
            }

            // USB-C strain relief routing bridge at lower rear (Z = 22 mm)
            translate([0, P03_Y_REAR + 2.2, 22.0])
            difference() {
                cube([14.0, 4.4, 7.0], center = true);
                cube([9.0, 3.0, 7.4], center = true);
            }
        }

        // Dual USB-C inner port cutouts (USB-UART CH343P & USB-OTG)
        for (sx = [-1, 1]) {
            translate([sx * (P03_USBC_SPACING_X / 2), (P03_Y_INNER + P03_Y_REAR) / 2, P03_USBC_Z])
                centered_rounded_xz_plate(P03_USBC_SLOT_W, P03_PLATE_T + 1.0, P03_USBC_SLOT_H, 1.8);
        }

        // Outer recessed boot pocket for bulky USB-C plug overmolds
        translate([0, P03_Y_REAR - 0.5, P03_USBC_Z])
            centered_rounded_xz_plate(P03_USBC_RECESS_W, 1.4, P03_USBC_RECESS_H, 3.0);

        // [P09] 3525 Speaker Grille Matrix (7 x 5 staggered acoustic holes)
        for (gx = [-3 : 3]) {
            for (gz = [-2 : 2]) {
                hx = gx * P03_GRILLE_PITCH;
                hz = P03_GRILLE_Z + gz * P03_GRILLE_PITCH;
                if (abs(hx) <= 14.5 && abs(hz - P03_GRILLE_Z) <= 10.0) {
                    translate([hx, (P03_Y_INNER + P03_Y_REAR) / 2, hz])
                    rotate([90, 0, 0])
                        cylinder(h = P03_PLATE_T + 1.2, d = P03_GRILLE_HOLE_DIA, center = true);
                }
            }
        }

        // 4x Countersunk M3 mounting holes aligned to P02 corner bosses
        lid_holes = [
            [-P02_BOSS_X, P02_BOSS_Z_TOP],
            [ P02_BOSS_X, P02_BOSS_Z_TOP],
            [-P02_BOSS_X, P02_BOSS_Z_BOT],
            [ P02_BOSS_X, P02_BOSS_Z_BOT]
        ];
        for (pos = lid_holes) {
            translate([pos[0], (P03_Y_INNER + P03_Y_REAR) / 2, pos[1]])
            rotate([90, 0, 0])
                cylinder(h = P03_PLATE_T + 1.0, d = 3.4, center = true);
            translate([pos[0], P03_Y_REAR - 0.6, pos[1]])
            rotate([90, 0, 0])
                cylinder(h = 1.4, d1 = 3.4, d2 = 6.2, center = true);
        }
    }
}

// -----------------------------------------------------------------------------
// [P04] Đế chống lật — Weighted Anti-Tip Desk Stand
// -----------------------------------------------------------------------------
module part_P04_pedestal() {
    color(COL_GRAPHITE)
    difference() {
        union() {
            // Lower chamfered circular pedestal disc
            cylinder(h = 2.0, d1 = P04_DIA - 2.4, d2 = P04_DIA);
            translate([0, 0, 2.0])
                cylinder(h = P04_H - 4.0, d = P04_DIA);
            translate([0, 0, P04_H - 2.0])
                cylinder(h = 2.0, d1 = P04_DIA, d2 = P04_DIA - 6.0);
        }

        // Internal steel washer/ballast pocket (sealed at bottom during assembly)
        translate([0, 0, 1.8])
            cylinder(h = P04_BALLAST_H, d = P04_BALLAST_DIA);

        // Silicone anti-slip perimeter ring groove at Z = 0
        translate([0, 0, -0.1])
        difference() {
            cylinder(h = 1.0, d = P04_DIA - 6.0);
            cylinder(h = 1.2, d = P04_DIA - 14.0);
        }

        // 4x M3 bottom-up mounting holes to secure P02 body
        for (sx = [-1, 1]) {
            for (sy = [-1, 1]) {
                translate([sx * 24.0, sy * 18.0, -0.1])
                    cylinder(h = P04_H + 0.5, d = 3.4);
                translate([sx * 24.0, sy * 18.0, -0.1])
                    cylinder(h = 3.0, d = 6.2);
            }
        }
    }

    // Internal steel ballast ring visualization
    if (SHOW_ELECTRONICS) {
        color(COL_BALLAST)
        translate([0, 0, 2.2])
            cylinder(h = P04_BALLAST_H - 0.8, d = P04_BALLAST_DIA - 2.0);
    }
}

// -----------------------------------------------------------------------------
// [P05..P10] Internal Electronics Mockups & Keep-Out Volumes
// -----------------------------------------------------------------------------
module part_P05_st7789_module() {
    // [P05] Carrier PCB (32.0 x 43.0 x 4.5 mm - ESTIMATED_UNMEASURED)
    color(COL_LCD_PCB)
    translate([P05_CX, P05_CY, P05_CZ])
        cube([P05_PCB_W, P05_PCB_T, P05_PCB_H], center = true);

    // Active 27.72 x 27.72 mm IPS TFT display window (DATASHEET_NOMINAL)
    color(COL_LCD_ACTIVE)
    translate([0, P05_CY - P05_PCB_T / 2 - 0.1, P01_LCD_WIN_Z])
        cube([P05_ACTIVE_W, 0.4, P05_ACTIVE_H], center = true);

    // Rear 8-pin header / solder wire clearance envelope
    color([0.9, 0.8, 0.2, 0.35])
    translate([0, P05_CY + P05_PCB_T / 2 + P05_WIRE_ZONE_Y / 2, P05_CZ - P05_PCB_H / 2 + 3.5])
        cube([23.0, P05_WIRE_ZONE_Y, 7.0], center = true);
}

module part_P06_esp32_s3_cam() {
    // [P06] Main PCB V1695
    color(COL_ESP32_PCB)
    translate([P06_CX, P06_CY, P06_CZ])
        cube([P06_PCB_W, P06_PCB_L, 1.6], center = true);

    // WROOM-1 RF shield can
    color(COL_SHIELD_CAN)
    translate([0, P06_CY - P06_PCB_L / 2 + P06_ANT_L + 6.5, P06_CZ + 2.4])
        cube([P06_ANT_W, 13.0, 3.2], center = true);

    // Exposed PCB Wi-Fi meander antenna tip (-Y front tip of P06)
    color([0.85, 0.72, 0.22, 1.0])
    translate([0, P06_CY - P06_PCB_L / 2 + P06_ANT_L / 2, P06_CZ + 0.8])
        cube([P06_ANT_W, P06_ANT_L, 1.6], center = true);

    // Dual USB-C connectors at rear (+Y end of P06)
    color(COL_SHIELD_CAN)
    for (sx = [-1, 1]) {
        translate([sx * 6.0, P06_CY + P06_PCB_L / 2 - 3.5, P03_USBC_Z])
            cube([9.0, 7.2, 3.2], center = true);
    }

    // BOOT & RESET tactile switches
    color([0.9, 0.9, 0.9, 1.0])
    for (bx = [P02_BOOT_X, P02_RESET_X]) {
        translate([bx, P02_BTN_Y, P06_CZ + 1.8])
            cube([3.5, 4.5, 2.0], center = true);
    }
}

module part_P07_ov2640_camera() {
    // [P07] OV2640 Sensor head + lens barrel
    color(COL_CAMERA)
    translate([P07_CX, P07_CY, P07_CZ])
        cube([P07_W, P07_D, P07_H], center = true);

    color([0.08, 0.10, 0.14, 1.0])
    translate([P07_CX, P07_CY - P07_D / 2 - 0.5, P07_CZ])
    rotate([90, 0, 0])
        cylinder(h = 1.6, d = P07_LENS_DIA, center = true);

    // FPC curved bend ribbon (bend radius R = P07_FPC_BEND_R >= 6.0 mm)
    color(COL_FPC_RIBBON)
    translate([0, (P07_CY + P07_D / 2 + P06_CY - P06_PCB_L / 2) / 2, P07_CZ - 1.5])
        cube([P07_FPC_W, 10.5, 0.4], center = true);
}

module part_P08_inmp441_mic() {
    // [P08] INMP441 MEMS I2S Microphone
    color(COL_MIC_PCB)
    translate([P08_CX, P08_CY, P08_CZ])
        cube([P08_W, P08_D, P08_H], center = true);

    // Acoustic tunnel link from MEMS port to P01 front-top aperture
    color([0.85, 0.85, 0.90, 0.45])
    translate([0, (P01_Y_FRONT + P08_CY) / 2, P01_MIC_Z])
    rotate([90, 0, 0])
        cylinder(h = abs(P08_CY - P01_Y_FRONT), d = P01_MIC_DIA, center = true);
}

module part_P09_speaker_3525() {
    // [P09] 3525 8 Ohm 2W Speaker
    color(COL_SPEAKER)
    translate([P09_CX, P09_CY, P09_CZ])
        cube([P09_W, P09_D, P09_H], center = true);
}

module part_P10_amp_and_wire_duct() {
    // [P10] Reserved MAX98357A pocket + 22-24 AWG wire harness channel
    color(COL_AMP_POCKET)
    translate([P10_CX, P10_CY, P10_CZ])
        cube([P10_POCKET_W, P10_POCKET_D, P10_POCKET_H], center = true);

    color(COL_WIRE_DUCT)
    translate([WIRE_DUCT_CX, WIRE_DUCT_CY, WIRE_DUCT_CZ])
        cube([P10_POCKET_W, P10_POCKET_D, P10_POCKET_H], center = true);
}

module keepout_volumes() {
    // Wi-Fi PCB antenna keep-out (>= 10 mm clear envelope)
    ant_cy = P06_CY - P06_PCB_L / 2 + P06_ANT_L / 2;
    color(COL_KEEPOUT_WIFI)
    translate([0, ant_cy, P06_CZ + 0.8])
        cube([P06_ANT_W + 2 * P02_WIFI_KEEPOUT_MM, P06_ANT_L + 2 * P02_WIFI_KEEPOUT_MM, 2 * P02_WIFI_KEEPOUT_MM], center = true);

    // OV2640 68 deg Optical FOV Clearance Cone
    color(COL_KEEPOUT_FOV)
    translate([0, P01_Y_FRONT - 10.0, P01_CAM_Z])
    rotate([90, 0, 0])
        cylinder(h = 22.0, d1 = P07_LENS_DIA, d2 = P07_LENS_DIA + 2 * 22.0 * tan(P07_FOV_DEG / 2), center = true);

    // FPC Bend Radius Clearance Volume (R >= 6 mm)
    color(COL_KEEPOUT_FPC)
    translate([0, -25.0, 75.75])
        cube([10.0, 9.5, 10.5], center = true);
}

// -----------------------------------------------------------------------------
// Top-Level View Dispatcher
// -----------------------------------------------------------------------------
module khanhchos_assembly() {
    exp_y = (VIEW_MODE == "exploded") ? EXPLODE_STEP_Y : 0;
    exp_z = (VIEW_MODE == "exploded") ? EXPLODE_STEP_Z : 0;

    if (VIEW_MODE == "front") {
        part_P01_front_bezel();
        if (SHOW_ELECTRONICS) {
            part_P05_st7789_module();
            part_P07_ov2640_camera();
            part_P08_inmp441_mic();
        }
    } else if (VIEW_MODE == "rear") {
        part_P03_rear_lid();
        if (SHOW_ELECTRONICS) {
            part_P09_speaker_3525();
            part_P06_esp32_s3_cam();
        }
    } else {
        // Assembled, Exploded, or Section
        translate([0, -exp_y, 0])
            part_P01_front_bezel();

        part_P02_main_body();

        translate([0, exp_y, 0])
            part_P03_rear_lid();

        translate([0, 0, -exp_z])
            part_P04_pedestal();

        if (SHOW_ELECTRONICS) {
            translate([0, -0.55 * exp_y, 0]) {
                part_P05_st7789_module();
                part_P07_ov2640_camera();
                part_P08_inmp441_mic();
            }
            part_P06_esp32_s3_cam();
            translate([0, 0.55 * exp_y, 0])
                part_P09_speaker_3525();
            part_P10_amp_and_wire_duct();
        }

        if (SHOW_KEEPOUT_ZONES && VIEW_MODE != "exploded") {
            keepout_volumes();
        }
    }
}

if (VIEW_MODE == "section") {
    // Half-section cut along X = 0 to inspect internal stack, FPC bend, and acoustic path
    difference() {
        khanhchos_assembly();
        translate([60, 0, 55])
            cube([120, 200, 200], center = true);
    }
} else {
    khanhchos_assembly();
}
