"""Line sensor order: which input wire belongs to which place under the robot.  No GUI code here.

Place 0 is S1 = the far RIGHT sensor, the last place is the far LEFT one (robot seen from behind, driving away).
order[place] = input (0 = the pin of S1, 1 = the pin of S2, ...).  The robot stores the whole order as ONE number
(settings order5 / order8, 0 = normal), so an order can never use the same wire twice.  Same maths as fb_core.c.
"""
from math import factorial

PINS_STM32 = ["PB7", "PB14", "PB10", "PB11", "PB12", "PB3", "PB4", "PB6"]     # firebot_config.h, input S1 first


def order_name(count):
    return "order8" if count == 8 else "order5"


def encode(order):
    """[0, 1, 2, ...] -> 0; every other order has its own number."""
    if sorted(order) != list(range(len(order))):
        raise ValueError("every input must be used exactly once")
    n = len(order)
    return sum(sum(b < a for b in order[i + 1:]) * factorial(n - 1 - i) for i, a in enumerate(order))


def decode(code, count):
    code = max(0, min(factorial(count) - 1, int(code)))
    left, out = list(range(count)), []
    for i in range(count, 0, -1):
        k, code = divmod(code, factorial(i - 1))
        out.append(left.pop(k))
    return out


def swap_to(order, place, wire):
    """Give `place` the input `wire`; the place that had it gets the old one, so nothing is used twice."""
    out = list(order)
    other = out.index(wire)
    out[other], out[place] = out[place], wire
    return out


def lit_inputs(mask, order, reverse=False):
    """Set of inputs that are black now, worked back from the robot's telemetry mask (bit 0 = far LEFT place)."""
    n = len(order)
    return {order[p] for p in range(n) if mask >> (p if reverse else n - 1 - p) & 1}


class OrderLearner:
    """Slide a black card / tape under the sensors from RIGHT to LEFT: the sequence in which they turn black is the order."""
    CONFIRM = 2                                       # telemetry frames (50 ms each) before a reading counts

    def __init__(self, count):
        self.count = count
        self.restart()

    def restart(self, note=""):
        self.order, self.hits, self.ready, self.note = [], {}, False, note

    @property
    def done(self):
        return len(self.order) == self.count

    def feed(self, lit):
        """lit = set of black inputs now.  Returns True when something changed."""
        if self.done:
            return False
        if not self.ready:                            # first all sensors must see the white floor
            self.hits[-1] = self.hits.get(-1, 0) + 1 if not lit else 0
            if self.hits[-1] >= self.CONFIRM + 1:
                self.ready, self.hits = True, {}
                return True
            return False
        fresh = []
        for i in range(self.count):
            self.hits[i] = self.hits.get(i, 0) + 1 if i in lit else 0
            if self.hits[i] == self.CONFIRM and i not in self.order:
                fresh.append(i)
        if len(fresh) > 1:
            self.restart("Two sensors turned black together. Take the card away and slide it more slowly.")
            return True
        self.order += fresh
        return bool(fresh)

    def missing(self):
        return [i for i in range(self.count) if i not in self.order]
