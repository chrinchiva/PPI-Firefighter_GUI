// Comms.h - non-blocking serial protocol and EEPROM storage
// Frame:  $payload*HH\n    HH = XOR of payload bytes, hex
// PC -> robot: $id,CMD[,args]*HH      id 1..65535 (0 = no reply wanted)
// robot -> PC: A ack, T telemetry, P parameter, E end of list, I info, W pong
#pragma once

// ================= EEPROM =================
const uint16_t EE_MAGIC = 0xFB20;

uint8_t crc8(const uint8_t *d, uint16_t n) {
  uint8_t c = 0x5A;
  while (n--) { c ^= *d++; for (uint8_t i = 0; i < 8; i++) c = (c & 0x80) ? (c << 1) ^ 0x07 : (c << 1); }
  return c;
}

void defaultParams() {
  for (uint8_t i = 0; i < PARAM_COUNT; i++) prm[i] = pgm_read_float(&PARAM_INFO[i].def);
}

bool loadParams() {
  defaultParams();
  uint16_t magic; EEPROM.get(0, magic);
  if (magic != EE_MAGIC || EEPROM.read(2) != PARAM_COUNT) return false;
  float tmp[PARAM_COUNT];
  for (uint16_t i = 0; i < sizeof(tmp); i++) ((uint8_t *)tmp)[i] = EEPROM.read(3 + i);
  if (EEPROM.read(3 + sizeof(tmp)) != crc8((uint8_t *)tmp, sizeof(tmp))) return false;
  for (uint8_t i = 0; i < PARAM_COUNT; i++)
    prm[i] = constrain(tmp[i], pgm_read_float(&PARAM_INFO[i].lo), pgm_read_float(&PARAM_INFO[i].hi));
  return true;
}

void saveParams() {            // blocking (EEPROM), only allowed while not driving
  uint16_t magic = EE_MAGIC; EEPROM.put(0, magic);
  EEPROM.update(2, PARAM_COUNT);
  for (uint16_t i = 0; i < sizeof(prm); i++) EEPROM.update(3 + i, ((uint8_t *)prm)[i]);
  EEPROM.update(3 + sizeof(prm), crc8((uint8_t *)prm, sizeof(prm)));
}

// ================= TX (never blocks the control loop) =================
char tx[160];
uint8_t txLen = 0, txPos = 0;
bool machineMode = false;

void txChar(char c) { if (txLen < sizeof(tx) - 6) tx[txLen++] = c; }
void txStr(const char *s) { while (*s) txChar(*s++); }
void txP(const __FlashStringHelper *f) {
  const char *p = reinterpret_cast<const char *>(f);
  char c; while ((c = pgm_read_byte(p++))) txChar(c);
}
void txInt(long v) { char b[12]; ltoa(v, b, 10); txStr(b); }
void txFlt(float v, uint8_t dec) { char b[16]; dtostrf(v, 1, dec, b); txStr(b); }
void txC(long v) { txChar(','); txInt(v); }
void txName(uint8_t i) { char n[11]; memcpy_P(n, PARAM_INFO[i].name, sizeof(n)); n[10] = 0; txStr(n); }

void frameBegin(char type) { txLen = txPos = 0; txChar('$'); txChar(type); }
void frameEnd() {
  uint8_t cs = 0;
  for (uint8_t i = 1; i < txLen; i++) cs ^= (uint8_t)tx[i];
  const char *hex = "0123456789ABCDEF";
  tx[txLen++] = '*'; tx[txLen++] = hex[cs >> 4]; tx[txLen++] = hex[cs & 15]; tx[txLen++] = '\n';
}
void lineEnd() { tx[txLen++] = '\n'; }

struct Ack { uint16_t id; uint8_t code; int8_t param; };
Ack acks[4];
uint8_t ackHead = 0, ackCount = 0;
void pushAck(uint16_t id, uint8_t code, int8_t param = -1) {
  if (!id || ackCount >= 4) return;
  Ack &a = acks[(ackHead + ackCount) & 3];
  a.id = id; a.code = code; a.param = param; ackCount++;
}

