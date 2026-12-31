// Field simulator for the PPI Firefighter Robot Challenge 2026 (Rev B field, Team A lane; Team B = mirror image).
// It runs the REAL robot code (fb_core.cpp / fb_comms.cpp) against a simple physical model:
// differential drive, 5 IR sensors on a 38 mm black line, stop bars, LED fire targets, water pump.
//   ./sim --tests         run all scenarios, print a table, exit code 0 = all passed
//   ./sim --stdio         protocol harness for the Python tests (one line in -> robot output -> "#done")
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <deque>
#include <functional>
#ifdef SIM_STM32
#include "stm32_core.h"
#else
#include "../FireBotMission/fb_core.h"
#include "../FireBotMission/fb_comms.h"
#include "../FireBotMission/fb_hal.h"
#endif

static const double PI_ = 3.14159265358979323846;

// ------------------------------------------------------------------------------------------------ world
struct Seg { double x1, y1, x2, y2; };
struct Bar { double x, y; };                          // 250 (x) by 38 (y), centred
struct Target { double x, y; bool on; double wet; };

struct World {
  // configuration
  double pitch = 20, sens_fwd = 70, wheelbase = 150, vmax = 600, tau = 0.05, nose = 120, flame_fwd = 100;
  double noise = 0;               // probability that one sensor reading is wrong
  int ns = 5;                     // line sensors on the bar: 5 or 8
  int wire[8] = {0, 1, 2, 3, 4, 5, 6, 7};   // wire[place] = input it is plugged into (place 0 = S1, far RIGHT)
  int raw = -1;                   // >= 0: the inputs read exactly this (stdio "#raw")
  bool mirror = false;
  // state
  double t = 0;                   // seconds
  double x = 0, y = 0, th = PI_ / 2;
  double vl = 0, vr = 0;
  int pwm_l = 0, pwm_r = 0;
  bool pump = false;
  std::vector<Seg> segs;
  std::vector<Bar> bars;
  Target tg[2];                   // [0] = fire 1 (outer), [1] = fire 2 (inner)
  uint8_t eeprom[1024];
  std::deque<uint8_t> rx;
  std::string tx;
  bool button = false; int side_sw = -1;
  // metrics
  double still_t = 0, best_still_water = 0, odo = 0;
  bool seen_pump = false;
  uint32_t seed = 12345;
  double rnd() { seed = seed * 1664525u + 1013904223u; return (seed >> 8) / 16777216.0; }
} W;

// Field size in mm, both lanes together.  SIMFIELD="4.8x3.6" (metres) scales the Rev B layout exactly like
// firebot/field_model.py: positions scale, tape / bars / Safe Zone keep their real size, curves stay circles.
struct Geo {
  double W = 4000, L = 4000, sx = 1, sy = 1, k = 1;
  double X(double x) const { return x * sx; }
  double Y(double y) const { return y * sy; }
} G;
static void geo_init() {
  const char* e = getenv("SIMFIELD"); double w, l;
  if (e && sscanf(e, "%lfx%lf", &w, &l) == 2) { G.W = w * 1000; G.L = l * 1000; G.sx = G.W / 4000; G.sy = G.L / 4000; G.k = std::min(G.sx, G.sy); }
}
static double mx(double x) { return W.mirror ? G.W - x : x; }
static void add_seg(double x1, double y1, double x2, double y2) { W.segs.push_back({mx(x1), y1, mx(x2), y2}); }
static void add_arc(double cx, double cy, double r, double a0, double a1) {
  int n = (int)(fabs(a1 - a0) / 2) + 1;
  for (int i = 0; i < n; i++) {
    double u = (a0 + (a1 - a0) * i / n) * PI_ / 180, v = (a0 + (a1 - a0) * (i + 1) / n) * PI_ / 180;
    add_seg(cx + r * cos(u), cy + r * sin(u), cx + r * cos(v), cy + r * sin(v));
  }
}

static void build_field() {
  W.segs.clear(); W.bars.clear();
  const double xs = G.X(1540), xt = G.X(1060), x1 = G.X(450), xw = G.X(500), yt = G.Y(3100), yb = G.Y(3500), ye = G.Y(250);
  const double r1 = 300 * G.k, r = 600 * G.k, h = r / sqrt(2.0), top = G.Y(2757), low = top - r * sqrt(2.0) - (xt - xw - 2 * (r - h));
  add_seg(xs, ye, xs, yb);                              // start line -> J -> fire 2
  add_seg(xs, yt, x1 + r1, yt);                         // T line
  add_arc(x1 + r1, yt + r1, r1, -90, -180);             // 90 deg turn toward fire 1
  add_seg(x1, yt + r1, x1, yb);
  add_seg(xt, yt, xt, top);                             // return leg from the T-junction (south)
  add_arc(xt - r, top, r, 0, -45);                      // C2
  add_seg(xt - r + h, top - h, xw + r - h, low + h);    // diagonal (cone gate)
  add_arc(xw + r, low, r, 135, 180);                    // C1
  add_seg(xw, low, xw, ye);                             // straight to water bar and finish bar
  W.bars = {{mx(xs), yb}, {mx(x1), yb}, {mx(xw), G.Y(1100)}, {mx(xw), ye}};
  W.tg[0] = {mx(x1), G.Y(3850), false, 0};
  W.tg[1] = {mx(xs), G.Y(3850), false, 0};
}

