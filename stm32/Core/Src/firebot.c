/* firebot.c - state machine, adaptive PID, line/cross logic and fire sequence.
 * Same behaviour as the Arduino FireBot_Full sketch.  Nothing here blocks. */
#include <math.h>
#include <stdlib.h>
#include "firebot.h"
#include "firebot_internal.h"

extern TIM_HandleTypeDef htim2;     /* motor PWM : CH1 = ENA (left), CH2 = ENB (right) */
extern TIM_HandleTypeDef htim3;     /* servo     : CH1, 1 us per count                 */
#if FB_USE_ADC1
extern ADC_HandleTypeDef hadc1;     /* only needed for an analog flame sensor          */
#endif

/* ---------------- GLOBALS ---------------- */
float prm[PARAM_COUNT];
State state = ST_WAIT_START;
ErrorCode errorCode = ERR_NONE;
uint32_t nowMs = 0, lastHostMs = 0, loopMaxUs = 0;
static uint32_t stateStartMs = 0;
bool tuneRun = false, remoteRun = false;

uint8_t lineMask = 0;
static uint8_t lineCount = 0;
float linePos = 0, lineErr = 0;
static int8_t lastDir = 1;                  /* +1 line last seen RIGHT, -1 LEFT */
static bool lastSeenCentered = true;

float pidP = 0, pidI = 0, pidD = 0, corr = 0;
static float integ = 0, prevErr = 0, dFilt = 0;
static bool pidFresh = true;
float kp, ki, kd, baseSpd = 0;

static float errAvg = 0;
static int8_t lastSign = 0;
static uint32_t signTimes[8];
static uint8_t signHead = 0, signUsed = 0;
static uint32_t calmSinceMs = 0;
bool oscillating = false, stableFast = false;

bool inCross = false;
static uint8_t crossOnCnt = 0, crossOffCnt = 0, lostCnt = 0, foundCnt = 0;
uint8_t crossCount = 0;
static uint8_t crossBase = 0;
static uint32_t crossStartMs = 0, crossEndMs = 0, arriveMs = 0;
static bool arriving = false;

static uint8_t cornerPhase = 0, cornerCnt = 0;     /* 0 none, 1 advance, 2 pivot */
static int8_t cornerDir = 0;
static uint32_t cornerMs = 0;

static uint8_t resumePhase = 0;                    /* 0 none, 1 turn back, 2 leave the fire point */
static uint32_t resumeMs = 0;
static long turnNet = 0;                           /* ms turned while aiming, + = right */
static bool fromLine = false;

int pwmL = 0, pwmR = 0, servoAngle = 90, flameRaw = 1023;
bool pumpOn = false;
static uint32_t testMotorMs = 0, pumpTestEndMs = 0, pumpTestReadyMs = 0;
static bool pumpTestActive = false;
uint8_t sprayCount = 0;
static uint32_t outSampleMs = 0;
static uint16_t outCnt = 0;

