# Copyright (c) 2026, Tico Hannan. BSD 3-Clause License, see LICENSE.
import json
import math
import os
from pathlib import Path

import pytest

from wiremodel import build, ngspice, overlay
from wiremodel.analyse import analyse
from wiremodel.library import Library
from wiremodel.links import BIG, feed, pulse, rs485, star_waves
from wiremodel.quantity import Q, QuantityError, fmt, q
from wiremodel.system import board_problems, fingerprint, load, problems

EXAMPLE = Path(__file__).parent.parent / "examples" / "two-loggers.json"


def known(x, unit):
    return {"typ": x, "unit": unit, "label": "documented"}


# ---- quantities ----------------------------------------------------------

def test_quantity_needs_a_label_and_a_value():
    with pytest.raises(QuantityError):
        q(100)
    with pytest.raises(QuantityError):
        q({"typ": 100, "unit": "ohm"})
    with pytest.raises(QuantityError):
        q({"label": "assumed"})
    with pytest.raises(QuantityError):
        q({"typ": 5, "min": 6, "max": 7, "label": "assumed"})


def test_unknown_without_typ_takes_the_middle():
    assert q({"min": 2, "max": 4, "label": "assumed"}).typ == 3
    assert q({"min": 1e-12, "max": 1e-8, "label": "assumed"}).typ == pytest.approx(1e-10)
    assert not q({"min": 2, "max": 4, "label": "assumed"}).known
    assert q({"typ": 2, "label": "measured"}).known


def test_fmt():
    assert fmt(4700, "ohm") == "4.7 kΩ"
    assert fmt(52e-12, "F") == "52 pF"
    assert fmt(8.68e-6, "s") == "8.68 µs"
    assert fmt(6, "m") == "6 m"


def test_library_reads_cleanly():
    assert Library().problems() == []


# ---- RS485 against hand calculation --------------------------------------

def rs485_link(term, bias_ohm, n=2, length=10.0):
    mod = {"ports": {"bus": {"kind": "rs485", "drive": "low_only", "vcc": known(3.3, "V"), "v_open": known(3.0, "V"),
                             "r_out": known(60, "ohm"), "t_edge": known(10e-9, "s"), "r_in": known(24000, "ohm"),
                             "c_in": known(100e-12, "F"), "bias": known(bias_ohm, "ohm"),
                             "termination": known(120, "ohm"), "threshold": known(0.2, "V")}}}
    lib = Library()
    lib.add({"m": mod}, {"c": {"z0": known(100, "ohm"), "delay": known(5e-9, "s/m"), "r": known(0.1, "ohm/m")}})
    link = {"type": "rs485", "baud": 100000, "cable": "c",
            "stations": [{"board": f"s{i}", "module": "m", "termination": term} for i in range(n)],
            "segments_m": [known(length, "m")] * (n - 1)}
    return rs485("bus", link, lib)


def test_rs485_idle_level_without_termination():
    m = rs485_link(False, 2000)
    r = m.evaluate(m.typ())
    # two stations: bias 2 k each to 3.3 V, receivers 24 k each: 3.3 * (2/2000) / (2/2000 + 2/24000)
    assert r["idle_v"] == pytest.approx(3.3 * (1 / 1000) / (1 / 1000 + 1 / 12000))
    # 10 m at 5 ns/m and 100 ohm is 500 pF, plus two inputs of 100 pF
    assert r["c_total_f"] == pytest.approx(700e-12)
    assert r["tau_s"] == pytest.approx(700e-12 / (1 / 1000 + 1 / 12000))
    assert r["roundtrip_frac"] == pytest.approx(2 * 50e-9 / 10e-6)


def test_rs485_termination_pulls_the_idle_level_under_the_threshold():
    m = rs485_link(True, 2000)
    r = m.evaluate(m.typ())
    g = 2 / 2000 + 2 / 24000 + 2 / 120
    assert r["idle_v"] == pytest.approx(3.3 * (2 / 2000) / g)
    assert r["idle_v"] < 0.2
    assert r["release_frac"] >= BIG   # the line never reads 1 again by itself
    res = analyse(m)
    status = {c["check"]: c["status"] for c in res["checks"]}
    assert status["idle_v"] == "fails" and status["release_frac"] == "fails"


def test_rs485_driven_low_and_release_time():
    m = rs485_link(False, 2000)
    v = m.typ()
    r = m.evaluate(v)
    g, i_b = 1 / 1000 + 1 / 12000, 3.3 / 1000
    v0 = (i_b - 3.0 / 60) / (g + 1 / 60)
    assert r["low_v"] == pytest.approx(-v0)
    t = r["tau_s"] * math.log((r["idle_v"] - v0) / (r["idle_v"] - 0.2))
    assert r["release_frac"] == pytest.approx(t / 10e-6)


def test_rs485_needs_one_segment_per_gap():
    lib = Library()
    with pytest.raises(ValueError, match="segments_m"):
        rs485("bus", {"type": "rs485", "stations": [{"module": "xy485"}, {"module": "xy485"}], "segments_m": []}, lib)


