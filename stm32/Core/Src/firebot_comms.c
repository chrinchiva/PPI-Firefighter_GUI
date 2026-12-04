/* firebot_comms.c - USART2 protocol (115200 8N1), interrupt driven, never blocks.
 * Frame:  $payload*HH\n   HH = XOR of the payload bytes.  Same protocol as the Arduino version. */
#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "firebot_internal.h"

extern UART_HandleTypeDef huart2;

/* ================= RX (interrupt -> ring buffer) ================= */
static volatile uint8_t ring[256];
static volatile uint8_t ringHead = 0;
static uint8_t ringTail = 0;
static uint8_t rxByte;

static void rxArm(void) { HAL_UART_Receive_IT(&huart2, &rxByte, 1); }

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart) {
  if (huart->Instance != USART2) return;
  uint8_t next = (uint8_t)(ringHead + 1);
  if (next != ringTail) { ring[ringHead] = rxByte; ringHead = next; }
  rxArm();
}
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart) {
  if (huart->Instance == USART2) rxArm();                 /* recover after noise / overrun */
}

bool commsIrqOk(void) { return NVIC_GetEnableIRQ(USART2_IRQn) != 0; }
void commsInit(void) { rxArm(); }

/* ================= TX ================= */
static char tx[200];
static uint16_t txLen = 0;
static bool txPending = false, machineMode = false;

static void txChar(char c) { if (txLen < sizeof(tx) - 6) tx[txLen++] = c; }
static void txStr(const char *s) { while (*s) txChar(*s++); }
static void txUint(uint32_t v) {
  char b[11]; int n = 0;
  do { b[n++] = (char)('0' + v % 10U); v /= 10U; } while (v);
  while (n) txChar(b[--n]);
}
static void txInt(long v) { if (v < 0) { txChar('-'); txUint((uint32_t)(-v)); } else txUint((uint32_t)v); }
static void txFlt(float v, int dec) {
  uint32_t mul = 1; for (int i = 0; i < dec; i++) mul *= 10U;
  if (v < 0) { txChar('-'); v = -v; }
  uint32_t s = (uint32_t)(v * (float)mul + 0.5f);
  txUint(s / mul);
  if (dec) { txChar('.'); for (uint32_t m = mul / 10U; m; m /= 10U) txChar((char)('0' + (s / m) % 10U)); }
}
static void txC(long v) { txChar(','); txInt(v); }

static void frameBegin(char type) { txLen = 0; txChar('$'); txChar(type); }
static void frameEnd(void) {
  uint8_t cs = 0;
  for (uint16_t i = 1; i < txLen; i++) cs ^= (uint8_t)tx[i];
  static const char hex[] = "0123456789ABCDEF";
  tx[txLen++] = '*'; tx[txLen++] = hex[cs >> 4]; tx[txLen++] = hex[cs & 15]; tx[txLen++] = '\n';
  txPending = true;
}
static void lineEnd(void) { tx[txLen++] = '\r'; tx[txLen++] = '\n'; txPending = true; }

typedef struct { uint16_t id; uint8_t code; int16_t param; } Ack;
static Ack acks[4];
static uint8_t ackHead = 0, ackCount = 0;
static void pushAck(uint16_t id, uint8_t code, int param) {
  if (!id || ackCount >= 4) return;
  Ack *a = &acks[(ackHead + ackCount) & 3];
  a->id = id; a->code = code; a->param = (int16_t)param; ackCount++;
}

static int dumpIdx = -1;
static bool infoPending = false;
static uint8_t humanPart = 0, helpPart = 0;
static uint32_t lastTeleMs = 0;
static uint16_t teleSeq = 0;

static const char *const STATE_NAMES[] = {"WAIT_START", "FOLLOW_LINE", "RECOVER_LINE", "SCAN_FIRE", "AIM",
  "SPRAY", "VERIFY_FIRE", "COMPLETE", "NO_FIRE_FOUND", "ERROR", "TEST"};
static const char *const ERROR_NAMES[] = {"NONE", "LINE_LOST", "CROSS_STUCK", "AIM_TIMEOUT", "FIRE_NOT_OUT", "PC_LINK_LOST"};

