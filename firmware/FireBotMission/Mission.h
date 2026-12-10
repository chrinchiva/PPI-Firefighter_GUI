// Mission.h - the mission table and the actions that run when a line is counted.
//
// A "line" is a CROSS (>= cross_min sensors black) or a BAR (>= bar_min sensors black, the stop line).
// Every line the robot drives over is COUNTED.  Count n runs table row n:
//   GO    drive straight over the line
//   TURN  drive on (turn_adv or ADV ms), pivot LEFT/RIGHT until the new line is found
//   FIRE  stop on the bar, flame check, spray until out, then U-turn LEFT/RIGHT to the line
//   END   stop on the bar, wait WAIT ms, run straight to the end of the line, stop
// IF FIRE OUT: when a fire was already put out in this run, the row does the ALT action instead
//   (TURN to ALT DIR, GO, or END) and the next count jumps to GO TO (0 = next row).
// SIDE RED mirrors every LEFT/RIGHT, so one table drives both teams (field Rev B is an exact mirror).
#pragma once

const uint8_t MAX_STEPS = 12;
enum : uint8_t { LN_CROSS = 0, LN_BAR = 1 };
enum : uint8_t { ACT_GO = 0, ACT_FIRE = 1, ACT_TURN = 2, ACT_END = 3 };
enum : uint8_t { DIR_LEFT = 0, DIR_RIGHT = 1 };
enum : uint8_t { IF_NONE = 0, IF_TURN = 1, IF_GO = 2, IF_END = 3 };

struct Step {
  uint8_t on, line, act, dir, ifout, altdir, gotoStep;
  uint16_t adv, wait;
};
Step steps[MAX_STEPS];

// default table = BLUE side, both fires possible (Field Rev B, see docs/USER_GUIDE.md)
// (kept in flash; the settings and the table in EEPROM can be changed from the app)
static const Step DEF_STEPS[MAX_STEPS] PROGMEM = {
  //                on line     act       dir        ifout    altdir     goto adv wait
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 0},      // 1  J: straight to Fire 2
    {1, LN_BAR,   ACT_FIRE, DIR_RIGHT, IF_NONE, DIR_LEFT, 0, 0, 0},      // 2  Fire 2 bar
    {1, LN_CROSS, ACT_TURN, DIR_RIGHT, IF_NONE, DIR_LEFT, 0, 0, 0},      // 3  J again: turn to the T line
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_TURN, DIR_LEFT, 7, 0, 0},      // 4  T: straight to Fire 1, or fire out -> turn LEFT, step 7
    {1, LN_BAR,   ACT_FIRE, DIR_RIGHT, IF_NONE, DIR_LEFT, 0, 0, 0},      // 5  Fire 1 bar
    {1, LN_CROSS, ACT_TURN, DIR_RIGHT, IF_NONE, DIR_LEFT, 0, 0, 0},      // 6  T again: turn south
    {1, LN_BAR,   ACT_END,  DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 3000},   // 7  water bar: stop 3 s, run to the end
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 0},
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 0},
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 0},
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 0},
    {1, LN_CROSS, ACT_GO,   DIR_LEFT,  IF_NONE, DIR_LEFT, 0, 0, 0},
};
void defaultSteps() { memcpy_P(steps, DEF_STEPS, sizeof(steps)); }

// ---------------- run-time variables ----------------
bool missionRun = false;              // this run follows the table
bool fireOut = false;                 // a fire was put out in this run
bool startPending = false;            // waiting for START_DELAY
bool evLatched = false;               // a line is being passed: do not count it again
uint8_t evOnCnt = 0, evOffCnt = 0;
unsigned long blankUntilMs = 0;       // no counting until then (after a turn)
uint8_t pendAct = ACT_GO, pendAfter = ACT_GO;
int8_t pendDir = 1;                   // already mirrored: +1 right, -1 left
int8_t fireUDir = 1;                  // U-turn direction after the FIRE step
unsigned long pendAdvMs = 0, pendWaitMs = 0;
// turn
bool turnSeenOff = false;
unsigned long turnMinMs = 0;
bool endAdvancing = false;            // last advance of the END action (drive on, then finish)

