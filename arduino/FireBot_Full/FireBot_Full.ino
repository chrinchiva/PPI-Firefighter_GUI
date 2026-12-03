/*
  PPI FireBot - line following fire-fighting robot, Arduino Uno + L298N
  State machine + Adaptive PID + non-blocking serial link to the Python GUI.
  Serial Monitor (115200, "Newline") shows readable text until the GUI connects.
  Typed commands: HELP, START, STOP, SCAN, GET, SET kp 40, SAVE, DEF, TEST 1
*/
#include <Servo.h>
#include <EEPROM.h>
#include "Config.h"

// ---------------- GLOBALS ----------------
float prm[PARAM_COUNT];
Servo flameServo;                 // the servo turns ONLY the flame sensor, not the nozzle

State state = ST_WAIT_START;
ErrorCode errorCode = ERR_NONE;
unsigned long nowMs = 0, stateStartMs = 0;
bool tuneRun = false;             // follow forever, ignore target crossing
bool remoteRun = false;           // started by the GUI -> link guard active
unsigned long lastHostMs = 0;

// sensors / line
uint8_t lineMask = 0, lineCount = 0;
float linePos = 0, lineErr = 0;
int8_t lastDir = 1;               // +1 line was last seen to the RIGHT, -1 LEFT
bool lastSeenCentered = true;

// PID
float pidP = 0, pidI = 0, pidD = 0, corr = 0;
float integ = 0, prevErr = 0, dFilt = 0;
bool pidFresh = true;
float kp, ki, kd, baseSpd = 0;

// adaptive
float errAvg = 0;
int8_t lastSign = 0;
unsigned long signTimes[8];
uint8_t signHead = 0, signUsed = 0;
unsigned long calmSinceMs = 0;
bool oscillating = false, stableFast = false;

// cross / lost
bool inCross = false;
uint8_t crossOnCnt = 0, crossOffCnt = 0, lostCnt = 0, foundCnt = 0, crossCount = 0;
unsigned long crossStartMs = 0, crossEndMs = 0, arriveMs = 0;
bool arriving = false;

// motors / servo / pump
int pwmL = 0, pwmR = 0;
int servoAngle = 90;
bool pumpOn = false;
unsigned long testMotorMs = 0, pumpTestEndMs = 0, pumpTestReadyMs = 0;
bool pumpTestActive = false;

// flame
int flameRaw = 0;
uint8_t sprayCount = 0;

// timing
unsigned long lastCtlUs = 0;
unsigned int loopMaxUs = 0;

// ================= OUTPUTS =================
void driveOne(uint8_t en, uint8_t inA, uint8_t inB, int v) {
  if (v > 0)      { digitalWrite(inA, HIGH); digitalWrite(inB, LOW);  }
  else if (v < 0) { digitalWrite(inA, LOW);  digitalWrite(inB, HIGH); }
  else            { digitalWrite(inA, LOW);  digitalWrite(inB, LOW);  }
  analogWrite(en, v < 0 ? -v : v);
}

void setMotors(int l, int r) {              // -255..255, positive = forward
  pwmL = constrain(l, -255, 255);
  pwmR = constrain(r, -255, 255);
  int ol = constrain((int)(pwmL * prm[P_TRIM_L] / 100.0f), -255, 255);
  int orr = constrain((int)(pwmR * prm[P_TRIM_R] / 100.0f), -255, 255);
  if (prm[P_INV_L] > 0.5f) ol = -ol;
  if (prm[P_INV_R] > 0.5f) orr = -orr;
  driveOne(PIN_ENA, PIN_IN1, PIN_IN2, ol);
  driveOne(PIN_ENB, PIN_IN3, PIN_IN4, orr);
}

void stopMotors() { setMotors(0, 0); }

// The ONLY place that writes the pump pin.
void applyPump() {
  bool on = (state == ST_SPRAY);
#if ENABLE_PUMP_TEST
  if (state == ST_TEST && pumpTestActive) on = true;
#endif
  pumpOn = on;
  digitalWrite(PIN_PUMP, on ? HIGH : LOW);
}

void setServo(int a) {
  a = constrain(a, 0, 180);
  servoAngle = a;
  flameServo.write(a);
}

// ================= SENSORS =================
void readLine() {
  uint8_t level = prm[P_LINE_LEVEL] > 0.5f ? HIGH : LOW;
  uint8_t m = 0, c = 0;
  int sum = 0;
  for (uint8_t i = 0; i < 5; i++) {
    if (digitalRead(PIN_LINE[i]) == level) { m |= (1 << i); c++; sum += (int)i - 2; }
  }
  lineMask = m; lineCount = c;
  if (c) linePos = (float)sum / c;          // weights -2,-1,0,+1,+2
}

