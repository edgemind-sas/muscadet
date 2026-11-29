"""Round trips a spec has to survive, and the shapes that used to break them.

``muscadet.declare`` exists so a model can arrive as data: a COD3S Platform
export, a YAML knowledge base, a generated study. What that asks of
``component_spec`` / ``build_component`` is not merely that they run, but that
what comes back declares the SAME component -- a spec that rebuilds something
subtly different is worse than one that refuses, because nothing points at the
difference.

Each test below pins one shape that came back different, or not at all.
"""

import copy

import cod3s
import Pycatshoo as Pyc
import pytest
from cod3s.pycatshoo.automaton import DelayOccDistribution

import muscadet
from muscadet.declare import ComponentSpecError
from muscadet.kb.continuous import SourceSinusoidalContinuous  # noqa: F401

PROFILE_SAMPLE_TIMES = (0.0, 3.0, 6.0, 12.0, 18.0)
TEMPO_DELAY = 7.0
EXP_RATE = 0.1


class RtDiscrete(muscadet.ObjFlow):
    """One discrete output, enough to hang an automaton on."""

    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_out(name="f", var_prod_default=True)


class RtTempo(muscadet.ObjFlow):
    """A temporised output whose law is given as an OBJECT, not a mapping.

    The mapping spelling ``{"cls": "delay", "time": 7}`` stays a plain dict on
    the flow and always round-tripped; only the object spelling went through
    pydantic's union serialisation, which is what dropped its parameters.
    """

    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_out_tempo(
            name="b",
            var_prod_default=True,
            occ_enable_flow=DelayOccDistribution(time=TEMPO_DELAY),
        )


