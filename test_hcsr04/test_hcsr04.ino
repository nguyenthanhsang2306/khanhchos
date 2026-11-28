/*
 * Sketch test nhanh cảm biến siêu âm HC-SR04 trên Arduino UNO R3
 * Đấu dây:
 *   VCC  -> 5V
 *   GND  -> GND
 *   TRIG -> A0
 *   ECHO -> A1
 * Mở Serial Monitor ở tốc độ 115200 baud để xem khoảng cách.
 */

const uint8_t PIN_TRIG = A0;
const uint8_t PIN_ECHO = A1;

void setup() {
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(LED_BUILTIN, OUTPUT);

  digitalWrite(PIN_TRIG, LOW);
  digitalWrite(LED_BUILTIN, LOW);

  Serial.begin(115200);
  Serial.println(F("=== Test do khoang cach HC-SR04 (115200 baud) ==="));
}

void loop() {
  // Phát xung kích 10 us trên chân TRIG
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  // Đo độ rộng xung HIGH trên chân ECHO (timeout 30 ms)
  unsigned long durationUs = pulseIn(PIN_ECHO, HIGH, 30000UL);
  float distCm = (float)durationUs / 58.0f;

  if (durationUs == 0 || distCm < 2.0f || distCm > 400.0f) {
    digitalWrite(LED_BUILTIN, LOW);
    Serial.println(F("Khong nhan duoc Echo (kiem tra day / ngoai tam do)"));
  } else {
    digitalWrite(LED_BUILTIN, (distCm <= 20.0f) ? HIGH : LOW);
    Serial.print(F("Khoang cach: "));
    Serial.print(distCm, 1);
    Serial.println(F(" cm"));
  }

  delay(100);
}