bool isFire(int v) {
  return prm[P_FIRE_LOW] > 0.5f ? (v < prm[P_FIRE_TH]) : (v > prm[P_FIRE_TH]);
}
int fireStrength(int v) { return prm[P_FIRE_LOW] > 0.5f ? 1023 - v : v; }

// ---- Non-blocking sampler: move servo, wait, take N spaced samples ----
bool smpBusy = false;
unsigned long smpNextMs = 0;
uint8_t smpTaken = 0, smpHits = 0;
long smpSum = 0;
int smpStrength = 0;
bool smpDetected = false;

void samplerStart(int angle) {
  int travel = abs(angle - servoAngle);
  setServo(angle);
  smpBusy = true; smpTaken = 0; smpHits = 0; smpSum = 0;
  smpNextMs = nowMs + (unsigned long)prm[P_SETTLE] + (unsigned long)travel * 3UL;  // wait until servo arrives
}

bool samplerUpdate() {                      // true once, when finished
  if (!smpBusy || (long)(nowMs - smpNextMs) < 0) return false;
  flameRaw = analogRead(PIN_FLAME);
  smpSum += fireStrength(flameRaw);
  if (isFire(flameRaw)) smpHits++;
  smpTaken++;
  smpNextMs = nowMs + (unsigned long)prm[P_SMP_MS];
  if (smpTaken < (uint8_t)prm[P_SMP_N]) return false;
  smpBusy = false;
  smpStrength = smpSum / smpTaken;
  uint8_t need = min((uint8_t)prm[P_SMP_HIT], smpTaken);
  smpDetected = smpHits >= need;
  return true;
}

// ================= STATE CONTROL =================
void enterState(State s) {
  state = s;
  stateStartMs = nowMs;
  smpBusy = false;
  pumpTestActive = false;
  if (s != ST_FOLLOW_LINE && s != ST_RECOVER_LINE) stopMotors();
  if (s == ST_COMPLETE || s == ST_NO_FIRE_FOUND || s == ST_ERROR || s == ST_WAIT_START) {
    setServo((int)prm[P_NOZ_ANG]);
    remoteRun = false;
  }
  applyPump();
}

void fail(ErrorCode e) { errorCode = e; enterState(ST_ERROR); }

void resetPid() { integ = 0; dFilt = 0; pidFresh = true; pidP = pidI = pidD = corr = 0; }

void resetAdaptive() {
  kp = prm[P_KP]; ki = prm[P_KI]; kd = prm[P_KD];
  errAvg = 0; lastSign = 0; signUsed = 0; signHead = 0;
  calmSinceMs = nowMs; oscillating = false; stableFast = false;
}

void resetMission() {
  errorCode = ERR_NONE;
  resetPid(); resetAdaptive();
  crossCount = 0; sprayCount = 0; inCross = false; arriving = false;
  crossOnCnt = crossOffCnt = lostCnt = foundCnt = 0;
  crossEndMs = nowMs - 60000UL;
  lastDir = 1; lastSeenCentered = true; lineErr = 0;
  baseSpd = prm[P_SPD_MIN];
}

void startRun(bool tune, bool fromGui) {
  resetMission();
  tuneRun = tune; remoteRun = fromGui;
  readLine();
  if (lineCount >= (uint8_t)prm[P_CROSS_MIN]) { inCross = true; crossStartMs = nowMs; }  // starting on a cross: do not count it
  setServo((int)prm[P_NOZ_ANG]);
  enterState(ST_FOLLOW_LINE);
}

void startScan(bool fromGui);

void stopRun() { errorCode = ERR_NONE; tuneRun = false; enterState(ST_WAIT_START); }

// ================= ADAPTIVE PID =================
static float approach(float cur, float target, float step) {
  if (target > cur + step) return cur + step;
  if (target < cur - step) return cur - step;
  return target;
}

