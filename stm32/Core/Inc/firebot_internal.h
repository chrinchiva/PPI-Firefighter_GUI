/* firebot_internal.h - shared between firebot.c, firebot_comms.c and firebot_store.c */
#ifndef FIREBOT_INTERNAL_H
#define FIREBOT_INTERNAL_H

#include <stdbool.h>
#include <stdint.h>
#include "firebot_config.h"

typedef enum {
  ST_WAIT_START, ST_FOLLOW_LINE, ST_RECOVER_LINE, ST_SCAN_FIRE, ST_AIM,
  ST_SPRAY, ST_VERIFY_FIRE, ST_COMPLETE, ST_NO_FIRE_FOUND, ST_ERROR, ST_TEST
} State;
typedef enum { ERR_NONE, ERR_LINE_LOST, ERR_CROSS_STUCK, ERR_AIM_TIMEOUT, ERR_FIRE_NOT_OUT, ERR_PC_LINK_LOST } ErrorCode;
enum { ACK_OK, ACK_UNKNOWN, ACK_BAD_ARG, ACK_BAD_STATE, ACK_COOLDOWN, ACK_DISABLED };

typedef struct { char name[11]; float def, lo, hi; } ParamInfo;
extern const ParamInfo PARAM_INFO[PARAM_COUNT];
extern float prm[PARAM_COUNT];

extern State state;
extern ErrorCode errorCode;
extern uint32_t nowMs, lastHostMs;
extern bool tuneRun, remoteRun, oscillating, stableFast, inCross, pumpOn;
extern uint8_t lineMask, crossCount, sprayCount;
extern float linePos, lineErr, pidP, pidI, pidD, corr, kp, ki, kd, baseSpd;
extern int pwmL, pwmR, servoAngle, flameRaw;
extern uint32_t loopMaxUs;

/* firebot.c */
void stopRun(void);
void startRun(bool tune, bool fromGui);
void startBenchScan(bool fromGui);
void enterTest(void);
void testMotors(int l, int r);
void testServo(int angle);
uint8_t testPump(long ms);
void stopMotors(void);
void paramChanged(int index);
void resetAdaptive(void);
bool isIdle(void);
bool isFire(int v);

/* firebot_store.c */
void defaultParams(void);
bool loadParams(void);
bool saveParams(void);

/* firebot_comms.c */
void commsInit(void);
void serviceRx(void);
void serviceTx(void);
bool commsIrqOk(void);

#endif
