// TEST 1 - five digital line sensors  (Serial Monitor 115200)
const uint8_t PIN_LINE[5] = {A5, A4, A3, A2, A1};   // S1 (left) = A5 ... S5 (right) = A1 : sensor bar mounted reversed
const uint8_t LINE_DETECT_LEVEL = HIGH;             // change to LOW if your module is inverted

void setup() {
  Serial.begin(115200);
  for (uint8_t i = 0; i < 5; i++) pinMode(PIN_LINE[i], INPUT);
  pinMode(8, OUTPUT); digitalWrite(8, LOW);          // keep pump OFF
  Serial.println(F("TEST 1: line sensors. RAW = pin level, SEE = 1 means line detected"));
}

void loop() {
  static unsigned long last = 0;
  if (millis() - last < 250) return;
  last = millis();
  int sum = 0, count = 0;
  Serial.print(F("RAW:"));
  for (uint8_t i = 0; i < 5; i++) Serial.print(digitalRead(PIN_LINE[i]) == HIGH ? F(" H") : F(" L"));
  Serial.print(F("  SEE S1-S5:"));
  for (uint8_t i = 0; i < 5; i++) {
    bool see = digitalRead(PIN_LINE[i]) == LINE_DETECT_LEVEL;
    Serial.print(see ? F(" 1") : F(" 0"));
    if (see) { sum += (int)i - 2; count++; }
  }
  if (count == 0) Serial.println(F("  -> NO LINE"));
  else if (count >= 4) Serial.println(F("  -> CROSS LINE"));
  else {
    float pos = (float)sum / count;
    Serial.print(F("  -> position ")); Serial.print(pos, 2);
    Serial.println(pos > 0 ? F(" (line is RIGHT)") : pos < 0 ? F(" (line is LEFT)") : F(" (CENTRE)"));
  }
}
