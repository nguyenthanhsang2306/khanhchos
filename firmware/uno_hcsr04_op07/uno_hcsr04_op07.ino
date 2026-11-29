/*
 * Arduino UNO R3 + HC-SR04 + OP07CP (CP07CP)
 * Chức năng:
 *   1. Đo khoảng cách bằng HC-SR04 (TRIG=A0, ECHO=A1).
 *   2. Xuất PWM theo khoảng cách ra D5 (0..50 cm -> PWM 80..180 tương ứng ~1.57V..3.53V,
 *      nằm gọn trong vùng tuyến tính của OP07CP khi cấp nguồn đơn 5V).
 *   3. Xuất điện áp ngưỡng 20 cm cố định ra D6 (PWM 120 ~ 2.35V).
 *   4. Đọc lại ngõ ra OP07CP #1 (Voltage Follower) tại A2 và OP07CP #2 (Comparator) tại A3.
 *
 * Mở Serial Monitor ở tốc độ 115200 baud để xem trực quan.
 */

const uint8_t PIN_TRIG     = A0;
const uint8_t PIN_ECHO     = A1;
const uint8_t PIN_OP1_BUF  = A2;  // Ngõ ra OP07CP #1 (chân 6)
const uint8_t PIN_OP2_CMP  = A3;  // Ngõ ra OP07CP #2 (chân 6)

const uint8_t PIN_PWM_DIST = 5;   // D5 -> lọc RC -> IN+ (chân 3) của OP07CP #1
const uint8_t PIN_PWM_REF  = 6;   // D6 -> lọc RC -> IN+ (chân 3) của OP07CP #2 (~2.35V)

const float   DIST_MIN_CM     = 2.0f;
const float   DIST_MAX_CM     = 400.0f;
const float   DIST_MAP_MAX_CM = 50.0f;
const float   DIST_STOP_CM    = 20.0f;

const uint8_t PWM_MIN_SAFE = 80;   // ~1.57V tại 0 cm
const uint8_t PWM_MAX_SAFE = 180;  // ~3.53V tại 50 cm
const uint8_t PWM_REF_20CM = 120;  // ~2.35V tại 20 cm

uint8_t currentPwmDist = PWM_MAX_SAFE;

static uint8_t distanceToSafePwm(float distCm) {
  float clamped = distCm;
  if (clamped < 0.0f) {
    clamped = 0.0f;
  } else if (clamped > DIST_MAP_MAX_CM) {
    clamped = DIST_MAP_MAX_CM;
  }
  float pwmF = PWM_MIN_SAFE + (clamped / DIST_MAP_MAX_CM) * (float)(PWM_MAX_SAFE - PWM_MIN_SAFE);
  return (uint8_t)(pwmF + 0.5f);
}

void setup() {
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(LED_BUILTIN, OUTPUT);

  pinMode(PIN_PWM_DIST, OUTPUT);
  pinMode(PIN_PWM_REF, OUTPUT);

  digitalWrite(PIN_TRIG, LOW);
  digitalWrite(LED_BUILTIN, LOW);
  analogWrite(PIN_PWM_DIST, currentPwmDist);
  analogWrite(PIN_PWM_REF, PWM_REF_20CM);

  Serial.begin(115200);
  Serial.println(F("=== HC-SR04 + OP07CP (115200 baud) ==="));
  Serial.println(F("Chan: TRIG=A0, ECHO=A1 | D5=PWM_KC, D6=PWM_REF(2.35V), A2=OP1, A3=OP2"));
}

void loop() {
  // 1. Đo khoảng cách HC-SR04
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long durationUs = pulseIn(PIN_ECHO, HIGH, 30000UL);
  float distCm = (float)durationUs / 58.0f;
  bool valid = (durationUs > 0) && (distCm >= DIST_MIN_CM) && (distCm <= DIST_MAX_CM);

  if (valid) {
    currentPwmDist = distanceToSafePwm(distCm);
    analogWrite(PIN_PWM_DIST, currentPwmDist);
    digitalWrite(LED_BUILTIN, (distCm <= DIST_STOP_CM) ? HIGH : LOW);
  } else {
    digitalWrite(LED_BUILTIN, LOW);
  }

  // 2. Đọc điện áp từ 2 tầng Op-Amp OP07CP
  float vTarget = ((float)currentPwmDist * 5.0f) / 255.0f;
  float vOp1    = ((float)analogRead(PIN_OP1_BUF) * 5.0f) / 1023.0f;
  float vOp2    = ((float)analogRead(PIN_OP2_CMP) * 5.0f) / 1023.0f;

  // 3. In dễ đọc
  Serial.print(F("KC: "));
  if (valid) {
    Serial.print(distCm, 1);
    Serial.print(F(" cm"));
  } else {
    Serial.print(F("--- cm"));
  }

  Serial.print(F(" | D5(muc tieu): "));
  Serial.print(vTarget, 2);
  Serial.print(F("V | OP1(A2): "));
  Serial.print(vOp1, 2);
  Serial.print(F("V | OP2(A3): "));
  Serial.print(vOp2, 2);
  Serial.print(F("V "));

  if (vOp2 > 2.65f) {
    Serial.println(F("[CANH BAO]"));
  } else if (vOp2 < 2.35f) {
    Serial.println(F("[AN TOAN]"));
  } else {
    Serial.println(F("[VUNG CHUYEN]"));
  }

  delay(300);
}
