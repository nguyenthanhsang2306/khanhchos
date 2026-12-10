/*
 * Sketch test độc lập cảm biến âm thanh CU212906 trên Arduino UNO R3
 * (Chưa cần nối màn hình TFT ST7789 — an toàn để dùng LED_BUILTIN trên D13)
 *
 * Đấu dây:
 *   VCC / + -> 5V (hoặc 3.3V nếu module yêu cầu)
 *   GND / G -> GND
 *   AO      -> A0 (nếu module có 4 chân; bỏ qua nếu module chỉ có 3 chân DO)
 *   DO / OUT-> D2
 *
 * Mở Serial Monitor hoặc Serial Plotter ở tốc độ 115200 baud.
 * Lệnh Serial:
 *   h : Hiện hướng dẫn và đấu chân
 *   p : Đổi chế độ xuất Serial Monitor <-> Serial Plotter
 *   i : Đảo cực kích DO (Active-HIGH <-> Active-LOW)
 *   r : Đặt lại giá trị Peak và số lần kích (TRIG)
 */

const uint8_t PIN_SOUND_AO = A0;
const uint8_t PIN_SOUND_DO = 2;

const unsigned long SAMPLE_WINDOW_MS = 50UL;

bool doActiveLow = false;       // false: kích mức HIGH, true: kích mức LOW
bool plotterMode = false;       // false: văn bản dễ đọc, true: Serial Plotter

uint16_t peakP2P = 0;
uint32_t triggerCount = 0;
bool prevWindowTriggered = false;

static bool readDigitalTriggered() {
  int raw = digitalRead(PIN_SOUND_DO);
  return doActiveLow ? (raw == LOW) : (raw == HIGH);
}

static void printHelp() {
  Serial.println(F("=== Test Cam Bien Am Thanh CU212906 (115200 baud) ==="));
  Serial.println(F("Dau day: VCC->5V | GND->GND | AO->A0 | DO->D2"));
  Serial.println(F("Lenh: [h] Tro giup | [p] Doi Plotter | [i] Dao cuc DO | [r] Reset Peak/Trig"));
  Serial.print(F("Trang thai DO: "));
  Serial.println(doActiveLow ? F("Active-LOW") : F("Active-HIGH"));
}

static void handleSerialCommands() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == '\n' || cmd == '\r' || cmd == ' ') {
      continue;
    }

    switch (cmd) {
      case 'h':
      case 'H':
        printHelp();
        break;

      case 'p':
      case 'P':
        plotterMode = !plotterMode;
        Serial.print(F("# Che do xuat: "));
        Serial.println(plotterMode ? F("Serial Plotter") : F("Serial Monitor"));
        break;

      case 'i':
      case 'I':
        doActiveLow = !doActiveLow;
        prevWindowTriggered = false;
        Serial.print(F("# Cuc kich DO: "));
        Serial.println(doActiveLow ? F("Active-LOW") : F("Active-HIGH"));
        break;

      case 'r':
      case 'R':
        peakP2P = 0;
        triggerCount = 0;
        prevWindowTriggered = false;
        Serial.println(F("# Da dat lai Peak va Trigger count"));
        break;

      default:
        break;
    }
  }
}

void setup() {
  pinMode(PIN_SOUND_DO, INPUT);
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  Serial.begin(115200);
  printHelp();
}

void loop() {
  handleSerialCommands();

  unsigned long startMs = millis();
  uint16_t minVal = 1023;
  uint16_t maxVal = 0;
  uint32_t sumVal = 0;
  uint16_t sampleCount = 0;
  uint16_t lastRaw = 0;
  bool doTriggered = false;

  // Lấy mẫu liên tục trong 50 ms để bắt kịp xung vỗ tay ngắn
  while ((unsigned long)(millis() - startMs) < SAMPLE_WINDOW_MS) {
    uint16_t val = (uint16_t)analogRead(PIN_SOUND_AO);
    if (val < minVal) {
      minVal = val;
    }
    if (val > maxVal) {
      maxVal = val;
    }
    sumVal += val;
    sampleCount++;
    lastRaw = val;

    if (readDigitalTriggered()) {
      doTriggered = true;
    }
  }

  uint16_t p2p = (sampleCount > 0 && maxVal >= minVal) ? (maxVal - minVal) : 0;
  uint16_t avgVal = (sampleCount > 0) ? (uint16_t)(sumVal / sampleCount) : 0;

  if (p2p > peakP2P) {
    peakP2P = p2p;
  }

  if (doTriggered && !prevWindowTriggered) {
    triggerCount++;
  }
  prevWindowTriggered = doTriggered;

  digitalWrite(LED_BUILTIN, doTriggered ? HIGH : LOW);

  if (plotterMode) {
    Serial.print(F("ao_p2p:"));
    Serial.print(p2p);
    Serial.print(F(" ao_raw:"));
    Serial.print(lastRaw);
    Serial.print(F(" do_trig:"));
    Serial.println(doTriggered ? 100 : 0);
  } else {
    Serial.print(F("AO_raw: "));
    Serial.print(lastRaw);
    Serial.print(F(" | avg: "));
    Serial.print(avgVal);
    Serial.print(F(" | p2p: "));
    Serial.print(p2p);
    Serial.print(F(" (peak: "));
    Serial.print(peakP2P);
    Serial.print(F(") | DO: "));
    Serial.print(doTriggered ? F("KICH") : F("YEN "));
    Serial.print(F(" | TRIG: "));
    Serial.println(triggerCount);
  }
}
