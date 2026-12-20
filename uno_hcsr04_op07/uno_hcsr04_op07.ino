/*
 * Arduino UNO R3 + HC-SR04 + 2x OP07CP (nguon 2S 18650 ~6.4-8.4V)
 * Do an mon Cam bien & Xu ly tin hieu:
 *   1. Do khoang cach bang HC-SR04 (TRIG=A0, ECHO=A1), phat hien loi mat Echo.
 *   2. Hieu chuan tuyen tinh (CAL_A, CAL_B) va chay song song 3 duong loc so:
 *      Raw, Median 5 mau (khu nhieu gai), EMA alpha=0.30 (lam muot).
 *   3. Xuat PWM theo khoang cach ra D5 (0..50 cm -> PWM 135..185 ~2.66V..3.63V)
 *      va nguong tham chieu 20 cm ra D6 (PWM 155 ~3.05V), nam gon trong vung
 *      tuyen tinh OP07CP va giu |V_dist - V_ref| <= 0.59V de giam nguy co dan diode bao ve.
 *   4. Doc OP07CP #1 (A2) va OP07CP #2 (A3) QUA CAU CHIA DOI 10k + 10k sau 100 ms
 *      (1 hang so thoi gian tau RC, dat ~63.2% dap ung buoc); chon che do D13:
 *      SW (phan mem) hoac HW_OPAMP (phan cung A3) voi hysteresis phan mem.
 *   5. Ho tro do dap ung buoc RC (lenh 's') va xuat CSV/Plotter o 115200 baud.
 */

// --- So do chan (dong bo voi HUONG_DAN_DAU_NOI.md) ---
const uint8_t PIN_TRIG      = A0;
const uint8_t PIN_ECHO      = A1;
const uint8_t PIN_OP1_BUF   = A2;  // Qua cau chia doi 10k + 10k tu chan 6 OP07CP #1
const uint8_t PIN_OP2_CMP   = A3;  // Qua cau chia doi 10k + 10k tu chan 6 OP07CP #2
const uint8_t PIN_RESET_BTN = 4;   // D4: nut nhan reset bo loc/chot (INPUT_PULLUP)
const uint8_t PIN_PWM_DIST  = 5;   // D5 -> loc RC -> IN+ (chan 3) OP07CP #1
const uint8_t PIN_PWM_REF   = 6;   // D6 -> loc RC -> IN+ (chan 3) OP07CP #2

// --- He so cau chia ap (10k + 10k => nhan 2.0 de quy doi ve dien ap OUT that) ---
const float DIVIDER_OP1 = 2.0f;
const float DIVIDER_OP2 = 2.0f;

// --- Gioi han do & dai PWM an toan cho OP07CP nguon 2S 18650 (6.4-8.4V) ---
const float   DIST_MIN_CM     = 2.0f;
const float   DIST_MAX_CM     = 400.0f;
const float   DIST_MAP_MAX_CM = 50.0f;

const uint8_t PWM_MIN_SAFE = 135;  // ~2.66V tai 0 cm
const uint8_t PWM_MAX_SAFE = 185;  // ~3.63V tai 50 cm
const uint8_t PWM_REF_20CM = 155;  // ~3.05V tai 20 cm

// --- He so hieu chuan tuyen tinh (giu 1.0/0.0 khi thu du lieu de tranh hieu chuan kep) ---
const float CAL_A = 1.000f;
const float CAL_B = 0.000f;

// --- Nguong canh bao co tre hysteresis phan mem ---
const float SW_ALARM_ON_CM  = 20.0f;  // Bat canh bao khi <= 20 cm
const float SW_ALARM_OFF_CM = 22.0f;  // Tat canh bao khi >= 22 cm
const float HW_ALARM_ON_V   = 3.60f;  // Hysteresis mem tren OUT OP2: >= 3.60V (tai chan A3 >= 1.80V)
const float HW_ALARM_OFF_V  = 2.80f;  // Hysteresis mem tren OUT OP2: <= 2.80V (tai chan A3 <= 1.40V)