def test_unknown_bias_makes_the_release_depend_on_measurement():
    system = load(EXAMPLE)
    res = build.results(system, simulate=False)["links"]["rs485"]
    row = {c["check"]: c for c in res["checks"]}["release_frac"]
    assert row["status"] == "depends"
    assert row["measure_first"][0] == "xy485.bias"


# ---- pulse: waves against hand calculation -------------------------------

def test_waves_matched_source_gives_one_clean_step():
    (w,) = star_waves(3.3, 100, 1e-9, [(0, 100, 30e-9, 0, 2.31)])
    assert w["v_max"] == pytest.approx(3.3, abs=1e-6)
    assert w["t_first"] == pytest.approx(30e-9 + 0.7e-9, abs=0.2e-9)
    assert w["t_last"] == w["t_first"]


def test_waves_strong_source_doubles_at_the_open_end():
    (w,) = star_waves(3.3, 20, 1e-10, [(0, 100, 30e-9, 0, 2.31)])
    assert w["v_max"] == pytest.approx(2 * 3.3 * 100 / 120, rel=1e-3)
    assert w["t_last"] > w["t_first"]      # it swings back through the threshold


def test_waves_weak_source_climbs_in_steps():
    (w,) = star_waves(3.3, 300, 1e-10, [(0, 100, 30e-9, 0, 2.31)])
    # first arrival 1.65 V, second (after one more round trip) 2.475 V: crosses 2.31 V at three delays
    assert w["t_first"] == pytest.approx(90e-9, abs=0.5e-9)
    assert w["v_max"] <= 3.3 + 1e-6


def test_waves_short_run_behaves_as_a_resistor_and_capacitor():
    (w,) = star_waves(3.3, 100, 1e-12, [(0, 100, 1e-11, 100e-12, 2.31)])
    assert w["t_first"] == pytest.approx(100 * 100e-12 * math.log(3.3 / 0.99), rel=0.02)


def test_pulse_series_resistor_tames_the_far_end():
    lib = Library()
    def model(series):
        link = {"type": "pulse", "source": {"board": "a", "module": "gps_pps", "port": "PPS"},
                "runs": [{"to": {"board": "b", "module": "teensy41"}, "cable": "cat5e_pair",
                          "length_m": known(6, "m"), **({"series_ohm": known(series, "ohm")} if series else {})}]}
        m = pulse("pps", link, lib)
        v = m.typ()
        v["gps_pps.r_out"] = 20
        return m.evaluate(v)
    assert model(0)["peak_over_v"] > 1.0
    assert model(80)["peak_over_v"] < 0
    assert model(80)["arrive.b_s"] == pytest.approx(30e-9 + 0.7 * 5e-9, abs=2e-9)


# ---- feed ----------------------------------------------------------------

def test_feed_voltage_drop():
    lib = Library()
    link = {"type": "feed", "source": {"board": "a", "module": "supply_5v"}, "load": {"board": "b", "module": "teensy41"},
            "cable": "cat5e_pair", "pairs": 2, "length_m": known(6, "m"), "fuse_ohm": known(0.5, "ohm")}
    m = feed("f", link, lib)
    v = m.typ()
    r = m.evaluate(v)
    r_loop = 0.05 + 0.5 + 2 * 0.094 * 6 / 2
    assert r["r_loop_ohm"] == pytest.approx(r_loop)
    assert r["v_peak"] == pytest.approx(5.0 - 0.3 * r_loop)
    assert r["v_dip"] < r["v_peak"]


# ---- system, build, decks ------------------------------------------------

def test_example_has_no_problems_and_builds_the_same_twice(tmp_path):
    system = load(EXAMPLE)
    assert problems(system) == []
    a = build.files(system, simulate=False)
    b = build.files(system, simulate=False)
    assert a == b
    assert {"system.svg", "report.md", "results.json", "link-rs485.svg", "decks/rs485__typ.cir",
            "decks/pps__worst.cir", "board-logger_far.svg"} <= set(a)
    build.write(system, tmp_path, simulate=False)
    assert build.current(system, tmp_path) == []
    system["links"]["rs485"]["baud"] = 9600
    assert build.current(system, tmp_path)
    assert fingerprint(system) != json.loads((tmp_path / "results.json").read_text())["fingerprint"]


def test_board_pin_used_twice_is_reported():
    board = {"parts": {"a": {}, "b": {}}, "wires": [{"from": ["controller", "9"], "to": ["a", "CS"], "signal": "cs"},
                                                     {"from": ["controller", "9"], "to": ["b", "PWM"], "signal": "servo"}]}
    assert any("pin 9" in p for p in board_problems("x", board))
    board["wires"][1]["to"] = ["nowhere", "x"]
    assert any("unknown part" in p for p in board_problems("x", board))


def test_decks_name_every_value_and_end_properly():
    system = load(EXAMPLE)
    for name, text in build.files(system, simulate=False).items():
        if name.endswith(".cir"):
            assert text.rstrip().endswith(".end")
            assert ".control" in text and "meas tran" in text and "wrdata" in text
            assert "[assumed]" in text