void updateAdaptive(float e, float dt) {
  float ae = fabs(e);
  errAvg += (dt / (0.25f + dt)) * (ae - errAvg);

  // remember when the error flips sign (zig-zag detection)
  int8_t s = (e > 0.01f) ? 1 : (e < -0.01f) ? -1 : 0;
  if (s != 0) {
    if (lastSign != 0 && s != lastSign) {
      signTimes[signHead] = nowMs;
      signHead = (signHead + 1) & 7;
      if (signUsed < 8) signUsed++;
    }
    lastSign = s;
  }
  uint8_t recent = 0;
  for (uint8_t i = 0; i < signUsed; i++)
    if (nowMs - signTimes[i] <= (unsigned long)prm[P_OSC_WIN]) recent++;
  oscillating = recent >= (uint8_t)prm[P_OSC_CNT];

  if (ae > prm[P_E_SMALL] || oscillating) calmSinceMs = nowMs;
  stableFast = (nowMs - calmSinceMs) >= (unsigned long)prm[P_STABLE_MS];

  bool adaptive = prm[P_ADAPT] > 0.5f;
  if (!adaptive) {
    kp = prm[P_KP]; ki = prm[P_KI]; kd = prm[P_KD];
  } else {
    float tp = prm[P_KP], ti = prm[P_KI], td = prm[P_KD];
    if (oscillating) {                       // zig-zag: softer P, more damping, no I
      tp *= prm[P_KP_CALM]; td *= prm[P_KD_CALM]; ti = 0;
    } else if (ae >= prm[P_E_LARGE] || errAvg >= prm[P_E_LARGE]) {   // sharp turn
      tp *= prm[P_KP_BOOST]; td *= prm[P_KD_BOOST]; ti *= 0.5f;
    } else if (stableFast) {                 // calm straight
      tp *= 0.90f;
    }
    tp = constrain(tp, prm[P_KP_MIN], max(prm[P_KP_MIN], prm[P_KP_MAX]));
    ti = constrain(ti, prm[P_KI_MIN], max(prm[P_KI_MIN], prm[P_KI_MAX]));
    td = constrain(td, prm[P_KD_MIN], max(prm[P_KD_MIN], prm[P_KD_MAX]));
    kp = approach(kp, tp, prm[P_KP_RATE] * dt);   // slow, bounded changes
    ki = approach(ki, ti, prm[P_KI_RATE] * dt);
    kd = approach(kd, td, prm[P_KD_RATE] * dt);
    kp = constrain(kp, prm[P_KP_MIN], max(prm[P_KP_MIN], prm[P_KP_MAX]));
    ki = constrain(ki, prm[P_KI_MIN], max(prm[P_KI_MIN], prm[P_KI_MAX]));
    kd = constrain(kd, prm[P_KD_MIN], max(prm[P_KD_MIN], prm[P_KD_MAX]));
  }

  // speed: slower when the error is large, faster only when calm (adaptive)
  float target = prm[P_SPD_BASE] - prm[P_SLOW] * ae;
  if (adaptive) {
    if (stableFast) target = prm[P_SPD_MAX] - prm[P_SLOW] * ae;
    if (oscillating) target *= 0.85f;
  }
  target = max(target, min(prm[P_SPD_MIN], prm[P_SPD_BASE]));
  target = constrain(target, 0.0f, 255.0f);
  if (target < baseSpd) baseSpd = target;                    // brake immediately
  else baseSpd = approach(baseSpd, target, prm[P_ACCEL] * dt); // accelerate gently
}

// ================= PID =================
// error = linePos - 0.  error > 0 => line is to the RIGHT => turn RIGHT
// => left wheel faster, right wheel slower:  L = base + corr,  R = base - corr
void runPid(float dt) {
  lineErr = linePos;
  if (fabs(lineErr) > 0.01f) { lastDir = lineErr > 0 ? 1 : -1; lastSeenCentered = false; }
  else lastSeenCentered = true;

  updateAdaptive(lineErr, dt);

  if (pidFresh) { prevErr = lineErr; dFilt = 0; pidFresh = false; }
  float rawD = (lineErr - prevErr) / dt;
  prevErr = lineErr;
  float tau = prm[P_D_TAU] / 1000.0f;
  dFilt += (dt / (tau + dt)) * (rawD - dFilt);

  float newInteg = integ;
  if (integ * lineErr < 0) newInteg = 0;                       // error crossed over
  if (fabs(lineErr) < 0.01f) newInteg -= newInteg * min(1.0f, 4.0f * dt);   // bleed off on centre
  else newInteg += lineErr * dt;
  newInteg = constrain(newInteg, -prm[P_I_LIM], prm[P_I_LIM]);

  pidP = kp * lineErr;
  pidD = kd * dFilt;
  float test = baseSpd + fabs(pidP + ki * newInteg + pidD);
  bool saturated = test > 255.0f || fabs(pidP + ki * newInteg + pidD) > baseSpd;
  if (!(saturated && fabs(newInteg) > fabs(integ))) integ = newInteg;   // anti-windup
  pidI = ki * integ;
  corr = pidP + pidI + pidD;

  int l = (int)(baseSpd + corr);
  int r = (int)(baseSpd - corr);
  setMotors(constrain(l, 0, 255), constrain(r, 0, 255));
}

