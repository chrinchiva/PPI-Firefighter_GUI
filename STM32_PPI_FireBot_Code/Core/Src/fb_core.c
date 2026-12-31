/* fb_core.c - PPI FireBot Mission firmware, robot logic. One tick = 5 ms.
 * C port of firmware/FireBotMission/fb_core.cpp (same behaviour, same protocol numbers).
 * If you change the logic there, change it here too. */
#include "fb_core.h"
#include "fb_hal.h"
#include <math.h>
#include <string.h>

#define P      fb_P
#define L      fb_L
#define steps  fb_steps
#define PV(n)  (P[P_##n])
#define DT     0.005f

float   fb_P[P_COUNT];
fb_Step fb_steps[FB_MAX_STEPS];
fb_Live fb_L;

/* --------------------------------------------------------------------------------------------- */
static struct {
  uint8_t  phase, after, act, dir, opt;
  uint32_t t, wait_ms, adv_ms;
  bool     seen, tune, remote;
  uint8_t  attempts, out_cnt, smp_i, smp_hits;
  uint32_t smp_t, last_seen;
  uint8_t  lost_cnt, ok_cnt, rec_stage;
  float    last_pos;
  uint32_t hb;
  int16_t  test_l, test_r;
  uint32_t test_t, pump_off_at;
} R;

static struct {
  uint8_t  on_cnt, off_cnt, bar_cnt;
  bool     active, fired;
  uint8_t  maxn;
  uint32_t lock_until;
} D;

static struct { uint16_t off_ms, ok_ms; int8_t sign; bool guard; } C;

static struct {
  float acc, prev, df, kp, ki, kd, spd;
  uint32_t calm_since;
  uint32_t stamp[8];
  uint8_t  nstamp;
  int8_t   last_sign;
  bool     osc, calm;
} F;

static uint32_t now;
static uint8_t  n_black;
static float    out_l, out_r;

static inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
static inline float approach(float v, float target, float step) {
  if (v < target) { v += step; if (v > target) v = target; }
  else if (v > target) { v -= step; if (v < target) v = target; }
  return v;
}
static inline bool timed_out(uint32_t since, uint32_t ms) { return (int32_t)(now - since) >= (int32_t)ms; }
static inline bool reached(uint32_t t) { return (int32_t)(now - t) >= 0; }

// ---- 5 or 8 line sensors: everything below works the same way for both ----------------------------
// The position is always -2..+2 (8 sensors are scaled to it), so the PID gains do not change.
// Sensor counts written for 5 sensors (stop_min, cross_min) are scaled to 8: 5 -> 8, 4 -> 6, 3 -> 5.
static uint8_t nsens(void) { return (PV(n_sens) > 6.5f && hal_sensor_count() >= 8) ? 8 : 5; }
static uint8_t full_mask(void) { return (uint8_t)((1u << nsens()) - 1u); }
static uint8_t outer_mask(void) { return (uint8_t)(1u | (1u << (nsens() - 1))); }
static uint8_t centre_mask(void) { return nsens() == 5 ? 0x04 : 0x18; }
static uint8_t scale_cnt(uint8_t c5) { return nsens() == 5 ? c5 : (uint8_t)((c5 * 8u + 2u) / 5u); }

// ---- sensor wire order (settings order5 / order8) ----------------------------------------------------
// The code is the number of a permutation (0 = normal), so the same wire can never be used twice.
// Place 0 = S1 (far RIGHT).  wire_of[place] = the input S(x+1) that is really connected there.
static uint8_t  wire_of[8];
static uint8_t  order_n = 0;
static uint16_t order_code = 0;
static void order_update(void) {
  const uint8_t n = nsens();
  const uint16_t code = (uint16_t)(n == 5 ? PV(order5) : PV(order8));
  if (n == order_n && code == order_code) return;
  uint8_t left[8];
  uint16_t f = 1, c = code;
  for (uint8_t i = 0; i < n; i++) { left[i] = i; if (i) f = (uint16_t)(f * i); }      // f = (n-1)!
  for (uint8_t i = 0; i < n; i++) {
    uint8_t k = (uint8_t)(c / f); c = (uint16_t)(c % f);
    wire_of[i] = left[k];
    for (uint8_t j = k; j + 1 < n - i; j++) left[j] = left[j + 1];
    if (i + 1 < n) f = (uint16_t)(f / (n - 1 - i));
  }
  order_n = n; order_code = code;
}
static uint8_t reorder(uint8_t raw) {                      // bit n-1 = S1 ... bit 0 = Sn, before and after
  order_update();
  if (order_code == 0) return raw;
  uint8_t m = 0;
  for (uint8_t i = 0; i < order_n; i++) if ((raw >> (order_n - 1 - wire_of[i])) & 1) m |= (uint8_t)(1u << (order_n - 1 - i));
  return m;
}

static uint8_t plain_max(void) {
  float p = PV(pitch) < 1 ? 1 : PV(pitch);
  float r = PV(line_w) * 1.05f / p;
  uint8_t m = (uint8_t)r;
  if (r > (float)m) m++;
  if (m < 1) m = 1;
  return m > nsens() - 1 ? (uint8_t)(nsens() - 1) : m;
}
static uint8_t cross_need(void) {
  uint8_t m = (uint8_t)PV(cross_min);
  return m ? scale_cnt(m) : (uint8_t)(plain_max() + 1);
}
static bool is_cross(uint8_t n) {
  if (n < cross_need()) return false;
  return PV(cross_edge) < 0.5f || (L.mask & outer_mask()) != 0;
}
static uint8_t popcount8(uint8_t m) { uint8_t n = 0; for (uint8_t i = 0; i < 8; i++) n += (m >> i) & 1; return n; }

/* --------------------------------------------------------------------------------------------- */
static void drive(float l, float r) { out_l = clampf(l, -255, 255); out_r = clampf(r, -255, 255); }
static void halt(void) { out_l = out_r = 0; }
static void pump(bool on) { hal_pump(on); if (on) L.flags |= F_PUMP; else L.flags &= (uint16_t)~F_PUMP; }
static void spin(uint8_t dir, float speed) { if (dir == D_LEFT) drive(-speed, speed); else drive(speed, -speed); }
static void set_phase(uint8_t ph) { R.phase = ph; R.t = now; }

