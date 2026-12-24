// Field simulator for the PPI Firefighter Robot Challenge 2026 (Rev B field, Team A lane; Team B = mirror image).
// It runs the REAL robot code (fb_core.cpp / fb_comms.cpp) against a simple physical model:
// differential drive, 5 IR sensors on a 38 mm black line, stop bars, LED fire targets, water pump.
//   ./sim --tests         run all scenarios, print a table, exit code 0 = all passed
//   ./sim --stdio         protocol harness for the Python tests (one line in -> robot output -> "#done")
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <deque>
#include <functional>
#include "../FireBotMission/fb_core.h"
#include "../FireBotMission/fb_comms.h"
#include "../FireBotMission/fb_hal.h"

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

static double mx(double x) { return W.mirror ? 4000 - x : x; }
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
  add_seg(1540, 250, 1540, 3500);                       // start line -> J -> fire 2
  add_seg(1540, 3100, 750, 3100);                       // T line
  add_arc(750, 3400, 300, -90, -180);                   // R300 90 deg turn toward fire 1
  add_seg(450, 3400, 450, 3500);
  add_seg(1060, 3100, 1060, 2757);                      // return leg from the T-junction (south)
  add_arc(460, 2757, 600, 0, -45);                      // C2
  add_seg(884.3, 2332.7, 675.7, 2124.1);                // diagonal (cone gate)
  add_arc(1100, 1700, 600, 135, 180);                   // C1
  add_seg(500, 1700, 500, 250);                         // straight to water bar and finish bar
  W.bars = {{mx(1540), 3500}, {mx(450), 3500}, {mx(500), 1100}, {mx(500), 250}};
  W.tg[0] = {mx(450), 3850, false, 0};
  W.tg[1] = {mx(1540), 3850, false, 0};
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
  bool in_water = fabs(W.x - mx(500)) < 250 && W.y > 1000 && W.y < 1500;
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
  uint8_t m = 0;
  for (int i = 0; i < W.ns; i++) {
    double px, py; sensor_xy(i, px, py);
    bool b = black_at(px, py);
    if (W.noise > 0 && W.rnd() < W.noise) b = !b;
    if (b) m |= 1 << i;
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
  W.t = 0; W.vl = W.vr = 0; W.pwm_l = W.pwm_r = 0; W.pump = false; W.seen_pump = false; W.odo = 0; W.still_t = W.best_still_water = 0;
  build_field();
  W.tg[0].on = s.fire[0]; W.tg[1].on = s.fire[1]; W.tg[0].wet = W.tg[1].wet = 0;
  W.x = mx(s.x0) + (s.red ? -s.dx : s.dx); W.y = s.y0 + s.dy; W.th = s.red ? PI_ - s.th0 - s.dth : s.th0 + s.dth;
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
  int steps = (int)(s.max_time / 0.005);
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
    double sx = mx(500);
    bool inside = fabs(W.x - sx) <= 300 && W.y >= 100 && W.y <= 700;
    double nx = W.x + W.nose * cos(W.th), ny = W.y + W.nose * sin(W.th);
    bool nose_in = fabs(nx - sx) <= 300 && ny >= 100 && ny <= 700;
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
      fb::steps[3] = fb::Step{1, fb::EV_CROSS, fb::A_TURN, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0};
      fb::steps[4] = fb::Step{1, fb::EV_BAR, fb::A_END, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0};
    };
    v.push_back(s);
  }
  // edited table: fire 1 only (turn at J at once)
  for (int red = 0; red < 2; red++) {
    Scn s; s.red = red; s.fire[0] = true; s.expect_f_out[0] = true; s.expect_count = 5;
    s.name = std::string(red ? "RED  " : "BLUE ") + "edited table: fire 1 only (5 steps)";
    s.setup = [] {
      fb::P[P_m_steps] = 5;
      fb::steps[0] = fb::Step{1, fb::EV_CROSS, fb::A_TURN, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0};
      fb::steps[1] = fb::Step{1, fb::EV_CROSS, fb::A_GO, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0};
      fb::steps[2] = fb::Step{1, fb::EV_BAR, fb::A_FIRE, fb::D_RIGHT, 0, 0, FB_ALT_NONE, 0, 0};
      fb::steps[3] = fb::Step{1, fb::EV_CROSS, fb::A_TURN, fb::D_RIGHT, 0, 0, FB_ALT_NONE, 0, 0};
      fb::steps[4] = fb::Step{1, fb::EV_BAR, fb::A_END, fb::D_LEFT, 0, 0, FB_ALT_NONE, 0, 0};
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
      else if (!strncmp(buf, "#sensors ", 9)) {}
    } else for (char* p = buf; *p; p++) W.rx.push_back((uint8_t)*p);
    for (int i = 0; i < 40; i++) { tick_once(); fb::comms_poll(100); }
    fwrite(W.tx.data(), 1, W.tx.size(), stdout);
    W.tx.clear();
    fputs("#done\n", stdout);
    fflush(stdout);
  }
  return 0;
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
  if (argc > 2 && !strcmp(argv[1], "--sweep")) return sweep(atoi(argv[2]), argc > 3 ? (uint32_t)atoi(argv[3]) : 1);
  if (argc > 1 && !strcmp(argv[1], "--stdio")) return stdio_mode();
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
