"""Setup Guide, check list and sensor order: the parts a first starter depends on."""
import random
import re
from pathlib import Path

import pytest

from core import i18n
from firebot import checks, guide, sensors
from firebot import field_model as fm
from firebot import mission_model as mm
from firebot.params import PARAMS
from tests.test_gui import TABS, make_app
from tests.test_gui import pytestmark as needs_display

ROOT = Path(__file__).resolve().parent.parent
ALL = {5: 31, 8: 255}


@pytest.fixture
def khmer():
    i18n.set_language("km")
    yield
    i18n.set_language("en")


def defaults(**kw):
    v = {p.name: p.default for p in PARAMS}
    v.update(kw)
    return v


def situation(n=5, **kw):
    steps = mm.default_steps()
    base = dict(connected=True, read=True, new_firmware=True, values=defaults(n_sens=n, pitch=20 if n == 5 else 14), steps=steps,
                robot_steps=dict(enumerate(mm.default_steps(), 1)), seen_black=ALL[n], seen_white=ALL[n], flame=False)
    base.update(kw)
    return checks.Situation(**base)


def states(s):
    return {c.key: c.state for c in checks.run(s)}


# ---------------------------------------------------------------- check list
@pytest.mark.parametrize("n", [5, 8])
def test_everything_good_is_ready(n):
    result = checks.run(situation(n))
    assert {c.state for c in result} == {checks.OK} and checks.summary(result)[0] == checks.OK


def bad_situations():
    def steps(i, **kw):
        out = mm.default_steps()
        for k, v in kw.items():
            setattr(out[i], k, v)
        return out
    return [
        ("link", checks.BAD, dict(connected=False)), ("link", checks.WAIT, dict(read=False)), ("link", checks.WARN, dict(new_firmware=False)),
        ("error", checks.WARN, dict(error="LINE_LOST")), ("sensors", checks.BAD, dict(seen_black=30)), ("sensors", checks.BAD, dict(seen_white=15)),
        ("pitch", checks.BAD, dict(values=defaults(pitch=5))), ("pitch", checks.WARN, dict(values=defaults(pitch=60))),
        ("flame", checks.BAD, dict(flame=True)), ("flame", checks.WAIT, dict(flame=None)),
        ("fire", checks.WARN, dict(steps=steps(1, opt=5))),
        ("routeBLUE", checks.BAD, dict(steps=steps(2, on=3))), ("routeRED", checks.BAD, dict(steps=steps(2, on=2))),
        ("routeRED", checks.BAD, dict(steps=steps(4, opt=3))), ("routeBLUE", checks.BAD, dict(steps=steps(0, act=4))),
        ("routeBLUE", checks.BAD, dict(steps=steps(0, ev=1))), ("routeBLUE", checks.BAD, dict(m_steps=4)),
        ("routeBLUE", checks.BAD, dict(steps=steps(2, dir=0))), ("routeBLUE", checks.BAD, dict(steps=steps(1, act=3))),
        ("side", checks.OK, dict(values=defaults(side_sw=1))),
        ("start", checks.WARN, dict(values=defaults(start_step=3))), ("start", checks.WARN, dict(values=defaults(start_fd=1))),
        ("order", checks.OK, dict(values=defaults(order5=7))),
        ("sent", checks.BAD, dict(steps=steps(6, wait=9000))), ("sent", checks.WAIT, dict(robot_steps={})), ("saved", checks.WARN, dict(unsaved=True)),
    ]


@pytest.mark.parametrize("key,state,change", bad_situations())
def test_every_problem_is_reported(key, state, change):
    assert states(situation(**change))[key] == state


def test_check_list_is_completely_khmer(khmer):
    for _key, _state, change in bad_situations():
        result = checks.run(situation(**change))
        for c in result:
            assert i18n.has_khmer(c.title) and i18n.has_khmer(c.text), (c.title, c.text)
            assert "{" not in c.text
        assert i18n.has_khmer(checks.summary(result)[1])