static void fail(uint8_t code) {
  halt(); pump(false);
  L.error = code;
  L.flags &= (uint16_t)~(F_TUNE | F_REMOTE);
  R.tune = R.remote = false;
  set_phase(PH_ERROR);
}

static bool flame_raw(void) {
  if (PV(flame_adc) > 0.5f) {
    uint16_t v = hal_flame_analog();
    return PV(fire_low) > 0.5f ? (v < (uint16_t)PV(fire_th)) : (v > (uint16_t)PV(fire_th));
  }
  bool hi = hal_flame_digital();
  return PV(flame_on) > 0.5f ? hi : !hi;
}

/* --------------------------------------------------------------------------------------------- */
static void pid_reset(float e) {
  F.acc = 0; F.prev = e; F.df = 0;
  F.kp = PV(kp); F.ki = PV(ki); F.kd = PV(kd);
  F.nstamp = 0; F.last_sign = 0; F.osc = false; F.calm = false;
  F.calm_since = now;
}

static void follow(float limit) {
  float e = L.pos;
  float ae = fabsf(e);
  int8_t sg = e > 0.15f ? 1 : (e < -0.15f ? -1 : 0);
  if (sg != 0 && sg != F.last_sign) {
    if (F.last_sign != 0) {
      if (F.nstamp >= 8) { for (uint8_t i = 1; i < 8; i++) F.stamp[i - 1] = F.stamp[i]; F.nstamp = 7; }
      F.stamp[F.nstamp++] = now;
    }
    F.last_sign = sg;
  }
  uint8_t keep = 0;
  for (uint8_t i = 0; i < F.nstamp; i++) if (!timed_out(F.stamp[i], (uint32_t)PV(osc_win))) F.stamp[keep++] = F.stamp[i];
  F.nstamp = keep;
  F.osc = F.nstamp >= (uint8_t)PV(osc_count);
  if (ae > PV(e_small)) F.calm_since = now;
  F.calm = timed_out(F.calm_since, (uint32_t)PV(stable_ms));

  float kp_t = PV(kp), ki_t = PV(ki), kd_t = PV(kd);
  float spd_t = PV(spd_base);
  if (PV(adapt) > 0.5f) {
    if (F.osc)                  { kp_t *= PV(kp_calm); kd_t *= PV(kd_calm); ki_t = 0; }
    else if (ae >= PV(e_large)) { kp_t *= PV(kp_boost); kd_t *= PV(kd_boost); }
    else if (F.calm)            { kp_t *= 0.9f; spd_t = PV(spd_max); }
    kp_t = clampf(kp_t, PV(kp_min), PV(kp_max));
    ki_t = clampf(ki_t, PV(ki_min), PV(ki_max));
    kd_t = clampf(kd_t, PV(kd_min), PV(kd_max));
  }
  spd_t -= PV(slow_gain) * ae;
  if (F.osc) spd_t = PV(spd_min) + (spd_t - PV(spd_min)) * 0.5f;
  spd_t = clampf(spd_t, PV(spd_min), 255);
  if (limit > 0 && spd_t > limit) spd_t = limit;

  F.kp = approach(F.kp, kp_t, PV(kp_rate) * DT);
  F.ki = approach(F.ki, ki_t, PV(ki_rate) * DT);
  F.kd = approach(F.kd, kd_t, PV(kd_rate) * DT);
  if (spd_t < F.spd) F.spd = spd_t; else F.spd = approach(F.spd, spd_t, PV(accel) * DT);

  F.acc = clampf(F.acc + e * DT, -PV(i_lim), PV(i_lim));
  float de = (e - F.prev) / DT;
  F.prev = e;
  float alpha = DT / (PV(d_tau) * 0.001f + DT);
  F.df += alpha * (de - F.df);
  L.p = F.kp * e; L.i = F.ki * F.acc; L.d = F.kd * F.df;
  L.corr = L.p + L.i + L.d;
  L.kp = F.kp; L.ki = F.ki; L.kd = F.kd;
  L.base = (int16_t)F.spd;
  float lo = -PV(rev_lim);
  drive(fmaxf(F.spd + L.corr, lo), fmaxf(F.spd - L.corr, lo));
  L.flags = (uint16_t)((L.flags & ~(F_OSC | F_FAST)) | (F.osc ? F_OSC : 0) | ((F.calm && !F.osc) ? F_FAST : 0));
}

static void straight(float speed) {
  F.spd = speed;
  drive(speed, speed);
  L.base = (int16_t)speed;
  L.p = L.i = L.d = L.corr = 0;
}

/* --------------------------------------------------------------------------------------------- */
static void follow_again(void) {
  pid_reset(L.pos);
  F.spd = PV(spd_min);
  D.active = false; D.fired = false; D.on_cnt = D.off_cnt = D.bar_cnt = 0; D.maxn = 0;
  D.lock_until = now + (uint32_t)PV(cross_lock);
  R.lost_cnt = 0;
  set_phase(PH_FOLLOW);
}

static void follow_from_bar(void) {            // go on after a stop ON a bar: this bar must not be counted a second time
  follow_again();
  D.active = true; D.fired = true;
}

static void begin_advance(uint32_t ms, uint8_t next) {
  R.after = next;
  R.adv_ms = ms;
  R.ok_cnt = 0;
  if (ms == 0) { R.seen = false; set_phase(next); return; }
  set_phase(PH_ADVANCE);
}

static void begin_uturn(void) { R.seen = false; R.ok_cnt = 0; set_phase(PH_UTURN_OUT); }

// The fire step is finished: U-turn, or go straight on when the step has no U-turn.
static void leave_fire(void) { if (R.opt & O_UTURN) begin_uturn(); else follow_from_bar(); }

// Is this step used by the team that is driving?  on: 0 = nobody, 1 = both, 2 = BLUE only, 3 = RED only
static bool step_on(uint8_t on) { return on == 1 || on == (uint8_t)(2 + L.side); }

