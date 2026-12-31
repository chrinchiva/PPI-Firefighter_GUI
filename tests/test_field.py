"""The field picture of the Mission tab: geometry, size check, route of the table, and the tab itself."""
import pytest

from firebot import field_model as fm
from firebot import mission_model as mm
from tests.test_gui import make_app
from tests.test_gui import pytestmark as needs_display        # one display check per run: a second Tk() can fail


def test_sample_size_equals_the_simulator_field():
    f = fm.Field(4, 4)
    assert (f.x_start, f.x_t, f.x_fire1, f.x_water) == (1540, 1060, 450, 500)
    assert (f.y_t, f.y_bar, f.y_fire, f.y_water, f.y_end) == (3100, 3500, 3850, 1100, 250)
    assert f.y_curve_end == pytest.approx(1700, abs=0.2) and f.safe == (200, 100, 800, 700)


@pytest.mark.parametrize("w,l", [(4.8, 3.6), (3.6, 4.8), (4, 4), (2.4, 2.4), (12, 12), (4.2, 2.5), (2.5, 4.2), (2.4, 4.0)])
def test_every_accepted_size_keeps_the_layout(w, l):
    f = fm.Field(w, l)
    assert f.y_water + 100 < f.y_curve_end < f.y_curve_top < f.y_t < f.y_t + f.r_fire < f.y_bar < f.y_fire < f.L
    assert f.x_fire1 + f.r_fire < f.x_t < f.x_start and f.x_start + fm.BAR / 2 < f.W / 2
    assert f.x_fire1 - fm.BAR / 2 > 0 and f.safe[0] >= 0 and f.safe[1] < f.y_end < f.safe[3] < f.y_water
    for line in f.lines:                                   # no jumps where arcs meet straights
        assert all(0 < x < f.W / 2 and 0 < y < f.L for x, y in line)
    arc = f.lines[2]
    assert max(abs(b[0] - a[0]) for a, b in zip(arc, arc[1:])) <= f.x_t - f.x_water


@pytest.mark.parametrize("w,l", [("abc", 3), ("", 3), (1, 1), (13, 13), (4.8, 2.4), ("nan", 4), (4, "inf")])
def test_bad_sizes_are_refused(w, l):
    with pytest.raises(ValueError):
        fm.Field(w, l)


def test_six_boards():
    cols, rows = fm.Field(4.8, 3.6).boards()
    assert cols == [2400] and rows == [1200, 2400]
    cols, rows = fm.Field("3,6", 4.8).boards()
    assert cols == [1200, 2400] and rows == [2400]
    assert fm.Field(5, 4).boards() == ([], [])


def test_route_follows_the_table():
    assert fm.route(mm.default_steps(), 7) == ({"J": [1, 3], "F2": [2], "T": [4, 6], "F1": [5], "WATER": [7]}, True)
    assert fm.route(*mm.preset_steps("Fire 1 only")) == ({"J": [1], "T": [2, 4], "F1": [3], "WATER": [5]}, True)
    assert fm.route(*mm.preset_steps("Fire 2 only"))[1]
    steps = mm.default_steps()
    steps[2].dir = 0                                       # wrong way at J
    assert not fm.route(steps, 7)[1]


@needs_display
def test_field_view_redraws_and_remembers_the_size(tmp_path, monkeypatch):
    app, s = make_app("en")
    try:
        mt = app.mission
        app.tabs.set("Mission")
        mt.show_view("FIELD")
        app.update()
        mt.draw_field()
        assert mt._field_photo and mt.field.width == 4.8
        first = mt._field_key
        mt.width_var.set("5")
        mt.length_var.set("4")
        mt.apply_field()
        mt.draw_field()
        assert mt._field_key != first and mt.layout_var.get() == fm.CUSTOM
        assert s.reload()["field_width"] == 5 and s.get("field_length") == 4
        mt.width_var.set("zero")
        mt.apply_field()
        assert mt.field.width == 5                          # a wrong entry changes nothing
        out = tmp_path / "f.png"
        monkeypatch.setattr("firebot.mission_tab.filedialog.asksaveasfilename", lambda **k: str(out))
        mt.save_picture()
        assert out.stat().st_size > 5000
        mt.show_view("TABLE")
        app.update()
        assert mt.table_box.winfo_manager() and not mt.field_box.winfo_manager()
    finally:
        app.destroy()