// --- Tham so loc so & chu ky lay mau ---
const uint8_t       MED_WIN          = 5;
const float         EMA_ALPHA        = 0.30f;
const uint8_t       FAULT_MISS_LIMIT = 3;
const unsigned long SAMPLE_PERIOD_MS = 100UL;
const unsigned long FAULT_BLINK_MS   = 200UL;
const unsigned long BTN_DEBOUNCE_MS  = 50UL;

enum ControlMode {
  MODE_SW = 0,
  MODE_HW_OPAMP = 1
};

enum OutputFormat {
  FMT_READABLE = 0,
  FMT_CSV      = 1,
  FMT_PLOTTER  = 2
};

// --- Trang thai he thong ---
ControlMode  controlMode  = MODE_SW;
OutputFormat outputFormat = FMT_READABLE;

uint8_t appliedPwmDist = PWM_MAX_SAFE;
bool    swAlarm        = false;
bool    hwAlarm        = false;
bool    sensorFault    = false;
uint8_t missCount      = 0;

// --- Bo dem bo loc so ---
float   medBuf[MED_WIN];
uint8_t medCount = 0;
uint8_t medIdx   = 0;
bool    emaInit  = false;
float   distEma  = 0.0f;

// --- Dinh thoi non-blocking ---
unsigned long lastSampleMs = 0;
unsigned long lastBlinkMs  = 0;
bool          blinkState   = false;

// --- Chong doi nut nhan D4 ---
bool          btnLastRead    = HIGH;
bool          btnStableState = HIGH;
unsigned long btnLastEdgeMs  = 0;

static float pwmToTargetVolts(uint8_t pwm) {
  if (pwm == 0) {
    return 0.0f;
  }
  return (5.0f * (float)(pwm + 1)) / 256.0f;
}

static uint8_t distanceToSafePwm(float distCm) {
  float clamped = distCm;
  if (clamped < 0.0f) {
    clamped = 0.0f;
  } else if (clamped > DIST_MAP_MAX_CM) {
    clamped = DIST_MAP_MAX_CM;
  }
  float pwmF = (float)PWM_MIN_SAFE +
               (clamped / DIST_MAP_MAX_CM) * (float)(PWM_MAX_SAFE - PWM_MIN_SAFE);
  return (uint8_t)(pwmF + 0.5f);
}

static float readPinVoltage(uint8_t pin) {
  return ((float)analogRead(pin) * 5.0f) / 1023.0f;
}

static float computeMedian(const float* buf, uint8_t count) {
  if (count == 0) {
    return 0.0f;
  }
  float tmp[MED_WIN];
  for (uint8_t i = 0; i < count; i++) {
    tmp[i] = buf[i];
  }
  for (uint8_t i = 1; i < count; i++) {
    float key = tmp[i];
    int8_t j = (int8_t)i - 1;
    while (j >= 0 && tmp[j] > key) {
      tmp[j + 1] = tmp[j];
      j--;
    }
    tmp[j + 1] = key;
  }
  if (count & 1U) {
    return tmp[count / 2U];
  }
  return 0.5f * (tmp[count / 2U - 1U] + tmp[count / 2U]);
}

static void resetFiltersAndAlarms() {
  medCount    = 0;
  medIdx      = 0;
  emaInit     = false;
  distEma     = 0.0f;
  swAlarm     = false;
  hwAlarm     = false;
  sensorFault = false;
  missCount   = 0;
  digitalWrite(LED_BUILTIN, LOW);
}

static void printCsvHeader() {
  Serial.println(F("t_ms,raw_cm,med_cm,ema_cm,v_target_V,v_op1_V,v_op2_V,sw_alarm,hw_alarm,valid,mode"));
}