# ---------------------------------------------------------------------------
# A time profile, in both the hand-written and the read-back direction
# ---------------------------------------------------------------------------
def test_a_profile_mapping_builds_a_flow():
    """``{"cls": "SinusoidalProfile", ...}`` is documented as working wherever
    the object does. ``add_flow`` runs the whole flow mapping through
    ``ObjCOD3S.from_dict``, which resolves every nested ``cls`` against the
    ObjCOD3S registry -- and a Profile is not an ObjCOD3S.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtProfileMap")
    try:
        comp = muscadet.build_component(
            system,
            {
                "name": "C",
                "flows": [
                    {
                        "cls": "FlowContinuousOut",
                        "name": "q",
                        "var_fed_default": 5.0,
                        "profile": {
                            "cls": "SinusoidalProfile",
                            "amplitude": 3.0,
                            "period": 24.0,
                        },
                    }
                ],
            },
        )

        profile = comp.flows_out["q"].profile
        assert type(profile).__name__ == "SinusoidalProfile"
        assert profile.amplitude == pytest.approx(3.0)
        assert profile.period == pytest.approx(24.0)
    finally:
        system.deleteSys()
        cod3s.terminate_session()


def test_a_profiled_output_survives_a_round_trip():
    """One of the six shipped continuous components had no round trip at all."""
    system = muscadet.engines.pycatshoo.System(name="DclRtProfile")
    try:
        comp = muscadet.build_component(
            system,
            {
                "name": "SIN",
                "cls": "SourceSinusoidalContinuous",
                "params": {
                    "flow": "q",
                    "amplitude": 3.0,
                    "period": 24.0,
                    "offset": 5.0,
                },
            },
        )
        rebuilt = muscadet.build_component(
            system, dict(muscadet.component_spec(comp), name="SIN2")
        )

        # Same curve, not merely the same class: the parameters are what a
        # spec has to carry.
        original = comp.flows_out["q"].profile
        copy = rebuilt.flows_out["q"].profile
        assert [original.factor(t) for t in PROFILE_SAMPLE_TIMES] == [
            copy.factor(t) for t in PROFILE_SAMPLE_TIMES
        ]
    finally:
        system.deleteSys()
        cod3s.terminate_session()


@pytest.mark.parametrize(
    "profile",
    [
        {
            "cls": "TrapezoidProfile",
            "low": 2.0,
            "high": 8.0,
            "period": 24.0,
            "high_duration": 10.0,
            "ramp_duration": 5.0 / 60.0,
            "phase_shift": 8.0,
            "value_min": 3.0,
            "value_max": 7.0,
        },
        {
            "cls": "PiecewiseLinearProfile",
            "points": [[0.0, 0.5], [6.0, 1.5], [12.0, 1.0]],
            "period": 24.0,
            "phase_shift": 2.0,
            "value_max": 1.2,
        },
    ],
    ids=["trapezoid", "piecewise_linear"],
)
def test_a_new_profile_shape_survives_a_round_trip(profile):
    """Each shape writes back every constructor parameter, and nothing else."""
    system = muscadet.engines.pycatshoo.System(name="DclRtProfileShape")
    try:
        comp = muscadet.build_component(
            system,
            {
                "name": "C",
                "flows": [
                    {
                        "cls": "FlowContinuousOut",
                        "name": "q",
                        "var_fed_default": 5.0,
                        "profile": profile,
                    }
                ],
            },
        )
        spec = muscadet.component_spec(comp)
        (flow,) = [f for f in spec["flows"] if f["name"] == "q"]
        written = flow["profile"]

        # Every declared key comes back with its value, defaults filled in.
        for key, value in profile.items():
            assert written[key] == value
        expected_keys = {
            "TrapezoidProfile": {
                "cls",
                "low",
                "high",
                "period",
                "high_duration",
                "ramp_duration",
                "phase_shift",
                "value_min",
                "value_max",
            },
            "PiecewiseLinearProfile": {
                "cls",
                "points",
                "period",
                "phase_shift",
                "value_min",
                "value_max",
            },
        }[profile["cls"]]
        assert set(written) == expected_keys

        rebuilt = muscadet.build_component(system, dict(spec, name="C2"))
        original = comp.flows_out["q"].profile
        copy = rebuilt.flows_out["q"].profile
        assert type(copy) is type(original)
        times = [i * 0.37 for i in range(200)]
        assert [original.factor(t) for t in times] == [copy.factor(t) for t in times]
    finally:
        system.deleteSys()
        cod3s.terminate_session()


# ---------------------------------------------------------------------------
# An occurrence law declared as an object
# ---------------------------------------------------------------------------
def test_a_tempo_law_keeps_its_parameters():
    """Pydantic serialises a union-typed field through its DECLARED member.

    ``occ_enable_flow`` is ``Union[dict, OccurrenceDistributionModel]`` and the
    base carries no fields, so a ``DelayOccDistribution(time=7)`` came out as
    ``{"cls": "DelayOccDistribution"}`` and rebuilt at ``time=0``: a seven-unit
    temporisation became instantaneous, silently.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtTempo")
    try:
        system.add_component(name="C", cls="RtTempo")
        spec = muscadet.component_spec(system.comp["C"])

        assert spec["flows"][0]["occ_enable_flow"]["time"] == pytest.approx(TEMPO_DELAY)

        rebuilt = muscadet.build_component(system, dict(spec, name="C2"))
        assert rebuilt.flows_out["b"].occ_enable_flow.time == pytest.approx(TEMPO_DELAY)
    finally:
        system.deleteSys()
        cod3s.terminate_session()