static double dist_seg(double px, double py, const Seg& s) {
  double dx = s.x2 - s.x1, dy = s.y2 - s.y1, l2 = dx * dx + dy * dy;
  double u = l2 > 0 ? ((px - s.x1) * dx + (py - s.y1) * dy) / l2 : 0;
  u = u < 0 ? 0 : (u > 1 ? 1 : u);
  double qx = s.x1 + u * dx, qy = s.y1 + u * dy;
  return hypot(px - qx, py - qy);
}
static bool black_at(double px, double py) {
  for (auto& b : W.bars) if (fabs(px - b.x) <= 125 && fabs(py - b.y) <= 19) return true;
  for (auto& s : W.segs) if (dist_seg(px, py, s) <= 19) return true;
  return false;
}
static void sensor_xy(int i, double& px, double& py) {            // i = 0 is S1 (far left)
  double lat = ((W.ns - 1) / 2.0 - i) * W.pitch;
  px = W.x + W.sens_fwd * cos(W.th) - lat * sin(W.th);
  py = W.y + W.sens_fwd * sin(W.th) + lat * cos(W.th);
}

static void physics_ms() {
  auto target = [](int pwm) { double a = fabs((double)pwm); if (a < 25) return 0.0; return (pwm > 0 ? 1 : -1) * (a / 255.0) * W.vmax; };
  double tl = target(W.pwm_l), tr = target(W.pwm_r), k = 0.001 / W.tau;
  W.vl += (tl - W.vl) * k; W.vr += (tr - W.vr) * k;
  double v = (W.vl + W.vr) / 2, w = (W.vr - W.vl) / W.wheelbase;
  W.x += v * cos(W.th) * 0.001; W.y += v * sin(W.th) * 0.001; W.th += w * 0.001;
  W.odo += fabs(v) * 0.001;
  W.t += 0.001;
  bool still = fabs(W.vl) < 8 && fabs(W.vr) < 8;
  bool in_water = fabs(W.x - mx(G.X(500))) < 250 && W.y > G.Y(1100) - 100 && W.y < G.Y(1100) + 400;
  if (still && in_water) { W.still_t += 0.001; if (W.still_t > W.best_still_water) W.best_still_water = W.still_t; } else W.still_t = 0;
  for (auto& g : W.tg) {
    if (!g.on) continue;
    double ang = atan2(g.y - W.y, g.x - W.x) - W.th;
    while (ang > PI_) ang -= 2 * PI_;
    while (ang < -PI_) ang += 2 * PI_;
    double d = hypot(g.x - W.x, g.y - W.y);
    if (W.pump && d < 650 && fabs(ang) < 0.6) { g.wet += 0.001; if (g.wet > 0.6) g.on = false; }
  }
}

// ------------------------------------------------------------------------------------------------ HAL
uint32_t hal_millis(void) { return (uint32_t)(W.t * 1000 + 0.5); }
uint32_t hal_micros(void) { return (uint32_t)(W.t * 1e6); }
uint8_t hal_sensor_count(void) { return 8; }                     // the simulated board has 8 sensor inputs
uint8_t hal_read_sensors(void) {
  if (W.raw >= 0) return (uint8_t)W.raw;
  uint8_t m = 0;
  for (int i = 0; i < W.ns; i++) {
    double px, py; sensor_xy(i, px, py);
    bool b = black_at(px, py);
    if (W.noise > 0 && W.rnd() < W.noise) b = !b;
    if (b) m |= 1 << (W.ns - 1 - W.wire[W.ns - 1 - i]);            // bit n-1 = input S1; crossed wires move the bit
  }
  return m;     // line_level default = 1: black line = HIGH
}
bool hal_flame_digital(void) {
  double fx = W.x + W.flame_fwd * cos(W.th), fy = W.y + W.flame_fwd * sin(W.th);
  for (auto& g : W.tg) {
    if (!g.on) continue;
    double ang = atan2(g.y - fy, g.x - fx) - W.th;
    while (ang > PI_) ang -= 2 * PI_;
    while (ang < -PI_) ang += 2 * PI_;
    if (hypot(g.x - fx, g.y - fy) < 700 && fabs(ang) < 0.8) return true;
  }
  return false;
}
uint16_t hal_flame_analog(void) { return hal_flame_digital() ? 100 : 900; }
void hal_motor(int16_t l, int16_t r) { W.pwm_l = l; W.pwm_r = r; }
void hal_pump(bool on) { W.pump = on; if (on) W.seen_pump = true; }
bool hal_button_start(void) { return W.button; }
int8_t hal_side_switch(void) { return (int8_t)W.side_sw; }
void hal_led(bool) {}
void hal_store_read(uint16_t a, void* d, uint16_t n) { memcpy(d, W.eeprom + a, n); }
void hal_store_write(uint16_t a, const void* s, uint16_t n) { memcpy(W.eeprom + a, s, n); }
void hal_store_commit(void) {}
int hal_serial_read(void) { if (W.rx.empty()) return -1; int c = W.rx.front(); W.rx.pop_front(); return c; }
uint16_t hal_serial_free(void) { return 200; }
void hal_serial_write(const uint8_t* d, uint16_t n) { W.tx.append((const char*)d, n); }