static void on_event(uint8_t kind) {
  uint8_t row = L.step;
  fb_Step s = steps[row - 1];
  uint8_t act = s.act, dir = s.dir, next = (uint8_t)(row + 1);
  if (!step_on(s.on)) act = A_GO;
  else if (PV(fire_skip) > 0.5f && L.fire_done && s.alt_act != FB_ALT_NONE) {
    act = s.alt_act; dir = s.alt_dir;
    if (s.alt_next) next = s.alt_next;
  }
  L.count++;
  L.step = next;
  L.lastev = (uint8_t)(kind + 1);
  R.act = act;
  R.opt = s.opt;
  R.dir = (uint8_t)((dir ^ L.side) & 1);
  R.wait_ms = s.wait ? s.wait : (uint32_t)PV(refill_ms);
  D.fired = true;
  switch (act) {
    case A_TURN:
      begin_advance(s.adv ? s.adv : (uint32_t)PV(turn_adv), PH_TURN_OUT);
      break;
    case A_FIRE: case A_WAIT: case A_END: case A_STOP:
      begin_advance((uint32_t)PV(stop_adv), PH_BRAKE);
      break;
    default: break;
  }
}

/* --------------------------------------------------------------------------------------------- */
static void detect_events(void) {
  uint8_t n = n_black;
  uint8_t smin = scale_cnt((uint8_t)PV(stop_min));
  if (is_cross(n)) { if (D.on_cnt < 250) D.on_cnt++; D.off_cnt = 0; } else { if (D.off_cnt < 250) D.off_cnt++; D.on_cnt = 0; }
  if (n >= smin) { if (D.bar_cnt < 250) D.bar_cnt++; } else D.bar_cnt = 0;
  if (!D.active && D.on_cnt >= (uint8_t)PV(cross_on) && reached(D.lock_until)) {
    D.active = true; D.fired = false; D.maxn = n;
  }
  if (!D.active) return;
  if (n > D.maxn) D.maxn = n;
  if (!D.fired && L.step >= 1 && L.step <= (uint8_t)PV(m_steps) && L.step <= FB_MAX_STEPS) {
    const fb_Step* s = &steps[L.step - 1];
    bool bar = D.bar_cnt >= (uint8_t)PV(cross_on);
    if (s->ev == EV_BAR) { if (bar) on_event(EV_BAR); }
    else if (D.on_cnt >= (uint8_t)PV(cross_on) && (!C.guard || D.maxn >= smin)) on_event(D.maxn >= smin ? EV_BAR : EV_CROSS);
  }
  if (D.off_cnt >= (uint8_t)PV(cross_off)) {
    if (!D.fired) { if (L.ignored < 255) L.ignored++; }
    D.active = false; D.fired = false; D.maxn = 0;
    D.lock_until = now + (uint32_t)PV(cross_lock);
  }
}

static void start_recover(void) {
  R.rec_stage = 0; R.last_pos = L.pos;
  set_phase(PH_RECOVER);
}

/* --------------------------------------------------------------------------------------------- */
static void phase_follow(void) {
  if (n_black == 0) {
    if (R.lost_cnt < 250) R.lost_cnt++;
    if (R.lost_cnt >= (uint8_t)PV(lost_cyc)) { start_recover(); return; }
    straight(F.spd > 0 ? F.spd : PV(spd_min));
    return;
  }
  R.lost_cnt = 0;
  if (!R.tune) detect_events();
  if (R.phase != PH_FOLLOW) return;
  if (is_cross(n_black)) straight(PV(cross_spd));
  else follow(0);
}

static void phase_recover(void) {
  uint32_t el = now - R.t;
  if (n_black > 0) { pid_reset(L.pos); F.spd = PV(spd_min); set_phase(PH_FOLLOW); R.lost_cnt = 0; return; }
  if (el >= (uint32_t)PV(rec_to)) { fail(E_LINE_LOST); return; }
  uint32_t gap = (uint32_t)PV(gap_ms), sweep = (uint32_t)PV(rec_sweep);
  uint8_t side = R.last_pos >= 0 ? D_RIGHT : D_LEFT;
  if (el < gap) { straight(PV(spd_min)); return; }
  el -= gap;
  uint8_t dir;
  if (el < sweep) dir = side;
  else if (el < sweep * 3) dir = side ^ 1;
  else dir = side;
  spin(dir, PV(rec_spd));
}

static void phase_turn(bool u) {
  uint32_t el = now - R.t;
  bool centre = (L.mask & centre_mask()) != 0;
  if (timed_out(R.t, (uint32_t)PV(turn_to))) { fail(E_LINE_LOST); return; }
  spin(R.dir, PV(turn_spd));
  if (R.phase == PH_TURN_OUT || R.phase == PH_UTURN_OUT) {
    if (!centre) { if (R.ok_cnt < 250) R.ok_cnt++; } else R.ok_cnt = 0;
    if (R.ok_cnt >= 3) R.seen = true;
    if (R.seen && el >= (uint32_t)(u ? PV(uturn_min) : PV(turn_min))) { set_phase(u ? PH_UTURN_IN : PH_TURN_IN); R.ok_cnt = 0; }
    return;
  }
  uint8_t plain = nsens() == 5 ? 2 : (plain_max() > 2 ? plain_max() : 2);   // a plain line under the bar
  if (centre && n_black <= plain && fabsf(L.pos) <= 0.6f) { if (R.ok_cnt < 250) R.ok_cnt++; } else R.ok_cnt = 0;
  if (R.ok_cnt >= 3) { halt(); follow_again(); }
}

static void phase_look(void) {
  halt();
  if (!timed_out(R.t, (uint32_t)PV(look_ms))) return;
  if (R.smp_i == 0 && R.smp_t == 0) R.smp_t = now - (uint32_t)PV(smp_ms);
  if (timed_out(R.smp_t, (uint32_t)PV(smp_ms))) {
    R.smp_t = now;
    if (flame_raw()) R.smp_hits++;
    R.smp_i++;
    if (R.smp_i >= (uint8_t)PV(smp_n)) {
      if (R.smp_hits >= (uint8_t)PV(smp_hit) && (R.opt & O_SPRAY)) {
        set_phase(PH_SPRAY); R.out_cnt = 0; R.attempts = 1;
        if (L.spray < 255) L.spray++;
        pump(true);
      } else leave_fire();
    }
  }
}