static void printHelp() {
  Serial.println(F("=== HC-SR04 + 2x OP07CP (2S 18650, cau chia 1:2 tai A2/A3, 115200 baud) ==="));
  Serial.println(F("Chan: TRIG=A0, ECHO=A1 | D5=PWM_KC(135..185), D6=PWM_REF(155), D4=Reset"));
  Serial.println(F("Lenh Serial:"));
  Serial.println(F("  h : Hien huong dan & tieu de CSV"));
  Serial.println(F("  m : Chuyen che do dieu khien D13: SW <-> HW_OPAMP"));
  Serial.println(F("  c : Chuyen sang dinh dang CSV (luu log ve may tinh)"));
  Serial.println(F("  p : Chuyen sang Arduino Serial Plotter"));
  Serial.println(F("  t : Chuyen ve dinh dang van ban de doc (mac dinh)"));
  Serial.println(F("  s : Do dap ung buoc RC (PWM 135 -> 185, moi 10 ms trong 600 ms)"));
  Serial.println(F("  r : Reset bo loc so, co loi va chot canh bao"));
  Serial.print(F("Tieu de CSV: "));
  printCsvHeader();
}

static void updateStatusLed(unsigned long nowMs) {
  if (sensorFault) {
    if ((unsigned long)(nowMs - lastBlinkMs) >= FAULT_BLINK_MS) {
      lastBlinkMs = nowMs;
      blinkState = !blinkState;
      digitalWrite(LED_BUILTIN, blinkState ? HIGH : LOW);
    }
    return;
  }
  bool activeAlarm = (controlMode == MODE_HW_OPAMP) ? hwAlarm : swAlarm;
  digitalWrite(LED_BUILTIN, activeAlarm ? HIGH : LOW);
}

static void runStepResponseTest() {
  Serial.println(F("# STEP_TEST: Dat D5=135, doi on dinh 600 ms..."));
  analogWrite(PIN_PWM_DIST, PWM_MIN_SAFE);
  delay(600);

  Serial.println(F("# STEP_START"));
  Serial.println(F("t_ms,v_target_V,v_op1_V,v_op2_V"));

  unsigned long tStartUs = micros();
  // 5 diem nen (t = -50..-10 ms) truoc khi nhay bac o t = 0, roi 61 diem (t = 0..600 ms)
  for (int16_t stepIdx = -5; stepIdx <= 60; stepIdx++) {
    int16_t tMs = stepIdx * 10;
    unsigned long targetUs = tStartUs + (unsigned long)(stepIdx + 5) * 10000UL;
    while ((long)(micros() - targetUs) < 0L) {
      // Cho den dung moc thoi gian 10 ms
    }

    uint8_t stepPwm = PWM_MIN_SAFE;
    if (stepIdx >= 0) {
      stepPwm = PWM_MAX_SAFE;
      if (stepIdx == 0) {
        analogWrite(PIN_PWM_DIST, PWM_MAX_SAFE);
      }
    }

    float vTarget = pwmToTargetVolts(stepPwm);
    float vOp1    = readPinVoltage(PIN_OP1_BUF) * DIVIDER_OP1;
    float vOp2    = readPinVoltage(PIN_OP2_CMP) * DIVIDER_OP2;

    Serial.print(tMs);
    Serial.print(',');
    Serial.print(vTarget, 3);
    Serial.print(',');
    Serial.print(vOp1, 3);
    Serial.print(',');
    Serial.println(vOp2, 3);
  }

  Serial.println(F("# STEP_END"));

  // Khoi phuc PWM theo khoang cach truoc do va cho RC on dinh lai
  analogWrite(PIN_PWM_DIST, appliedPwmDist);
  delay(150);
  lastSampleMs = millis();
}