// ================= STATE HANDLERS =================
void driveCross() {
  int s = (int)prm[P_CROSS_SPD];
  pidP = pidI = pidD = corr = 0; lineErr = 0;
  setMotors(s, s);
}

void arriveAtTarget() {
  arriving = false;
  startScan(remoteRun);
}

void handleFollow(float dt) {
  if (nowMs - stateStartMs < (unsigned long)prm[P_START_DLY] && crossCount == 0 && pidFresh && !arriving) {
    stopMotors(); return;
  }
  if (arriving) {
    driveCross();
    if (nowMs - arriveMs >= (unsigned long)prm[P_CROSS_ADV]) arriveAtTarget();
    return;
  }
  uint8_t crossMin = (uint8_t)prm[P_CROSS_MIN];

  if (inCross) {
    if (lineCount < crossMin) crossOffCnt++; else crossOffCnt = 0;
    if (crossOffCnt >= (uint8_t)prm[P_CROSS_OFF]) {
      inCross = false; crossEndMs = nowMs; crossOffCnt = 0; resetPid();
    } else {
      if (nowMs - crossStartMs > (unsigned long)prm[P_CROSS_TO]) { fail(ERR_CROSS_STUCK); return; }
      driveCross(); return;
    }
  }

  if (lineCount >= crossMin) {              // never feed a cross pattern into the PID
    lostCnt = 0;
    driveCross();
    if (++crossOnCnt >= (uint8_t)prm[P_CROSS_ON]) {
      crossOnCnt = 0; crossOffCnt = 0; inCross = true; crossStartMs = nowMs;
      if (nowMs - crossEndMs >= (unsigned long)prm[P_CROSS_LOCK]) {   // count once
        if (crossCount < 255) crossCount++;
        if (!tuneRun && prm[P_TARGET] >= 1 && crossCount >= (uint8_t)prm[P_TARGET]) {
          if (prm[P_CROSS_ADV] > 0) { arriving = true; arriveMs = nowMs; }
          else arriveAtTarget();
        }
      }
    }
    return;
  }
  crossOnCnt = 0;

  if (lineCount == 0) {                     // PID paused while the line is missing
    if (++lostCnt >= (uint8_t)prm[P_LOST_CYC]) {
      resetPid(); foundCnt = 0;
      enterState(ST_RECOVER_LINE);
    }
    return;
  }
  lostCnt = 0;
  runPid(dt);
}

void handleRecover() {
  if (lineCount > 0) {
    if (++foundCnt >= 2) {
      lostCnt = 0; resetPid(); baseSpd = prm[P_SPD_MIN]; calmSinceMs = nowMs;
      State s = ST_FOLLOW_LINE;
      state = s; stateStartMs = nowMs - (unsigned long)prm[P_START_DLY];   // no start delay again
      return;
    }
  } else foundCnt = 0;

  unsigned long t = nowMs - stateStartMs;
  if (t >= (unsigned long)prm[P_REC_TO]) { fail(ERR_LINE_LOST); return; }
  if (lineCount > 0) { stopMotors(); return; }
  int s = (int)prm[P_REC_SPD];
  if (lastSeenCentered && t < (unsigned long)prm[P_GAP_MS]) setMotors(s, s);   // small gap: go straight
  else {                                   // search the last seen side first, then the other side
    unsigned long sw = (unsigned long)prm[P_REC_SWEEP];
    int8_t d = lastDir;                    // limited sweep: do not turn right round onto the old line
    if (t >= sw && ((t - sw) / (2 * sw)) % 2 == 0) d = -lastDir;
    setMotors(d * s, -d * s);
  }
}

// ---- SCAN ----
int scanIdx = 0, scanN = 0;
int16_t scanVal[37];               // strength, or -1 when not detected
int fireAngle = 90;

int scanAngleAt(int i) { return (int)prm[P_SCAN_LO] + i * (int)prm[P_SCAN_STEP]; }

void startScan(bool fromGui) {
  remoteRun = fromGui;
  enterState(ST_SCAN_FIRE);
  int span = max(0, (int)prm[P_SCAN_HI] - (int)prm[P_SCAN_LO]);
  scanN = min(37, span / (int)prm[P_SCAN_STEP] + 1);
  scanIdx = 0;
  samplerStart(scanAngleAt(0));
}