int16_t dumpIdx = -1, misDumpIdx = -1;
bool infoPending = false;
uint8_t humanPart = 0, helpPart = 0;
unsigned long lastTeleMs = 0;
uint16_t teleSeq = 0;

const __FlashStringHelper *stateName(uint8_t s) {
  switch (s) {
    case ST_WAIT_START: return F("WAIT_START");
    case ST_FOLLOW_LINE: return F("FOLLOW_LINE");
    case ST_RECOVER_LINE: return F("RECOVER_LINE");
    case ST_SCAN_FIRE: return F("SCAN_FIRE");
    case ST_AIM: return F("AIM");
    case ST_SPRAY: return F("SPRAY");
    case ST_VERIFY_FIRE: return F("VERIFY_FIRE");
    case ST_COMPLETE: return F("COMPLETE");
    case ST_NO_FIRE_FOUND: return F("NO_FIRE_FOUND");
    case ST_ERROR: return F("ERROR");
    case ST_ADVANCE: return F("ADVANCE");
    case ST_TURN: return F("TURN");
    case ST_UTURN: return F("UTURN");
    case ST_STOP_WAIT: return F("STOP_WAIT");
    case ST_RUN_END: return F("RUN_END");
    default: return F("TEST");
  }
}
const __FlashStringHelper *errorName(uint8_t e) {
  switch (e) {
    case ERR_LINE_LOST: return F("LINE_LOST");
    case ERR_CROSS_STUCK: return F("CROSS_STUCK");
    case ERR_AIM_TIMEOUT: return F("AIM_TIMEOUT");
    case ERR_FIRE_NOT_OUT: return F("FIRE_NOT_OUT");
    case ERR_PC_LINK_LOST: return F("PC_LINK_LOST");
    case ERR_TURN_TIMEOUT: return F("TURN_TIMEOUT");
    default: return F("NONE");
  }
}

uint8_t flagBits() {
  uint8_t f = 0;
  if (prm[P_ADAPT] > 0.5f) f |= 1;
  if (oscillating) f |= 2;
  if (stableFast) f |= 4;
  if (inCross) f |= 8;
  if (pumpOn) f |= 16;
  if (isFire(flameRaw)) f |= 32;
  if (tuneRun) f |= 64;
  if (remoteRun) f |= 128;
  return f;
}

void buildTelemetry() {
  frameBegin('T');
  txC(teleSeq++); txC(nowMs); txC(state); txC(lineMask);
  txC((long)(linePos * 100)); txC((long)(lineErr * 100));
  txC((long)(pidP * 10)); txC((long)(pidI * 10)); txC((long)(pidD * 10)); txC((long)(corr * 10));
  txC((long)(kp * 100)); txC((long)(ki * 100)); txC((long)(kd * 100));
  txC((long)baseSpd); txC(pwmL); txC(pwmR);
  txC(crossCount); txC(flameRaw); txC(servoAngle); txC(sprayCount);
  txC(errorCode); txC(flagBits()); txC(loopMaxUs);
  frameEnd();
  loopMaxUs = 0;
}

void buildHuman(uint8_t part) {
  txLen = txPos = 0;
  if (part == 1) {
    txP(stateName(state)); txP(F(" S1-S5="));
    for (uint8_t i = 0; i < 5; i++) txChar((lineMask >> i) & 1 ? '1' : '0');
    txP(F(" POS=")); txFlt(linePos, 2); txP(F(" ERR=")); txFlt(lineErr, 2);
    txP(F(" P=")); txFlt(pidP, 1); txP(F(" I=")); txFlt(pidI, 1); txP(F(" D=")); txFlt(pidD, 1);
    txP(F(" Kp=")); txFlt(kp, 1); txP(F(" Ki=")); txFlt(ki, 1); txP(F(" Kd=")); txFlt(kd, 1);
  } else {
    txP(F("  PWM L=")); txInt(pwmL); txP(F(" R=")); txInt(pwmR);
    txP(F(" CROSS=")); txInt(crossCount); txP(F(" FLAME=")); txInt(flameRaw);
    txP(F(" SERVO=")); txInt(servoAngle); txP(F(" SPRAY=")); txInt(sprayCount);
    txP(F(" REASON=")); txP(errorName(errorCode));
  }
  lineEnd();
}

