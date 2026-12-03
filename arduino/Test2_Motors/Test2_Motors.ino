// TEST 2 - L298N and motors. LIFT THE WHEELS OFF THE GROUND FIRST.
// Remove the ENA / ENB jumpers. Press the START button (D7 to GND) or send 'g' to run.
const uint8_t ENA = 3, IN1 = 2, IN2 = 4;      // left
const uint8_t ENB = 5, IN3 = 10, IN4 = 12;    // right
const uint8_t BUTTON = 7;
const bool INVERT_LEFT = false;               // set true if left wheel turns backwards on "forward"
const bool INVERT_RIGHT = false;

void one(uint8_t en, uint8_t a, uint8_t b, int v, bool inv) {
  if (inv) v = -v;
  v = constrain(v, -255, 255);
  digitalWrite(a, v > 0); digitalWrite(b, v < 0);
  analogWrite(en, abs(v));
}
void drive(int l, int r) { one(ENA, IN1, IN2, l, INVERT_LEFT); one(ENB, IN3, IN4, r, INVERT_RIGHT); }

bool abortRequested() { return Serial.read() == 's' || digitalRead(BUTTON) == LOW; }

bool step(const __FlashStringHelper *name, int l, int r, unsigned long ms) {
  Serial.print(name); Serial.print(F("  L=")); Serial.print(l); Serial.print(F(" R=")); Serial.println(r);
  drive(l, r);
  unsigned long t = millis();
  while (millis() - t < ms)
    if (millis() - t > 300 && abortRequested()) { drive(0, 0); Serial.println(F("STOPPED")); return false; }
  drive(0, 0); delay(700);
  return true;
}

void sequence() {
  if (!step(F("LEFT wheel forward only"), 150, 0, 1500)) return;
  if (!step(F("RIGHT wheel forward only"), 0, 150, 1500)) return;
  if (!step(F("BOTH forward"), 150, 150, 1500)) return;
  if (!step(F("BOTH backward"), -150, -150, 1500)) return;
  if (!step(F("Spin RIGHT (clockwise)"), 140, -140, 1200)) return;
  if (!step(F("Spin LEFT"), -140, 140, 1200)) return;
  if (!step(F("Curve RIGHT"), 180, 90, 1500)) return;
  if (!step(F("Curve LEFT"), 90, 180, 1500)) return;
  const int speeds[] = {60, 80, 100, 130, 160, 200, 255};
  Serial.println(F("PWM sweep: note the lowest PWM where BOTH wheels start"));
  for (uint8_t i = 0; i < 7; i++) if (!step(F("PWM"), speeds[i], speeds[i], 1200)) return;
  Serial.println(F("DONE"));
}

void setup() {
  pinMode(8, OUTPUT); digitalWrite(8, LOW);
  const uint8_t o[] = {ENA, ENB, IN1, IN2, IN3, IN4};
  for (uint8_t i = 0; i < 6; i++) { pinMode(o[i], OUTPUT); digitalWrite(o[i], LOW); }
  pinMode(BUTTON, INPUT_PULLUP);
  Serial.begin(115200);
  Serial.println(F("TEST 2: motors. Wheels OFF the ground. 'g' or button = run, 's' or button = stop"));
}

void loop() {
  if (Serial.read() == 'g' || digitalRead(BUTTON) == LOW) {
    delay(300); while (digitalRead(BUTTON) == LOW) {}
    delay(1000);
    sequence();
    delay(500); while (digitalRead(BUTTON) == LOW) {}
    Serial.println(F("Ready. 'g' to repeat"));
  }
}
