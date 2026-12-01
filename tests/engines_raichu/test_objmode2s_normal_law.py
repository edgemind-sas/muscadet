"""The normal occurrence law on the native `cls: ObjMode2S` wire.

cod3s 1.31.0 adds `{"cls": "normal", "mu", "sigma", "low", "high"}`: a delay
drawn from the normal `(mu, sigma)` truncated to `[low, high]` each time the
direction arms, four parameters per common-cause order. The truncation
renormalises the density on the interval; `low` is 0 and `high` no bound when
left out. The engine draws a `{"distrib": "normal", ...}` transition; this
module locks the reading of the wire and the drawn distribution against the
closed form of the truncated normal.
"""

from __future__ import annotations

import math

import pyraichu
import pytest
from muscadet.engines.raichu.mode_objects import TranslationError, failure_mode_object
from pyraichu.plugins import expand_model

MU, SIGMA, LOW, HIGH = 300.0, 200.0, 200.0, 700.0


def store(name: str) -> dict:
    return {
        "name": name,
        "attributes": [
            {"name": "working", "kind": "bool", "init": {"kind": "bool", "value": True}}
        ],
        "ports": [],
        "interfaces": [],
        "automata": [],
        "sensitive_functions": [],
        "equations": [],
    }


def mode(**fields):
    spec = {
        "cls": "ObjMode2S",
        "fm_name": "late",
        "targets": ["S"],
        "behaviour": "internal",
        "occ_state": "occ",
        "not_occ_state": "rep",
        "occ_law": {"cls": "normal", "mu": [MU], "sigma": [SIGMA], "low": [LOW], "high": [HIGH]},
        "occ_param_name": ["ttf_mu", "ttf_sigma", "ttf_low", "ttf_high"],
        "not_occ_law": {"cls": "exp", "rate": [0.0]},
        "not_occ_param_name": ["mu"],
        "occ_effects": {"working": False},
    }
    spec.update(fields)
    return failure_mode_object(spec)


def test_the_normal_law_reads_into_a_normal_transition():
    assert mode()["failure"] == [{"law": "normal", "mu": MU, "sigma": SIGMA, "low": LOW, "high": HIGH}]


def test_the_bounds_may_be_left_out():
    """As a whole, or `None` on one order: 0 below, and no bound above."""
    expected = [{"law": "normal", "mu": MU, "sigma": SIGMA, "low": 0.0}]
    assert mode(occ_law={"cls": "normal", "mu": [MU], "sigma": [SIGMA]})["failure"] == expected
    assert (
        mode(occ_law={"cls": "normal", "mu": [MU], "sigma": [SIGMA], "low": [None], "high": [None]})["failure"]
        == expected
    )


def test_a_common_cause_vector_reads_one_law_per_order():
    obj = mode(
        targets=["S", "T"],
        occ_law={"cls": "normal", "mu": [10.0, None], "sigma": [2.0, None], "high": [16.0, None]},
        not_occ_law={"cls": "exp", "rate": [0.0, 0.0]},
    )
    assert obj["failure"] == [{"law": "normal", "mu": 10.0, "sigma": 2.0, "low": 0.0, "high": 16.0}, None]


@pytest.mark.parametrize(
    "law, message",
    [
        ({"cls": "normal", "mu": [10.0], "sigma": [0.0]}, "strictly positive"),
        ({"cls": "normal", "mu": [10.0], "sigma": [2.0], "low": [-1.0]}, "non-negative"),
        ({"cls": "normal", "mu": [10.0], "sigma": [2.0], "low": [5.0], "high": [5.0]}, "empty"),
        ({"cls": "normal", "mu": [-1000.0], "sigma": [1.0]}, "no probability"),
        ({"cls": "normal", "mu": [10.0]}, "'sigma'"),
        ({"cls": "normal", "mu": [10.0, 20.0], "sigma": [2.0]}, "differ in length"),
        ({"cls": "normal", "mu": [10.0], "sigma": [None]}, "sigma"),
        ({"cls": "normal", "mu": [None], "sigma": [None], "high": [3.0]}, "inactive order"),
    ],
)
def test_an_ill_posed_normal_law_is_refused(law, message):
    with pytest.raises(TranslationError, match=message):
        mode(occ_law=law)


