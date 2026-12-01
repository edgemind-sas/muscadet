"""A failure mode drawn from a truncated normal law, on both engines.

cod3s 1.31.0 adds ``{"cls": "normal", "mu", "sigma", "low", "high"}`` to the
laws of ``ObjMode2S``: the delay of a direction follows the normal ``(mu,
sigma)`` conditioned on ``[low, high]``, renormalised on the interval.
``low`` is 0 and ``high`` no bound when left out. Four parameters per
common-cause order.

What is held here:

- the declaration read back from a mode is a document: an absent upper bound
  is ``None`` in it, never ``Infinity``, and it agrees with the parameter
  vector written beside the law;
- that document runs on PyCATSHOO and on RAICHU, each held to the closed form
  of the truncated normal and to the other.
"""

import json
import math

import pytest

import cod3s
import muscadet
from muscadet.declare import (
    MODE_LAW_PARAM_FIELDS,
    MODE_LAW_PARAMS,
    ComponentSpecError,
    check_failure_mode_spec,
)
from muscadet.engines.pycatshoo.system import build_system, drop_system

NB_RUNS = 4000

#: Off-centre in a two-sided interval, then the default bounds cutting 7 % of
#: the law: an untruncated or a clipped law misses both.
LAWS = {
    "two-sided": (
        {"cls": "normal", "mu": 300.0, "sigma": 200.0, "low": 200.0, "high": 700.0},
        (100.0, 300.0, 500.0, 800.0),
    ),
    "default-bounds": (
        {"cls": "normal", "mu": 300.0, "sigma": 200.0},
        (1e-6, 150.0, 300.0, 600.0),
    ),
}


class NormalProbeTarget(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow(dict(cls="FlowOut", name="f", var_prod_default=True))


def declared(law: dict) -> dict:
    """The declaration of a source whose output a mode drawn from ``law``
    takes down for good, read back from the system that builds it."""
    system = muscadet.engines.pycatshoo.System(name="NormalMode")
    try:
        system.add_component(name="A", cls="NormalProbeTarget")
        system.add_component(
            cls="ObjMode2S",
            mode_name="late",
            targets=["A"],
            occ_law=dict(law),
            not_occ_law={"cls": "exp", "rate": 0.0},
            occ_effects={"f_fed_available_out": False},
        )
        declaration = muscadet.engine.system_declaration(system)
    finally:
        drop_system(system)
    # Through strict JSON, as a store would write it.
    return json.loads(json.dumps(declaration, allow_nan=False))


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
    """The share of histories in which the mode has occurred at each sample."""
    system = build_system(declared(law))
    try:
        system.add_indicator_var(
            component="A", var="f_fed_out", stats=["mean"], name="up"
        )
        system.simulate({"nb_runs": NB_RUNS, "schedule": list(samples), "seed": seed})
        up = system.indicators["up_f_fed_out"].values["values"].to_list()
    finally:
        drop_system(system)
    return [1.0 - share for share in up]


def on_raichu(law: dict, samples, seed: int) -> list:
    pytest.importorskip("pyraichu")
    result = muscadet.simulate_declaration_on(
        "raichu",
        declared(law),
        {"nb_runs": NB_RUNS, "schedule": list(samples), "seed": seed},
    )
    return [1.0 - share for share in result.indicators["A_f_fed_out"].mean]


def standard_error(share: float) -> float:
    return math.sqrt(share * (1 - share) / NB_RUNS)


# --- the document ------------------------------------------------------------


def test_the_normal_law_declares_its_four_fields():
    assert MODE_LAW_PARAMS["normal"] == ("mu", "sigma", "low", "high")
    assert MODE_LAW_PARAM_FIELDS["normal"] == "mu"


def test_a_bounded_mode_reads_back_its_four_parameters():
    spec = declared(LAWS["two-sided"][0])["components"]["A__late"]
    assert spec["occ_law"] == {
        "cls": "normal",
        "mu": [300.0],
        "sigma": [200.0],
        "low": [200.0],
        "high": [700.0],
    }
    assert spec["occ_param_name"] == ["occ_mu", "occ_sigma", "occ_low", "occ_high"]
    assert spec["occ_param"] == [[300.0, 200.0, 200.0, 700.0]]
    assert check_failure_mode_spec(spec) == "A__late"


def test_an_unbounded_mode_reads_back_as_a_document():
    """No ``Infinity``: the absent bound is ``None``, in the law and in the
    vector, and the two agree."""
    spec = declared(LAWS["default-bounds"][0])["components"]["A__late"]
    assert spec["occ_law"]["low"] == [0.0]
    assert spec["occ_law"]["high"] == [None]
    assert spec["occ_param"] == [[300.0, 200.0, 0.0, None]]
    assert check_failure_mode_spec(spec) == "A__late"


@pytest.mark.parametrize(
    "index, value, field", [(0, 310.0, "mu"), (1, 150.0, "sigma"), (3, 650.0, "high")]
)
def test_a_vector_disagreeing_with_the_law_is_refused(index, value, field):
    spec = declared(LAWS["two-sided"][0])["components"]["A__late"]
    spec["occ_param"][0][index] = value
    with pytest.raises(ComponentSpecError, match=field):
        check_failure_mode_spec(spec)


# --- the run -----------------------------------------------------------------


@pytest.mark.parametrize("case", sorted(LAWS))
@pytest.mark.parametrize("run", [on_pycatshoo, on_raichu], ids=["pycatshoo", "raichu"])
def test_the_occurrence_instant_follows_the_truncated_normal(run, case):
    """Four standard errors of a proportion at a fixed seed; a sample outside
    the interval is held to 0 or 1 within one history in a thousand."""
    law, samples = LAWS[case]
    measured = run(law, samples, seed=17)
    for instant, share, expected in zip(samples, measured, expected_curve(law, samples)):
        assert abs(share - expected) <= max(4 * standard_error(expected), 1e-3), (
            f"at {instant} the mode has occurred in {share:.4f} of the histories, "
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
            f"at {instant} PyCATSHOO has the mode occurred in {a:.4f} of the "
            f"histories and RAICHU in {b:.4f}"
        )


def test_delete():
    cod3s.terminate_session()
