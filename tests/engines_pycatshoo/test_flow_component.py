"""The flow component a model declares is built here, as a plain ``ObjFlow``."""

import pytest

import muscadet
from muscadet import obj as declaration
from muscadet.engines.pycatshoo.flow_component import ObjFlow as LiveObjFlow


def _declares(self, **kwargs):
    self.add_flow_in(name="power", logic="and")
    self.add_flow_out(name="water", var_prod_cond=["power"])
    self.add_flow_out_tempo(name="alarm", time_to_start_flow=2, var_prod_cond=["power"])


class FlowComponentDeclared(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        _declares(self, **kwargs)

    def set_flows(self, **kwargs):
        super().set_flows(**kwargs)
        self.add_exp_failure_mode("stuck", failure_rate=0.1, repair_rate=0.5)


class FlowComponentLive(LiveObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        _declares(self, **kwargs)

    def set_flows(self, **kwargs):
        super().set_flows(**kwargs)
        self.add_exp_failure_mode("stuck", failure_rate=0.1, repair_rate=0.5)


class FlowComponentPeer(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow(
            {
                "cls": "FlowIn",
                "name": "water",
                "component_authorized": [{"class_name_bkd": "FlowComponentDeclared"}],
            }
        )


@pytest.fixture(scope="module")
def the_system():
    system = muscadet.engines.pycatshoo.System(name="FlowComponentSys")
    try:
        system.add_component(name="Declared", cls="FlowComponentDeclared")
        system.add_component(name="Live", cls="FlowComponentLive")
        system.add_component(name="Peer", cls="FlowComponentPeer")
        yield system
    finally:
        system.deleteSys()


def _without_identity(spec):
    return {
        key: value for key, value in spec.items() if key not in ("name", "source_cls")
    }


def test_the_reserved_members_are_those_of_the_live_class():
    own = {
        name
        for name, value in vars(LiveObjFlow).items()
        if (callable(value) or isinstance(value, property))
        and not name.startswith("__")
    }
    assert declaration.LIVE_ONLY_MEMBERS == own - set(dir(muscadet.ObjFlow))


def test_the_engine_builds_a_plain_component(the_system):
    assert type(the_system.comp["Declared"]) is LiveObjFlow
    assert type(the_system.comp["Live"]) is FlowComponentLive


def test_a_declared_class_and_a_live_one_read_back_as_the_same_document(the_system):
    declared = muscadet.component_spec(the_system.comp["Declared"])
    live = muscadet.component_spec(the_system.comp["Live"])

    assert declared["source_cls"] == "FlowComponentDeclared"
    assert _without_identity(declared) == _without_identity(live)


def test_a_connection_authorisation_matches_the_class_the_model_wrote(the_system):
    assert the_system.comp["Declared"].class_name_bkd == "FlowComponentDeclared"

    connections = the_system.auto_connect("Declared|Live", "Peer")

    assert [connection["source"] for connection in connections] == ["Declared"]


def test_a_document_naming_a_declaration_class_is_expanded(the_system):
    comp = muscadet.build_component(
        the_system, {"name": "FromDocument", "cls": "FlowComponentDeclared"}
    )
    assert type(comp) is LiveObjFlow
    assert _without_identity(muscadet.component_spec(comp)) == _without_identity(
        muscadet.component_spec(the_system.comp["Declared"])
    )


SHARED_PROFILE = muscadet.SinusoidalProfile(amplitude=0.0, offset=1.0)


class FlowComponentShared(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_continuous_out(name="q", profile=SHARED_PROFILE)
        self.add_flow_out(name="ok", var_prod_default=True)

    def set_flows(self, **kwargs):
        super().set_flows(**kwargs)
        self.add_exp_failure_mode("stuck", failure_rate=0.1, repair_rate=0.5)
        self.add_atm2states("memory", cond_occ_12=False, cond_occ_21=False)


def test_a_keyword_door_hands_over_what_the_class_handed_it(the_system):
    """A shared profile stays shared: the engine takes it as the class gave it."""
    comp = the_system.add_component(name="Shared", cls="FlowComponentShared")

    assert comp.flows_out["q"].profile is SHARED_PROFILE
    # Declared after the failure mode, built after it.
    assert list(comp.declared_failure_modes) == ["stuck"]
    assert list(comp.declared_automata) == ["memory"]


def test_a_two_step_build_of_a_declaration_class_is_refused_by_name(the_system):
    with pytest.raises(TypeError, match="partial_init") as refusal:
        the_system.add_component(
            name="Late", cls="FlowComponentDeclared", partial_init=True
        )

    assert "FlowComponentDeclared" in str(refusal.value)
    assert "Late" not in the_system.comp


def test_a_document_cannot_slip_a_constructor_key_among_the_class_params(the_system):
    with pytest.raises(muscadet.ComponentSpecError, match="label"):
        muscadet.build_component(
            the_system,
            {"name": "X", "cls": "FlowComponentDeclared", "params": {"label": "x"}},
        )


def test_the_continuous_library_names_every_allocation_field_of_the_live_output():
    """The library writes the list down, to load where no engine is installed."""
    import muscadet.kb.continuous as continuous
    from muscadet.engines.pycatshoo.flow_continuous import FlowContinuousOut

    declared = sorted(
        name for name in FlowContinuousOut.model_fields if name.startswith("allocation")
    )

    assert list(continuous.ALLOCATION_KEYS) == declared