// ------------------------------------------------------------------------------------------------ runner
static void tick_once() {
  fb::tick();
  for (int i = 0; i < 5; i++) physics_ms();
}

struct Result {
  bool pass = true;
  std::string why;
  double time = 0, still = 0, odo = 0, stop_gap[2] = {-1, -1};
  int count = 0, step = 0, spray = 0, err = 0, phase = 0;
  bool f_out[2] = {false, false};
  std::vector<std::string> log;
};
static void fail_(Result& r, const std::string& s) { r.pass = false; if (!r.why.empty()) r.why += "; "; r.why += s; }

static const char* PHN[] = {"WAIT", "START_DELAY", "FOLLOW", "ADVANCE", "BRAKE", "TURN_OUT", "TURN_IN", "UTURN_OUT", "UTURN_IN",
                            "LOOK", "SPRAY", "VERIFY", "REFILL", "END_RUN", "END_ROLL", "RECOVER", "DONE", "ERROR", "TEST"};

struct Scn {
  std::string name;
  bool red = false;
  bool fire[2] = {false, false};               // fire 1, fire 2
  std::vector<int> wire;                       // crossed sensor wires: wire[place] = input (empty = normal)
  std::function<void()> setup;                 // change parameters / table after init
  double x0 = 1540, y0 = 190, th0 = PI_ / 2;   // start pose in lane-A coordinates (mirrored for RED)
  double dx = 0, dy = 0, dth = 0;              // start error
  double pitch = 20, vmax = 600, noise = 0, sens_fwd = 70;
  int ns = 5;                                  // 5 or 8 line sensors
  double max_time = 40;
  bool expect_done = true;
  int expect_count = 7;                        // -1 = do not check
  int expect_spray_min = -1;
  bool expect_f_out[2] = {false, false};       // fires that must be out at the end
  bool check_safe = true;
  bool check_wait = true;
  std::function<void(Result&)> extra;
  std::function<void(double)> during;          // called every tick (for runtime commands)
};

static bool trace_on = false; static double trace_t0 = 0, trace_t1 = 0;
static Result run(const Scn& s) {
  Result r;
  memset(&W.eeprom, 0xFF, sizeof(W.eeprom));
  W.rx.clear(); W.tx.clear();
  W.mirror = s.red; W.pitch = s.pitch; W.vmax = s.vmax; W.noise = s.noise; W.sens_fwd = s.sens_fwd; W.ns = s.ns;
  for (int i = 0; i < 8; i++) W.wire[i] = i < (int)s.wire.size() ? s.wire[i] : i;
  W.t = 0; W.vl = W.vr = 0; W.pwm_l = W.pwm_r = 0; W.pump = false; W.seen_pump = false; W.odo = 0; W.still_t = W.best_still_water = 0;
  build_field();
  W.tg[0].on = s.fire[0]; W.tg[1].on = s.fire[1]; W.tg[0].wet = W.tg[1].wet = 0;
  W.x = mx(G.X(s.x0)) + (s.red ? -s.dx : s.dx); W.y = G.Y(s.y0) + s.dy; W.th = s.red ? PI_ - s.th0 - s.dth : s.th0 + s.dth;
  if (s.red && s.th0 == PI_ / 2) W.th = PI_ / 2 - s.dth;
  fb::init();
  fb::P[P_side] = s.red ? 1 : 0;
  fb::P[P_pitch] = (float)s.pitch;                                // the coach enters the real sensor pitch in the app
  fb::set_param(P_n_sens, (float)s.ns);                           // ... and the number of sensors
  if (s.setup) s.setup();
  if (const char* e = getenv("SIMSET")) {                          // SIMSET="turn_adv=150,kp=40" overrides settings (experiments)
    std::string z = e; size_t p = 0;
    while (p < z.size()) { size_t q = z.find(',', p); if (q == std::string::npos) q = z.size(); std::string kv = z.substr(p, q - p); size_t eq = kv.find('=');
      if (eq != std::string::npos) { int i = fb::param_index(kv.substr(0, eq).c_str()); if (i >= 0) fb::set_param(i, (float)atof(kv.c_str() + eq + 1)); } p = q + 1; }
  }
  uint8_t ack = fb::cmd_start(true);
  if (ack) { fail_(r, "start refused"); return r; }
  int last_phase = -1;
  int steps = (int)(s.max_time * std::max(1.0, G.L / 4000) * std::max(1.0, G.W / 4000) / 0.005);   // a longer track takes longer
  for (int i = 0; i < steps; i++) {
    if (s.during) s.during(W.t);
    tick_once();
    if (trace_on && W.t >= trace_t0 && W.t <= trace_t1)
      printf("   t=%.3f mask=%d%d%d%d%d pos=%+.2f ph=%s xy=(%.0f,%.0f) th=%.0f pwm=%d,%d\n", W.t, fb::L.mask & 1, fb::L.mask >> 1 & 1, fb::L.mask >> 2 & 1,
             fb::L.mask >> 3 & 1, fb::L.mask >> 4 & 1, fb::L.pos, PHN[fb::L.phase], W.x, W.y, W.th * 180 / PI_, W.pwm_l, W.pwm_r);
    if (fb::L.phase != last_phase) {
      last_phase = fb::L.phase;
      char b[160];
      snprintf(b, sizeof(b), "%6.2fs %-9s count=%d step=%d pos=(%.0f,%.0f) side=%d", W.t, PHN[last_phase], fb::L.count, fb::L.step, W.x, W.y, fb::L.side);
      r.log.push_back(b);
    }
    if (!W.tg[0].on && s.fire[0]) r.f_out[0] = true;
    if (!W.tg[1].on && s.fire[1]) r.f_out[1] = true;
    if (fb::L.phase == fb::PH_DONE || fb::L.phase == fb::PH_ERROR) break;
  }
  r.time = W.t; r.still = W.best_still_water; r.odo = W.odo;
  r.count = fb::L.count; r.step = fb::L.step; r.spray = fb::L.spray; r.err = fb::L.error; r.phase = fb::L.phase;
  if (s.expect_done && r.phase != fb::PH_DONE) { fail_(r, std::string("did not finish, phase ") + PHN[r.phase] + " err=" + std::to_string(r.err)); }
  if (!s.expect_done && r.phase == fb::PH_DONE) fail_(r, "finished but should not");
  if (s.expect_count >= 0 && r.count != s.expect_count) fail_(r, "count " + std::to_string(r.count) + " != " + std::to_string(s.expect_count));
  for (int k = 0; k < 2; k++) if (s.expect_f_out[k] && W.tg[k].on) fail_(r, "fire " + std::to_string(k + 1) + " still burning");
  for (int k = 0; k < 2; k++) if (s.fire[k] && !s.expect_f_out[k] && !W.tg[k].on) {}   // informational
  if (s.expect_spray_min >= 0 && r.spray < s.expect_spray_min) fail_(r, "spray count too low");
  if (s.expect_done) {
    double sx = mx(G.X(500)), z0 = std::max(20.0, G.Y(250) - 150), z1 = z0 + 600;
    bool inside = fabs(W.x - sx) <= 300 && W.y >= z0 && W.y <= z1;
    double nx = W.x + W.nose * cos(W.th), ny = W.y + W.nose * sin(W.th);
    bool nose_in = fabs(nx - sx) <= 300 && ny >= z0 && ny <= z1;
    if (s.check_safe && !(inside && nose_in)) fail_(r, "not inside Safe Zone (axle " + std::to_string((int)W.x) + "," + std::to_string((int)W.y) + ")");
    if (s.check_wait && r.still < 3.0) fail_(r, "water stop shorter than 3.0 s (" + std::to_string(r.still) + ")");
    if (r.err && r.err != fb::E_FIRE_NOT_OUT) fail_(r, "error code " + std::to_string(r.err));
  }
  if (s.extra) s.extra(r);
  return r;
}

