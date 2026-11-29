/*
 * Firmware chuẩn cho xe Arduino UNO R3 (thu thập dữ liệu CSV & demo chạy độc lập)
 * Sơ đồ chân bám sát Ke_hoach_xe_Arduino_phat_hien_va_cham.docx:
 *   - A4/A5: SDA / SCL của MPU6050 (qua chuyển mức I2C 5V <-> 3.3V)
 *   - A0/A1: TRIG / ECHO của HC-SR04 (đọc không chặn bằng ngắt PCINT1)
 *   - D5/D6: PWMA / PWMB của TB6612FNG
 *   - D7/D8, D9/D10: AIN1/AIN2, BIN1/BIN2
 *   - D11: STBY (giữ LOW lúc khởi động)
 *   - D3: Công tắc hành trình cản trước (INPUT_PULLUP, nhấn = LOW)
 *   - D4: Nút chạy lại (INPUT_PULLUP, nhấn = LOW)
 *   - D13: LED_BUILTIN báo chốt dừng
 */

#include <Arduino.h>
#include <Wire.h>
#include <avr/interrupt.h>
#include "collision_tree.h"

// Đặt 0 khi thu dữ liệu CSV (tắt dừng theo HC-SR04), đặt 1 khi chạy DEMO hoàn chỉnh
#define FIRMWARE_MODE_DEMO 0

// ===================== SƠ ĐỒ CHÂN =====================
const uint8_t PIN_TRIG       = A0;
const uint8_t PIN_ECHO       = A1;

const uint8_t PIN_BUMPER     = 3;
const uint8_t PIN_BTN_RESUME = 4;
const uint8_t PIN_PWMA       = 5;
const uint8_t PIN_PWMB       = 6;
const uint8_t PIN_AIN1       = 7;
const uint8_t PIN_AIN2       = 8;
const uint8_t PIN_BIN1       = 9;
const uint8_t PIN_BIN2       = 10;
const uint8_t PIN_STBY       = 11;
const uint8_t PIN_LED_STOP   = 13;

// ===================== THÔNG SỐ CẢM BIẾN & VÒNG LẶP =====================
const uint8_t  MPU_ADDR          = 0x68;
const float    ACC_LSB_PER_G     = 4096.0f;  // Dải +-8g
const float    GYRO_LSB_PER_DPS  = 65.5f;    // Dải +-500 deg/s

const uint32_t LOOP_PERIOD_MS    = 10;       // 100 Hz
const uint32_t HCSR04_PERIOD_MS  = 65;       // 65 ms
const uint32_t HCSR04_TIMEOUT_US = 30000;    // 30 ms
const float    DIST_STOP_CM      = 20.0f;
const uint8_t  PWM_RUN_LOW       = 110;

// Bộ đệm 10 mẫu x 6 kênh x 2 byte = 120 byte (tiết kiệm SRAM UNO R3)
const uint8_t  WIN_SIZE          = 10;
int16_t        imuBuf[WIN_SIZE][6];
uint8_t        imuCount          = 0;
uint8_t        imuWriteIdx       = 0;
uint8_t        treeTickCounter   = 0;

// ===================== BIẾN NGẮT HC-SR04 =====================
volatile bool     isrEchoMeasuring = false;
volatile bool     isrEchoRiseSeen  = false;
volatile bool     isrEchoReady     = false;
volatile uint32_t isrEchoStartUs   = 0;
volatile uint32_t isrEchoWidthUs   = 0;

// ===================== TRẠNG THÁI XE =====================
bool     stoppedLatch   = true;
bool     imuOk          = false;
uint8_t  imuFailCount   = 0;
uint8_t  currentPwm     = 0;
bool     brakeCmdFlag   = false;
float    lastDistCm     = 999.0f;
bool     lastEchoValid  = false;
uint32_t lastLoopMs     = 0;
uint32_t lastTrigMs     = 0;
uint32_t lastTrigUs     = 0;

ISR(PCINT1_vect) {
  uint32_t nowUs = micros();
  bool highNow = (PINC & (1 << PC1)) != 0;
  if (!isrEchoMeasuring) return;

  if (highNow && !isrEchoRiseSeen) {
    isrEchoStartUs = nowUs;
    isrEchoRiseSeen = true;
  } else if (!highNow && isrEchoRiseSeen) {
    isrEchoWidthUs = nowUs - isrEchoStartUs;
    isrEchoReady = true;
    isrEchoMeasuring = false;
  }
}