void serviceTx() {
  if (txPos < txLen) {                       // drain only what fits: no waiting
    int room = Serial.availableForWrite();
    if (room > 0) {
      uint8_t n = min((int)(txLen - txPos), room);
      Serial.write((const uint8_t *)tx + txPos, n);
      txPos += n;
    }
    return;
  }
  if (ackCount) {
    Ack a = acks[ackHead]; ackHead = (ackHead + 1) & 3; ackCount--;
    if (machineMode) {
      frameBegin('A'); txC(a.id); txC(a.code);
      if (a.param >= 0) { txC(a.param); txChar(','); txFlt(prm[a.param], 3); }
      frameEnd();
    }
    return;
  }
  if (infoPending) { infoPending = false; frameBegin('I'); txP(F(",FireBot," FW_VERSION)); txC(PARAM_COUNT); frameEnd(); return; }
  if (dumpIdx >= 0) {
    if (dumpIdx >= PARAM_COUNT) {
      dumpIdx = -1;
      if (machineMode) { frameBegin('E'); txC(PARAM_COUNT); frameEnd(); }
      return;
    }
    if (machineMode) {
      frameBegin('P'); txC(dumpIdx); txChar(','); txName(dumpIdx); txChar(','); txFlt(prm[dumpIdx], 3); frameEnd();
    } else {
      txLen = txPos = 0; txName(dumpIdx); txP(F(" = ")); txFlt(prm[dumpIdx], 3); lineEnd();
    }
    dumpIdx++;
    return;
  }
  if (misDumpIdx >= 0) {                     // mission table: $M,i,on,line,act,dir,adv,wait,ifout,altdir,goto  then $X,n
    if (misDumpIdx >= MAX_STEPS) {
      misDumpIdx = -1;
      if (machineMode) { frameBegin('X'); txC(MAX_STEPS); frameEnd(); }
      return;
    }
    if (machineMode) {
      const Step &s = steps[misDumpIdx];
      frameBegin('M'); txC(misDumpIdx); txC(s.on); txC(s.line); txC(s.act); txC(s.dir);
      txC(s.adv); txC(s.wait); txC(s.ifout); txC(s.altdir); txC(s.gotoStep); frameEnd();
    }
    misDumpIdx++;
    return;
  }
  if (!machineMode && helpPart) {
    helpPart = 0; txLen = txPos = 0;
    txP(F("Commands: START STOP TUNE SCAN GET MGET SET <name> <value> SAVE LOAD DEF TEST <0|1>")); lineEnd();
    return;
  }
  if (machineMode) {
    if (nowMs - lastTeleMs >= (unsigned long)prm[P_TELE_MS]) { lastTeleMs = nowMs; buildTelemetry(); }
  } else {
    if (humanPart == 1) { humanPart = 0; buildHuman(2); }
    else if (nowMs - lastTeleMs >= 300) { lastTeleMs = nowMs; humanPart = 1; buildHuman(1); }
  }
}

// ================= COMMANDS =================
bool isIdle() {
  return state == ST_WAIT_START || state == ST_COMPLETE || state == ST_NO_FIRE_FOUND || state == ST_ERROR;
}

int8_t findParam(const char *name) {
  for (uint8_t i = 0; i < PARAM_COUNT; i++) if (strcmp_P(name, PARAM_INFO[i].name) == 0) return i;
  return -1;
}