// ---- AIM ----
enum AimPhase : uint8_t { AIM_TURN, AIM_PROBE_C, AIM_PROBE_L, AIM_PROBE_R };
uint8_t aimPhase = AIM_TURN;
unsigned long aimTurnEndMs = 0;
int8_t aimDir = 0, aimLastDir = 0;   // +1 right, -1 left
float aimPulse = 70;
int sC, sL, sR; bool dC, dL, dR;

int probeAngle(int8_t side) {        // side: -1 left, 0 centre, +1 right
  int toLeft = prm[P_LEFT_HI] > 0.5f ? 1 : -1;
  return constrain((int)prm[P_NOZ_ANG] - side * toLeft * (int)prm[P_PROBE], 0, 180);
}

void aimTurn(int8_t dir, unsigned long ms) {
  aimLastDir = dir;
  aimPhase = AIM_TURN;
  aimTurnEndMs = nowMs + ms;
  int s = (int)prm[P_AIM_SPD];
  setServo((int)prm[P_NOZ_ANG]);
  setMotors(dir * s, -dir * s);
}

void aimProbe() { stopMotors(); aimPhase = AIM_PROBE_C; samplerStart(probeAngle(0)); }

void startAim(bool fromScan) {
  enterState(ST_AIM);
  aimPulse = prm[P_AIM_PULSE];
  aimLastDir = 0;
  int diff = fireAngle - (int)prm[P_NOZ_ANG];          // >0 = larger angle
  bool isLeft = prm[P_LEFT_HI] > 0.5f ? diff > 0 : diff < 0;
  aimDir = isLeft ? -1 : 1;
  unsigned long first = (unsigned long)(abs(diff) * prm[P_AIM_MSDEG]);
  if (fromScan && abs(diff) > (int)prm[P_PROBE] / 2 && first > 0) aimTurn(aimDir, first);
  else aimProbe();
}

void handleAim() {
  if (nowMs - stateStartMs >= (unsigned long)prm[P_AIM_TO]) { fail(ERR_AIM_TIMEOUT); return; }
  if (aimPhase == AIM_TURN) {
    if ((long)(nowMs - aimTurnEndMs) >= 0) aimProbe();
    return;
  }
  if (!samplerUpdate()) return;
  if (aimPhase == AIM_PROBE_C) { sC = smpStrength; dC = smpDetected; aimPhase = AIM_PROBE_L; samplerStart(probeAngle(-1)); return; }
  if (aimPhase == AIM_PROBE_L) { sL = smpStrength; dL = smpDetected; aimPhase = AIM_PROBE_R; samplerStart(probeAngle(1)); return; }
  sR = smpStrength; dR = smpDetected;
  int m = (int)prm[P_AIM_MARGIN];
  if (dC && sC + m >= sL && sC + m >= sR) {           // fire re-confirmed straight ahead
    sprayCount++;
    setServo((int)prm[P_NOZ_ANG]);
    enterState(ST_SPRAY);
    return;
  }
  int8_t dir = aimDir;
  if (dC || dL || dR) {
    int l = dL ? sL : 0, r = dR ? sR : 0;
    if (l != r) dir = (l > r) ? -1 : 1;
  }
  if (aimLastDir != 0 && dir != aimLastDir) aimPulse = max(25.0f, aimPulse * 0.6f);  // overshoot: smaller steps
  aimDir = dir;
  aimTurn(dir, (unsigned long)aimPulse);
}

// ---- VERIFY ----
uint8_t vfyStep = 0;
bool vfySeen = false, vfyStarted = false;
int vfyBest = 0;

void startVerify() { enterState(ST_VERIFY_FIRE); vfyStep = 0; vfySeen = false; vfyStarted = false; vfyBest = 0; }

void handleVerify() {
  if (!vfyStarted) {
    if (nowMs - stateStartMs < (unsigned long)prm[P_VFY_MS]) return;   // let water/steam settle
    vfyStarted = true; samplerStart(probeAngle(0)); return;
  }
  if (!samplerUpdate()) return;
  if (smpDetected) {
    vfySeen = true;
    if (smpStrength > vfyBest) { vfyBest = smpStrength; fireAngle = servoAngle; }
  }
  vfyStep++;
  if (vfyStep < 6) {                       // two rounds of centre / left / right
    const int8_t side[3] = {0, -1, 1};
    samplerStart(probeAngle(side[vfyStep % 3]));
    return;
  }
  if (!vfySeen) { enterState(ST_COMPLETE); return; }
  if (sprayCount >= (uint8_t)prm[P_MAX_SPRAY]) { fail(ERR_FIRE_NOT_OUT); return; }
  startAim(false);
}

