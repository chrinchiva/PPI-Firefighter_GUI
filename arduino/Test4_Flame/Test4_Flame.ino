// TEST 4 - flame sensor analog output on A0, with threshold helper
// Serial Monitor: 'n' = measure with NO fire, 'f' = measure WITH fire, 'c' = calculate
#define FLAME_LOW_IS_FIRE_DEFAULT true
const uint8_t PIN_FLAME = A0;
int threshold = 400;
bool lowIsFire = FLAME_LOW_IS_FIRE_DEFAULT;
int nMin = -1, nMax = -1, fMin = -1, fMax = -1;
long nAvg = -1, fAvg = -1;

void measure(int &mn, int &mx, long &avg) {
  Serial.println(F("Measuring 5 s..."));
  mn = 1023; mx = 0; long sum = 0; int n = 0;
  unsigned long t = millis();
  while (millis() - t < 5000) {
    int v = analogRead(PIN_FLAME);
    mn = min(mn, v); mx = max(mx, v); sum += v; n++;
    delay(20);
  }
  avg = sum / n;
  Serial.print(F("min=")); Serial.print(mn); Serial.print(F(" avg=")); Serial.print(avg);
  Serial.print(F(" max=")); Serial.println(mx);
}

void calculate() {
  if (nAvg < 0 || fAvg < 0) { Serial.println(F("Do 'n' and 'f' first")); return; }
  lowIsFire = fAvg < nAvg;
  int fireEdge = lowIsFire ? fMax : fMin;      // weakest fire reading
  int noEdge = lowIsFire ? nMin : nMax;        // strongest no-fire reading
  bool overlap = lowIsFire ? fireEdge >= noEdge : fireEdge <= noEdge;
  threshold = (fireEdge + noEdge) / 2;
  Serial.print(F("fire_low = ")); Serial.print(lowIsFire ? 1 : 0);
  Serial.print(F("   fire_th = ")); Serial.println(threshold);
  if (overlap) Serial.println(F("WARNING: readings overlap. Shield the sensor from sunlight, move closer, repeat."));
}

void setup() {
  pinMode(8, OUTPUT); digitalWrite(8, LOW);
  Serial.begin(115200);
  Serial.println(F("TEST 4: flame. n = no fire, f = fire at working distance, c = calculate"));
}

void loop() {
  char c = Serial.read();
  if (c == 'n') measure(nMin, nMax, nAvg);
  if (c == 'f') measure(fMin, fMax, fAvg);
  if (c == 'c') calculate();
  static unsigned long last = 0;
  if (millis() - last >= 300) {
    last = millis();
    int v = analogRead(PIN_FLAME);
    bool fire = lowIsFire ? v < threshold : v > threshold;
    Serial.print(F("A0=")); Serial.print(v); Serial.print(F("  th=")); Serial.print(threshold);
    Serial.println(fire ? F("  -> FIRE") : F("  -> no fire"));
  }
}