static void handleSerial() {
  while (Serial.available() > 0) {
    char cmd = (char)Serial.read();
    if (cmd == '\r' || cmd == '\n' || cmd == ' ') {
      continue;
    }

    switch (cmd) {
      case 'h':
      case 'H':
        printHelp();
        break;

      case 'm':
      case 'M':
        controlMode = (controlMode == MODE_SW) ? MODE_HW_OPAMP : MODE_SW;
        Serial.print(F("# MODE="));
        Serial.println((controlMode == MODE_HW_OPAMP) ? F("HW_OPAMP") : F("SW"));
        updateStatusLed(millis());
        break;

      case 'c':
      case 'C':
        outputFormat = FMT_CSV;
        Serial.println(F("# FORMAT=CSV"));
        printCsvHeader();
        break;

      case 'p':
      case 'P':
        outputFormat = FMT_PLOTTER;
        Serial.println(F("# FORMAT=PLOTTER"));
        break;

      case 't':
      case 'T':
        outputFormat = FMT_READABLE;
        Serial.println(F("# FORMAT=READABLE"));
        break;

      case 's':
      case 'S':
        runStepResponseTest();
        break;

      case 'r':
      case 'R':
        resetFiltersAndAlarms();
        Serial.println(F("# RESET_OK"));
        break;

      default:
        break;
    }
  }
}

static void handleResetButton(unsigned long nowMs) {
  bool rawRead = digitalRead(PIN_RESET_BTN);
  if (rawRead != btnLastRead) {
    btnLastRead = rawRead;
    btnLastEdgeMs = nowMs;
  }
  if ((unsigned long)(nowMs - btnLastEdgeMs) >= BTN_DEBOUNCE_MS && rawRead != btnStableState) {
    btnStableState = rawRead;
    if (btnStableState == LOW) {
      resetFiltersAndAlarms();
      Serial.println(F("# BTN_D4_RESET"));
    }
  }
}

static void printSample(unsigned long nowMs,
                        bool valid,
                        float distRaw,
                        float distMed,
                        float distEmaVal,
                        float vTargetApplied,
                        float vOp1,
                        float vOp2) {
  if (outputFormat == FMT_CSV) {
    Serial.print(nowMs);
    Serial.print(',');
    if (valid) {
      Serial.print(distRaw, 2);
      Serial.print(',');
      Serial.print(distMed, 2);
      Serial.print(',');
      Serial.print(distEmaVal, 2);
    } else {
      Serial.print(F("-1.0,-1.0,-1.0"));
    }
    Serial.print(',');
    Serial.print(vTargetApplied, 3);
    Serial.print(',');
    Serial.print(vOp1, 3);
    Serial.print(',');
    Serial.print(vOp2, 3);
    Serial.print(',');
    Serial.print(swAlarm ? 1 : 0);
    Serial.print(',');
    Serial.print(hwAlarm ? 1 : 0);
    Serial.print(',');
    Serial.print(valid ? 1 : 0);
    Serial.print(',');
    Serial.println((controlMode == MODE_HW_OPAMP) ? F("HW_OPAMP") : F("SW"));
    return;
  }

  if (outputFormat == FMT_PLOTTER) {
    Serial.print(F("raw:"));
    Serial.print(valid ? distRaw : -1.0f, 2);
    Serial.print(F(" med:"));
    Serial.print(valid ? distMed : -1.0f, 2);
    Serial.print(F(" ema:"));
    Serial.print(valid ? distEmaVal : -1.0f, 2);
    Serial.print(F(" v_op1:"));
    Serial.print(vOp1, 2);
    Serial.print(F(" v_op2:"));
    Serial.println(vOp2, 2);
    return;
  }

  // FMT_READABLE
  Serial.print(F("KC: "));
  if (valid) {
    Serial.print(distRaw, 1);
    Serial.print(F(" | Med: "));
    Serial.print(distMed, 1);
    Serial.print(F(" | EMA: "));
    Serial.print(distEmaVal, 1);
    Serial.print(F(" cm"));
  } else {
    Serial.print(F("--- | Med: --- | EMA: --- cm"));
  }

  Serial.print(F(" || D5: "));
  Serial.print(vTargetApplied, 2);
  Serial.print(F("V | OP1: "));
  Serial.print(vOp1, 2);
  Serial.print(F("V | OP2: "));
  Serial.print(vOp2, 2);
  Serial.print(F("V | "));
  Serial.print((controlMode == MODE_HW_OPAMP) ? F("[HW] ") : F("[SW] "));

  if (sensorFault) {
    Serial.println(F("LOI_CAM_BIEN"));
  } else if (!valid) {
    Serial.println(F("MAT_ECHO"));
  } else {
    bool activeAlarm = (controlMode == MODE_HW_OPAMP) ? hwAlarm : swAlarm;
    Serial.println(activeAlarm ? F("CANH_BAO") : F("AN_TOAN"));
  }
}