# ---------------------------------------------------------------------------
# An occurrence law holding an engine handle
# ---------------------------------------------------------------------------
def test_an_automaton_whose_rate_is_a_variable_rebuilds():
    """A law may hold the PyCATSHOO variable its rate lives in.

    That is what ``add_exp_failure_mode`` itself writes, so an indicator can
    reference the rate by name. ``copy.deepcopy`` on such a declaration raises
    ``Pickling of "Pycatshoo.IVariable" instances is not enabled`` -- which is
    why ``common.copy_declaration`` exists, and why this path must use it.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtVarLaw")
    try:
        system.add_component(name="C", cls="RtDiscrete")
        comp = system.comp["C"]
        rate = comp.addVariable("lambda_x", Pyc.TVarType.t_double, EXP_RATE)
        comp.add_atm2states(
            name="m",
            occ_law_12={"cls": "exp", "rate": rate},
            effects_12=[("f", False)],
        )

        # The declaration as the component recorded it, handle and all. Taken
        # from ``declared_automata`` rather than from ``component_spec``, which
        # refuses to WRITE OUT an engine handle -- see the test below. Building
        # from one is supported, and this is the path that raised "Pickling of
        # Pycatshoo.IVariable instances is not enabled".
        declared = comp.declared_automata["m"]
        rebuilt = muscadet.build_component(
            system,
            {
                "name": "C2",
                "flows": [{"cls": "FlowOut", "name": "f", "var_prod_default": True}],
                "automata": [declared],
            },
        )

        assert "C2_m" in rebuilt.automata_d
        # And the caller's own declaration is not emptied by the build.
        assert comp.declared_automata["m"]["occ_law_12"]["rate"] is rate
    finally:
        system.deleteSys()
        cod3s.terminate_session()


def test_reading_back_an_engine_handle_is_refused_by_name():
    """A spec is data, and a PyCATSHOO variable is not.

    It reached the spec unchallenged because ``automata`` and ``failure_modes``
    are recorded verbatim rather than dumped field by field, so they skipped the
    gate every other section goes through. The failure then landed at
    ``json.dumps``, naming a type and no declaration.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtVarRefuse")
    try:
        system.add_component(name="C", cls="RtDiscrete")
        comp = system.comp["C"]
        comp.add_atm2states(
            name="m",
            occ_law_12={
                "cls": "exp",
                "rate": comp.addVariable("lb", Pyc.TVarType.t_double, EXP_RATE),
            },
            effects_12=[("f", False)],
        )

        with pytest.raises(ComponentSpecError) as error:
            muscadet.component_spec(comp)

        message = str(error.value)
        assert "automaton m" in message
        assert "occ_law_12" in message
        assert "rate" in message
    finally:
        system.deleteSys()
        cod3s.terminate_session()


# ---------------------------------------------------------------------------
# A duplicate instance name
# ---------------------------------------------------------------------------
def test_a_duplicate_name_is_refused_by_name():
    """``add_component`` warns and returns None on a name already held.

    Every line after it dereferenced that None, so the caller got
    ``'NoneType' object has no attribute 'metadata'``: a traceback naming
    neither the spec nor the name that collided.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtDuplicate")
    try:
        spec = {
            "name": "C",
            "flows": [{"cls": "FlowOut", "name": "f", "var_prod_default": True}],
        }
        muscadet.build_component(system, spec)

        with pytest.raises(ComponentSpecError) as error:
            muscadet.build_component(system, spec)

        assert "C" in str(error.value)
        assert "already holds" in str(error.value)
    finally:
        system.deleteSys()
        cod3s.terminate_session()


def test_delete():
    """Each test deletes its own system; this closes the session."""
    cod3s.terminate_session()


# ---------------------------------------------------------------------------
# The constructor's own declaration
# ---------------------------------------------------------------------------
def test_the_constructor_keys_survive_a_round_trip():
    """Four keys ``build_component`` reads that ``component_spec`` never wrote.

    ``create_default_out_automata`` is the one that matters: it is behaviour,
    not decoration. Dropped, the rebuilt component had no ok/nok automaton on
    its discrete outputs and any indicator naming one was silently gone.
    ``metadata`` is where a platform export attaches what it knows about an
    instance, and losing it discards the provenance of an imported model.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtCtor")
    try:
        system.add_component(
            name="C",
            cls="RtDiscrete",
            label="Etiquette",
            description="Une description",
            metadata={"origin": "platform", "platform_id": "id-42"},
            create_default_out_automata=True,
        )
        comp = system.comp["C"]
        assert "C_f" in comp.automata_d, "the default out automaton was not built"

        spec = muscadet.component_spec(comp)
        assert spec["label"] == "Etiquette"
        assert spec["description"] == "Une description"
        assert spec["metadata"] == {"origin": "platform", "platform_id": "id-42"}
        assert spec["create_default_out_automata"] is True

        rebuilt = muscadet.build_component(system, dict(spec, name="C2"))
        assert rebuilt.label == "Etiquette"
        assert rebuilt.description == "Une description"
        assert rebuilt.metadata == {"origin": "platform", "platform_id": "id-42"}
        assert "C2_f" in rebuilt.automata_d
    finally:
        system.deleteSys()
        cod3s.terminate_session()