// argv[0] = command word
uint8_t execute(uint8_t argc, char **argv, bool framed, int8_t &echoParam) {
  const char *c = argv[0];
  if (!strcmp_P(c, PSTR("HB")) || !strcmp_P(c, PSTR("PING"))) return ACK_OK;
  if (!strcmp_P(c, PSTR("HELLO"))) { machineMode = true; infoPending = true; return ACK_OK; }
  if (!strcmp_P(c, PSTR("BYE"))) { machineMode = false; return ACK_OK; }
  if (!strcmp_P(c, PSTR("HELP"))) { helpPart = 1; return ACK_OK; }
  if (!strcmp_P(c, PSTR("GET"))) { dumpIdx = 0; return ACK_OK; }
  if (!strcmp_P(c, PSTR("STOP"))) { stopRun(); return ACK_OK; }
  if (!strcmp_P(c, PSTR("MGET"))) { misDumpIdx = 0; return ACK_OK; }
  if (!strcmp_P(c, PSTR("MSET"))) {          // MSET,i,on,line,act,dir,adv,wait,ifout,altdir,goto   (not while driving)
    if (!isIdle() && state != ST_TEST) return ACK_BAD_STATE;
    if (argc < 11) return ACK_BAD_ARG;
    long v[10];
    for (uint8_t k = 0; k < 10; k++) {
      const char *p = argv[k + 1];
      if (*p == '-') p++;
      if (!*p) return ACK_BAD_ARG;
      for (const char *q = p; *q; q++) if (*q < '0' || *q > '9') return ACK_BAD_ARG;
      v[k] = atol(argv[k + 1]);
    }
    if (v[0] < 0 || v[0] >= MAX_STEPS) return ACK_BAD_ARG;
    Step &s = steps[v[0]];
    s.on = v[1] ? 1 : 0;
    s.line = constrain(v[2], 0, 1); s.act = constrain(v[3], 0, 3); s.dir = constrain(v[4], 0, 1);
    s.adv = constrain(v[5], 0, 5000); s.wait = constrain(v[6], 0, 60000);
    s.ifout = constrain(v[7], 0, 3); s.altdir = constrain(v[8], 0, 1); s.gotoStep = constrain(v[9], 0, MAX_STEPS);
    return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("MJUMP")) || !strcmp_P(c, PSTR("MSKIP"))) {   // coach tools while a mission runs
    if (!missionRun || state != ST_FOLLOW_LINE) return ACK_BAD_STATE;
    if (c[1] == 'J') crossCount = constrain((int)prm[P_START_AT], 1, (int)MAX_STEPS) - 1;   // back to 'start at count'
    else if (crossCount < 255) crossCount++;                                                  // this step is skipped
    return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("SET"))) {
    if (argc < 3) return ACK_BAD_ARG;
    int8_t i = findParam(argv[1]);
    if (i < 0) return ACK_BAD_ARG;
    char *end; float v = (float)strtod(argv[2], &end);
    if (end == argv[2] || *end || isnan(v) || isinf(v)) return ACK_BAD_ARG;
    prm[i] = constrain(v, pgm_read_float(&PARAM_INFO[i].lo), pgm_read_float(&PARAM_INFO[i].hi));
    echoParam = i;
    if (state != ST_FOLLOW_LINE) resetAdaptive();
    if (i == P_INV_L || i == P_INV_R || i == P_TRIM_L || i == P_TRIM_R) setMotors(pwmL, pwmR);
    return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("START")) || !strcmp_P(c, PSTR("TUNE"))) {
    bool tune = c[0] == 'T';
    if (state == ST_FOLLOW_LINE || state == ST_RECOVER_LINE) return tune == tuneRun ? ACK_OK : ACK_BAD_STATE;
    if (!isIdle()) return ACK_BAD_STATE;
    startRun(tune, framed);
    return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("SCAN"))) {          // fire sequence without the line (bench test)
    if (!isIdle()) return ACK_BAD_STATE;
    resetMission(); tuneRun = false; startScan(framed);
    return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("SAVE"))) { if (!isIdle() && state != ST_TEST) return ACK_BAD_STATE; stopMotors(); saveParams(); saveSteps(); return ACK_OK; }
  if (!strcmp_P(c, PSTR("LOAD"))) { if (!isIdle()) return ACK_BAD_STATE; bool ok = loadParams(); loadSteps(); resetAdaptive(); dumpIdx = 0; return ok ? ACK_OK : ACK_BAD_ARG; }
  if (!strcmp_P(c, PSTR("DEF")))  { if (!isIdle()) return ACK_BAD_STATE; defaultParams(); defaultSteps(); resetAdaptive(); dumpIdx = 0; return ACK_OK; }
  if (!strcmp_P(c, PSTR("TEST"))) {
    if (argc < 2) return ACK_BAD_ARG;
    if (atoi(argv[1])) { if (state == ST_TEST) return ACK_OK; if (!isIdle()) return ACK_BAD_STATE; errorCode = ERR_NONE; enterState(ST_TEST); }
    else if (state == ST_TEST) stopRun();
    return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("MOT"))) {
    if (state != ST_TEST) return ACK_BAD_STATE;
    if (argc < 3) return ACK_BAD_ARG;
    testMotorMs = nowMs; setMotors(atoi(argv[1]), atoi(argv[2])); return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("SRV"))) {
    if (state != ST_TEST) return ACK_BAD_STATE;
    if (argc < 2) return ACK_BAD_ARG;
    setServo(atoi(argv[1])); return ACK_OK;
  }
  if (!strcmp_P(c, PSTR("PUMP"))) {
#if ENABLE_PUMP_TEST
    if (state != ST_TEST) return ACK_BAD_STATE;
    if (argc < 2) return ACK_BAD_ARG;
    long ms = atol(argv[1]);
    if (ms <= 0) { pumpTestActive = false; applyPump(); return ACK_OK; }
    if ((long)(nowMs - pumpTestReadyMs) < 0) return ACK_COOLDOWN;
    ms = min(ms, (long)PUMP_TEST_MAX_MS);
    pumpTestActive = true; pumpTestEndMs = nowMs + ms; pumpTestReadyMs = nowMs + ms + PUMP_TEST_COOLDOWN_MS;
    applyPump(); return ACK_OK;
#else
    return ACK_DISABLED;
#endif
  }
  return ACK_UNKNOWN;
}