# ---------------------------------------------------------------- guide
def test_guide_is_complete_in_both_languages():
    known = set(states(situation()))
    for item in guide.GUIDE:
        for lang in ("en", "km"):
            texts = getattr(item, lang)
            assert len(texts) == 3 and all(t.strip() for t in texts)
            assert all(i18n.has_khmer(t) == (lang == "km") for t in texts), (item.key, lang)
        assert item.en[1].count("\n") == item.km[1].count("\n"), item.key          # same number of things to do
        assert not item.tab or item.tab in TABS
        assert item.view in ("", "SENSORS", "STEPS", "FIELD", "CHECK")
        assert item.auto == ("*",) or set(item.auto) <= known, item.key
    assert set(guide.WORDS["en"]) == set(guide.WORDS["km"])


def test_guide_document_is_up_to_date():
    assert (ROOT / "docs" / "SETUP_GUIDE.md").read_text(encoding="utf-8") == guide.markdown()


def test_guide_names_the_buttons_as_the_khmer_app_shows_them(khmer):
    for shown_as in guide.ON_SCREEN.values():
        assert i18n.has_khmer(i18n.tr(shown_as)), shown_as
    text = "\n".join(guide.on_screen(t) for item in guide.GUIDE for t in item.km)
    for name in guide.ON_SCREEN:
        assert not re.search(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", text), name
    assert i18n.tr("Send table") in text and "STOP BAR" in text


def test_guide_steps_tick_themselves():
    by_key = {i.key: i for i in guide.GUIDE}
    good, off = checks.run(situation()), checks.run(situation(connected=False))
    assert all(guide.finished(i, good, set()) == bool(i.auto) for i in guide.GUIDE)
    assert not any(guide.finished(i, off, set()) for i in guide.GUIDE)
    assert guide.finished(by_key["motors"], off, {"motors"})
    assert not guide.finished(by_key["send"], checks.run(situation(unsaved=True)), set())


@needs_display
@pytest.mark.parametrize("lang", ["en", "km"])
def test_guide_tab_walks_through_every_step(lang):
    app, s = make_app(lang)
    try:
        g = app.guide
        for other in ("en", "km"):
            g.set_language(other)
            for i, item in enumerate(guide.GUIDE):
                g.show(i)
                if item.tab:
                    g.open_page()
                    assert app.tabs.get() == i18n.tr(item.tab)
        g.show(5)
        g.toggle_done()
        assert "motors" in s.reload()["guide_done"]
        g.toggle_done()
        assert "motors" not in s.reload()["guide_done"]
    finally:
        app.destroy()
        i18n.set_language("en")


# ---------------------------------------------------------------- sensor order
def test_order_number_is_unique_and_reversible():
    assert len({tuple(sensors.decode(c, 5)) for c in range(120)}) == 120
    assert all(sensors.encode(sensors.decode(c, 5)) == c for c in range(120))
    assert all(sensors.encode(sensors.decode(c, 8)) == c for c in range(40320))


def slide(learner, wires, width=2, per=4):
    """A black card `width` sensors wide passes under the places from S1 to the last; every place is `per` frames."""
    for _ in range(5):
        learner.feed(set())
    n = len(wires)
    for t in range((n + width) * per):
        lit = {wires[p] for p in range(n) if p * per <= t < (p + width) * per}
        learner.feed(lit)
        if t % per == 1:
            learner.feed(lit ^ {wires[-1]})                # one wrong reading must not count
            learner.feed(lit)


@pytest.mark.parametrize("n", [5, 8])
def test_learning_finds_any_order(n):
    r = random.Random(4)
    for _ in range(200):
        wires = r.sample(range(n), n)
        k = sensors.OrderLearner(n)
        slide(k, wires, r.randint(1, n))
        assert k.done and k.order == wires


def test_learning_waits_for_white_and_refuses_two_at_once():
    k = sensors.OrderLearner(5)
    for _ in range(10):
        k.feed({2})
    assert not k.ready and not k.order
    for _ in range(4):
        k.feed(set())
    assert k.ready
    k.feed({0, 1})
    k.feed({0, 1})
    assert not k.ready and k.note and not k.order
    slide(k, [4, 2, 0, 1, 3])
    assert k.order == [4, 2, 0, 1, 3]


def test_every_team_and_preset_reaches_the_safe_zone():
    for name in mm.PRESETS:
        steps, count = mm.preset_steps(name)
        assert all(fm.walk(steps, count, side).complete for side in (0, 1)), name