def test_a_bare_component_carries_no_decoration():
    """``label`` defaults to the name and ``description`` to the label, so
    writing them unconditionally would fill every spec with its own name
    twice. A spec says what was declared, not what was defaulted."""
    system = muscadet.engines.pycatshoo.System(name="DclRtBare")
    try:
        system.add_component(name="C", cls="RtDiscrete")
        spec = muscadet.component_spec(system.comp["C"])

        for key in ("label", "description", "metadata", "create_default_out_automata"):
            assert key not in spec, key
    finally:
        system.deleteSys()
        cod3s.terminate_session()


# ---------------------------------------------------------------------------
# What a spec must NOT carry, and what drives what
# ---------------------------------------------------------------------------
def test_a_spec_carries_no_runtime_plumbing():
    """A sensitive method's name is recomputed at every build, so a spec
    carrying one says nothing and goes stale the moment a generated model
    renames a flow. An unset handle -- ``None`` until ``set_flows()`` wires it
    -- says nothing either. Both serialise, so neither is caught by the
    refusal that catches a live object, and both filled every flow of every
    spec."""
    system = muscadet.engines.pycatshoo.System(name="DclRtPlumbing")
    try:
        system.add_component(name="C", cls="RtDiscrete")
        spec = muscadet.component_spec(system.comp["C"])
        flow = spec["flows"][0]

        assert not [key for key in flow if key.startswith("sm_")]
        assert not [key for key in flow if flow[key] is None]
        # ... and the declarations sharing the same prefix are still there.
        assert flow["var_prod_default"] is True
        assert flow["var_type"] == "bool"
    finally:
        system.deleteSys()
        cod3s.terminate_session()


def test_a_renamed_flow_gets_its_own_sensitive_method():
    """Which is why dropping the name loses nothing."""
    system = muscadet.engines.pycatshoo.System(name="DclRtRename")
    try:
        system.add_component(name="C", cls="RtDiscrete")
        spec = muscadet.component_spec(system.comp["C"])
        spec["flows"][0]["name"] = "g"

        rebuilt = muscadet.build_component(system, dict(spec, name="C2"))

        assert rebuilt.flows_out["g"].sm_flow_fed_name == "set_g_fed_out"
    finally:
        system.deleteSys()
        cod3s.terminate_session()


def test_building_does_not_write_through_the_caller_s_spec():
    """A spec is data the caller keeps, and building must not empty it.

    The flows section is no longer copied here -- ``postprocess_flow_specs``
    opens with a copy of its own -- so this pins the property rather than the
    number of copies made to get it.
    """
    system = muscadet.engines.pycatshoo.System(name="DclRtNoWriteThrough")
    try:
        spec = {
            "name": "C",
            "flows": [{"cls": "FlowOut", "name": "f", "var_prod_default": True}],
            "failure_modes": [
                {
                    "cls": "delay",
                    "name": "fm",
                    "failure_time": 3.0,
                    "failure_effects": [["f", False]],
                }
            ],
        }
        reference = copy.deepcopy(spec)

        muscadet.build_component(system, spec)
        muscadet.build_component(system, dict(spec, name="C2"))

        assert spec == reference
    finally:
        system.deleteSys()
        cod3s.terminate_session()
