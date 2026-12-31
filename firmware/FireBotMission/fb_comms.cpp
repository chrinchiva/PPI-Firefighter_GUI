#include "fb_comms.h"
#include "fb_core.h"
#include "fb_hal.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace fb {
namespace {

const uint8_t LINE_MAX = 90;
char     line_buf[LINE_MAX];
uint8_t  line_len = 0;
bool     link_on = false;
uint16_t seq = 0;
uint32_t next_tele = 0, next_status = 0;
int16_t  get_idx = -1;           // streaming of the settings (GET)
int16_t  mget_idx = -1;          // streaming of the mission table (MGET)
uint32_t loop_us_max = 0;

void put_frame(const char* payload) {          // $payload*HH\n  - sent in three pieces (no second buffer: little RAM)
  uint8_t cs = 0;
  uint16_t n = 0;
  for (const char* p = payload; *p; p++) { cs ^= (uint8_t)*p; n++; }
  static const char hex[] = "0123456789ABCDEF";
  uint8_t head = '$';
  uint8_t tail[4] = {'*', (uint8_t)hex[cs >> 4], (uint8_t)hex[cs & 15], '\n'};
  hal_serial_write(&head, 1);
  hal_serial_write((const uint8_t*)payload, n);
  hal_serial_write(tail, 4);
}

bool room(uint16_t n) { return hal_serial_free() >= n; }

// "12", "0.05", "-1.5" : at most 3 decimals, no trailing zeros (snprintf has no %f on AVR)
void fmt_float(float v, char* out) {
  if (v != v) { strcpy(out, "0"); return; }
  bool neg = v < 0; if (neg) v = -v;
  if (v > 9999999.0f) v = 9999999.0f;
  long scaled = (long)(v * 1000.0f + 0.5f);
  long ip = scaled / 1000, fp = scaled % 1000;
  char tmp[28];
  if (fp == 0) snprintf(tmp, sizeof(tmp), "%ld", ip);
  else {
    snprintf(tmp, sizeof(tmp), "%ld.%03ld", ip, fp);
    int e = (int)strlen(tmp);
    while (e > 0 && tmp[e - 1] == '0') tmp[--e] = 0;
  }
  if (neg && scaled != 0) { out[0] = '-'; strcpy(out + 1, tmp); } else strcpy(out, tmp);
}

void ack(long id, int code, int idx = -1, float value = 0) {
  char b[64], f[20];
  if (idx >= 0) { fmt_float(value, f); snprintf(b, sizeof(b), "A,%ld,%d,%d,%s", id, code, idx, f); }
  else snprintf(b, sizeof(b), "A,%ld,%d", id, code);
  put_frame(b);
}

long ival(const char* s) { return strtol(s, nullptr, 10); }

void send_param(int i) {
  char name[24], f[20], b[72];
  param_name(i, name);
  fmt_float(P[i], f);
  snprintf(b, sizeof(b), "P,%d,%s,%s", i, name, f);
  put_frame(b);
}

void send_step(int i) {      // i: 1-based
  const Step& s = steps[i - 1];
  char b[72];
  snprintf(b, sizeof(b), "M,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u", i, s.on, s.ev, s.act, s.dir, s.adv, s.wait, s.alt_act, s.alt_dir, s.alt_next, s.opt);
  put_frame(b);
}

void send_tele(uint32_t loop_us) {
  char b[150];
  Live& l = L;
  snprintf(b, sizeof(b), "T,%u,%lu,%u,%u,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%u,%u,0,%u,%u,%u,%lu",
           seq++, (unsigned long)hal_millis(), state_number(), l.mask,
           (int)(l.pos * 100), (int)(l.err * 100), (int)(l.p * 10), (int)(l.i * 10), (int)(l.d * 10), (int)(l.corr * 10),
           (int)(l.kp * 100), (int)(l.ki * 100), (int)(l.kd * 100), l.base, l.pwm_l, l.pwm_r,
           l.count, l.flame, l.spray, l.error, l.flags, (unsigned long)loop_us);
  put_frame(b);
}

void send_status() {
  char b[72];
  snprintf(b, sizeof(b), "S,%u,%u,%u,%u,%u,%u,%u,%u", L.phase, L.step, L.count, L.side, L.fire_done, L.ignored, L.lastev, (unsigned)P[P_m_steps]);
  put_frame(b);
}

// ---- commands ---------------------------------------------------------------------------------------
void run_command(long id, char** f, int n) {
  const char* c = f[0];
  if (!strcmp(c, "HB")) { heartbeat(); return; }
  if (!strcmp(c, "PING")) { ack(id, ACK_OK); return; }
  if (!strcmp(c, "HELLO")) {
    link_on = true; next_tele = hal_millis();
    char b[48];
    snprintf(b, sizeof(b), "I,PPI-FireBot,%s,%d", FB_VERSION, FB_PARAM_COUNT);
    put_frame(b);
    return;
  }
  if (!strcmp(c, "BYE")) { link_on = false; return; }
  if (!strcmp(c, "STOP")) { cmd_stop(); ack(id, ACK_OK); return; }
  if (!strcmp(c, "GET")) { get_idx = 0; ack(id, ACK_OK); return; }
  if (!strcmp(c, "MGET")) { mget_idx = 1; ack(id, ACK_OK); return; }
  if (!strcmp(c, "SET")) {
    if (n < 3) { ack(id, ACK_BAD_VALUE); return; }
    int i = param_index(f[1]);
    if (i < 0) { ack(id, ACK_UNKNOWN); return; }
    if (!set_param(i, (float)atof(f[2]))) { ack(id, ACK_BAD_VALUE); return; }
    if (i == P_side && !running()) L.side = (uint8_t)P[P_side];
    if (i == P_start_step || i == P_m_steps) { if (!running()) { L.step = (uint8_t)P[P_start_step]; L.count = L.step - 1; } }
    ack(id, ACK_OK, i, P[i]);
    return;
  }
  if (!strcmp(c, "SAVE")) { if (running()) { ack(id, ACK_NOT_ALLOWED); return; } save(); ack(id, ACK_OK); return; }
  if (!strcmp(c, "DEF")) {
    if (running()) { ack(id, ACK_NOT_ALLOWED); return; }
    defaults_params(); defaults_steps(); get_idx = 0; ack(id, ACK_OK); return;
  }
  if (!strcmp(c, "START")) { ack(id, cmd_start(true)); return; }
  if (!strcmp(c, "TUNE"))  { ack(id, cmd_tune()); return; }
  if (!strcmp(c, "TEST"))  { ack(id, n > 1 ? cmd_test(ival(f[1]) != 0) : (uint8_t)ACK_BAD_VALUE); return; }
  if (!strcmp(c, "MOT"))   { ack(id, n > 2 ? cmd_motor((int)ival(f[1]), (int)ival(f[2])) : (uint8_t)ACK_BAD_VALUE); return; }
  if (!strcmp(c, "PUMP"))  { ack(id, n > 1 ? cmd_pump((int)ival(f[1])) : (uint8_t)ACK_BAD_VALUE); return; }
  if (!strcmp(c, "SRV") || !strcmp(c, "SCAN")) { ack(id, ACK_DISABLED); return; }
  if (!strcmp(c, "SIDE"))  { ack(id, n > 1 ? cmd_side((int)ival(f[1])) : (uint8_t)ACK_BAD_VALUE); return; }
  if (!strcmp(c, "SKIP"))  { ack(id, cmd_skip()); return; }
  if (!strcmp(c, "JUMP"))  { ack(id, n > 1 ? cmd_jump((int)ival(f[1]), n > 2 ? (int)ival(f[2]) : -1) : (uint8_t)ACK_BAD_VALUE); return; }
  if (!strcmp(c, "MDEF"))  { if (running()) { ack(id, ACK_NOT_ALLOWED); return; } defaults_steps(); P[P_m_steps] = 7; mget_idx = 1; ack(id, ACK_OK); return; }
  if (!strcmp(c, "MSET")) {                       // MSET,i,on,ev,act,dir,adv,wait,alt_act,alt_dir,alt_next
    if (n < 11) { ack(id, ACK_BAD_VALUE); return; }
    if (running()) { ack(id, ACK_NOT_ALLOWED); return; }
    Step s;
    s.on = (uint8_t)ival(f[2]); s.ev = (uint8_t)ival(f[3]); s.act = (uint8_t)ival(f[4]); s.dir = (uint8_t)ival(f[5]);
    s.adv = (uint16_t)ival(f[6]); s.wait = (uint16_t)ival(f[7]);
    s.alt_act = (uint8_t)ival(f[8]); s.alt_dir = (uint8_t)ival(f[9]); s.alt_next = (uint8_t)ival(f[10]);
    s.opt = n > 11 ? (uint8_t)ival(f[11]) : (uint8_t)O_ALL;        // older apps do not send it
    ack(id, set_step((int)ival(f[1]), s) ? ACK_OK : ACK_BAD_VALUE);
    return;
  }
  ack(id, ACK_UNKNOWN);
}

}  // namespace