static void phase_spray(void) {
  halt();
  pump(true);
  if (!(R.opt & O_CHECK)) {                // no flame check wanted: spray for pump_ms, then go on
    if (timed_out(R.t, (uint32_t)PV(pump_ms))) { pump(false); L.fire_done = 1; leave_fire(); }
    return;
  }
  if (PV(spray_mode) > 0.5f) {
    if (!flame_raw()) { if (R.out_cnt < 250) R.out_cnt++; } else R.out_cnt = 0;
    if (R.out_cnt >= (uint8_t)PV(out_hits)) { pump(false); L.fire_done = 1; leave_fire(); return; }
    if (timed_out(R.t, (uint32_t)PV(spray_lim))) { pump(false); L.error = E_FIRE_NOT_OUT; leave_fire(); }
  } else if (timed_out(R.t, (uint32_t)PV(pump_ms))) {
    pump(false); set_phase(PH_VERIFY);
  }
}

static void phase_verify(void) {
  halt();
  if (!timed_out(R.t, (uint32_t)PV(vfy_ms))) return;
  if (flame_raw()) {
    if (R.attempts < (uint8_t)PV(max_spray)) {
      R.attempts++; if (L.spray < 255) L.spray++;
      set_phase(PH_SPRAY); pump(true);
    } else { L.error = E_FIRE_NOT_OUT; leave_fire(); }
  } else { L.fire_done = 1; leave_fire(); }
}

static void phase_end_run(void) {
  if (n_black > 0) R.last_seen = now;
  else if (timed_out(R.last_seen, (uint32_t)PV(end_lost))) { set_phase(PH_END_ROLL); return; }
  if (n_black == 0 || n_black >= cross_need()) straight(PV(cross_spd));
  else follow(PV(cross_spd));
}

static void to_done(void) {
  halt(); pump(false);
  L.flags &= (uint16_t)~(F_TUNE | F_REMOTE);
  R.tune = R.remote = false;
  set_phase(PH_DONE);
}

/* ---- FIRE SCAN TEST (bench, started from the GUI) - same steps as the old FireBot firmware:
 *  1 SCAN   : servo sweeps scan_lo..scan_hi in scan_step, sampling the flame sensor at each angle
 *  2 AIM    : turn the robot (or only the servo when noz_servo = 1) until the centre probe sees the fire
 *  3 SPRAY  : pump on (until out when spray_mode = 1, else pump_ms)
 *  4 VERIFY : look centre / left / right again; fire still there -> aim + spray again (max_spray times)
 *  ends in DONE (fire out), NO_FIRE_FOUND, or ERROR (AIM_TIMEOUT / FIRE_NOT_OUT). STOP or the button stop it. */
static struct {
  int16_t  val[37];
  uint8_t  n, i, sub, taken, hits, vstep;
  int      servo, fire_ang, base, s_c, s_l, s_r;
  bool     busy, det, d_c, d_l, d_r, seen, vstarted;
  int8_t   dir, last_dir;
  float    pulse;
  long     sum;
  int      strength, best;
  uint32_t next, turn_end, aim_t;
} S = { .servo = -1 };

enum { AIM_TURN, AIM_C, AIM_L, AIM_R };