static void setupEchoInterrupt() {
  PCICR  |= (1 << PCIE1);
  PCMSK1 |= (1 << PCINT9);
}

static void triggerHCSR04(uint32_t nowMs) {
  noInterrupts();
  isrEchoMeasuring = true;
  isrEchoRiseSeen  = false;
  isrEchoReady     = false;
  interrupts();

  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  lastTrigMs = nowMs;
  lastTrigUs = micros();
}

static bool initMPU6050() {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B); // PWR_MGMT_1
  Wire.write(0x00); // Đánh thức chip
  if (Wire.endTransmission() != 0) return false;

  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x1C); // ACCEL_CONFIG
  Wire.write(0x10); // +-8g
  if (Wire.endTransmission() != 0) return false;

  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x1B); // GYRO_CONFIG
  Wire.write(0x08); // +-500 dps
  if (Wire.endTransmission() != 0) return false;

  return true;
}

static bool readMPU6050Raw(int16_t out[6]) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x3B); // ACCEL_XOUT_H
  if (Wire.endTransmission(false) != 0) return false;

  uint8_t n = Wire.requestFrom((uint8_t)MPU_ADDR, (uint8_t)14, (uint8_t)true);
  if (n < 14) return false;

  int16_t ax = (int16_t)((Wire.read() << 8) | Wire.read());
  int16_t ay = (int16_t)((Wire.read() << 8) | Wire.read());
  int16_t az = (int16_t)((Wire.read() << 8) | Wire.read());
  Wire.read(); Wire.read(); // Bỏ qua nhiệt độ
  int16_t gx = (int16_t)((Wire.read() << 8) | Wire.read());
  int16_t gy = (int16_t)((Wire.read() << 8) | Wire.read());
  int16_t gz = (int16_t)((Wire.read() << 8) | Wire.read());

  out[0] = ax; out[1] = ay; out[2] = az;
  out[3] = gx; out[4] = gy; out[5] = gz;
  return true;
}

static void motorForward(uint8_t pwm) {
  digitalWrite(PIN_STBY, HIGH);
  digitalWrite(PIN_AIN1, HIGH); digitalWrite(PIN_AIN2, LOW);
  digitalWrite(PIN_BIN1, HIGH); digitalWrite(PIN_BIN2, LOW);
  analogWrite(PIN_PWMA, pwm);
  analogWrite(PIN_PWMB, pwm);
  currentPwm = pwm;
  brakeCmdFlag = false;
}

static void motorShortBrake() {
  digitalWrite(PIN_AIN1, HIGH); digitalWrite(PIN_AIN2, HIGH);
  digitalWrite(PIN_BIN1, HIGH); digitalWrite(PIN_BIN2, HIGH);
  analogWrite(PIN_PWMA, 255);
  analogWrite(PIN_PWMB, 255);
  currentPwm = 0;
  brakeCmdFlag = true;
}

static void latchStop(const char* reason) {
  motorShortBrake();
  stoppedLatch = true;
  digitalWrite(PIN_LED_STOP, HIGH);
  if (FIRMWARE_MODE_DEMO) {
    Serial.print(F("# STOP: "));
    Serial.println(reason);
  }
}

void setup() {
  pinMode(PIN_STBY, OUTPUT);
  digitalWrite(PIN_STBY, LOW); // Giữ STBY LOW lúc khởi động

  pinMode(PIN_PWMA, OUTPUT); pinMode(PIN_PWMB, OUTPUT);
  pinMode(PIN_AIN1, OUTPUT); pinMode(PIN_AIN2, OUTPUT);
  pinMode(PIN_BIN1, OUTPUT); pinMode(PIN_BIN2, OUTPUT);

  pinMode(PIN_TRIG, OUTPUT); digitalWrite(PIN_TRIG, LOW);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_BUMPER, INPUT_PULLUP);
  pinMode(PIN_BTN_RESUME, INPUT_PULLUP);
  pinMode(PIN_LED_STOP, OUTPUT);
  digitalWrite(PIN_LED_STOP, HIGH);

  setupEchoInterrupt();
  Wire.begin();
  Wire.setClock(400000UL);
  imuOk = initMPU6050();

  Serial.begin(115200);
  if (!imuOk) {
    Serial.println(F("# ERROR: MPU6050 init failed! STBY=LOW"));
  } else if (!FIRMWARE_MODE_DEMO) {
    Serial.println(F("t_ms,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,pwm,bumper,brake_cmd"));
  } else {
    Serial.println(F("# DEMO MODE READY (nhan D4 de chay)"));
  }

  lastLoopMs = millis();
  lastTrigMs = lastLoopMs;
}

