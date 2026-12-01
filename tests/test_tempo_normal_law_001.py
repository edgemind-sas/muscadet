"""A temporised output waiting on a truncated normal law, on both engines.

``{"cls": "normal", "mu", "sigma", "low", "high"}`` on ``occ_enable_flow`` (or
``occ_disable_flow``) draws the wait from the normal ``(mu, sigma)``
conditioned on ``[low, high]``: the truncation renormalises the density on
the interval and puts no probability on a bound. ``low`` is 0 when absent and
``high`` is no bound when absent.

One declaration, two engines. PyCATSHOO has no normal law type, so cod3s
(1.30.0) derives one from ``IDistLaw``; RAICHU draws its own ``normal``
transition. Neither is the other's reference: both are held to the closed
form of the truncated normal, and then to each other.
"""

import math

import pytest

import cod3s
import muscadet
from muscadet.engines.pycatshoo.system import build_system, drop_system

NB_RUNS = 4000

#: Off-centre in a two-sided interval, then the default bounds cutting a sixth
#: of the law: an untruncated or a clipped law misses both by many standard
#: errors.
LAWS = {
    "two-sided": (
        {"cls": "normal", "mu": 300.0, "sigma": 200.0, "low": 200.0, "high": 700.0},
        (100.0, 300.0, 500.0, 800.0),
    ),
    "default-bounds": (
        {"cls": "normal", "mu": 200.0, "sigma": 200.0},
        (1e-6, 100.0, 300.0, 600.0),
    ),
}


def relay_document(enable: dict) -> dict:
    """A source always feeding a relay whose output switches on after ``enable``."""
    flow_common = {
        "var_type": "bool",
        "var_fed_default": False,
        "component_authorized": [{"class_name_bkd": ".*"}],
    }

    def component(name, flows):
        return {
            "name": name,
            "cls": "ObjFlow",
            "flows": flows,
            "capacities": [],
            "measurements_in": [],
            "measurements_out": [],
            "rules": [],
            "transfers": [],
            "automata": [],
            "failure_modes": [],
        }

    return {
        "version": "1.0.0",
        "name": "tempo_normal",
        "generated_indicators": True,
        "components": {
            "SRC": component(
                "SRC",
                [
                    {
                        **flow_common,
                        "cls": "FlowOut",
                        "name": "cmd",
                        "var_prod_default": True,
                    }
                ],
            ),
            "RELAY": component(
                "RELAY",
                [
                    {**flow_common, "cls": "FlowIn", "name": "cmd"},
                    {
                        **flow_common,
                        "cls": "FlowOutTempo",
                        "name": "out",
                        "var_prod_cond": [["cmd"]],
                        "occ_enable_flow": enable,
                        "occ_disable_flow": {"cls": "delay", "time": 0.0},
                    },
                ],
            ),
        },
        "connections": [
            {
                "source": "SRC",
                "source_box": "cmd_out",
                "target": "RELAY",
                "target_box": "cmd_in",
                "flow": "cmd",
            }
        ],
        "indicators": [],
    }


def normal_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def truncated_normal_cdf(t, mu, sigma, low=0.0, high=math.inf):
    if t <= low:
        return 0.0
    if t >= high:
        return 1.0
    below = normal_cdf((low - mu) / sigma)
    above = 1.0 if math.isinf(high) else normal_cdf((high - mu) / sigma)
    return (normal_cdf((t - mu) / sigma) - below) / (above - below)


def expected_curve(law: dict, samples) -> list:
    parameters = {key: value for key, value in law.items() if key != "cls"}
    return [truncated_normal_cdf(instant, **parameters) for instant in samples]


def on_pycatshoo(law: dict, samples, seed: int) -> list:
    """The share of histories with the output switched on at each sample."""
    system = build_system(relay_document(law))
    try:
        system.add_indicator_var(
            component="RELAY", var="out_fed_out", stats=["mean"], name="on"
        )
        system.simulate({"nb_runs": NB_RUNS, "schedule": list(samples), "seed": seed})
        return system.indicators["on_out_fed_out"].values["values"].to_list()
    finally:
        drop_system(system)


def on_raichu(law: dict, samples, seed: int) -> list:
    pytest.importorskip("pyraichu")
    result = muscadet.simulate_declaration_on(
        "raichu",
        relay_document(law),
        {"nb_runs": NB_RUNS, "schedule": list(samples), "seed": seed},
    )
    return list(result.indicators["RELAY_out_fed_out"].mean)


def standard_error(share: float) -> float:
    return math.sqrt(share * (1 - share) / NB_RUNS)


@pytest.mark.parametrize("case", sorted(LAWS))
@pytest.mark.parametrize("run", [on_pycatshoo, on_raichu], ids=["pycatshoo", "raichu"])
def test_the_switch_on_instant_follows_the_truncated_normal(run, case):
    """Four standard errors of a proportion at a fixed seed; a sample outside
    the interval is held to 0 or 1 within one history in a thousand."""
    law, samples = LAWS[case]
    measured = run(law, samples, seed=17)
    for instant, share, expected in zip(samples, measured, expected_curve(law, samples)):
        assert abs(share - expected) <= max(4 * standard_error(expected), 1e-3), (
            f"at {instant} the output is on in {share:.4f} of the histories, "
            f"where {law} gives {expected:.4f}"
        )


@pytest.mark.parametrize("case", sorted(LAWS))
def test_the_two_engines_agree(case):
    """A two-sample comparison of proportions, each engine on its own draws."""
    law, samples = LAWS[case]
    reference = on_pycatshoo(law, samples, seed=29)
    native = on_raichu(law, samples, seed=31)
    for instant, a, b in zip(samples, reference, native):
        pooled = (a + b) / 2
        spread = math.sqrt(2 * pooled * (1 - pooled) / NB_RUNS)
        assert abs(a - b) <= max(4 * spread, 1e-3), (
            f"at {instant} PyCATSHOO switches on {a:.4f} of the histories and "
            f"RAICHU {b:.4f}"
        )


def test_the_declaration_reads_back_the_law_it_was_built_from():
    system = build_system(
        relay_document({"cls": "normal", "mu": 300.0, "sigma": 50.0, "high": 500.0})
    )
    try:
        declaration = muscadet.engine.system_declaration(system)
    finally:
        drop_system(system)
    (tempo,) = [
        flow
        for flow in declaration["components"]["RELAY"]["flows"]
        if flow["name"] == "out"
    ]
    assert tempo["occ_enable_flow"] == {
        "cls": "NormalOccDistribution",
        "mu": 300.0,
        "sigma": 50.0,
        "low": 0,
        "high": 500.0,
    }


def test_delete():
    cod3s.terminate_session()