static void show(const Scn& s, const Result& r, bool verbose) {
  printf("%-4s %-52s t=%5.1fs count=%d spray=%d wait=%.2fs odo=%5.0fmm %s\n", r.pass ? "PASS" : "FAIL", s.name.c_str(), r.time, r.count,
         r.spray, r.still, r.odo, r.pass ? "" : r.why.c_str());
  if (verbose || !r.pass) for (auto& l : r.log) printf("       %s\n", l.c_str());
}

// The number of a sensor order, same as firebot/sensors.py: 0 = normal
static int order_code(const std::vector<int>& w) {
  int n = (int)w.size(), code = 0;
  for (int i = 0; i < n; i++) { int f = 1, less = 0; for (int j = i + 1; j < n; j++) if (w[j] < w[i]) less++; for (int k = 2; k <= n - 1 - i; k++) f *= k; code += less * f; }
  return code;
}

// ------------------------------------------------------------------------------------------------ scenarios
static std::vector<Scn> scenarios() {
  std::vector<Scn> v;
  for (int red = 0; red < 2; red++) {
    const char* sd = red ? "RED  (Team B) " : "BLUE (Team A) ";
    for (int f = 1; f <= 2; f++) {                       // which fire is lit
      Scn s; s.red = red; s.fire[f - 1] = true; s.expect_f_out[f - 1] = true;
      s.name = std::string(sd) + "fire " + std::to_string(f) + " lit, default table";
      s.expect_spray_min = 1;
      v.push_back(s);
    }
    { Scn s; s.red = red; s.fire[0] = s.fire[1] = true; s.expect_f_out[0] = s.expect_f_out[1] = true; s.expect_spray_min = 2;
      s.name = std::string(sd) + "BOTH fires lit"; v.push_back(s); }
    { Scn s; s.red = red; s.name = std::string(sd) + "NO fire lit (nothing to spray)"; s.expect_spray_min = -1;
      s.extra = [](Result& r) { if (r.spray != 0) fail_(r, "sprayed without fire"); }; v.push_back(s); }
    for (int f = 1; f <= 2; f++) {                       // skip the other fire after the first is out
      Scn s; s.red = red; s.fire[f - 1] = true; s.expect_f_out[f - 1] = true;
      s.name = std::string(sd) + "fire " + std::to_string(f) + " lit, fire_skip = 1";
      s.setup = [] { fb::P[P_fire_skip] = 1; };
      s.expect_count = f == 2 ? 5 : 7;                   // fire 2 out -> skip F1 (count 5 = water bar); fire 1 lit: F2 had no fire, nothing skipped
      v.push_back(s);
    }
  }
  // 8 line sensors: the same missions must work without changing any other setting
  for (int red = 0; red < 2; red++) {
    const char* sd = red ? "RED  8 sensors " : "BLUE 8 sensors ";
    for (int f = 1; f <= 2; f++) {
      Scn s; s.ns = 8; s.pitch = 14; s.red = red; s.fire[f - 1] = true; s.expect_f_out[f - 1] = true; s.expect_spray_min = 1;
      s.name = std::string(sd) + "fire " + std::to_string(f) + " lit, pitch 14"; v.push_back(s);
    }
    { Scn s; s.ns = 8; s.pitch = 14; s.red = red; s.fire[0] = s.fire[1] = true; s.expect_f_out[0] = s.expect_f_out[1] = true;
      s.expect_spray_min = 2; s.name = std::string(sd) + "BOTH fires lit, pitch 14"; v.push_back(s); }
    { Scn s; s.ns = 8; s.pitch = 14; s.red = red; s.name = std::string(sd) + "NO fire lit, pitch 14";
      s.extra = [](Result& r) { if (r.spray != 0) fail_(r, "sprayed without fire"); }; v.push_back(s); }
    for (int f = 1; f <= 2; f++) {
      Scn s; s.ns = 8; s.pitch = 14; s.red = red; s.fire[f - 1] = true; s.expect_f_out[f - 1] = true;
      s.name = std::string(sd) + "fire " + std::to_string(f) + " lit, fire_skip = 1";
      s.setup = [] { fb::P[P_fire_skip] = 1; };
      s.expect_count = f == 2 ? 5 : 7;
      v.push_back(s);
    }
    for (double pitch : {10.0, 12.0, 16.0, 18.0}) {
      Scn s; s.ns = 8; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true; s.pitch = pitch; s.max_time = 70;
      s.name = std::string(sd) + "fire 1, sensor pitch " + std::to_string((int)pitch) + " mm"; v.push_back(s);
    }
    { Scn s; s.ns = 8; s.pitch = 14; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true; s.noise = 0.003;
      s.max_time = 50; s.name = std::string(sd) + "fire 1, 0.3% sensor noise"; v.push_back(s); }
    { Scn s; s.ns = 8; s.pitch = 14; s.red = red; s.fire[1] = true; s.expect_f_out[1] = true; s.dx = 12; s.dth = 0.08;
      s.name = std::string(sd) + "fire 2, start 12 mm off and 4.5 deg crooked"; v.push_back(s); }
  }
  // robustness: sensor pitch, speed, noise, start error
  for (int red = 0; red < 2; red++) {
    const char* sd = red ? "RED  " : "BLUE ";
    for (double pitch : {17.0, 19.0, 21.0, 23.0}) {
      Scn s; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true; s.pitch = pitch; s.max_time = 70;
      s.name = std::string(sd) + "fire 1, sensor pitch " + std::to_string((int)pitch) + " mm";
      v.push_back(s);
    }
    for (double vm : {450.0, 800.0}) {
      Scn s; s.red = red; s.fire[1] = true; s.expect_f_out[1] = true; s.vmax = vm; s.max_time = 80;
      if (vm < 500) s.setup = [] { fb::P[P_kp] = 60; fb::P[P_ki] = 8; fb::P[P_kp_max] = 110; };
      s.name = std::string(sd) + "fire 2, motor speed x" + std::to_string((int)vm) + " mm/s"; v.push_back(s);
    }
    { Scn s; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true; s.noise = 0.003;
      s.name = std::string(sd) + "fire 1, 0.3% sensor noise"; v.push_back(s); }
    { Scn s; s.red = red; s.fire[1] = true; s.expect_f_out[1] = true; s.dx = 12; s.dth = 0.08;
      s.name = std::string(sd) + "fire 2, start 12 mm off and 4.5 deg crooked"; v.push_back(s); }
  }
  // skip a step: table edited -> fire 2 only plan (J straight, F2, back, J turn, T turn south, water)
  for (int red = 0; red < 2; red++) {
    Scn s; s.red = red; s.fire[1] = true; s.expect_f_out[1] = true; s.expect_count = 5;
    s.name = std::string(red ? "RED  " : "BLUE ") + "edited table: fire 2 only (5 steps)";
    s.setup = [] {
      fb::P[P_m_steps] = 5;
      fb::steps[3] = fb::Step{1, fb::EV_CROSS, fb::A_TURN, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
      fb::steps[4] = fb::Step{1, fb::EV_BAR, fb::A_END, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
    };
    v.push_back(s);
  }
  // edited table: fire 1 only (turn at J at once)
  for (int red = 0; red < 2; red++) {
    Scn s; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true; s.expect_count = 5;
    s.name = std::string(red ? "RED  " : "BLUE ") + "edited table: fire 1 only (5 steps)";
    s.setup = [] {
      fb::P[P_m_steps] = 5;
      fb::steps[0] = fb::Step{1, fb::EV_CROSS, fb::A_TURN, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
      fb::steps[1] = fb::Step{1, fb::EV_CROSS, fb::A_GO, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
      fb::steps[2] = fb::Step{1, fb::EV_BAR, fb::A_FIRE, fb::D_RIGHT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
      fb::steps[3] = fb::Step{1, fb::EV_CROSS, fb::A_TURN, fb::D_RIGHT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
      fb::steps[4] = fb::Step{1, fb::EV_BAR, fb::A_END, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
    };
    v.push_back(s);
  }
  // a step switched OFF is skipped: the line is still counted and the robot drives straight over it
  for (int red = 0; red < 2; red++) {
    Scn s; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true;
    s.name = std::string(red ? "RED  " : "BLUE ") + "step 2 (fire 2) switched OFF, fire 1 lit -> must still work";
    // with F2's bar skipped the robot would run off the end of the line, so instead skip step 1's GO (no change) and step 4's GO:
    s.name = std::string(red ? "RED  " : "BLUE ") + "steps 1 and 4 switched OFF (still straight)";
    s.setup = [] { fb::steps[0].on = 0; fb::steps[3].on = 0; };
    v.push_back(s);
  }
  // reset / jump: robot is put somewhere along the route and starts from that count
  struct J { const char* name; double x, y, th; int step; int fd; bool fire1, fire2; int count; };
  const double PIh = PI_ / 2;
  J js[] = {
    {"jump: put above J facing south, start at step 3 (fire 2 out)", 1540, 3420, -PIh, 3, 1, false, false, 7},
    {"jump: put on T line facing east, start at step 6", 880, 3100, 0, 6, 1, false, false, 7},
    {"jump: put before water bar facing south, start at step 7", 500, 1600, -PIh, 7, 1, false, false, 7},
    {"jump: put at start, start at step 4 is NOT used (control)", 1540, 190, PIh, 1, 0, false, true, 7},
  };
  for (int red = 0; red < 2; red++)
    for (auto& j : js) {
      Scn s; s.red = red; s.name = std::string(red ? "RED  " : "BLUE ") + j.name;
      s.x0 = j.x; s.y0 = j.y; s.th0 = j.th; s.fire[1] = j.fire2; s.fire[0] = j.fire1; s.expect_f_out[1] = j.fire2;
      int st = j.step, fd = j.fd;
      s.setup = [st, fd] { fb::P[P_start_step] = st; fb::P[P_start_fd] = fd; fb::P[P_start_blank] = 0; };
      s.expect_count = j.count;
      v.push_back(s);
    }
  // runtime SKIP in the water wait: finishes the wait early, so the 3 s check must NOT be applied
  { Scn s; s.name = "BLUE runtime SKIP ends the water wait early"; s.fire[1] = true; s.expect_f_out[1] = true; s.check_wait = false;
    s.during = [](double) { if (fb::L.phase == fb::PH_REFILL) fb::cmd_skip(); };
    s.extra = [](Result& r) { if (r.still > 1.0) fail_(r, "skip did not shorten the wait"); };
    v.push_back(s); }
  // crossed sensor wires: with the right order code every mission works, without it the robot must not finish
  const std::vector<std::vector<int>> crossed = {{4, 3, 2, 1, 0}, {1, 0, 2, 3, 4}, {2, 4, 0, 3, 1}, {7, 6, 5, 4, 3, 2, 1, 0}, {3, 0, 7, 1, 6, 2, 5, 4}, {1, 2, 3, 4, 5, 6, 7, 0}};
  for (int red = 0; red < 2; red++)
    for (auto& w : crossed) {
      Scn s; s.red = red; s.wire = w; s.ns = (int)w.size(); s.pitch = s.ns == 8 ? 14 : 20;
      s.fire[0] = s.fire[1] = true; s.expect_f_out[0] = s.expect_f_out[1] = true; s.expect_spray_min = 2; s.max_time = 50;
      std::string nm; for (int x : w) nm += std::to_string(x + 1);
      s.name = std::string(red ? "RED  " : "BLUE ") + "wires S1.. on inputs " + nm + ", order set";
      int code = order_code(w), n = s.ns;
      s.setup = [code, n] { fb::set_param(n == 8 ? P_order8 : P_order5, (float)code); };
      v.push_back(s);
    }
  { Scn s; s.wire = {2, 4, 0, 3, 1}; s.name = "BLUE crossed wires, order NOT set (control: must not finish)"; s.expect_done = false; s.expect_count = -1; v.push_back(s); }
  // the switches of a FIRE step, both teams
  for (int red = 0; red < 2; red++) {
    const std::string sd = red ? "RED  " : "BLUE ";
    { Scn s; s.red = red; s.name = sd + "flame check OFF: sprays at both places without a flame";
      s.setup = [] { fb::steps[1].opt = fb::steps[4].opt = fb::O_SPRAY | fb::O_UTURN; };
      s.extra = [](Result& r) { if (r.spray != 2) fail_(r, "should spray exactly 2 times"); }; v.push_back(s); }
    { Scn s; s.red = red; s.name = sd + "spray OFF: looks, never pumps"; s.fire[0] = s.fire[1] = true;
      s.setup = [] { fb::steps[1].opt = fb::steps[4].opt = fb::O_CHECK | fb::O_UTURN; };
      s.extra = [](Result& r) { if (r.spray != 0 || W.seen_pump) fail_(r, "pump ran"); }; v.push_back(s); }
    { Scn s; s.red = red; s.name = sd + "check and spray OFF: only stop and U-turn"; s.fire[0] = s.fire[1] = true;
      s.setup = [] { fb::steps[1].opt = fb::steps[4].opt = fb::O_UTURN; };
      s.extra = [](Result& r) { if (r.spray != 0 || W.seen_pump) fail_(r, "pump ran"); }; v.push_back(s); }
    { Scn s; s.red = red; s.name = sd + "fire step without U-turn goes on over the bar (bar counted once)"; s.expect_count = 8; s.check_wait = false;
      s.setup = [] { fb::P[P_m_steps] = 8;
        fb::steps[6] = fb::Step{1, fb::EV_BAR, fb::A_FIRE, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_CHECK | fb::O_SPRAY};
        fb::steps[7] = fb::Step{1, fb::EV_BAR, fb::A_STOP, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL}; };
      v.push_back(s); }
    { Scn s; s.red = red; s.name = sd + "WAIT at the water, then STOP on the finish bar (8 steps)"; s.expect_count = 8;
      s.setup = [] { fb::P[P_m_steps] = 8;
        fb::steps[6] = fb::Step{1, fb::EV_BAR, fb::A_WAIT, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL};
        fb::steps[7] = fb::Step{1, fb::EV_BAR, fb::A_STOP, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0, fb::O_ALL}; };
      v.push_back(s); }
    // one table, different for the teams: the turn at count 3 only for BLUE, then only for RED
    for (int who = 2; who <= 3; who++) {
      Scn s; s.red = red; bool mine = (who == 3) == (red == 1);
      s.name = sd + "count 3 turn only for " + (who == 2 ? "BLUE" : "RED") + (mine ? " (this team: finishes)" : " (other team: goes straight, no finish)");
      s.setup = [who] { fb::steps[2].on = (uint8_t)who; };
      s.expect_done = mine; if (!mine) s.expect_count = -1;
      v.push_back(s);
    }
  }
  // stuck fire (target never goes out): robot must give up after spray_lim and still finish
  { Scn s; s.name = "BLUE fire never goes out -> gives up, FIRE_NOT_OUT, still finishes"; s.fire[1] = true; s.max_time = 60;
    s.setup = [] { fb::P[P_spray_lim] = 3000; };
    s.during = [](double) { W.tg[1].wet = 0; };
    s.expect_f_out[1] = false;
    s.extra = [](Result& r) { if (r.err != fb::E_FIRE_NOT_OUT) fail_(r, "FIRE_NOT_OUT flag missing"); };
    s.check_wait = true;
    v.push_back(s);
  }
  return v;
}

// ------------------------------------------------------------------------------------------------ stdio harness
static int stdio_mode() {
  memset(&W.eeprom, 0xFF, sizeof(W.eeprom));
  build_field();
  fb::init(); fb::comms_init();
  char buf[512];
  while (fgets(buf, sizeof(buf), stdin)) {
    if (!strncmp(buf, "#", 1)) {                                  // "# store" = power-cycle the robot, keep the saved memory
      if (!strncmp(buf, "#reset", 6)) { fb::init(); fb::comms_init(); }
      else if (!strncmp(buf, "#place ", 7)) {                       // "#place red fire1 fire2 sensors pitch [wire order]": on the START line
        int red = 0, f1 = 0, f2 = 0, ns = 5; double pitch = 20; char w[16] = "";
        sscanf(buf + 7, "%d %d %d %d %lf %15s", &red, &f1, &f2, &ns, &pitch, w);
        W.mirror = red; W.ns = ns; W.pitch = pitch; W.raw = -1; build_field();
        for (int i = 0; i < 8; i++) W.wire[i] = i < (int)strlen(w) ? w[i] - '1' : i;
        W.tg[0].on = f1; W.tg[1].on = f2; W.tg[0].wet = W.tg[1].wet = 0;
        W.x = mx(G.X(1540)); W.y = G.Y(190); W.th = PI_ / 2; W.vl = W.vr = 0;
      }
      else if (!strncmp(buf, "#where", 6)) { char z[80]; snprintf(z, sizeof(z), "#at %d %d %d %d\n", (int)W.x, (int)W.y, (int)W.tg[0].on, (int)W.tg[1].on); fputs(z, stdout); }
      else if (!strncmp(buf, "#raw ", 5)) W.raw = atoi(buf + 5);        // what the sensor inputs read
    } else for (char* p = buf; *p; p++) W.rx.push_back((uint8_t)*p);
    for (int i = 0; i < 40; i++) { tick_once(); fb::comms_poll(100); }
    fwrite(W.tx.data(), 1, W.tx.size(), stdout);
    W.tx.clear();
    fputs("#done\n", stdout);
    fflush(stdout);
  }
  return 0;
}

// Settings saved by the version before (111 settings, no switch byte in the steps) must survive the new program.
static uint16_t old_sum(const uint8_t* d, int n) { uint16_t s = 0x5A5A; while (n--) s = (uint16_t)(((s << 1) | (s >> 15)) ^ *d++); return s; }
static int migrate_test() {
  memset(&W.eeprom, 0xFF, sizeof(W.eeprom)); build_field(); fb::init();
  const int oldn = P_order5; const int np = oldn * 4, ns = (int)sizeof(fb::steps);
  fb::set_param(P_kp, 55.5f); fb::set_param(P_n_sens, 8); fb::P[P_m_steps] = 5; fb::steps[0].act = fb::A_TURN; fb::steps[2].adv = 321;
  fb::save();
  uint8_t now[1024]; memcpy(now, W.eeprom, sizeof(now));
  uint16_t* h = (uint16_t*)W.eeprom; h[1] = (uint16_t)oldn;
  memcpy(W.eeprom + 6 + np, now + 6 + P_COUNT * 4, ns);
  for (int i = 0; i < FB_MAX_STEPS; i++) W.eeprom[6 + np + (i + 1) * (ns / FB_MAX_STEPS) - 1] = 0xAA;        // the unused byte held anything
  uint16_t c = old_sum(W.eeprom + 6, np) ^ old_sum(W.eeprom + 6 + np, ns); memcpy(W.eeprom + 6 + np + ns, &c, 2);
  fb::init();
  bool ok = fb::P[P_kp] == 55.5f && fb::P[P_n_sens] == 8 && fb::P[P_m_steps] == 5 && fb::steps[0].act == fb::A_TURN && fb::steps[2].adv == 321
         && fb::steps[1].opt == fb::O_ALL && fb::P[P_order5] == 0 && fb::P[P_order8] == 0;
  W.eeprom[40] ^= 1; fb::init();                                      // damaged memory: defaults, never garbage
  bool ok2 = fb::P[P_kp] == 38 && fb::P[P_m_steps] == 7;
  printf("old settings kept: %s, damaged settings refused: %s\n", ok ? "PASS" : "FAIL", ok2 ? "PASS" : "FAIL");
  return ok && ok2 ? 0 : 1;
}

// random robustness sweep: ./sim --sweep N [seed]      (SIMNS=8: 8 line sensors, pitch 10..18 mm)
static int sweep(int n, uint32_t seed) {
  W.seed = seed; int bad = 0;
  for (int i = 0; i < n; i++) {
    Scn s; double r1 = W.rnd(), r2 = W.rnd(), r3 = W.rnd(), r4 = W.rnd(), r5 = W.rnd(), r6 = W.rnd(), r7 = W.rnd();
    s.red = r1 > 0.5; int f = r2 < 0.5 ? 0 : 1; s.fire[f] = true; s.expect_f_out[f] = true;
    s.ns = getenv("SIMNS") && atoi(getenv("SIMNS")) == 8 ? 8 : 5;
    s.pitch = getenv("SIMPITCH") ? atof(getenv("SIMPITCH")) : (s.ns == 8 ? 10 + 8 * r3 : 15.2 + 8.8 * r3); s.vmax = 520 + 280 * r4; s.noise = getenv("SIMNOISE") ? atof(getenv("SIMNOISE")) : (r5 < 0.5 ? 0 : 0.002); s.dx = (r6 - 0.5) * 24; s.dth = (r7 - 0.5) * 0.16;
    s.max_time = 70; double adv = 180 + 120 * W.rnd(); double kp = 38 + 25 * W.rnd();
    s.setup = [adv, kp] { fb::P[P_turn_adv] = (float)adv; fb::P[P_kp] = (float)kp; };
    char nm[160]; snprintf(nm, sizeof(nm), "%s %ds fire%d pitch=%.1f vmax=%.0f noise=%.3f dx=%.0f dth=%.2f adv=%.0f kp=%.0f", s.red ? "RED " : "BLUE", s.ns, f + 1, s.pitch, s.vmax, s.noise, s.dx, s.dth, adv, kp);
    s.name = nm;
    Result r = run(s);
    if (!r.pass) { bad++; show(s, r, false); }
  }
  printf("sweep: %d runs, %d failed\n", n, bad);
  return bad ? 1 : 0;
}

int main(int argc, char** argv) {
  geo_init();
  if (argc > 2 && !strcmp(argv[1], "--sweep")) return sweep(atoi(argv[2]), argc > 3 ? (uint32_t)atoi(argv[3]) : 1);
  if (argc > 1 && !strcmp(argv[1], "--stdio")) return stdio_mode();
  if (argc > 1 && !strcmp(argv[1], "--migrate")) return migrate_test();
  bool verbose = argc > 1 && !strcmp(argv[1], "-v");
  if (const char* e = getenv("SIMTRACE")) { trace_on = sscanf(e, "%lf,%lf", &trace_t0, &trace_t1) == 2; }
  std::string only = argc > 2 ? argv[2] : "";
  auto all = scenarios();
  int bad = 0, n = 0;
  for (auto& s : all) {
    if (!only.empty() && s.name.find(only) == std::string::npos) continue;
    Result r = run(s);
    show(s, r, verbose);
    n++; if (!r.pass) bad++;
  }
  printf("\n%d scenarios, %d failed\n", n, bad);
  return bad ? 1 : 0;
}