#define PB(id) (prm[id] > 0.5f)
#define PU(id) ((uint32_t)prm[id])
static int clampi(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
static float clampf(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
static bool due(uint32_t t) { return (int32_t)(nowMs - t) >= 0; }

/* ================= OUTPUTS ================= */
static void driveOne(GPIO_TypeDef *pa, uint16_t a, GPIO_TypeDef *pb, uint16_t b, uint32_t channel, int v) {
  HAL_GPIO_WritePin(pa, a, v > 0 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  HAL_GPIO_WritePin(pb, b, v < 0 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  uint32_t full = __HAL_TIM_GET_AUTORELOAD(&htim2) + 1U;     /* follows the CubeMX period */
  __HAL_TIM_SET_COMPARE(&htim2, channel, (uint32_t)abs(v) * full / 255U);
}

static void setMotors(int l, int r) {                       /* -255..255, + = forward */
  pwmL = clampi(l, -255, 255);
  pwmR = clampi(r, -255, 255);
  int ol = clampi((int)(pwmL * prm[P_TRIM_L] / 100.0f), -255, 255);
  int orr = clampi((int)(pwmR * prm[P_TRIM_R] / 100.0f), -255, 255);
  if (PB(P_INV_L)) ol = -ol;
  if (PB(P_INV_R)) orr = -orr;
  driveOne(IN1_GPIO_Port, IN1_Pin, IN2_GPIO_Port, IN2_Pin, TIM_CHANNEL_1, ol);
  driveOne(IN3_GPIO_Port, IN3_Pin, IN4_GPIO_Port, IN4_Pin, TIM_CHANNEL_2, orr);
}
void stopMotors(void) { setMotors(0, 0); }

/* The ONLY place that switches the pump on. */
static void applyPump(void) {
  bool on = (state == ST_SPRAY);
#if ENABLE_PUMP_TEST
  if (state == ST_TEST && pumpTestActive) on = true;
#endif
  pumpOn = on;
  HAL_GPIO_WritePin(PUMP_MOTOR_GPIO_Port, PUMP_MOTOR_Pin, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
#ifdef Led_red_Pin
  HAL_GPIO_WritePin(Led_red_GPIO_Port, Led_red_Pin, state == ST_ERROR ? GPIO_PIN_SET : GPIO_PIN_RESET);
#endif
#ifdef Led_blue_Pin
  HAL_GPIO_WritePin(Led_blue_GPIO_Port, Led_blue_Pin,
                    (state >= ST_FOLLOW_LINE && state <= ST_VERIFY_FIRE) ? GPIO_PIN_SET : GPIO_PIN_RESET);
#endif
}

static void setServo(int angle) {
  servoAngle = clampi(angle, 0, 180);
  uint32_t pulse = (uint32_t)(prm[P_SRV_MIN] + servoAngle * (prm[P_SRV_MAX] - prm[P_SRV_MIN]) / 180.0f);
  __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, pulse);
}

void FireBot_EmergencyOff(void) {
  HAL_GPIO_WritePin(PUMP_MOTOR_GPIO_Port, PUMP_MOTOR_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN1_GPIO_Port, IN1_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN2_GPIO_Port, IN2_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN3_GPIO_Port, IN3_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN4_GPIO_Port, IN4_Pin, GPIO_PIN_RESET);
}

/* ================= SENSORS ================= */
static void readLine(void) {
  GPIO_TypeDef *const ports[5] = LINE_PORTS;
  const uint16_t pins[5] = LINE_PINS;
  GPIO_PinState level = PB(P_LINE_LEVEL) ? GPIO_PIN_SET : GPIO_PIN_RESET;
  uint8_t m = 0, c = 0;
  int sum = 0;
  for (int i = 0; i < 5; i++) {
    int k = PB(P_SENS_REV) ? 4 - i : i;
    if (HAL_GPIO_ReadPin(ports[k], pins[k]) == level) { m |= (uint8_t)(1 << i); c++; sum += i - 2; }
  }
  lineMask = m; lineCount = c;
  if (c) linePos = (float)sum / c;
}

static bool flameAnalog(void) {
#if FB_USE_ADC1
  return PB(P_FLAME_ADC);
#else
  return false;
#endif
}

static int readFlame(void) {
#if FB_USE_ADC1
  if (flameAnalog()) {
    HAL_ADC_Start(&hadc1);
    if (HAL_ADC_PollForConversion(&hadc1, 2) != HAL_OK) return flameRaw;
    return (int)(HAL_ADC_GetValue(&hadc1) >> 2);            /* 12 bit -> 0..1023 like Arduino */
  }
#endif
  GPIO_PinState on = PB(P_FLAME_ON) ? GPIO_PIN_SET : GPIO_PIN_RESET;
  return HAL_GPIO_ReadPin(FLAME_SENSOR_GPIO_Port, FLAME_SENSOR_Pin) == on ? 0 : 1023;
}

bool isFire(int v) {
  if (!flameAnalog()) return v < 512;
  return PB(P_FIRE_LOW) ? (v < prm[P_FIRE_TH]) : (v > prm[P_FIRE_TH]);
}
static int fireStrength(int v) { return (!flameAnalog() || PB(P_FIRE_LOW)) ? 1023 - v : v; }

/* ---- Non-blocking sampler: move servo, wait, take N spaced samples ---- */
static bool smpBusy = false, smpDetected = false;
static uint32_t smpNextMs = 0;
static uint8_t smpTaken = 0, smpHits = 0;
static long smpSum = 0;
static int smpStrength = 0;

static void samplerStart(int angle) {
  int travel = abs(angle - servoAngle);
  setServo(angle);
  smpBusy = true; smpTaken = 0; smpHits = 0; smpSum = 0;
  smpNextMs = nowMs + PU(P_SETTLE) + (uint32_t)travel * 3U;
}

static bool samplerUpdate(void) {
  if (!smpBusy || !due(smpNextMs)) return false;
  flameRaw = readFlame();
  smpSum += fireStrength(flameRaw);
  if (isFire(flameRaw)) smpHits++;
  smpTaken++;
  smpNextMs = nowMs + PU(P_SMP_MS);
  if (smpTaken < (uint8_t)prm[P_SMP_N]) return false;
  smpBusy = false;
  smpStrength = (int)(smpSum / smpTaken);
  uint8_t need = (uint8_t)prm[P_SMP_HIT] < smpTaken ? (uint8_t)prm[P_SMP_HIT] : smpTaken;
  smpDetected = smpHits >= need;
  return true;
}

/* ================= STATE CONTROL ================= */
static void enterState(State s) {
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

static void fail(ErrorCode e) { errorCode = e; enterState(ST_ERROR); }
static void resetPid(void) { integ = 0; dFilt = 0; pidFresh = true; pidP = pidI = pidD = corr = 0; }

void resetAdaptive(void) {
  kp = prm[P_KP]; ki = prm[P_KI]; kd = prm[P_KD];
  errAvg = 0; lastSign = 0; signUsed = 0; signHead = 0;
  calmSinceMs = nowMs; oscillating = false; stableFast = false;
}

static void resetMission(void) {
  errorCode = ERR_NONE;
  resetPid(); resetAdaptive();
  crossCount = 0; crossBase = 0; sprayCount = 0; inCross = false; arriving = false;
  crossOnCnt = crossOffCnt = lostCnt = foundCnt = 0;
  cornerPhase = cornerCnt = resumePhase = 0; turnNet = 0; fromLine = false;
  crossEndMs = nowMs - 60000U;
  lastDir = 1; lastSeenCentered = true; lineErr = 0;
  baseSpd = prm[P_SPD_MIN];
}

void startRun(bool tune, bool fromGui) {
  resetMission();
  tuneRun = tune; remoteRun = fromGui;
  readLine();
  if (lineCount >= (uint8_t)prm[P_CROSS_MIN]) { inCross = true; crossStartMs = nowMs; }
  setServo((int)prm[P_NOZ_ANG]);
  enterState(ST_FOLLOW_LINE);
}

void stopRun(void) { errorCode = ERR_NONE; tuneRun = false; enterState(ST_WAIT_START); }

bool isIdle(void) {
  return state == ST_WAIT_START || state == ST_COMPLETE || state == ST_NO_FIRE_FOUND || state == ST_ERROR;
}

void paramChanged(int i) {
  if (state != ST_FOLLOW_LINE) resetAdaptive();
  if (i == P_INV_L || i == P_INV_R || i == P_TRIM_L || i == P_TRIM_R) setMotors(pwmL, pwmR);
  if (i == P_SRV_MIN || i == P_SRV_MAX) setServo(servoAngle);
}

/* ================= ADAPTIVE PID ================= */
static float approach(float cur, float target, float step) {
  if (target > cur + step) return cur + step;
  if (target < cur - step) return cur - step;
  return target;
}
static float bounded(float v, ParamId lo, ParamId hi) {
  float h = prm[hi] > prm[lo] ? prm[hi] : prm[lo];
  return clampf(v, prm[lo], h);
}

static void updateAdaptive(float e, float dt) {
  float ae = fabsf(e);
  errAvg += (dt / (0.25f + dt)) * (ae - errAvg);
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
  for (uint8_t i = 0; i < signUsed; i++) if (nowMs - signTimes[i] <= PU(P_OSC_WIN)) recent++;
  oscillating = recent >= (uint8_t)prm[P_OSC_CNT];
  if (ae > prm[P_E_SMALL] || oscillating) calmSinceMs = nowMs;
  stableFast = (nowMs - calmSinceMs) >= PU(P_STABLE_MS);

  bool adaptive = PB(P_ADAPT);
  if (!adaptive) {
    kp = prm[P_KP]; ki = prm[P_KI]; kd = prm[P_KD];
  } else {
    float tp = prm[P_KP], ti = prm[P_KI], td = prm[P_KD];
    if (oscillating) { tp *= prm[P_KP_CALM]; td *= prm[P_KD_CALM]; ti = 0; }
    else if (ae >= prm[P_E_LARGE] || errAvg >= prm[P_E_LARGE]) { tp *= prm[P_KP_BOOST]; td *= prm[P_KD_BOOST]; ti *= 0.5f; }
    else if (stableFast) tp *= 0.90f;
    kp = bounded(approach(kp, bounded(tp, P_KP_MIN, P_KP_MAX), prm[P_KP_RATE] * dt), P_KP_MIN, P_KP_MAX);
    ki = bounded(approach(ki, bounded(ti, P_KI_MIN, P_KI_MAX), prm[P_KI_RATE] * dt), P_KI_MIN, P_KI_MAX);
    kd = bounded(approach(kd, bounded(td, P_KD_MIN, P_KD_MAX), prm[P_KD_RATE] * dt), P_KD_MIN, P_KD_MAX);
  }
  float target = prm[P_SPD_BASE] - prm[P_SLOW] * ae;
  if (adaptive) {
    if (stableFast) target = prm[P_SPD_MAX] - prm[P_SLOW] * ae;
    if (oscillating) target *= 0.85f;
  }
  float floorSpd = prm[P_SPD_MIN] < prm[P_SPD_BASE] ? prm[P_SPD_MIN] : prm[P_SPD_BASE];
  if (target < floorSpd) target = floorSpd;
  target = clampf(target, 0, 255);
  if (target < baseSpd) baseSpd = target;
  else baseSpd = approach(baseSpd, target, prm[P_ACCEL] * dt);
}

/* ================= PID =================
 * error = line position.  error > 0 => line is to the RIGHT => turn RIGHT
 * => left = base + correction, right = base - correction                    */
static void runPid(float dt) {
  lineErr = linePos;
  if (fabsf(lineErr) > 0.01f) { lastDir = lineErr > 0 ? 1 : -1; lastSeenCentered = false; }
  else lastSeenCentered = true;
  updateAdaptive(lineErr, dt);
  if (pidFresh) { prevErr = lineErr; dFilt = 0; pidFresh = false; }
  float rawD = (lineErr - prevErr) / dt;
  prevErr = lineErr;
  float tau = prm[P_D_TAU] / 1000.0f;
  dFilt += (dt / (tau + dt)) * (rawD - dFilt);
  float newInteg = integ;
  if (integ * lineErr < 0) newInteg = 0;
  if (fabsf(lineErr) < 0.01f) newInteg -= newInteg * (4.0f * dt < 1.0f ? 4.0f * dt : 1.0f);
  else newInteg += lineErr * dt;
  newInteg = clampf(newInteg, -prm[P_I_LIM], prm[P_I_LIM]);
  pidP = kp * lineErr;
  pidD = kd * dFilt;
  float u = fabsf(pidP + ki * newInteg + pidD);
  bool saturated = (baseSpd + u > 255.0f) || (u > baseSpd + prm[P_REV_LIM]);
  if (!(saturated && fabsf(newInteg) > fabsf(integ))) integ = newInteg;     /* anti-windup */
  pidI = ki * integ;
  corr = pidP + pidI + pidD;
  int low = -(int)prm[P_REV_LIM];
  setMotors(clampi((int)(baseSpd + corr), low, 255), clampi((int)(baseSpd - corr), low, 255));
}

/* ================= FIRE SEQUENCE ================= */
static int scanIdx = 0, scanN = 0;
static int16_t scanVal[37];
static int fireAngle = 90, aimBase = 90;
static int scanAngleAt(int i) { return (int)prm[P_SCAN_LO] + i * (int)prm[P_SCAN_STEP]; }

static void startScan(bool fromGui) {
  remoteRun = fromGui;
  enterState(ST_SCAN_FIRE);
  int span = (int)prm[P_SCAN_HI] - (int)prm[P_SCAN_LO];
  if (span < 0) span = 0;
  scanN = span / (int)prm[P_SCAN_STEP] + 1;
  if (scanN > 37) scanN = 37;
  scanIdx = 0; turnNet = 0; sprayCount = 0;
  samplerStart(scanAngleAt(0));
}

void startBenchScan(bool fromGui) { resetMission(); tuneRun = false; startScan(fromGui); }

/* fire point finished: stop (Arduino behaviour) or continue along the line (resume = 1) */
static void finishPoint(State result) {
  if (!(PB(P_RESUME) && fromLine)) { enterState(result); return; }
  resetPid(); baseSpd = prm[P_SPD_MIN];
  crossBase = crossCount; inCross = false; arriving = false; fromLine = false;
  setServo((int)prm[P_NOZ_ANG]);
  enterState(ST_FOLLOW_LINE);
  stopMotors();
  resumePhase = 1;
  resumeMs = nowMs + (uint32_t)labs(turnNet);
}

enum { AIM_TURN, AIM_PROBE_C, AIM_PROBE_L, AIM_PROBE_R };
static uint8_t aimPhase = AIM_TURN;
static uint32_t aimTurnEndMs = 0;
static int8_t aimDir = 0, aimLastDir = 0;
static float aimPulse = 70;
static int sC, sL, sR;
static bool dC, dL, dR;

static int toLeftSign(void) { return PB(P_LEFT_HI) ? 1 : -1; }
static int probeAngle(int side) {                       /* -1 left, 0 centre, +1 right */
  int base = PB(P_NOZ_SERVO) ? aimBase : (int)prm[P_NOZ_ANG];
  return clampi(base - side * toLeftSign() * (int)prm[P_PROBE], 0, 180);
}
static void aimProbe(void) { stopMotors(); aimPhase = AIM_PROBE_C; samplerStart(probeAngle(0)); }

static void aimTurn(int8_t dir, uint32_t ms) {
  aimLastDir = dir;
  if (PB(P_NOZ_SERVO)) {                                /* the servo aims, the robot stays still */
    aimBase = clampi(aimBase - dir * toLeftSign() * ((int)prm[P_PROBE] / 2), 0, 180);
    aimProbe();
    return;
  }
  aimPhase = AIM_TURN;
  aimTurnEndMs = nowMs + ms;
  turnNet += dir * (long)ms;
  setServo((int)prm[P_NOZ_ANG]);
  setMotors(dir * (int)prm[P_AIM_SPD], -dir * (int)prm[P_AIM_SPD]);
}

static void startAim(bool fromScan) {
  enterState(ST_AIM);
  aimPulse = prm[P_AIM_PULSE];
  aimLastDir = 0;
  aimBase = fireAngle;
  int diff = fireAngle - (int)prm[P_NOZ_ANG];
  bool isLeft = PB(P_LEFT_HI) ? diff > 0 : diff < 0;
  aimDir = isLeft ? -1 : 1;
  uint32_t first = (uint32_t)(abs(diff) * prm[P_AIM_MSDEG]);
  if (!PB(P_NOZ_SERVO) && fromScan && abs(diff) > (int)prm[P_PROBE] / 2 && first > 0) aimTurn(aimDir, first);
  else aimProbe();
}

static void startSpray(void) {
  sprayCount++;
  setServo(PB(P_NOZ_SERVO) ? aimBase : (int)prm[P_NOZ_ANG]);
  outCnt = 0; outSampleMs = nowMs;
  enterState(ST_SPRAY);
}

static void handleAim(void) {
  if (nowMs - stateStartMs >= PU(P_AIM_TO)) { fail(ERR_AIM_TIMEOUT); return; }
  if (aimPhase == AIM_TURN) { if (due(aimTurnEndMs)) aimProbe(); return; }
  if (!samplerUpdate()) return;
  if (aimPhase == AIM_PROBE_C) { sC = smpStrength; dC = smpDetected; aimPhase = AIM_PROBE_L; samplerStart(probeAngle(-1)); return; }
  if (aimPhase == AIM_PROBE_L) { sL = smpStrength; dL = smpDetected; aimPhase = AIM_PROBE_R; samplerStart(probeAngle(1)); return; }
  sR = smpStrength; dR = smpDetected;
  int m = (int)prm[P_AIM_MARGIN];
  if (dC && sC + m >= sL && sC + m >= sR) { startSpray(); return; }     /* confirmed ahead */
  int8_t dir = aimDir;
  if (dC || dL || dR) {
    int l = dL ? sL : 0, r = dR ? sR : 0;
    if (l != r) dir = (l > r) ? -1 : 1;
  }
  if (aimLastDir != 0 && dir != aimLastDir) { aimPulse *= 0.6f; if (aimPulse < 25) aimPulse = 25; }
  aimDir = dir;
  aimTurn(dir, (uint32_t)aimPulse);
}

static uint8_t vfyStep = 0;
static bool vfySeen = false, vfyStarted = false;
static int vfyBest = 0;
static void startVerify(void) { enterState(ST_VERIFY_FIRE); vfyStep = 0; vfySeen = false; vfyStarted = false; vfyBest = 0; }

// បាញ់ទឹករហូតទាល់តែភ្លើងរលត់ (មិនកំណត់ម៉ោងបាញ់ទេ)   -> spray_mode = 1 (spray_lim is the safety limit)
static void handleSpray(void) {
  uint32_t t = nowMs - stateStartMs;
  if (!PB(P_SPRAY_MODE)) { if (t >= PU(P_PUMP_MS)) startVerify(); return; }
  if (due(outSampleMs)) {                                /* spray until out, with a hard limit */
    outSampleMs = nowMs + 20U;
    flameRaw = readFlame();
    if (isFire(flameRaw)) outCnt = 0; else outCnt++;
  }
  if (t >= PU(P_SPRAY_LIM) || (t >= 300U && outCnt >= (uint16_t)prm[P_OUT_HITS])) startVerify();
}

static void handleVerify(void) {
  if (!vfyStarted) {
    if (nowMs - stateStartMs < PU(P_VFY_MS)) return;
    vfyStarted = true; samplerStart(probeAngle(0)); return;
  }
  if (!samplerUpdate()) return;
  if (smpDetected) { vfySeen = true; if (smpStrength > vfyBest) { vfyBest = smpStrength; fireAngle = servoAngle; } }
  vfyStep++;
  if (vfyStep < 6) { static const int8_t side[3] = {0, -1, 1}; samplerStart(probeAngle(side[vfyStep % 3])); return; }
  if (!vfySeen) { finishPoint(ST_COMPLETE); return; }
  if (sprayCount >= (uint8_t)prm[P_MAX_SPRAY]) { fail(ERR_FIRE_NOT_OUT); return; }
  startAim(false);
}

static void handleScan(void) {
  if (!samplerUpdate()) return;
  scanVal[scanIdx] = smpDetected ? (int16_t)smpStrength : -1;
  if (++scanIdx < scanN) { samplerStart(scanAngleAt(scanIdx)); return; }
  int best = -1;
  for (int i = 0; i < scanN; i++) if (scanVal[i] > best) best = scanVal[i];
  if (best < 0) { finishPoint(ST_NO_FIRE_FOUND); return; }
  long sum = 0; int n = 0;
  for (int i = 0; i < scanN; i++)
    if (scanVal[i] >= 0 && scanVal[i] >= best - (int)prm[P_AIM_MARGIN]) { sum += scanAngleAt(i); n++; }
  fireAngle = (int)(sum / n);
  startAim(true);
}

/* ================= LINE FOLLOWING ================= */
static void driveCross(void) {
  int s = (int)prm[P_CROSS_SPD];
  pidP = pidI = pidD = corr = 0; lineErr = 0;
  setMotors(s, s);
}

static void arriveAtTarget(void) { arriving = false; fromLine = true; startScan(remoteRun); }

static bool handleResume(void) {
  if (resumePhase == 1) {                      /* turn back to the line direction */
    if (!due(resumeMs)) {
      int s = (int)prm[P_AIM_SPD], d = turnNet > 0 ? -1 : 1;
      if (turnNet != 0) setMotors(d * s, -d * s);
      return true;
    }
    resumePhase = 2; resumeMs = nowMs + PU(P_RESUME_MS); turnNet = 0;
  }
  if (resumePhase == 2) {
    if (!due(resumeMs)) { driveCross(); return true; }
    resumePhase = 0; crossEndMs = nowMs; resetPid(); calmSinceMs = nowMs;
    if (lineCount >= (uint8_t)prm[P_CROSS_MIN]) { inCross = true; crossStartMs = nowMs; }
  }
  return false;
}

static bool handleCorner(void) {               /* 90-degree corner assist (from the old program) */
  if (cornerPhase == 1) {
    if (lineCount >= (uint8_t)prm[P_CROSS_MIN]) { cornerPhase = 0; return false; }   /* it was a cross */
    if (nowMs - cornerMs < PU(P_CORNER_ADV)) { driveCross(); return true; }
    cornerPhase = 2; cornerMs = nowMs;
  }
  if (cornerPhase == 2) {
    uint32_t t = nowMs - cornerMs;
    if (t >= 80U && (lineMask & 0x04)) { cornerPhase = 0; resetPid(); baseSpd = prm[P_SPD_MIN]; calmSinceMs = nowMs; return false; }
    if (t >= PU(P_CORNER_TO)) { cornerPhase = 0; fail(ERR_LINE_LOST); return true; }
    int s = (int)prm[P_CORNER_SPD];
    lastDir = cornerDir; lastSeenCentered = false;
    if (cornerDir < 0) setMotors(0, s); else setMotors(s, 0);
    return true;
  }
  if (!PB(P_CORNER_EN) || lineCount >= (uint8_t)prm[P_CROSS_MIN]) { cornerCnt = 0; return false; }
  int8_t d = ((lineMask & 0x03) == 0x03) ? -1 : ((lineMask & 0x18) == 0x18) ? 1 : 0;
  if (!d) { cornerCnt = 0; return false; }
  if (++cornerCnt < 3) return false;
  cornerCnt = 0; cornerDir = d; cornerPhase = 1; cornerMs = nowMs; lostCnt = 0;
  driveCross();
  return true;
}

static void handleFollow(float dt) {
  if (resumePhase && handleResume()) return;
  if (nowMs - stateStartMs < PU(P_START_DLY) && crossCount == 0 && pidFresh && !arriving) { stopMotors(); return; }
  if (arriving) { driveCross(); if (nowMs - arriveMs >= PU(P_CROSS_ADV)) arriveAtTarget(); return; }
  uint8_t crossMin = (uint8_t)prm[P_CROSS_MIN];

  if (inCross) {
    if (lineCount < crossMin) crossOffCnt++; else crossOffCnt = 0;
    if (crossOffCnt >= (uint8_t)prm[P_CROSS_OFF]) { inCross = false; crossEndMs = nowMs; crossOffCnt = 0; resetPid(); }
    else {
      if (nowMs - crossStartMs > PU(P_CROSS_TO)) { fail(ERR_CROSS_STUCK); return; }
      driveCross(); return;
    }
  }
  if (handleCorner()) return;

  if (lineCount >= crossMin) {                   /* never feed a cross pattern into the PID */
    lostCnt = 0;
    driveCross();
    if (++crossOnCnt >= (uint8_t)prm[P_CROSS_ON]) {
      crossOnCnt = 0; crossOffCnt = 0; inCross = true; crossStartMs = nowMs;
      if (nowMs - crossEndMs >= PU(P_CROSS_LOCK)) {          /* count once */
        if (crossCount < 255) crossCount++;
        if (!tuneRun && prm[P_TARGET] >= 1 && crossCount >= crossBase + (uint8_t)prm[P_TARGET]) {
          if (prm[P_CROSS_ADV] > 0) { arriving = true; arriveMs = nowMs; }
          else arriveAtTarget();
        }
      }
    }
    return;
  }
  crossOnCnt = 0;
  if (lineCount == 0) {                          /* PID paused while the line is missing */
    if (++lostCnt >= (uint8_t)prm[P_LOST_CYC]) { resetPid(); foundCnt = 0; enterState(ST_RECOVER_LINE); }
    return;
  }
  lostCnt = 0;
  runPid(dt);
}

static void handleRecover(void) {
  if (lineCount > 0) {
    if (++foundCnt >= 2) {
      lostCnt = 0; resetPid(); baseSpd = prm[P_SPD_MIN]; calmSinceMs = nowMs;
      state = ST_FOLLOW_LINE; stateStartMs = nowMs - PU(P_START_DLY);
      return;
    }
  } else foundCnt = 0;
  uint32_t t = nowMs - stateStartMs;
  if (t >= PU(P_REC_TO)) { fail(ERR_LINE_LOST); return; }
  if (lineCount > 0) { stopMotors(); return; }
  int s = (int)prm[P_REC_SPD];
  if (lastSeenCentered && t < PU(P_GAP_MS)) setMotors(s, s);
  else {
    uint32_t sw = PU(P_REC_SWEEP);
    int8_t d = lastDir;
    if (t >= sw && ((t - sw) / (2 * sw)) % 2 == 0) d = -lastDir;
    setMotors(d * s, -d * s);
  }
}

/* ================= TEST (GUI manual control) ================= */
void enterTest(void) { errorCode = ERR_NONE; enterState(ST_TEST); }
void testMotors(int l, int r) { testMotorMs = nowMs; setMotors(l, r); }
void testServo(int angle) { setServo(angle); }
uint8_t testPump(long ms) {
#if ENABLE_PUMP_TEST
  if (ms <= 0) { pumpTestActive = false; applyPump(); return ACK_OK; }
  if (!due(pumpTestReadyMs)) return ACK_COOLDOWN;
  if (ms > PUMP_TEST_MAX_MS) ms = PUMP_TEST_MAX_MS;
  pumpTestActive = true; pumpTestEndMs = nowMs + (uint32_t)ms; pumpTestReadyMs = pumpTestEndMs + PUMP_TEST_COOLDOWN_MS;
  applyPump(); return ACK_OK;
#else
  (void)ms; return ACK_DISABLED;
#endif
}
static void handleTest(void) {
  if ((pwmL || pwmR) && nowMs - testMotorMs > TEST_MOTOR_TIMEOUT_MS) stopMotors();
  if (pumpTestActive && due(pumpTestEndMs)) pumpTestActive = false;
}

static void controlStep(float dt) {
  readLine();
  if (state != ST_SCAN_FIRE && state != ST_AIM && state != ST_VERIFY_FIRE && state != ST_SPRAY) flameRaw = readFlame();
  if (remoteRun && state >= ST_FOLLOW_LINE && state <= ST_VERIFY_FIRE && nowMs - lastHostMs > HOST_TIMEOUT_MS)
    fail(ERR_PC_LINK_LOST);
  switch (state) {
    case ST_FOLLOW_LINE:  handleFollow(dt); break;
    case ST_RECOVER_LINE: handleRecover(); break;
    case ST_SCAN_FIRE:    handleScan(); break;
    case ST_AIM:          handleAim(); break;
    case ST_SPRAY:        handleSpray(); break;
    case ST_VERIFY_FIRE:  handleVerify(); break;
    case ST_TEST:         handleTest(); break;
    default:              if (pwmL || pwmR) stopMotors(); break;
  }
  applyPump();
}

/* ================= BUTTON ================= */
static void serviceButton(void) {
  static bool stable = true, last = true;
  static uint32_t changed = 0;
  bool r = HAL_GPIO_ReadPin(FB_BTN_PORT, FB_BTN_PIN) == GPIO_PIN_SET;   /* true = released */
  if (r != last) { last = r; changed = nowMs; }
  if (nowMs - changed >= 30U && r != stable) {
    stable = r;
    if (!stable) { if (state == ST_WAIT_START) startRun(false, false); else stopRun(); }
  }
}

/* ================= INIT / TASK ================= */
static uint32_t lastCtlCyc = 0;

void FireBot_Init(void) {
  FireBot_EmergencyOff();
  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;      /* cycle counter for microsecond timing */
  DWT->CYCCNT = 0;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
#if FB_USE_ADC1
  HAL_ADCEx_Calibration_Start(&hadc1);
#endif
  loadParams();
  nowMs = HAL_GetTick();
  resetMission();
  setServo((int)prm[P_NOZ_ANG]);
  enterState(ST_WAIT_START);
  commsInit();
#if FB_USE_WATCHDOG
  __HAL_DBGMCU_FREEZE_IWDG();                          /* do not reset while paused in the debugger */
  IWDG->KR = 0xCCCC; IWDG->KR = 0x5555; IWDG->PR = 3; IWDG->RLR = 1250; IWDG->KR = 0xAAAA;   /* about 1 s */
#endif
  lastCtlCyc = DWT->CYCCNT;
}

void FireBot_Task(void) {
  static uint32_t blinkMs = 0;
  nowMs = HAL_GetTick();
#if FB_USE_WATCHDOG
  IWDG->KR = 0xAAAA;
#endif
  /* LED: slow blink = running OK, very fast blink = USART2 interrupt is NOT enabled in CubeMX */
  if (nowMs - blinkMs >= (commsIrqOk() ? 500U : 80U)) { blinkMs = nowMs; HAL_GPIO_TogglePin(FB_LED_PORT, FB_LED_PIN); }
  serviceRx();
  serviceButton();
  uint32_t perUs = SystemCoreClock / 1000000U;
  uint32_t cyc = DWT->CYCCNT;
  if (cyc - lastCtlCyc >= CONTROL_PERIOD_US * perUs) {
    float dt = (float)(cyc - lastCtlCyc) / (float)SystemCoreClock;       /* real dt, seconds */
    lastCtlCyc = cyc;
    if (dt > 0.05f) dt = 0.05f;
    controlStep(dt);
    uint32_t took = (DWT->CYCCNT - cyc) / perUs;
    if (took > loopMaxUs) loopMaxUs = took;
  }
  serviceTx();
}