def test_the_parameter_names_follow_the_law():
    with pytest.raises(TranslationError, match="disagrees"):
        mode(occ_param_name=["ttf_low", "ttf_high"])


def _normal_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def truncated_normal_cdf(t: float, mu: float, sigma: float, low: float, high: float) -> float:
    if t <= low:
        return 0.0
    if t >= high:
        return 1.0
    below = _normal_cdf((low - mu) / sigma)
    above = 1.0 if math.isinf(high) else _normal_cdf((high - mu) / sigma)
    return (_normal_cdf((t - mu) / sigma) - below) / (above - below)


@pytest.mark.parametrize(
    "law, bounds",
    [
        (
            {"cls": "normal", "mu": [MU], "sigma": [SIGMA], "low": [LOW], "high": [HIGH]},
            (MU, SIGMA, LOW, HIGH),
        ),
        # The default lower bound cuts 7 % of this law; no upper bound.
        ({"cls": "normal", "mu": [MU], "sigma": [SIGMA]}, (MU, SIGMA, 0.0, math.inf)),
    ],
    ids=["two-sided", "default-bounds"],
)
def test_the_drawn_date_matches_the_closed_form(law, bounds):
    body = expand_model(
        {
            "name": "normal",
            "components": [store("S")],
            "connections": [],
            "indicators": [],
            "plugins": {"muscadet": {"objects": [mode(occ_law=law)]}},
        }
    )
    body["indicators"] = [
        {
            "name": "S_working",
            "target": "attribute",
            "attr": {"component": "S", "attribute": "working"},
        }
    ]
    schedule = [1e-6, 100.0, 250.0, 300.0, 400.0, 550.0, 650.0, 800.0, 1200.0]
    nb_runs = 20000
    result = pyraichu.monte_carlo(
        pyraichu.load_model(body),
        nb_runs=nb_runs,
        t_max=schedule[-1],
        samples=schedule,
        seed=20261202,
    )
    for t, up in zip(schedule, result.indicators["S_working"].mean):
        expected = truncated_normal_cdf(t, *bounds)
        tolerance = max(4.0 * math.sqrt(expected * (1.0 - expected) / nb_runs), 2e-3)
        assert abs((1.0 - up) - expected) <= tolerance, (t, 1.0 - up, expected)


def test_an_operator_session_reports_the_law_of_a_normal_transition():
    """An operator session draws nothing: the arming instant and the law are
    what bound the date the operator may give."""
    obj = mode(
        not_occ_law={"cls": "normal", "mu": [10.0], "sigma": [4.0]},
        not_occ_param_name=["ttr_mu", "ttr_sigma", "ttr_low", "ttr_high"],
    )
    body = expand_model(
        {
            "name": "normal",
            "components": [store("S")],
            "connections": [],
            "indicators": [],
            "plugins": {"muscadet": {"objects": [obj]}},
        }
    )
    sim = pyraichu.Interactive(pyraichu.load_model(body), t_max=2000.0, seed=1, operator_control=True)
    (armed,) = sim.deferred()
    assert armed["transition"] == "late.fm.failure"
    assert armed["law"] == {"distrib": "normal", "mu": MU, "sigma": SIGMA, "low": LOW, "high": HIGH}

    sim.set_date("late.fm.failure", 450.0)
    sim.fire("late.fm.failure")
    (repair,) = sim.deferred()
    assert repair["transition"] == "late.fm.repair"
    assert repair["armed_at"] == 450.0
    assert repair["law"]["distrib"] == "normal"
    assert (repair["law"]["mu"], repair["law"]["sigma"]) == (10.0, 4.0)
    assert repair["law"].get("high") is None