def test_parse_measurements():
    text = "idle_0              =  2.079e+00\nlow_0 = -2.89e+00 at= 1.0e-05\ntrel_0 = 2.7e-05\nError: measure  x  failed\n"
    assert ngspice.parse_measurements(text) == {"idle_0": 2.079, "low_0": -2.89, "trel_0": 2.7e-05}


@pytest.mark.skipif(not ngspice.find() and not os.environ.get("WIREMODEL_NEED_NGSPICE"), reason="ngspice not installed")
def test_ngspice_agrees_with_the_formulas():
    assert ngspice.find(), "ngspice is required for this run"
    res = build.results(load(EXAMPLE))
    made = build.files(load(EXAMPLE))
    assert {"waves-rs485.svg", "waves-pps.svg", "waves-feed_far.svg"} <= set(made)
    assert "<polyline" in made["waves-pps.svg"] and "waves-rs485.svg" in made["report.md"]
    failed = {f"{lid}/{corner}": sim.get("error") for lid, r in res["links"].items()
              for corner, sim in r["simulated"].items() if not sim["ran"]}
    assert not failed, failed
    seen = {lid: {"calculated": {c["check"]: c["typ"] for c in r["checks"] if "typ" in c},
                  "simulated": r["simulated"]["typ"]["values"]} for lid, r in res["links"].items()}
    print(json.dumps(seen, indent=1))
    for lid, r in res["links"].items():
        sim = r["simulated"]["typ"]["values"]
        for c in r["checks"]:
            if c["check"] in sim and c["check"] in ("idle_v", "low_v", "v_peak", "high_margin_v"):
                assert sim[c["check"]] == pytest.approx(c["typ"], rel=0.05, abs=0.02), (lid, c["check"], seen[lid])
    rs = res["links"]["rs485"]
    assert rs["simulated"]["typ"]["values"]["release_frac"] == pytest.approx(rs["typ"]["release_frac"], rel=0.25, abs=0.03), seen["rs485"]
    feed_r = res["links"]["feed_far"]
    assert feed_r["simulated"]["typ"]["values"]["v_dip"] >= feed_r["typ"]["v_dip"] - 0.01, seen["feed_far"]   # the formula is a bound
    pps = res["links"]["pps"]
    assert pps["simulated"]["typ"]["values"]["skew_s"] == pytest.approx(pps["typ"]["skew_s"], abs=5e-9), seen["pps"]


# ---- proposals -----------------------------------------------------------

BASE = {"links": {"rs485": {"baud": 115200, "stations": [{"node": "a", "termination": True}, {"node": "b", "termination": True}]}},
        "devices": {"pps_b": {"pins": {"in": "3"}}}}


def prop(pid, changes, status="open", expects=None):
    return {"proposal": overlay.SCHEMA, "id": pid, "title": pid, "status": status, "changes": changes, "expects": expects or {}}


def test_proposal_changes_only_what_it_names():
    out = overlay.apply(BASE, [prop("p", {"devices": {"pps_b": {"pins": {"in": "5"}}, "led": {"pins": {"out": "2"}}}})])
    assert out["devices"]["pps_b"]["pins"]["in"] == "5" and out["devices"]["led"]["pins"]["out"] == "2"
    assert out["links"] == BASE["links"] and BASE["devices"]["pps_b"]["pins"]["in"] == "3"
    assert "pps_b" not in overlay.apply(BASE, [prop("p", {"devices": {"pps_b": None}})])["devices"]


def test_withdrawn_proposals_are_not_applied():
    assert overlay.apply(BASE, [prop("p", {"links": {"rs485": {"baud": 9600}}}, status="withdrawn")]) == BASE


def test_two_proposals_on_one_value_conflict():
    a = prop("a", {"devices": {"pps_b": {"pins": {"in": "5"}}}})
    b = prop("b", {"devices": {"pps_b": {"pins": {"in": "6"}}}})
    c = prop("c", {"devices": {"pps_b": None}})
    same = prop("d", {"devices": {"pps_b": {"pins": {"in": "5"}}}})
    assert overlay.conflicts([a, b]) and overlay.conflicts([a, c])
    assert overlay.conflicts([a, same]) == []
    assert overlay.conflicts([a, prop("e", {"links": {"rs485": {"baud": 9600}}})]) == []


def test_stale_proposal_is_reported():
    p = prop("p", {"devices": {"pps_b": {"pins": {"in": "5"}}}}, expects={"devices.pps_b.pins.in": "4"})
    assert overlay.stale(BASE, [p])
    p["expects"] = {"devices.pps_b.pins.in": "3", "links.rs485.stations.1.node": "b"}
    assert overlay.stale(BASE, [p]) == []


def test_summary_describes_changes_in_plain_lines(tmp_path):
    (tmp_path / "10-a.json").write_text(json.dumps(prop("a", {"links": {"rs485": {"stations": [
        {"node": "a", "termination": False}, {"node": "b", "termination": True}]}}})))
    s = overlay.summary(BASE, overlay.load_folder(tmp_path))
    assert s["changes"] == ["links.rs485.stations.0.termination: true -> false"]
    assert s["merged"]["links"]["rs485"]["stations"][0]["termination"] is False
