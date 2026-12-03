// TEST 5 - pump through a logic-level N-MOSFET on D8
// The pump is OFF at start. Press the button (D7) or send 'g': 5 cycles of 500 ms ON / 3 s OFF.
// Press again or send 's' to stop immediately.
const uint8_t PIN_PUMP = 8, BUTTON = 7;
bool running = false, on = false;
uint8_t cycles = 0;
unsigned long t = 0;

void pump(bool v) { on = v; digitalWrite(PIN_PUMP, v ? HIGH : LOW); Serial.println(v ? F("PUMP ON") : F("PUMP OFF")); }

void setup() {
  digitalWrite(PIN_PUMP, LOW);
  pinMode(PIN_PUMP, OUTPUT);
  pinMode(BUTTON, INPUT_PULLUP);
  Serial.begin(115200);
  Serial.println(F("TEST 5: pump is OFF. Button or 'g' to start. Nozzle into a container!"));
}

void loop() {
  static bool lastB = HIGH; static unsigned long bt = 0;
  char c = Serial.read();
  bool b = digitalRead(BUTTON), pressed = false;
  if (b != lastB && millis() - bt > 50) { bt = millis(); lastB = b; pressed = (b == LOW); }

  if (running && (pressed || c == 's')) { running = false; pump(false); Serial.println(F("STOPPED")); return; }
  if (!running && (pressed || c == 'g')) { running = true; cycles = 1; t = millis(); pump(true); return; }
  if (!running) return;
  if (on && millis() - t >= 500) { t = millis(); pump(false); }
  else if (!on && millis() - t >= 3000) {
    if (cycles >= 5) { running = false; Serial.println(F("DONE")); return; }
    cycles++; t = millis(); pump(true);
  }
}