void setMotors(int l, int r);
void stopMotors();
void setServo(int a);
void enterState(State s);
void fail(ErrorCode e);
void resetPid();
void runPid(float dt);
void driveCross();
void startScan(bool fromGui);
static_assert(3 + 4 * PARAM_COUNT + 1 <= 512, "settings block would overlap the mission table in EEPROM");

int8_t dirSign(uint8_t d) {           // table direction -> +1 right / -1 left, mirrored for RED
  int8_t s = (d == DIR_RIGHT) ? 1 : -1;
  return prm[P_SIDE] > 0.5f ? -s : s;
}

uint8_t stepsUsed() { return min((uint8_t)prm[P_MIS_STEPS], MAX_STEPS); }
bool stepActive(uint8_t n) { return n >= 1 && n <= stepsUsed() && steps[n - 1].on; }   // n = 1-based count

// the line type the robot must stop for: BAR needs bar_min sensors, everything else cross_min
uint8_t needSensors() {
  uint8_t n = crossCount + 1;
  uint8_t cm = (uint8_t)prm[P_CROSS_MIN];
  if (stepActive(n) && steps[n - 1].line == LN_BAR) return max((uint8_t)prm[P_BAR_MIN], cm);
  return cm;
}

void resumeFollow() {
  resetPid(); baseSpd = prm[P_SPD_MIN]; calmSinceMs = nowMs;
  lostCnt = 0; foundCnt = 0; crossOnCnt = 0; crossOffCnt = 0; inCross = false; startPending = false;
  evLatched = true; evOnCnt = evOffCnt = 0;          // released when the pattern is gone
  crossEndMs = nowMs;
  blankUntilMs = nowMs + (unsigned long)prm[P_CURVE_MS];
  state = ST_FOLLOW_LINE; stateStartMs = nowMs;      // (no stopMotors: the next cycle sets the motors)
}

// ---------------- actions ----------------
void startStopWait(uint8_t after, unsigned long waitMs) {
  pendAfter = after; pendWaitMs = waitMs;
  enterState(ST_STOP_WAIT);
}

void startTurn(int8_t dir, bool uturn) {
  pendDir = dir; turnSeenOff = false;
  turnMinMs = (unsigned long)prm[uturn ? P_UTURN_MIN : P_TURN_MIN];
  enterState(uturn ? ST_UTURN : ST_TURN);
  setServo((int)prm[P_NOZ_ANG]);
  int s = (int)prm[P_TURN_SPD];
  setMotors(dir * s, -dir * s);
}

void startRunEnd() {
  resetPid(); baseSpd = prm[P_SPD_MIN]; lostCnt = 0;
  enterState(ST_RUN_END);
}

void finishMission() { missionRun = false; enterState(ST_COMPLETE); }

void startFireAction() {              // robot stands on the bar
  sprayCount = 0;
  if (fireOut) { startTurn(fireUDir, true); return; }       // the only fire is out already: just turn back
  startScan(remoteRun);
}

// called when the sprayer / scan is over
void missionFireDone(bool out) {
  if (out) fireOut = true;
  startTurn(fireUDir, true);
}

void afterAdvance() {
  switch (pendAct) {
    case ACT_TURN: startTurn(pendDir, false); break;
    case ACT_FIRE: startStopWait(ACT_FIRE, pendWaitMs); break;
    case ACT_END:  startStopWait(ACT_END, pendWaitMs); break;
    default: resumeFollow(); break;
  }
}

void beginAction(uint8_t act, int8_t dir, unsigned long advMs, unsigned long waitMs) {
  pendAct = act; pendDir = dir; pendWaitMs = waitMs;
  if (act == ACT_TURN && advMs == 0) advMs = (unsigned long)prm[P_TURN_ADV];
  if (act == ACT_FIRE) fireUDir = dir;
  if (act == ACT_GO && advMs == 0) return;                   // GO: nothing to do, the cross is passed straight
  pendAdvMs = advMs;
  if (advMs == 0) { afterAdvance(); return; }
  enterState(ST_ADVANCE);                                    // drive straight first
  driveCross();
}