void setup() {
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_RESET_BTN, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);

  pinMode(PIN_PWM_DIST, OUTPUT);
  pinMode(PIN_PWM_REF, OUTPUT);

  digitalWrite(PIN_TRIG, LOW);
  digitalWrite(LED_BUILTIN, LOW);
  analogWrite(PIN_PWM_DIST, appliedPwmDist);
  analogWrite(PIN_PWM_REF, PWM_REF_20CM);

  Serial.begin(115200);
  printHelp();

  // Cho mach loc RC on dinh truoc lan doc ADC dau tien
  delay(150);
  lastSampleMs = millis();
  lastBlinkMs  = lastSampleMs;
}

void loop() {
  handleSerial();
  unsigned long nowMs = millis();
  handleResetButton(nowMs);
  updateStatusLed(nowMs);

  if ((unsigned long)(nowMs - lastSampleMs) < SAMPLE_PERIOD_MS) {
    return;
  }
  lastSampleMs = nowMs;

  // 1. Doc A2/A3 TRUOC khi cap nhat PWM moi (sau ~100 ms ≈ 1 tau RC tu chu ky truoc)
  float vTargetApplied = pwmToTargetVolts(appliedPwmDist);
  float vOp1           = readPinVoltage(PIN_OP1_BUF) * DIVIDER_OP1;
  float vOp2           = readPinVoltage(PIN_OP2_CMP) * DIVIDER_OP2;

  // 2. Cap nhat canh bao phan cung OP07CP #2 co tre hysteresis
  if (vOp2 >= HW_ALARM_ON_V) {
    hwAlarm = true;
  } else if (vOp2 <= HW_ALARM_OFF_V) {
    hwAlarm = false;
  }

  // 3. Kich HC-SR04 va do do rong xung ECHO
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long durationUs = pulseIn(PIN_ECHO, HIGH, 30000UL);
  float distRaw = (float)durationUs / 58.0f;
  bool valid = (durationUs > 0) && (distRaw >= DIST_MIN_CM) && (distRaw <= DIST_MAX_CM);

  float distCal = -1.0f;
  float distMed = -1.0f;
  uint8_t nextPwm = appliedPwmDist;

  // 4. Xu ly chuoi loc so va tinh PWM cho chu ky tiep theo
  if (valid) {
    missCount   = 0;
    sensorFault = false;

    distCal = CAL_A * distRaw + CAL_B;

    medBuf[medIdx] = distCal;
    medIdx = (medIdx + 1U) % MED_WIN;
    if (medCount < MED_WIN) {
      medCount++;
    }
    distMed = computeMedian(medBuf, medCount);

    if (!emaInit) {
      distEma = distCal;
      emaInit = true;
    } else {
      distEma = EMA_ALPHA * distCal + (1.0f - EMA_ALPHA) * distEma;
    }

    if (distMed <= SW_ALARM_ON_CM) {
      swAlarm = true;
    } else if (distMed >= SW_ALARM_OFF_CM) {
      swAlarm = false;
    }

    nextPwm = distanceToSafePwm(distCal);
    analogWrite(PIN_PWM_DIST, nextPwm);
  } else {
    if (missCount < 255) {
      missCount++;
    }
    if (missCount >= FAULT_MISS_LIMIT) {
      sensorFault = true;
    }
  }

  // 5. In log theo distRaw va vTargetApplied (khop thoi diem voi vOp1/vOp2 vua doc)
  printSample(nowMs, valid, distRaw, distMed, distEma, vTargetApplied, vOp1, vOp2);
  appliedPwmDist = nextPwm;
  updateStatusLed(millis());
}