void comms_parse_line(char* line) {
  char* s = strrchr(line, '$');
  if (!s) return;
  char* star = strrchr(s, '*');
  if (!star || star[1] == 0 || star[2] == 0 || star[3] != 0) return;
  uint8_t cs = 0;
  for (char* p = s + 1; p < star; p++) cs ^= (uint8_t)*p;
  char hex[3] = {star[1], star[2], 0};
  if ((uint8_t)strtol(hex, nullptr, 16) != cs) return;
  *star = 0;
  char* f[14];
  int n = 0;
  char* p = s + 1;
  while (n < 14) { f[n++] = p; char* q = strchr(p, ','); if (!q) break; *q = 0; p = q + 1; }
  if (n < 2) return;
  run_command(ival(f[0]), f + 1, n - 1);
}

void comms_init() { line_len = 0; link_on = false; get_idx = mget_idx = -1; seq = 0; }

void comms_poll(uint32_t loop_us) {
  if (loop_us > loop_us_max) loop_us_max = loop_us;
  for (int guard = 0; guard < 64; guard++) {
    int c = hal_serial_read();
    if (c < 0) break;
    if (c == '\n' || c == '\r') {
      if (line_len) { line_buf[line_len] = 0; comms_parse_line(line_buf); line_len = 0; }
    } else if (line_len < LINE_MAX - 1) line_buf[line_len++] = (char)c;
    else line_len = 0;                       // too long: throw it away
  }
  if (get_idx >= 0 && room(80)) {
    if (get_idx < FB_PARAM_COUNT) send_param(get_idx++);
    else { char b[16]; snprintf(b, sizeof(b), "E,%d", FB_PARAM_COUNT); put_frame(b); get_idx = -1; }
  }
  if (mget_idx >= 0 && room(80)) {
    if (mget_idx <= FB_MAX_STEPS) send_step(mget_idx++);
    else { char b[16]; snprintf(b, sizeof(b), "ME,%d", FB_MAX_STEPS); put_frame(b); mget_idx = -1; }
  }
  if (!link_on) return;
  uint32_t now = hal_millis();
  if ((int32_t)(now - next_tele) >= 0 && room(120)) {
    uint32_t period = (uint32_t)P[P_tele_ms]; if (period < 20) period = 20;
    next_tele = now + period;
    send_tele(loop_us_max);
    loop_us_max = 0;
  }
  if ((int32_t)(now - next_status) >= 0 && room(60)) {
    next_status = now + 200;
    send_status();
  }
}

}  // namespace fb
