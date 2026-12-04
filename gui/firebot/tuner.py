"""Performance metrics, advice and the Smart Tuner (coordinate search on the real robot).

Pure logic: no GUI and no serial here.  The Smart Tuner returns a list of actions:
("set", name, value), ("run",), ("stop",), ("log", text), ("done", reason)
"""
import math

from .protocol import F_FAST, F_OSC

FOLLOW, RECOVER, WAIT, ERROR = 1, 2, 0, 9


def metrics(samples):
    """samples: list of Telemetry in time order."""
    follow = [t for t in samples if t.state == FOLLOW and not t.flags & 8]
    if len(follow) < 5:
        return None
    duration = max((samples[-1].ms - samples[0].ms) / 1000.0, 0.001)
    errs = [t.err for t in follow]
    changes, last = 0, 0
    for e in errs:
        s = (e > 0.01) - (e < -0.01)
        if s:
            if last and s != last:
                changes += 1
            last = s
    lost = sum(1 for a, b in zip(samples, samples[1:]) if b.state == RECOVER and a.state != RECOVER)
    n = len(follow)
    return dict(
        n=n, duration=duration,
        rms=math.sqrt(sum(e * e for e in errs) / n),
        mean=sum(abs(e) for e in errs) / n,
        peak=max(abs(e) for e in errs),
        bias=sum(errs) / n,
        zigzag=changes / duration,
        lost=lost,
        speed=sum(t.base for t in follow) / n,
        saturated=100.0 * sum(1 for t in follow if max(t.pwm_l, t.pwm_r) >= 255 or min(t.pwm_l, t.pwm_r) <= 0) / n,
        osc=100.0 * sum(1 for t in follow if t.flags & F_OSC) / n,
        fast=100.0 * sum(1 for t in follow if t.flags & F_FAST) / n,
    )


def cost(m):
    """Lower is better: accuracy + smoothness + staying on the line + speed."""
    if not m:
        return float("inf")
    return (m["rms"] + 0.12 * m["zigzag"] + 0.15 * m["peak"]
            + 20.0 * m["lost"] / max(m["duration"], 1) + 1.0 * (1 - m["speed"] / 255.0))


def advice(m, values):
    if not m:
        return ["No line-following data. Start a run (TUNE RUN) and analyse again."]
    out = []
    if m["lost"]:
        out.append(f"Line lost {m['lost']} time(s): lower spd_base / spd_max, raise slow_gain, or raise kp a little.")
    if m["zigzag"] > 3:
        out.append(f"Zig-zag {m['zigzag']:.1f} sign changes/s: lower kp by about 10 %, or raise kd / d_tau.")
    if m["peak"] >= 1.9 and m["zigzag"] <= 3:
        out.append("The outer sensors are reached: raise kp or kp_boost, or lower speed before turns.")
    if abs(m["bias"]) > 0.25:
        side = "right" if m["bias"] > 0 else "left"
        out.append(f"The line stays to the {side} (bias {m['bias']:+.2f}): adjust trim_l / trim_r, check the sensor bar, or add a little ki.")
    if m["saturated"] > 25:
        out.append("PWM is saturated often: lower kp or raise spd_base slightly.")
    if m["rms"] < 0.35 and m["lost"] == 0 and m["zigzag"] < 2:
        out.append("Tracking is good: you can raise spd_base and spd_max in steps of 5-10.")
    if values.get("kp", 0) > values.get("kp_max", 999) or values.get("kp", 0) < values.get("kp_min", 0):
        out.append("kp base is outside kp_min..kp_max, so adaptive mode will clamp it.")
    return out or ["No clear problem. Change one setting at a time and compare."]