static uint8_t flagBits(void) {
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

static void buildTelemetry(void) {
  frameBegin('T');
  txC(teleSeq++); txC((long)(nowMs & 0x7FFFFFFF)); txC(state); txC(lineMask);
  txC((long)(linePos * 100)); txC((long)(lineErr * 100));
  txC((long)(pidP * 10)); txC((long)(pidI * 10)); txC((long)(pidD * 10)); txC((long)(corr * 10));
  txC((long)(kp * 100)); txC((long)(ki * 100)); txC((long)(kd * 100));
  txC((long)baseSpd); txC(pwmL); txC(pwmR);
  txC(crossCount); txC(flameRaw); txC(servoAngle); txC(sprayCount);
  txC(errorCode); txC(flagBits()); txC((long)loopMaxUs);
  frameEnd();
  loopMaxUs = 0;
}

static void buildHuman(uint8_t part) {
  txLen = 0;
  if (part == 1) {
    txStr(STATE_NAMES[state]); txStr(" S1-S5=");
    for (int i = 0; i < 5; i++) txChar((lineMask >> i) & 1 ? '1' : '0');
    txStr(" POS="); txFlt(linePos, 2); txStr(" ERR="); txFlt(lineErr, 2);
    txStr(" P="); txFlt(pidP, 1); txStr(" I="); txFlt(pidI, 1); txStr(" D="); txFlt(pidD, 1);
    txStr(" Kp="); txFlt(kp, 1); txStr(" Ki="); txFlt(ki, 1); txStr(" Kd="); txFlt(kd, 1);
  } else {
    txStr("  PWM L="); txInt(pwmL); txStr(" R="); txInt(pwmR);
    txStr(" CROSS="); txInt(crossCount); txStr(" FLAME="); txInt(flameRaw);
    txStr(" SERVO="); txInt(servoAngle); txStr(" SPRAY="); txInt(sprayCount);
    txStr(" REASON="); txStr(ERROR_NAMES[errorCode]);
  }
  lineEnd();
}

static void buildNext(void) {
  if (ackCount) {
    Ack a = acks[ackHead]; ackHead = (ackHead + 1) & 3; ackCount--;
    if (machineMode) {
      frameBegin('A'); txC(a.id); txC(a.code);
      if (a.param >= 0) { txC(a.param); txChar(','); txFlt(prm[a.param], 3); }
      frameEnd();
    }
    return;
  }
  if (infoPending) { infoPending = false; frameBegin('I'); txStr(",FireBot," FW_VERSION); txC(PARAM_COUNT); frameEnd(); return; }
  if (dumpIdx >= 0) {
    if (dumpIdx >= PARAM_COUNT) { dumpIdx = -1; if (machineMode) { frameBegin('E'); txC(PARAM_COUNT); frameEnd(); } return; }
    if (machineMode) { frameBegin('P'); txC(dumpIdx); txChar(','); txStr(PARAM_INFO[dumpIdx].name); txChar(','); txFlt(prm[dumpIdx], 3); frameEnd(); }
    else { txLen = 0; txStr(PARAM_INFO[dumpIdx].name); txStr(" = "); txFlt(prm[dumpIdx], 3); lineEnd(); }
    dumpIdx++;
    return;
  }
  if (!machineMode && helpPart) {
    helpPart = 0; txLen = 0;
    txStr("Commands: START STOP TUNE SCAN GET SET <name> <value> SAVE LOAD DEF TEST <0|1>"); lineEnd();
    return;
  }
  if (machineMode) {
    if (nowMs - lastTeleMs >= (uint32_t)prm[P_TELE_MS]) { lastTeleMs = nowMs; buildTelemetry(); }
  } else {
    if (humanPart == 1) { humanPart = 0; buildHuman(2); }
    else if (nowMs - lastTeleMs >= 300U) { lastTeleMs = nowMs; humanPart = 1; buildHuman(1); }
  }
}

void serviceTx(void) {
  if (huart2.RxState == HAL_UART_STATE_READY) rxArm();
  if (huart2.gState != HAL_UART_STATE_READY) return;      /* previous message still going out */
  if (!txPending) buildNext();
  if (txPending && HAL_UART_Transmit_IT(&huart2, (uint8_t *)tx, txLen) == HAL_OK) txPending = false;
}

/* ================= COMMANDS ================= */
static int findParam(const char *name) {
  for (int i = 0; i < PARAM_COUNT; i++) if (strcmp(name, PARAM_INFO[i].name) == 0) return i;
  return -1;
}

static uint8_t execute(int argc, char **argv, bool framed, int *echo) {
  const char *c = argv[0];
  if (!strcmp(c, "HB") || !strcmp(c, "PING")) return ACK_OK;
  if (!strcmp(c, "HELLO")) { machineMode = true; infoPending = true; return ACK_OK; }
  if (!strcmp(c, "BYE")) { machineMode = false; return ACK_OK; }
  if (!strcmp(c, "HELP")) { helpPart = 1; return ACK_OK; }
  if (!strcmp(c, "GET")) { dumpIdx = 0; return ACK_OK; }
  if (!strcmp(c, "STOP")) { stopRun(); return ACK_OK; }
  if (!strcmp(c, "SET")) {
    if (argc < 3) return ACK_BAD_ARG;
    int i = findParam(argv[1]);
    if (i < 0) return ACK_BAD_ARG;
    char *end; float v = strtof(argv[2], &end);
    if (end == argv[2] || *end || isnan(v) || isinf(v)) return ACK_BAD_ARG;
    prm[i] = v < PARAM_INFO[i].lo ? PARAM_INFO[i].lo : v > PARAM_INFO[i].hi ? PARAM_INFO[i].hi : v;
    *echo = i; paramChanged(i);
    return ACK_OK;
  }
  if (!strcmp(c, "START") || !strcmp(c, "TUNE")) {
    bool tune = c[0] == 'T';
    if (state == ST_FOLLOW_LINE || state == ST_RECOVER_LINE) return tune == tuneRun ? ACK_OK : ACK_BAD_STATE;
    if (!isIdle()) return ACK_BAD_STATE;
    startRun(tune, framed);
    return ACK_OK;
  }
  if (!strcmp(c, "SCAN")) { if (!isIdle()) return ACK_BAD_STATE; startBenchScan(framed); return ACK_OK; }
  if (!strcmp(c, "SAVE")) { if (!isIdle() && state != ST_TEST) return ACK_BAD_STATE; stopMotors(); return saveParams() ? ACK_OK : ACK_BAD_ARG; }
  if (!strcmp(c, "LOAD")) { if (!isIdle()) return ACK_BAD_STATE; bool ok = loadParams(); resetAdaptive(); dumpIdx = 0; return ok ? ACK_OK : ACK_BAD_ARG; }
  if (!strcmp(c, "DEF"))  { if (!isIdle()) return ACK_BAD_STATE; defaultParams(); resetAdaptive(); dumpIdx = 0; return ACK_OK; }
  if (!strcmp(c, "TEST")) {
    if (argc < 2) return ACK_BAD_ARG;
    if (atoi(argv[1])) { if (state == ST_TEST) return ACK_OK; if (!isIdle()) return ACK_BAD_STATE; enterTest(); }
    else if (state == ST_TEST) stopRun();
    return ACK_OK;
  }
  if (!strcmp(c, "MOT")) { if (state != ST_TEST) return ACK_BAD_STATE; if (argc < 3) return ACK_BAD_ARG; testMotors(atoi(argv[1]), atoi(argv[2])); return ACK_OK; }
  if (!strcmp(c, "SRV")) { if (state != ST_TEST) return ACK_BAD_STATE; if (argc < 2) return ACK_BAD_ARG; testServo(atoi(argv[1])); return ACK_OK; }
  if (!strcmp(c, "PUMP")) { if (state != ST_TEST) return ACK_BAD_STATE; if (argc < 2) return ACK_BAD_ARG; return testPump(atol(argv[1])); }
  return ACK_UNKNOWN;
}

static int hexVal(char c) { if (c >= '0' && c <= '9') return c - '0'; if (c >= 'A' && c <= 'F') return c - 'A' + 10; return -1; }
static uint16_t lastCmdId = 0;
static uint8_t lastCmdCode = 0;

static void handleLine(char *s, int len) {
  bool framed = s[0] == '$';
  if (framed) {
    if (len < 6 || s[len - 3] != '*') return;
    int h = hexVal(s[len - 2]), l = hexVal(s[len - 1]);
    uint8_t cs = 0;
    for (int i = 1; i < len - 3; i++) cs ^= (uint8_t)s[i];
    if (h < 0 || l < 0 || cs != (uint8_t)(h * 16 + l)) return;       /* damaged: the PC repeats it */
    s[len - 3] = 0; s++;
    lastHostMs = nowMs;
  } else if (strchr(s, '*')) return;
  char *argv[5]; int argc = 0;
  const char *sep = framed ? "," : " ,";
  for (char *t = strtok(s, sep); t && argc < 5; t = strtok(NULL, sep)) argv[argc++] = t;
  if (!argc) return;
  uint16_t id = 0; char **a = argv;
  if (framed) {
    if (argc < 2) return;
    id = (uint16_t)atol(argv[0]); a++; argc--;
    if (id && id == lastCmdId && strcmp(a[0], "HELLO")) { pushAck(id, lastCmdCode, -1); return; }
  } else {
    for (char *p = a[0]; *p; p++) *p = (char)toupper((unsigned char)*p);
  }
  int echo = -1;
  uint8_t code = execute(argc, a, framed, &echo);
  if (framed) { if (id) { lastCmdId = id; lastCmdCode = code; pushAck(id, code, echo); } }
  else if (code != ACK_OK) helpPart = 1;
}

void serviceRx(void) {
  static char line[48];
  static int n = 0;
  static bool overflow = false;
  int budget = 64;
  while (budget-- && ringTail != ringHead) {
    char c = (char)ring[ringTail];
    ringTail = (uint8_t)(ringTail + 1);
    if (c == '\n' || c == '\r') {
      if (n && !overflow) { line[n] = 0; handleLine(line, n); }
      n = 0; overflow = false;
      return;
    }
    if (c == '$') { n = 0; overflow = false; }
    if (n < (int)sizeof(line) - 1) line[n++] = c; else overflow = true;
  }
}
