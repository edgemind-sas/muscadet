"""A model written on ``muscadet.System`` is the model the engine builds.

The declaration writes a document, PyCATSHOO builds it. What is held here is
that the system so built is the one the same calls build on the live system
of the engine, read back as the same document.
"""

import json

import cod3s
import muscadet
import muscadet.kb.rbd
import pytest

from .models import FEARED_EVENT, FLOW, without_provenance

RUN_PARAMS = {"nb_runs": 5, "schedule": [0.0, 5.0, 10.0], "seed": 4242}


class SysDeclEngineFeed(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_out(name="water", component_authorized=[{"class_name_bkd": "SysDeclEngineWet"}])


class SysDeclEngineWet(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_in(name="water")


class SysDeclEngineDry(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_in(name="water")


def write_series(system):
    """The same calls, whatever ``system`` is."""
    system.add_component(name="Src", cls="Source")
    system.add_component(name="Blk", cls="Block")
    system.add_component(name="Tgt", cls="Target")
    system.connect_flow(source="Src", target="Blk", flow_name=FLOW)
    system.connect_flow(source="Blk", target="Tgt", flow_name=FLOW)
    system.comp["Blk"].add_exp_failure_mode(
        name="failure", failure_rate=0.1, repair_rate=0.5, failure_effects=[(FLOW, False)]
    )
    system.add_component(
        cls="ObjEvent",
        name=FEARED_EVENT,
        cond=[[{"attr": f"{FLOW}_fed_in", "obj": "Tgt", "value": False}]],
    )
    system.add_indicator_var(component="^Tgt$", var=f"^{FLOW}_fed_in$", stats=["mean"])


def write_authorised(system):
    system.add_component(name="Feed", cls="SysDeclEngineFeed")
    system.add_component(name="Wet", cls="SysDeclEngineWet")
    system.add_component(name="Dry", cls="SysDeclEngineDry")
    system.auto_connect("Feed", "Wet|Dry")


def read_back(system):
    try:
        return without_provenance(json.loads(json.dumps(muscadet.system_spec(system))))
    finally:
        system.deleteSys()
        cod3s.terminate_session()


@pytest.mark.parametrize("write", [write_series, write_authorised])
def test_the_engine_builds_what_the_live_system_builds(write):
    live = muscadet.engines.pycatshoo.System(name="Twin")
    write(live)
    from_live = read_back(live)

    declared = muscadet.System(name="Twin")
    write(declared)
    from_declaration = read_back(muscadet.build_system(declared.declaration()))

    assert from_declaration == from_live


def test_an_authorisation_naming_a_class_of_the_model_holds_once_built():
    """The class is the model's; the engine builds a plain component."""
    declared = muscadet.System(name="Authorised")
    write_authorised(declared)

    built = muscadet.build_system(declared.declaration())
    try:
        assert built.comp["Feed"].is_connected_to("Wet", "water")
        assert not built.comp["Feed"].is_connected_to("Dry", "water")
    finally:
        built.deleteSys()
        cod3s.terminate_session()


def test_a_declaration_runs_on_the_engine_it_names():
    declared = muscadet.System(name="DeclaredRun")
    write_series(declared)

    result = declared.simulate(RUN_PARAMS, targets=[FEARED_EVENT])

    live = muscadet.engines.pycatshoo.System(name="DeclaredRun")
    try:
        write_series(live)
        expected = live.simulate(RUN_PARAMS, targets=[FEARED_EVENT])
        assert type(result) is type(expected)
    finally:
        live.deleteSys()
        cod3s.terminate_session()


def test_the_live_system_is_named_from_the_translator():
    assert muscadet.engines.pycatshoo.System.__module__ == (
        "muscadet.engines.pycatshoo.live_system"
    )
    assert muscadet.System.__module__ == "muscadet.system"
    assert not issubclass(muscadet.engines.pycatshoo.System, muscadet.System)


def test_the_engine_does_not_fill_a_declaration():
    """``build_system(document, system=...)`` fills a live system, and says so."""
    declared = muscadet.System(name="Filled")
    write_series(declared)

    with pytest.raises(TypeError, match="muscadet.System is a declaration"):
        muscadet.build_system(declared.declaration(), system=muscadet.System(name="X"))


def test_an_indicator_naming_no_variable_is_refused_when_the_engine_builds():
    declared = muscadet.System(name="NoSuchVariable")
    write_series(declared)
    declared.add_indicator_var(component="Tgt", var="^no_such_variable$")

    with pytest.raises(muscadet.SystemSpecError, match="resolved to 0 indicators"):
        try:
            muscadet.build_system(declared.declaration())
        finally:
            cod3s.terminate_session()