class SmartTuner:
    SAFE = dict(kp=(8, 120), kd=(0, 30), ki=(0, 20), spd_base=(70, 220))
    STEP = dict(kp=7.0, kd=1.5, ki=1.5, spd_base=12.0)

    def __init__(self, values, names=("kp", "kd"), trial_s=8.0, settle_s=1.5, max_trials=24):
        self.original = dict(values)
        self.names = list(names) or ["kp", "kd"]
        self.best = {n: values[n] for n in self.names}
        self.step = {n: self.STEP[n] for n in self.names}
        self.trial_s, self.settle_s, self.max_trials = trial_s, settle_s, max_trials
        self.best_cost = None
        self.trials = 0
        self.history = []
        self.active = False
        self.index, self.sign = 0, 1
        self.candidate = None
        self.t0 = None
        self.samples = []

    def start(self):
        self.active = True
        self.running = False
        self.t0 = None
        acts = [("set", "adapt", 0)]
        acts += [("set", n, v) for n, v in self.best.items()]
        acts += [("run",), ("log", f"Baseline run: {self._text(self.best)}")]
        return acts

    def _text(self, g):
        return "  ".join(f"{k}={v:.1f}" for k, v in g.items())

    def _next_candidate(self):
        for _ in range(len(self.names) * 2):
            n = self.names[self.index]
            lo, hi = self.SAFE[n]
            value = max(lo, min(hi, self.best[n] + self.sign * self.step[n]))
            if abs(value - self.best[n]) > 1e-6:
                c = dict(self.best)
                c[n] = value
                return c
            self._advance(False)
        return None

    def _advance(self, improved):
        n = self.names[self.index]
        if improved:
            self.step[n] *= 1.2
        elif self.sign > 0:
            self.sign = -1
            return
        else:
            self.step[n] *= 0.6
        self.sign = 1
        self.index = (self.index + 1) % len(self.names)

    def finish(self, reason, keep=True):
        if not self.active:
            return []
        self.active = False
        acts = [("stop",)]
        use = self.best if (keep and self.best_cost is not None) else {n: self.original[n] for n in self.names}
        acts += [("set", n, v) for n, v in use.items()]
        if keep and self.best_cost is not None:
            kp = use.get("kp", self.original["kp"])
            kd = use.get("kd", self.original["kd"])
            ki = use.get("ki", self.original["ki"])
            acts += [("set", "kp_min", round(kp * 0.5, 1)), ("set", "kp_max", min(150, round(kp * 1.9, 1))),
                     ("set", "kd_min", round(kd * 0.4, 1)), ("set", "kd_max", min(50, round(kd * 2.5 + 2, 1))),
                     ("set", "ki_max", min(50, max(self.original["ki_max"], round(ki * 2, 1))))]
        acts.append(("set", "adapt", self.original["adapt"]))
        acts.append(("done", f"{reason}  Result: {self._text(use)}  (SAVE to EEPROM to keep it)"))
        return acts

    def feed(self, t):
        """Call for every telemetry sample while active."""
        if not self.active:
            return []
        if not self.running:                      # waiting for the run to begin
            if t.state != FOLLOW:
                return []
            self.running = True
        if t.state == ERROR:
            return self.finish("Robot entered ERROR (line lost). Best gains restored.")
        if t.state not in (FOLLOW, RECOVER):
            return self.finish("Robot was stopped.")
        if self.t0 is None:
            self.t0 = t.ms
            self.samples = []
        elapsed = (t.ms - self.t0) / 1000.0
        if elapsed < self.settle_s:
            return []
        self.samples.append(t)
        lost_now = t.state == RECOVER and self.candidate is not None
        if elapsed < self.settle_s + self.trial_s and not lost_now:
            return []
        return self._evaluate(lost_now)

    def _evaluate(self, lost_now):
        m = metrics(self.samples)
        score = float("inf") if lost_now else cost(m)
        gains = self.candidate or self.best
        self.trials += 1
        self.history.append((self.trials, dict(gains), score))
        acts = []
        if self.candidate is None:
            if m is None:
                return self.finish("Not enough line data in the baseline.", keep=False)
            self.best_cost = score
            acts.append(("log", f"#{self.trials} baseline cost {score:.3f}"))
        else:
            better = score < self.best_cost * 0.97          # 3 % margin against noise
            shown = "line lost" if lost_now else f"cost {score:.3f}"
            acts.append(("log", f"#{self.trials} {self._text(gains)}  {shown}  {'KEEP' if better else 'reject'}"))
            if better:
                self.best, self.best_cost = dict(self.candidate), score
            self._advance(better)
        if self.trials >= self.max_trials:
            return acts + self.finish("Maximum trials reached.")
        if self.candidate is not None and all(self.step[n] < self.STEP[n] * 0.2 for n in self.names):
            return acts + self.finish("Steps became very small - converged.")
        self.candidate = self._next_candidate()
        if self.candidate is None:
            return acts + self.finish("No more candidates.")
        if lost_now:   # go back to safe gains and let the robot settle on the line first
            acts += [("set", n, v) for n, v in self.best.items()]
        acts += [("set", n, v) for n, v in self.candidate.items()]
        self.t0 = None
        self.samples = []
        return acts