void loop() {
  uint32_t nowMs = millis();

  if ((nowMs - lastTrigMs) >= HCSR04_PERIOD_MS) {
    triggerHCSR04(nowMs);
  }

  bool measuring = false, ready = false;
  uint32_t widthUs = 0;
  noInterrupts();
  measuring = isrEchoMeasuring;
  ready = isrEchoReady;
  widthUs = isrEchoWidthUs;
  if (ready) isrEchoReady = false;
  interrupts();

  if (ready) {
    float d = (float)widthUs / 58.0f;
    if (d >= 2.0f && d <= 400.0f) {
      lastDistCm = d;
      lastEchoValid = true;
    } else {
      lastEchoValid = false;
    }
  } else if (measuring && ((uint32_t)(micros() - lastTrigUs) >= HCSR04_TIMEOUT_US)) {
    noInterrupts();
    isrEchoMeasuring = false;
    isrEchoRiseSeen = false;
    interrupts();
    lastEchoValid = false;
  }

  if ((nowMs - lastLoopMs) < LOOP_PERIOD_MS) return;
  lastLoopMs += LOOP_PERIOD_MS;
  if ((nowMs - lastLoopMs) >= LOOP_PERIOD_MS) lastLoopMs = nowMs;

  if (!imuOk) {
    digitalWrite(PIN_STBY, LOW);
    return;
  }

  int16_t raw[6];
  if (!readMPU6050Raw(raw)) {
    imuFailCount++;
    if (FIRMWARE_MODE_DEMO && imuFailCount >= 5) {
      digitalWrite(PIN_STBY, LOW);
      imuOk = false;
      Serial.println(F("# ERROR: MPU6050 mat mau lien tiep -> STBY=LOW"));
    }
    return;
  }
  imuFailCount = 0;

  // Đẩy mẫu vào bộ đệm vòng 10 mẫu
  for (uint8_t k = 0; k < 6; ++k) {
    imuBuf[imuWriteIdx][k] = raw[k];
  }
  imuWriteIdx = (imuWriteIdx + 1) % WIN_SIZE;
  if (imuCount < WIN_SIZE) imuCount++;

  uint8_t bumperPressed = (digitalRead(PIN_BUMPER) == LOW) ? 1 : 0;
  uint8_t resumePressed = (digitalRead(PIN_BTN_RESUME) == LOW) ? 1 : 0;

  // Xử lý nút chạy lại (chỉ mở chốt khi cản đã nhả và hết vật cản phía trước)
  if (stoppedLatch && resumePressed && !bumperPressed) {
    if (!FIRMWARE_MODE_DEMO || !lastEchoValid || (lastDistCm > DIST_STOP_CM)) {
      stoppedLatch = false;
      digitalWrite(PIN_LED_STOP, LOW);
      motorForward(PWM_RUN_LOW);
    }
  }

  if (FIRMWARE_MODE_DEMO && !stoppedLatch) {
    if (lastEchoValid && (lastDistCm <= DIST_STOP_CM)) {
      latchStop("HCSR04<=20cm");
    } else if (imuCount == WIN_SIZE) {
      treeTickCounter++;
      if (treeTickCounter >= 2) { // Đánh giá cây mỗi 20 ms
        treeTickCounter = 0;
        ImuFeatures feat = extract_imu_features(imuBuf, WIN_SIZE, ACC_LSB_PER_G, GYRO_LSB_PER_DPS);
        if (predict_collision(feat) == 1) {
          latchStop("DECISION_TREE");
        }
      }
    }
  }

  if (!FIRMWARE_MODE_DEMO) {
    Serial.print(nowMs); Serial.print(',');
    Serial.print((float)raw[0] / ACC_LSB_PER_G, 4); Serial.print(',');
    Serial.print((float)raw[1] / ACC_LSB_PER_G, 4); Serial.print(',');
    Serial.print((float)raw[2] / ACC_LSB_PER_G, 4); Serial.print(',');
    Serial.print((float)raw[3] / GYRO_LSB_PER_DPS, 2); Serial.print(',');
    Serial.print((float)raw[4] / GYRO_LSB_PER_DPS, 2); Serial.print(',');
    Serial.print((float)raw[5] / GYRO_LSB_PER_DPS, 2); Serial.print(',');
    Serial.print(currentPwm); Serial.print(',');
    Serial.print(bumperPressed); Serial.print(',');
    Serial.println(brakeCmdFlag ? 1 : 0);
  }
}