void handleScan() {
  if (!samplerUpdate()) return;
  scanVal[scanIdx] = smpDetected ? smpStrength : -1;
  if (++scanIdx < scanN) { samplerStart(scanAngleAt(scanIdx)); return; }
  int best = -1;
  for (int i = 0; i < scanN; i++) if (scanVal[i] > best) best = scanVal[i];
  if (best < 0) { enterState(ST_NO_FIRE_FOUND); return; }
  long sum = 0; int n = 0;
  for (int i = 0; i < scanN; i++)
    if (scanVal[i] >= 0 && scanVal[i] >= best - (int)prm[P_AIM_MARGIN]) { sum += scanAngleAt(i); n++; }
  fireAngle = sum / n;
  startAim(true);
}

// ---- TEST (GUI manual control) ----
void handleTest() {
  if ((pwmL || pwmR) && nowMs - testMotorMs > TEST_MOTOR_TIMEOUT_MS) stopMotors();
  if (pumpTestActive && (long)(nowMs - pumpTestEndMs) >= 0) pumpTestActive = false;
}

void controlStep(float dt) {
  readLine();
  if (state != ST_SCAN_FIRE && state != ST_AIM && state != ST_VERIFY_FIRE) flameRaw = analogRead(PIN_FLAME);

  if (remoteRun && state >= ST_FOLLOW_LINE && state <= ST_VERIFY_FIRE && nowMs - lastHostMs > HOST_TIMEOUT_MS)
    fail(ERR_PC_LINK_LOST);

  switch (state) {
    case ST_FOLLOW_LINE:  handleFollow(dt); break;
    case ST_RECOVER_LINE: handleRecover(); break;
    case ST_SCAN_FIRE:    handleScan(); break;
    case ST_AIM:          handleAim(); break;
    case ST_SPRAY:
      if (nowMs - stateStartMs >= (unsigned long)prm[P_PUMP_MS]) startVerify();
      break;
    case ST_VERIFY_FIRE:  handleVerify(); break;
    case ST_TEST:         handleTest(); break;
    default:              if (pwmL || pwmR) stopMotors(); break;
  }
  applyPump();
}

// ================= BUTTON =================
void serviceButton() {
  static bool stable = HIGH, last = HIGH;
  static unsigned long changed = 0;
  bool r = digitalRead(PIN_BUTTON);
  if (r != last) { last = r; changed = nowMs; }
  if (nowMs - changed >= 30 && r != stable) {
    stable = r;
    if (stable == LOW) {
      if (state == ST_WAIT_START) startRun(false, false);
      else stopRun();                    // running = emergency stop, finished = reset
    }
  }
}

#include "Comms.h"

// ================= SETUP / LOOP =================
void setup() {
  digitalWrite(PIN_PUMP, LOW);           // pump OFF before the pin becomes an output
  pinMode(PIN_PUMP, OUTPUT);
  const uint8_t outs[] = {PIN_ENA, PIN_ENB, PIN_IN1, PIN_IN2, PIN_IN3, PIN_IN4};
  for (uint8_t i = 0; i < 6; i++) { digitalWrite(outs[i], LOW); pinMode(outs[i], OUTPUT); }
  for (uint8_t i = 0; i < 5; i++) pinMode(PIN_LINE[i], INPUT);
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  Serial.begin(SERIAL_BAUD);
  loadParams();
  flameServo.attach(PIN_SERVO);
  setServo((int)prm[P_NOZ_ANG]);
  resetMission();
  nowMs = millis();
  enterState(ST_WAIT_START);
  lastCtlUs = micros();
}

void loop() {
  nowMs = millis();
  serviceRx();
  serviceButton();
  unsigned long us = micros();
  if (us - lastCtlUs >= CONTROL_PERIOD_US) {
    float dt = (us - lastCtlUs) * 1e-6f;     // real dt in seconds
    lastCtlUs = us;
    if (dt > 0.05f) dt = 0.05f;
    controlStep(dt);
    unsigned long took = micros() - us;
    if (took > 65535UL) took = 65535UL;
    if (took > loopMaxUs) loopMaxUs = took;
  }
  serviceTx();
}