// a line was counted
void missionLineEvent() {
  if (crossCount < 255) crossCount++;
  uint8_t n = crossCount;
  if (!stepActive(n)) return;                                // counted, drive straight
  const Step &st = steps[n - 1];
  uint8_t act = st.act;
  int8_t dir = dirSign(st.dir);
  uint8_t jump = 0;
  if (prm[P_ALT_EN] > 0.5f && fireOut && st.ifout != IF_NONE) {   // fire is out already: ALT action
    jump = st.gotoStep;
    if (st.ifout == IF_TURN) { act = ACT_TURN; dir = dirSign(st.altdir); }
    else if (st.ifout == IF_GO) act = ACT_GO;
    else act = ACT_END;
  }
  if (jump >= 1 && jump <= MAX_STEPS) crossCount = jump - 1;      // the next line is count 'jump'
  beginAction(act, dir, st.adv, st.wait);
}

// ---------------- state handlers ----------------
void handleAdvance() {
  driveCross();
  if (nowMs - stateStartMs < pendAdvMs) return;
  if (endAdvancing) { endAdvancing = false; finishMission(); return; }
  afterAdvance();
}

const unsigned long STOP_SETTLE_MS = 300;   // wheels need a moment to stop after the brake pulse

void handleStopWait() {
  unsigned long t = nowMs - stateStartMs;
  unsigned long b = (unsigned long)prm[P_BRAKE_MS];
  if (t < b) { int s = (int)prm[P_BRAKE_SPD]; setMotors(-s, -s); return; }
  if (pwmL || pwmR) stopMotors();
  if (t < b + STOP_SETTLE_MS + pendWaitMs) return;      // WAIT counts from the moment the robot really stands still
  if (pendAfter == ACT_FIRE) startFireAction();
  else startRunEnd();
}

void handleTurn() {
  unsigned long t = nowMs - stateStartMs;
  if (t >= (unsigned long)prm[P_TURN_TO]) { fail(ERR_TURN_TIMEOUT); return; }
  bool centre = (lineMask >> 2) & 1;                          // S3, the middle sensor
  if (!centre) turnSeenOff = true;                            // the middle sensor has left the old line
  // done: the new line is under the middle sensor and the robot points along it
  if (t >= turnMinMs && turnSeenOff && centre && fabs(linePos) <= 0.6f) {
    stopMotors();
    resumeFollow();
    return;
  }
  int s = (int)prm[P_TURN_SPD];
  setMotors(pendDir * s, -pendDir * s);
}

void handleRunEnd(float dt) {
  if (lineCount >= (uint8_t)prm[P_CROSS_MIN]) { driveCross(); lostCnt = 0; return; }   // bars: straight over them
  if (lineCount == 0) {
    if (++lostCnt >= (uint8_t)prm[P_LOST_CYC]) {
      if (prm[P_END_ADV] > 0) {                               // drive on a little, then stop
        pendAdvMs = (unsigned long)prm[P_END_ADV]; endAdvancing = true;
        enterState(ST_ADVANCE); driveCross();
      } else finishMission();
    }
    return;
  }
  lostCnt = 0;
  runPid(dt);
}

// ---------------- EEPROM (after the settings block) ----------------
const uint16_t EE_MIS_ADDR = 512;
const uint16_t EE_MIS_MAGIC = 0xFB31;

uint8_t crc8(const uint8_t *d, uint16_t n);

bool loadSteps() {
  defaultSteps();
  uint16_t magic; EEPROM.get(EE_MIS_ADDR, magic);
  if (magic != EE_MIS_MAGIC) return false;
  Step tmp[MAX_STEPS];
  for (uint16_t i = 0; i < sizeof(tmp); i++) ((uint8_t *)tmp)[i] = EEPROM.read(EE_MIS_ADDR + 2 + i);
  if (EEPROM.read(EE_MIS_ADDR + 2 + sizeof(tmp)) != crc8((uint8_t *)tmp, sizeof(tmp))) return false;
  memcpy(steps, tmp, sizeof(steps));
  return true;
}

void saveSteps() {
  uint16_t magic = EE_MIS_MAGIC; EEPROM.put(EE_MIS_ADDR, magic);
  for (uint16_t i = 0; i < sizeof(steps); i++) EEPROM.update(EE_MIS_ADDR + 2 + i, ((uint8_t *)steps)[i]);
  EEPROM.update(EE_MIS_ADDR + 2 + sizeof(steps), crc8((uint8_t *)steps, sizeof(steps)));
}
