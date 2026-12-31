"""Parameter descriptions. The first ARDUINO_COUNT entries match Config.h (Arduino);
the "STM32 options" group exists only in the STM32 firmware (firebot_config.h).
Values shown after connecting are always the ones read from the robot."""
from collections import namedtuple

Param = namedtuple("Param", "name default lo hi step group label")


def _p(group, name, default, lo, hi, step, label):
    return Param(name, default, lo, hi, step, group, label)


_G = "Motors & sensors"
_PID = "PID base gains"
_LIM = "Gain limits & filter"
_SPD = "Speed"
_AD = "Adaptive rules"
_CR = "Cross line"
_LO = "Line recovery"
_FS = "Fire scan"
_AIM = "Aiming"
_PU = "Pump & mission"
_ST = "STM32 options"
_MS = "Mission"

PARAMS = [
    _p(_G, "line_level", 1, 0, 1, 1, "Line detect level (ON = HIGH)"),
    _p(_G, "inv_l", 0, 0, 1, 1, "Invert LEFT motor"),
    _p(_G, "inv_r", 0, 0, 1, 1, "Invert RIGHT motor"),
    _p(_G, "trim_l", 100, 50, 120, 1, "Left motor trim %"),
    _p(_G, "trim_r", 100, 50, 120, 1, "Right motor trim %"),
    _p(_PID, "adapt", 1, 0, 1, 1, "Adaptive mode (OFF = fixed PID)"),
    _p(_PID, "kp", 38, 0, 150, 0.5, "Kp base"),
    _p(_PID, "ki", 4, 0, 50, 0.5, "Ki base"),
    _p(_PID, "kd", 5, 0, 50, 0.25, "Kd base"),
    _p(_LIM, "kp_min", 18, 0, 150, 1, "Kp minimum"),
    _p(_LIM, "kp_max", 75, 0, 150, 1, "Kp maximum"),
    _p(_LIM, "ki_min", 0, 0, 50, 0.5, "Ki minimum"),
    _p(_LIM, "ki_max", 10, 0, 50, 0.5, "Ki maximum"),
    _p(_LIM, "kd_min", 2, 0, 50, 0.5, "Kd minimum"),
    _p(_LIM, "kd_max", 14, 0, 50, 0.5, "Kd maximum"),
    _p(_LIM, "i_lim", 1.0, 0, 5, 0.1, "Integral limit (error x s)"),
    _p(_LIM, "d_tau", 40, 0, 200, 1, "D filter time (ms)"),
    _p(_SPD, "spd_base", 120, 0, 255, 1, "Base speed PWM"),
    _p(_SPD, "spd_max", 155, 0, 255, 1, "Fast speed PWM (calm)"),
    _p(_SPD, "spd_min", 75, 0, 255, 1, "Minimum speed PWM"),
    _p(_SPD, "slow_gain", 25, 0, 100, 1, "Slow-down per 1.0 error"),
    _p(_SPD, "accel", 150, 10, 1000, 10, "Acceleration PWM/s"),
    _p(_AD, "e_small", 0.6, 0, 2, 0.05, "Small error limit"),
    _p(_AD, "e_large", 1.0, 0.1, 2, 0.05, "Large error limit"),
    _p(_AD, "stable_ms", 600, 50, 5000, 50, "Calm time before fast (ms)"),
    _p(_AD, "osc_win", 1200, 200, 5000, 100, "Zig-zag window (ms)"),
    _p(_AD, "osc_count", 5, 2, 8, 1, "Sign changes = zig-zag"),
    _p(_AD, "kp_boost", 1.30, 1, 2, 0.05, "Turn: Kp factor"),
    _p(_AD, "kd_boost", 1.20, 1, 2, 0.05, "Turn: Kd factor"),
    _p(_AD, "kp_calm", 0.75, 0.4, 1, 0.05, "Zig-zag: Kp factor"),
    _p(_AD, "kd_calm", 1.35, 1, 2, 0.05, "Zig-zag: Kd factor"),
    _p(_AD, "kp_rate", 40, 1, 300, 1, "Max Kp change /s"),
    _p(_AD, "ki_rate", 8, 0.5, 100, 0.5, "Max Ki change /s"),
    _p(_AD, "kd_rate", 8, 0.5, 100, 0.5, "Max Kd change /s"),
    _p(_CR, "cross_min", 0, 0, 5, 1, "Sensors that mean CROSS line (0 = automatic from pitch and line width; counted for 5, scaled for 8 sensors)"),
    _p(_CR, "cross_edge", 1, 0, 1, 1, "Cross needs an OUTER sensor (S1 or the last one)"),
    _p(_CR, "curve_ms", 250, 0, 2000, 10, "Curve guard: line off-centre this long = curve (ms, 0=off)"),
    _p(_CR, "curve_pos", 0.45, 0.2, 1.5, 0.05, "Curve guard: off-centre position limit"),
    _p(_CR, "cross_on", 3, 1, 50, 1, "Confirm cycles (x5 ms)"),
    _p(_CR, "cross_off", 4, 1, 50, 1, "Release cycles (x5 ms)"),
    _p(_CR, "cross_lock", 200, 0, 2000, 10, "Lock-out after cross (ms)"),
    _p(_CR, "cross_spd", 100, 0, 255, 1, "Straight speed on cross"),
    _p(_CR, "cross_to", 1500, 200, 10000, 100, "Stuck-on-cross timeout (ms)"),
    _p(_CR, "cross_adv", 0, 0, 1000, 10, "(old firmware only) Drive past target cross"),
    _p(_CR, "target", 0, 0, 50, 1, "(old firmware only) TARGET_CROSSING"),
    _p(_LO, "lost_cyc", 8, 1, 100, 1, "Lost confirm cycles"),
    _p(_LO, "gap_ms", 100, 0, 1000, 10, "Straight over gap (ms)"),
    _p(_LO, "rec_spd", 100, 0, 255, 1, "Search spin speed"),
    _p(_LO, "rec_sweep", 550, 100, 3000, 10, "First search sweep (ms)"),
    _p(_LO, "rec_to", 2000, 200, 10000, 100, "RECOVERY_TIMEOUT_MS"),
    _p(_FS, "fire_low", 1, 0, 1, 1, "Low reading means fire"),
    _p(_FS, "fire_th", 400, 0, 1023, 1, "Flame threshold"),
    _p(_FS, "scan_lo", 20, 0, 180, 1, "Scan start angle"),
    _p(_FS, "scan_hi", 160, 0, 180, 1, "Scan end angle"),
    _p(_FS, "scan_step", 10, 5, 45, 1, "Scan step"),
    _p(_FS, "settle", 150, 30, 1000, 10, "Servo settle (ms)"),
    _p(_FS, "smp_n", 7, 1, 30, 1, "Samples per angle"),
    _p(_FS, "smp_ms", 20, 5, 100, 1, "Sample spacing (ms)"),
    _p(_FS, "smp_hit", 5, 1, 30, 1, "Hits needed"),
    _p(_AIM, "noz_ang", 90, 0, 180, 1, "Servo angle = nozzle direction"),
    _p(_AIM, "left_hi", 1, 0, 1, 1, "Larger servo angle looks LEFT"),
    _p(_AIM, "probe", 20, 5, 45, 1, "Side probe angle"),
    _p(_AIM, "aim_spd", 110, 0, 255, 1, "Aim turn speed"),
    _p(_AIM, "aim_pulse", 70, 20, 500, 5, "Aim pulse (ms)"),
    _p(_AIM, "aim_msdeg", 4, 0, 30, 0.5, "First turn: ms per degree"),
    _p(_AIM, "aim_to", 10000, 1000, 30000, 500, "Aim time limit (ms)"),
    _p(_AIM, "aim_margin", 30, 0, 300, 5, "Aim tolerance (ADC)"),
    _p(_PU, "pump_ms", 1500, 100, 8000, 100, "PUMP_DURATION_MS"),
    _p(_PU, "vfy_ms", 1200, 200, 8000, 100, "Wait before verify (ms)"),
    _p(_PU, "max_spray", 3, 1, 10, 1, "MAX_SPRAY_ATTEMPTS"),
    _p(_PU, "start_dly", 500, 0, 5000, 100, "Start delay (ms)"),
    _p(_PU, "tele_ms", 50, 20, 1000, 10, "Telemetry period (ms)"),
    _p(_ST, "sens_rev", 0, 0, 1, 1, "Reverse sensor order"),
    _p(_ST, "flame_on", 1, 0, 1, 1, "Digital flame: HIGH = fire"),
    _p(_ST, "flame_adc", 0, 0, 1, 1, "Analog flame sensor (needs ADC1)"),
    _p(_ST, "rev_lim", 0, 0, 255, 1, "PID reverse limit for inner wheel"),
    _p(_ST, "corner_en", 0, 0, 1, 1, "90° corner assist"),
    _p(_ST, "corner_adv", 45, 0, 500, 5, "Corner: drive forward first (ms)"),
    _p(_ST, "corner_spd", 150, 0, 255, 1, "Corner: pivot speed"),
    _p(_ST, "corner_to", 1500, 200, 5000, 100, "Corner: time limit (ms)"),
    _p(_ST, "noz_servo", 0, 0, 1, 1, "Aim nozzle with the servo only"),
    _p(_ST, "spray_mode", 1, 0, 1, 1, "Spray until fire is out"),
    _p(_ST, "spray_lim", 8000, 1000, 30000, 500, "Spray hard time limit (ms)"),
    _p(_ST, "out_hits", 10, 2, 100, 1, "No-fire readings = out"),
    _p(_ST, "resume", 0, 0, 1, 1, "Continue line after fire point"),
    _p(_ST, "resume_ms", 300, 0, 3000, 50, "Resume: drive straight (ms)"),
    _p(_ST, "srv_min", 500, 400, 1500, 10, "Servo pulse at 0° (µs)"),
    _p(_ST, "srv_max", 2500, 1500, 2600, 10, "Servo pulse at 180° (µs)"),
    _p(_MS, "side", 0, 0, 1, 1, "Side: 0 = BLUE (Team A), 1 = RED (Team B, mirror)"),
    _p(_MS, "side_sw", 0, 0, 1, 1, "Use the side switch on the robot (if fitted)"),
    _p(_MS, "start_step", 1, 1, 12, 1, "Start at step (count) number"),
    _p(_MS, "start_fd", 0, 0, 1, 1, "Start with fire already OUT"),
    _p(_MS, "m_steps", 7, 1, 12, 1, "Number of steps in the mission table"),
    _p(_MS, "fire_skip", 0, 0, 1, 1, "After a fire is out use the 'ALT' column"),
    _p(_MS, "start_blank", 600, 0, 5000, 50, "Ignore cross lines after start (ms)"),
    _p(_MS, "stop_min", 5, 3, 5, 1, "Sensors that mean STOP bar (of 5; with 8 sensors 5 -> 8, 4 -> 6, 3 -> 5)"),
    _p(_MS, "turn_adv", 200, 0, 1000, 10, "Drive forward before a turn (ms)"),
    _p(_MS, "turn_spd", 150, 50, 255, 1, "Turn / U-turn speed PWM"),
    _p(_MS, "turn_min", 90, 0, 1000, 10, "Turn: spin at least (ms)"),
    _p(_MS, "uturn_min", 380, 100, 2000, 10, "U-turn: spin at least (ms)"),
    _p(_MS, "turn_to", 2500, 500, 8000, 100, "Turn / U-turn time limit (ms)"),
    _p(_MS, "brake_ms", 60, 0, 500, 10, "Brake time at a stop (ms)"),
    _p(_MS, "brake_pwm", 120, 0, 255, 5, "Brake strength PWM"),
    _p(_MS, "stop_adv", 0, 0, 500, 10, "Roll on after the stop bar (ms)"),
    _p(_MS, "look_ms", 300, 0, 3000, 50, "Wait before looking for flame (ms)"),
    _p(_MS, "refill_ms", 3200, 500, 10000, 100, "Water tank stop time (ms)"),
    _p(_MS, "end_lost", 60, 50, 1000, 10, "Line gone for (ms) = end of line"),
    _p(_MS, "end_roll", 0, 0, 1000, 10, "Roll on after the line ends (ms)"),
    _p(_G, "pitch", 20, 8, 30, 0.5, "Line sensor pitch: centre to centre (mm)"),
    _p(_G, "line_w", 38, 20, 60, 1, "Black line width on the field (mm)"),
    # appended last on purpose: older robots keep the same setting numbers
    _p(_G, "n_sens", 5, 5, 8, 3, "Number of line sensors: 5 or 8 (set the real sensor pitch too)"),
    # one number = one order of the sensor wires (0 = normal), so an order can never contain the same wire twice
    _p(_G, "order5", 0, 0, 119, 1, "Sensor order code, 5 sensors (Mission > 1 SENSORS sets it)"),
    _p(_G, "order8", 0, 0, 40319, 1, "Sensor order code, 8 sensors (Mission > 1 SENSORS sets it)"),
]
HIDDEN = {"order5", "order8"}             # not in All Settings: a bare code means nothing to a person
ARDUINO_COUNT = next(i for i, p in enumerate(PARAMS) if p.group == _ST)   # settings of the old Arduino firmware
BY_NAME = {p.name: p for p in PARAMS}
GROUPS = list(dict.fromkeys(p.group for p in PARAMS))
BOOLS = {"line_level", "inv_l", "inv_r", "adapt", "fire_low", "left_hi",
         "sens_rev", "flame_on", "flame_adc", "corner_en", "noz_servo", "spray_mode", "resume",
         "side", "side_sw", "start_fd", "fire_skip", "cross_edge"}


def clamp(name, value):
    p = BY_NAME[name]
    value = max(p.lo, min(p.hi, value))
    if name == "n_sens":                      # only 5 or 8 sensors exist
        value = 8 if value >= 6.5 else 5
    return value


def sensor_count(values):
    """Number of line sensors (5 or 8) from the current settings."""
    return 8 if values.get("n_sens", 5) >= 6.5 else 5


def fmt(name, value):
    step = BY_NAME[name].step
    if step >= 1 and abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    return f"{value:.2f}"