static int iclamp(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
static int scan_angle(int i) { return (int)PV(scan_lo) + i * (int)PV(scan_step); }
static int to_left(void) { return PV(left_hi) > 0.5f ? 1 : -1; }
static int fire_strength(void) {                       /* bigger = stronger fire, 0..1023 */
  if (PV(flame_adc) > 0.5f) { int v = hal_flame_analog(); return PV(fire_low) > 0.5f ? 1023 - v : v; }
  return flame_raw() ? 1023 : 0;
}
static void smp_start(int angle) {                     /* move the servo, wait, then take smp_n samples */
  int from = S.servo < 0 ? (int)PV(noz_ang) : S.servo;
  int travel = angle > from ? angle - from : from - angle;
  S.servo = iclamp(angle, 0, 180);
  S.busy = true; S.taken = S.hits = 0; S.sum = 0;
  S.next = now + (uint32_t)PV(settle) + (uint32_t)travel * 3U;
}
static bool smp_done(void) {
  if (!S.busy || !reached(S.next)) return false;
  S.sum += fire_strength();
  if (flame_raw()) S.hits++;
  S.taken++;
  S.next = now + (uint32_t)PV(smp_ms);
  if (S.taken < (uint8_t)PV(smp_n)) return false;
  S.busy = false;
  S.strength = (int)(S.sum / S.taken);
  uint8_t need = (uint8_t)PV(smp_hit) < S.taken ? (uint8_t)PV(smp_hit) : S.taken;
  S.det = S.hits >= need;
  return true;
}
static int probe_angle(int side) {                     /* -1 left, 0 centre, +1 right */
  int base = PV(noz_servo) > 0.5f ? S.base : (int)PV(noz_ang);
  return iclamp(base - side * to_left() * (int)PV(probe), 0, 180);
}
static void aim_probe(void) { halt(); S.sub = AIM_C; smp_start(probe_angle(0)); }
static void aim_turn(int8_t dir, uint32_t ms) {
  S.last_dir = dir;
  if (PV(noz_servo) > 0.5f) {                          /* the servo aims, the robot stays still */
    S.base = iclamp(S.base - dir * to_left() * ((int)PV(probe) / 2), 0, 180);
    aim_probe();
    return;
  }
  S.sub = AIM_TURN; S.turn_end = now + ms;
  S.servo = (int)PV(noz_ang);
  drive(dir * PV(aim_spd), -dir * PV(aim_spd));        /* dir +1 = turn right */
}
static void start_aim(bool from_scan) {
  set_phase(PH_AIM); S.aim_t = now;
  S.pulse = PV(aim_pulse); S.last_dir = 0; S.base = S.fire_ang;
  int diff = S.fire_ang - (int)PV(noz_ang);
  bool is_left = PV(left_hi) > 0.5f ? diff > 0 : diff < 0;
  S.dir = is_left ? -1 : 1;
  int ad = diff < 0 ? -diff : diff;
  uint32_t first = (uint32_t)(ad * PV(aim_msdeg));
  if (PV(noz_servo) < 0.5f && from_scan && ad > (int)PV(probe) / 2 && first > 0) aim_turn(S.dir, first);
  else aim_probe();
}
static void start_fspray(void) {
  if (L.spray < 255) L.spray++;
  S.servo = PV(noz_servo) > 0.5f ? S.base : (int)PV(noz_ang);
  halt(); R.out_cnt = 0; R.smp_t = now;
  set_phase(PH_FSPRAY); pump(true);
}
static void scan_end(uint8_t ph) {
  halt(); pump(false); S.busy = false; S.servo = -1;
  L.flags &= (uint16_t)~F_REMOTE; R.remote = false;
  if (ph == PH_DONE) L.fire_done = 1;
  set_phase(ph);
}
static void phase_scan_test(void) {
  switch (R.phase) {
    case PH_SCAN: {
      halt();
      if (!smp_done()) return;
      S.val[S.i] = S.det ? (int16_t)S.strength : -1;
      if (++S.i < S.n) { smp_start(scan_angle(S.i)); return; }
      int best = -1;
      for (int i = 0; i < S.n; i++) if (S.val[i] > best) best = S.val[i];
      if (best < 0) { scan_end(PH_NOFIRE); return; }
      long sum = 0; int n = 0;
      for (int i = 0; i < S.n; i++)
        if (S.val[i] >= 0 && S.val[i] >= best - (int)PV(aim_margin)) { sum += scan_angle(i); n++; }
      S.fire_ang = (int)(sum / n);
      start_aim(true);
      return;
    }
    case PH_AIM: {
      if (timed_out(S.aim_t, (uint32_t)PV(aim_to))) { S.servo = -1; fail(E_AIM_TIMEOUT); return; }
      if (S.sub == AIM_TURN) { if (reached(S.turn_end)) aim_probe(); return; }
      halt();
      if (!smp_done()) return;
      if (S.sub == AIM_C) { S.s_c = S.strength; S.d_c = S.det; S.sub = AIM_L; smp_start(probe_angle(-1)); return; }
      if (S.sub == AIM_L) { S.s_l = S.strength; S.d_l = S.det; S.sub = AIM_R; smp_start(probe_angle(1)); return; }
      S.s_r = S.strength; S.d_r = S.det;
      int m = (int)PV(aim_margin);
      if (S.d_c && S.s_c + m >= S.s_l && S.s_c + m >= S.s_r) { start_fspray(); return; }   /* fire straight ahead */
      int8_t dir = S.dir;
      if (S.d_c || S.d_l || S.d_r) {
        int l = S.d_l ? S.s_l : 0, r = S.d_r ? S.s_r : 0;
        if (l != r) dir = l > r ? -1 : 1;
      }
      if (S.last_dir != 0 && dir != S.last_dir) { S.pulse *= 0.6f; if (S.pulse < 25) S.pulse = 25; }
      S.dir = dir;
      aim_turn(dir, (uint32_t)S.pulse);
      return;
    }
    case PH_FSPRAY: {
      halt(); pump(true);
      if (PV(spray_mode) < 0.5f) { if (timed_out(R.t, (uint32_t)PV(pump_ms))) goto verify; return; }
      if (timed_out(R.smp_t, 20)) { R.smp_t = now; if (flame_raw()) R.out_cnt = 0; else if (R.out_cnt < 250) R.out_cnt++; }
      if (timed_out(R.t, (uint32_t)PV(spray_lim)) || (timed_out(R.t, 300) && R.out_cnt >= (uint8_t)PV(out_hits))) goto verify;
      return;
    verify:
      pump(false); set_phase(PH_FVERIFY);
      S.vstep = 0; S.seen = false; S.vstarted = false; S.best = 0;
      return;
    }
    case PH_FVERIFY: {
      halt();
      if (!S.vstarted) {
        if (!timed_out(R.t, (uint32_t)PV(vfy_ms))) return;
        S.vstarted = true; smp_start(probe_angle(0)); return;
      }
      if (!smp_done()) return;
      if (S.det) { S.seen = true; if (S.strength > S.best) { S.best = S.strength; S.fire_ang = S.servo; } }
      S.vstep++;
      if (S.vstep < 6) { static const int8_t side[3] = {0, -1, 1}; smp_start(probe_angle(side[S.vstep % 3])); return; }
      if (!S.seen) { scan_end(PH_DONE); return; }
      if (L.spray >= (uint8_t)PV(max_spray)) { S.servo = -1; fail(E_FIRE_NOT_OUT); return; }
      start_aim(false);
      return;
    }
    default: return;
  }
}

uint8_t fb_cmd_scan(void) {
  if (fb_running() || R.phase == PH_TEST) return ACK_NOT_ALLOWED;
  L.error = 0; L.spray = 0; L.fire_done = 0;
  R.remote = true; R.hb = now; L.flags |= F_REMOTE;    /* the GUI started it: stop if the PC link is lost */
  int span = (int)PV(scan_hi) - (int)PV(scan_lo);
  if (span < 0) span = 0;
  int n = span / (int)PV(scan_step) + 1;
  S.n = (uint8_t)(n > 37 ? 37 : n);
  S.i = 0; S.servo = -1;
  set_phase(PH_SCAN);
  smp_start(scan_angle(0));
  return ACK_OK;
}

int fb_servo_target(void) {
  return (R.phase == PH_SCAN || R.phase == PH_AIM || R.phase == PH_FSPRAY || R.phase == PH_FVERIFY) ? S.servo : -1;
}

static void run_phase(void) {
  switch (R.phase) {
    case PH_WAIT: case PH_DONE: case PH_ERROR: case PH_NOFIRE: halt(); break;
    case PH_SCAN: case PH_AIM: case PH_FSPRAY: case PH_FVERIFY: phase_scan_test(); break;
    case PH_START_DELAY:
      halt();
      if (timed_out(R.t, (uint32_t)PV(start_dly))) { follow_again(); D.lock_until = now + (uint32_t)PV(start_blank); }
      break;
    case PH_FOLLOW:  phase_follow(); break;
    case PH_RECOVER: phase_recover(); break;
    case PH_ADVANCE:
      straight(PV(cross_spd));
      if (timed_out(R.t, R.adv_ms)) { R.seen = false; R.ok_cnt = 0; set_phase(R.after); }
      break;
    case PH_BRAKE:
      if (!timed_out(R.t, (uint32_t)PV(brake_ms))) drive(-PV(brake_pwm), -PV(brake_pwm));
      else {
        halt();
        if (R.act == A_FIRE && !(R.opt & O_CHECK)) {
          if (R.opt & O_SPRAY) { if (L.spray < 255) L.spray++; set_phase(PH_SPRAY); pump(true); }
          else leave_fire();
        }
        else if (R.act == A_FIRE) { R.smp_i = R.smp_hits = 0; R.smp_t = 0; set_phase(PH_LOOK); }
        else if (R.act == A_STOP) to_done();
        else set_phase(PH_REFILL);
      }
      break;
    case PH_TURN_OUT: case PH_TURN_IN:   phase_turn(false); break;
    case PH_UTURN_OUT: case PH_UTURN_IN: phase_turn(true);  break;
    case PH_LOOK:   phase_look(); break;
    case PH_SPRAY:  phase_spray(); break;
    case PH_VERIFY: phase_verify(); break;
    case PH_REFILL:
      halt();
      if (timed_out(R.t, R.wait_ms)) {
        if (R.act == A_END) { R.last_seen = now; pid_reset(L.pos); F.spd = PV(cross_spd); set_phase(PH_END_RUN); }
        else follow_from_bar();
      }
      break;
    case PH_END_RUN:  phase_end_run(); break;
    case PH_END_ROLL:
      straight(PV(cross_spd));
      if (timed_out(R.t, (uint32_t)PV(end_roll))) { R.act = A_STOP; set_phase(PH_BRAKE); }
      break;
    case PH_TEST:
      if (timed_out(R.test_t, 300)) { R.test_l = R.test_r = 0; }
      drive(R.test_l, R.test_r);
      if (R.pump_off_at && reached(R.pump_off_at)) { pump(false); R.pump_off_at = 0; }
      break;
    default: halt(); break;
  }
}

/* ============================================================================================= */
int fb_param_index(const char* name) {
  const char* p = FB_PARAM_NAMES;
  for (int i = 0; i < FB_PARAM_COUNT; i++) {
    const char* a = name; const char* b = p;
    while (fb_rd_byte(b) && *a == (char)fb_rd_byte(b)) { a++; b++; }
    if (!*a && !fb_rd_byte(b)) return i;
    while (fb_rd_byte(p)) p++;
    p++;
  }
  return -1;
}

const char* fb_param_name(int idx, char* buf) {
  const char* p = FB_PARAM_NAMES;
  for (int i = 0; i < idx; i++) { while (fb_rd_byte(p)) p++; p++; }
  int k = 0;
  while (fb_rd_byte(p) && k < 23) buf[k++] = (char)fb_rd_byte(p++);
  buf[k] = 0;
  return buf;
}

bool fb_set_param(int idx, float v) {
  if (idx < 0 || idx >= FB_PARAM_COUNT || v != v) return false;
  P[idx] = clampf(v, fb_rd_float(&FB_PARAM_LO[idx]), fb_rd_float(&FB_PARAM_HI[idx]));
  if (idx == P_n_sens) P[idx] = (P[idx] > 6.5f && hal_sensor_count() >= 8) ? 8.0f : 5.0f;
  return true;
}

bool fb_set_step(int idx, const fb_Step* s) {
  if (idx < 1 || idx > FB_MAX_STEPS) return false;
  if (s->on > 3 || s->opt > O_ALL || s->ev > 1 || s->act >= A_COUNT || s->dir > 1 || s->adv > 5000 || s->wait > 20000) return false;
  if (s->alt_act != FB_ALT_NONE && (s->alt_act >= A_COUNT || s->alt_dir > 1 || s->alt_next > FB_MAX_STEPS)) return false;
  steps[idx - 1] = *s;
  return true;
}

void fb_defaults_params(void) {
  for (int i = 0; i < FB_PARAM_COUNT; i++) P[i] = fb_rd_float(&FB_PARAM_DEF[i]);
}

static fb_Step mk(uint8_t ev, uint8_t act, uint8_t dir, uint8_t alt_act, uint8_t alt_dir, uint8_t alt_next) {
  fb_Step s = {1, ev, act, dir, 0, 0, alt_act, alt_dir, alt_next, O_ALL};
  return s;
}

/* Rev B field, BLUE side; RED mirrors LEFT/RIGHT by itself (see firmware/README.md) */
void fb_defaults_steps(void) {
  memset(steps, 0, sizeof(steps));
  for (int i = 0; i < FB_MAX_STEPS; i++) steps[i] = mk(EV_CROSS, A_GO, D_LEFT, FB_ALT_NONE, 0, 0);
  steps[0] = mk(EV_CROSS, A_GO,   D_LEFT,  FB_ALT_NONE, 0, 0);
  steps[1] = mk(EV_BAR,   A_FIRE, D_RIGHT, FB_ALT_NONE, 0, 0);
  steps[2] = mk(EV_CROSS, A_TURN, D_RIGHT, FB_ALT_NONE, 0, 0);
  steps[3] = mk(EV_CROSS, A_GO,   D_LEFT,  A_TURN, D_LEFT, 7);
  steps[4] = mk(EV_BAR,   A_FIRE, D_RIGHT, FB_ALT_NONE, 0, 0);
  steps[5] = mk(EV_CROSS, A_TURN, D_RIGHT, FB_ALT_NONE, 0, 0);
  steps[6] = mk(EV_BAR,   A_END,  D_LEFT,  FB_ALT_NONE, 0, 0);
}

/* ---- saved settings (same layout as the Arduino version) ---- */
#define MAGIC 0xFB20u
static uint16_t sum_add(uint16_t s, const uint8_t* d, uint16_t n) { while (n--) s = (uint16_t)(((s << 1) | (s >> 15)) ^ *d++); return s; }
static uint16_t sum_store(uint16_t addr, uint16_t n) {
  uint8_t buf[16];
  uint16_t s = 0x5A5A;
  while (n) { uint16_t k = n > sizeof(buf) ? (uint16_t)sizeof(buf) : n; hal_store_read(addr, buf, k); s = sum_add(s, buf, k); addr += k; n -= k; }
  return s;
}
#define HEAD  6u
#define OFF_P HEAD
#define OFF_S (HEAD + (uint16_t)sizeof(fb_P))
#define OFF_C (OFF_S + (uint16_t)sizeof(fb_steps))
static uint16_t layout_id(void) { return (uint16_t)(sizeof(fb_Step) * 256 + FB_MAX_STEPS); }

void fb_save(void) {
  uint16_t head[3] = {MAGIC, FB_PARAM_COUNT, layout_id()};
  hal_store_write(0, head, sizeof(head));
  hal_store_write(OFF_P, P, sizeof(fb_P));
  hal_store_write(OFF_S, steps, sizeof(fb_steps));
  uint16_t c = (uint16_t)(sum_add(0x5A5A, (const uint8_t*)P, sizeof(fb_P)) ^ sum_add(0x5A5A, (const uint8_t*)steps, sizeof(fb_steps)));
  hal_store_write(OFF_C, &c, sizeof(c));
  hal_store_commit();
}

bool fb_load_saved(void) {
  uint16_t head[3];
  hal_store_read(0, head, sizeof(head));
  const uint16_t n = head[1];             // an older program saved fewer settings: new ones are only ever added at the end
  if (head[0] != MAGIC || n > FB_PARAM_COUNT || n <= P_n_sens || head[2] != layout_id()) return false;
  const uint16_t np = (uint16_t)(n * sizeof(float)), off_s = (uint16_t)(OFF_P + np), off_c = (uint16_t)(off_s + sizeof(fb_steps));
  uint16_t c;
  hal_store_read(off_c, &c, sizeof(c));
  if (c != (uint16_t)(sum_store(OFF_P, np) ^ sum_store(off_s, sizeof(fb_steps)))) return false;
  hal_store_read(OFF_P, P, np);
  hal_store_read(off_s, steps, sizeof(fb_steps));
  bool ok = true;
  for (int i = 0; i < FB_PARAM_COUNT; i++) { float v = P[i]; if (!fb_set_param(i, v)) ok = false; }
  for (int i = 0; i < FB_MAX_STEPS; i++) {
    fb_Step s = steps[i];
    if (n <= P_order5) s.opt = O_ALL;     // this byte did not exist yet
    if (!fb_set_step(i + 1, &s)) ok = false;
  }
  if (!ok) { fb_defaults_params(); fb_defaults_steps(); return false; }
  return true;
}

void fb_init(void) {
  memset(&R, 0, sizeof(R)); memset(&D, 0, sizeof(D)); memset(&C, 0, sizeof(C)); memset(&F, 0, sizeof(F)); memset(&L, 0, sizeof(L));
  fb_defaults_params(); fb_defaults_steps();
  fb_load_saved();
  halt(); hal_pump(false);
  now = hal_millis();
  L.step = (uint8_t)PV(start_step);
  L.side = (uint8_t)PV(side);
  R.phase = PH_WAIT;
}

static bool idle_phase(uint8_t ph) { return ph == PH_WAIT || ph == PH_DONE || ph == PH_ERROR || ph == PH_NOFIRE; }

bool fb_running(void) {
  return !idle_phase(R.phase) && R.phase != PH_TEST;
}

uint8_t fb_cmd_start(bool from_pc) {
  (void)from_pc;
  if (fb_running() || R.phase == PH_TEST) return ACK_NOT_ALLOWED;
  uint8_t first = (uint8_t)PV(start_step);
  if (first < 1 || first > (uint8_t)PV(m_steps)) return ACK_BAD_VALUE;
  int8_t sw = hal_side_switch();
  L.side = (PV(side_sw) > 0.5f && sw >= 0) ? (uint8_t)sw : (uint8_t)PV(side);
  L.count = (uint8_t)(first - 1); L.step = first;
  L.fire_done = PV(start_fd) > 0.5f ? 1 : 0;
  L.spray = 0; L.error = 0; L.ignored = 0; L.lastev = 0;
  L.flags &= (uint16_t)~(F_TUNE | F_REMOTE);
  R.tune = false; R.remote = false;
  pid_reset(0); F.spd = 0;
  D.active = false; D.fired = false; D.on_cnt = D.off_cnt = D.bar_cnt = 0; D.maxn = 0; D.lock_until = now;
  set_phase(PH_START_DELAY);
  return ACK_OK;
}

void fb_cmd_stop(void) {
  halt(); pump(false);
  L.flags &= (uint16_t)~(F_TUNE | F_REMOTE);
  R.tune = R.remote = false;
  set_phase(PH_WAIT);
}

uint8_t fb_cmd_tune(void) {
  if (fb_running() || R.phase == PH_TEST) return ACK_NOT_ALLOWED;
  L.error = 0; L.count = 0; L.spray = 0;
  R.tune = true; R.remote = true; R.hb = now;
  L.flags |= F_TUNE | F_REMOTE;
  pid_reset(0); F.spd = 0;
  D.active = false; D.on_cnt = D.off_cnt = D.bar_cnt = 0; D.lock_until = now;
  set_phase(PH_START_DELAY);
  return ACK_OK;
}

bool fb_test_mode(void) { return R.phase == PH_TEST; }

uint8_t fb_cmd_test(bool on) {
  if (on) {
    if (fb_running()) return ACK_NOT_ALLOWED;
    R.remote = true; R.hb = now; L.flags |= F_REMOTE; L.error = 0;
    R.test_l = R.test_r = 0; R.test_t = now;
    set_phase(PH_TEST);
  } else if (R.phase == PH_TEST) {
    halt(); pump(false); L.flags &= (uint16_t)~F_REMOTE; R.remote = false;
    set_phase(PH_WAIT);
  }
  return ACK_OK;
}

uint8_t fb_cmd_motor(int l, int r) {
  if (R.phase != PH_TEST) return ACK_NOT_ALLOWED;
  R.test_l = (int16_t)clampf((float)l, -255, 255); R.test_r = (int16_t)clampf((float)r, -255, 255);
  R.test_t = now;
  return ACK_OK;
}

uint8_t fb_cmd_pump(int ms) {
  if (R.phase != PH_TEST) return ACK_NOT_ALLOWED;
  if (ms <= 0) { pump(false); R.pump_off_at = 0; return ACK_OK; }
  if (ms > 500) ms = 500;
  pump(true); R.pump_off_at = now + (uint32_t)ms;
  return ACK_OK;
}

uint8_t fb_cmd_jump(int step, int fd) {
  if (step < 1 || step > (int)PV(m_steps)) return ACK_BAD_VALUE;
  bool idle = R.phase == PH_WAIT || R.phase == PH_DONE || R.phase == PH_ERROR;
  if (!idle && R.phase != PH_FOLLOW) return ACK_NOT_ALLOWED;
  PV(start_step) = (float)step;
  if (fd >= 0) PV(start_fd) = fd ? 1.0f : 0.0f;
  L.step = (uint8_t)step; L.count = (uint8_t)(step - 1);
  if (fd >= 0) L.fire_done = fd ? 1 : 0;
  if (!idle) { D.fired = true; }
  return ACK_OK;
}

uint8_t fb_cmd_skip(void) {
  switch (R.phase) {
    case PH_FOLLOW:
      if (R.tune) return ACK_NOT_ALLOWED;
      if (L.step > (uint8_t)PV(m_steps)) return ACK_NOT_ALLOWED;
      L.count++; L.step++;
      D.fired = true;
      return ACK_OK;
    case PH_LOOK: case PH_SPRAY: case PH_VERIFY: pump(false); leave_fire(); return ACK_OK;
    case PH_SCAN: case PH_AIM: case PH_FSPRAY: case PH_FVERIFY: fb_cmd_stop(); return ACK_OK;
    case PH_REFILL: R.wait_ms = 0; return ACK_OK;
    case PH_ADVANCE: R.seen = false; set_phase(R.after); return ACK_OK;
    case PH_TURN_OUT: case PH_TURN_IN: case PH_UTURN_OUT: case PH_UTURN_IN: follow_again(); return ACK_OK;
    default: return ACK_NOT_ALLOWED;
  }
}

uint8_t fb_cmd_side(int side) {
  if (side < 0 || side > 1) return ACK_BAD_VALUE;
  PV(side) = (float)side;
  if (!fb_running()) L.side = (uint8_t)side;
  return ACK_OK;
}

void fb_heartbeat(void) { R.hb = now; }

uint8_t fb_state_number(void) {
  switch (R.phase) {
    case PH_WAIT: case PH_START_DELAY: return S_WAIT_START;
    case PH_FOLLOW: return D.active && !R.tune ? S_PASS_CROSS : S_FOLLOW_LINE;
    case PH_ADVANCE: case PH_BRAKE: return S_STOPPING;
    case PH_TURN_OUT: case PH_TURN_IN: return S_TURN;
    case PH_UTURN_OUT: case PH_UTURN_IN: return S_U_TURN;
    case PH_LOOK: return S_SCAN_FIRE;
    case PH_SPRAY: return S_SPRAY;
    case PH_VERIFY: return S_VERIFY_FIRE;
    case PH_REFILL: return S_REFILL;
    case PH_END_RUN: case PH_END_ROLL: return S_END_RUN;
    case PH_RECOVER: return S_RECOVER_LINE;
    case PH_DONE: return S_COMPLETE;
    case PH_ERROR: return S_ERROR;
    case PH_SCAN: return S_SCAN_FIRE;
    case PH_AIM: return S_AIM;
    case PH_FSPRAY: return S_SPRAY;
    case PH_FVERIFY: return S_VERIFY_FIRE;
    case PH_NOFIRE: return S_NO_FIRE_FOUND;
    default: return S_TEST;
  }
}

/* ---- the 5 ms tick ---- */
void fb_tick(void) {
  now = hal_millis();
  const uint8_t ns = nsens(), full = full_mask();
  uint8_t raw = hal_read_sensors() & full;
  if (PV(line_level) < 0.5f) raw ^= full;
  raw = reorder(raw);
  if (PV(sens_rev) > 0.5f) {
    uint8_t r = 0; for (uint8_t i = 0; i < ns; i++) if ((raw >> i) & 1) r |= (uint8_t)(1u << (ns - 1 - i));
    raw = r;
  }
  L.mask = raw;
  n_black = popcount8(raw);
  if (n_black > 0) {                     // -2..+2 for 5 AND for 8 sensors (8: weights -3.5..+3.5 scaled by 4/7)
    int s = 0;                           // in half steps: 2*i - (ns-1)
    for (uint8_t i = 0; i < ns; i++) if ((raw >> i) & 1) s += 2 * (int)i - (int)(ns - 1);
    L.pos = (float)s * 2.0f / ((float)n_black * (float)(ns - 1));
  }
  L.err = L.pos;
  if (PV(curve_ms) < 0.5f || plain_max() > 2) C.guard = false;
  else if (n_black >= 1 && n_black <= 2 && fabsf(L.pos) >= PV(curve_pos)) {
    int8_t sg = L.pos > 0 ? 1 : -1;
    if (sg != C.sign) { C.sign = sg; C.off_ms = 0; }
    C.ok_ms = 0; if (C.off_ms < 60000) C.off_ms += 5;
    if (C.off_ms >= (uint16_t)PV(curve_ms)) C.guard = true;
  } else if (n_black >= 1 && n_black <= 2) {
    C.off_ms = 0; if (C.ok_ms < 60000) C.ok_ms += 5;
    if (C.ok_ms >= 40) C.guard = false;
  }
  bool fire = flame_raw();
  L.flame = (PV(flame_adc) > 0.5f) ? hal_flame_analog() : (fire ? 1023 : 0);
  L.flags = (uint16_t)((L.flags & ~(F_FLAME | F_CROSS | F_ADAPT)) | (fire ? F_FLAME : 0) | (D.active ? F_CROSS : 0) | (PV(adapt) > 0.5f ? F_ADAPT : 0));

  if (R.remote && timed_out(R.hb, 1500)) fail(E_PC_LINK_LOST);
  run_phase();

  L.phase = R.phase;
  L.pwm_l = (int16_t)out_l; L.pwm_r = (int16_t)out_r;
  if (idle_phase(R.phase)) { L.base = 0; L.p = L.i = L.d = L.corr = 0; }

  float l = out_l * PV(trim_l) * 0.01f, r = out_r * PV(trim_r) * 0.01f;
  if (PV(inv_l) > 0.5f) l = -l;
  if (PV(inv_r) > 0.5f) r = -r;
  hal_motor((int16_t)clampf(l, -255, 255), (int16_t)clampf(r, -255, 255));
  hal_led(!idle_phase(R.phase));
}
