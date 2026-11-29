#ifndef COLLISION_TREE_H
#define COLLISION_TREE_H

#include <stdint.h>
#include <math.h>

// Tu dong sinh tu CollisionTreeModel (backend=numpy_cart, max_depth=4, min_samples_leaf=3)

struct ImuFeatures {
  float peak_decel_x;
  float peak_az_dev;
  float range_ax;
  float peak_abs_gy;
};

// Bo dem vong 10 mau x 6 kenh x 2 byte = 120 byte (ax, ay, az, gx, gy, gz)
static inline ImuFeatures extract_imu_features(
    const int16_t buf[][6],
    int count,
    float acc_lsb_per_g,
    float gyro_lsb_per_dps) {
  ImuFeatures feat = {0.0f, 0.0f, 0.0f, 0.0f};
  if (count <= 0) {
    return feat;
  }
  float min_ax = 1e6f;
  float max_ax = -1e6f;
  float max_az_dev = 0.0f;
  float max_abs_gy = 0.0f;

  for (int i = 0; i < count; ++i) {
    float ax_g = (float)buf[i][0] / acc_lsb_per_g;
    float az_g = (float)buf[i][2] / acc_lsb_per_g;
    float gy_dps = (float)buf[i][4] / gyro_lsb_per_dps;

    if (ax_g < min_ax) min_ax = ax_g;
    if (ax_g > max_ax) max_ax = ax_g;

    float az_dev = fabsf(az_g - 1.0f);
    if (az_dev > max_az_dev) max_az_dev = az_dev;

    float abs_gy = fabsf(gy_dps);
    if (abs_gy > max_abs_gy) max_abs_gy = abs_gy;
  }

  feat.peak_decel_x = -min_ax;
  feat.peak_az_dev  = max_az_dev;
  feat.range_ax     = max_ax - min_ax;
  feat.peak_abs_gy  = max_abs_gy;
  return feat;
}

static inline uint8_t predict_collision(const ImuFeatures& f) {
  if (f.range_ax <= 0.400850f) {
    if (f.peak_abs_gy <= 95.510002f) {
      return 0; // khong va cham
    } else {
      return 1; // va cham
    }
  } else {
    if (f.peak_az_dev <= 0.962100f) {
      if (f.peak_az_dev <= 0.356600f) {
        if (f.peak_az_dev <= 0.092800f) {
          return 1; // va cham
        } else {
          return 0; // khong va cham
        }
      } else {
        if (f.range_ax <= 0.575700f) {
          return 1; // va cham
        } else {
          return 1; // va cham
        }
      }
    } else {
      return 0; // khong va cham
    }
  }
}

/* Vector doi chieu Python <-> UNO R3 (peak_decel_x, peak_az_dev, range_ax, peak_abs_gy -> pred):
 *   #1: {2.2713f, 0.4206f, 2.3426f, 62.6200f} -> 1
 *   #2: {3.3568f, 0.5963f, 3.3906f, 130.8300f} -> 1
 *   #3: {3.3568f, 0.5963f, 3.8906f, 130.8300f} -> 1
 *   #4: {0.0178f, 0.0184f, 0.0344f, 0.9300f} -> 0
 *   #5: {0.0178f, 0.0184f, 0.0344f, 0.9300f} -> 0
 */

#endif // COLLISION_TREE_H