int hexVal(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

uint16_t lastCmdId = 0;
uint8_t lastCmdCode = 0;

void handleLine(char *s, uint8_t len) {
  bool framed = s[0] == '$';
  if (framed) {
    if (len < 6 || s[len - 3] != '*') return;
    int h = hexVal(s[len - 2]), l = hexVal(s[len - 1]);
    uint8_t cs = 0;
    for (uint8_t i = 1; i < len - 3; i++) cs ^= (uint8_t)s[i];
    if (h < 0 || l < 0 || cs != (uint8_t)(h * 16 + l)) return;   // corrupted: PC will retry
    s[len - 3] = 0; s++;
    lastHostMs = nowMs;
  } else if (strchr(s, '*')) return;

  char *argv[12]; uint8_t argc = 0;
  for (char *t = strtok(s, framed ? "," : " ,"); t && argc < 12; t = strtok(NULL, framed ? "," : " ,")) argv[argc++] = t;
  if (!argc) return;

  uint16_t id = 0; char **a = argv;
  if (framed) {
    if (argc < 2) return;
    id = (uint16_t)atol(argv[0]); a++; argc--;
    if (id && id == lastCmdId && strcmp_P(a[0], PSTR("HELLO"))) { pushAck(id, lastCmdCode); return; }  // repeated frame: do not run twice
  } else {
    for (char *p = a[0]; *p; p++) *p = toupper(*p);
  }
  int8_t echo = -1;
  uint8_t code = execute(argc, a, framed, echo);
  if (framed) {
    if (id) { lastCmdId = id; lastCmdCode = code; pushAck(id, code, echo); }
  } else {
    if (code == ACK_OK && echo >= 0) { /* shown by next GET */ }
    if (code != ACK_OK) helpPart = 1;
  }
}

void serviceRx() {
  static char rx[56];
  static uint8_t n = 0;
  static bool overflow = false;
  uint8_t budget = 32;                       // bounded work per loop
  while (budget-- && Serial.available() > 0) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (n && !overflow) { rx[n] = 0; handleLine(rx, n); }
      n = 0; overflow = false;
      return;                                // at most one command per loop
    }
    if (c == '$') { n = 0; overflow = false; }
    if (n < sizeof(rx) - 1) rx[n++] = c; else overflow = true;
  }
}
