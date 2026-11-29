"""``muscadet.System`` is a declaration: it records a model and writes its document.

Read without an engine: a model is written here as it always was, and what
comes out is the document an engine reads.
"""

import pytest

import muscadet
import muscadet.kb.rbd
from muscadet.declare import SystemSpecError, check_system_spec

FLOW = "is_ok"


class SysDecl001Feed(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_out(name="power")
        self.add_flow_out(name="water", component_authorized=[{"label": "wet"}])


class SysDecl001Load(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_in(name="power")
        self.add_flow_in(name="water")


def series(name="Series"):
    system = muscadet.System(name=name)
    system.add_component(name="Src", cls="Source")
    system.add_component(name="Blk", cls="Block")
    system.add_component(name="Tgt", cls="Target")
    system.connect_flow(source="Src", target="Blk", flow_name=FLOW)
    system.connect_flow(source="Blk", target="Tgt", flow_name=FLOW)
    return system


def test_a_model_writes_its_document_without_an_engine():
    document = series().declaration()

    check_system_spec(document)
    assert sorted(document["components"]) == ["Blk", "Src", "Tgt"]
    assert document["components"]["Blk"]["source_cls"] == "Block"
    assert document["connections"] == [
        {
            "source": "Blk",
            "source_box": f"{FLOW}_out",
            "target": "Tgt",
            "target_box": f"{FLOW}_in",
            "flow": FLOW,
        },
        {
            "source": "Src",
            "source_box": f"{FLOW}_out",
            "target": "Blk",
            "target_box": f"{FLOW}_in",
            "flow": FLOW,
        },
    ]
    assert document["indicators"] == []
    assert document["generated_indicators"] is True


def test_a_component_is_completed_through_the_system():
    system = series()
    system.comp["Blk"].add_exp_failure_mode(
        name="failure", failure_rate=0.1, repair_rate=0.5, failure_effects=[(FLOW, False)]
    )

    (mode,) = system.declaration()["components"]["Blk"]["failure_modes"]

    assert mode["name"] == "failure"
    assert mode["failure_rate"] == 0.1


def test_a_connection_drawn_twice_is_drawn_once():
    system = series()

    again = system.connect_flow(source="Src", target="Blk", flow_name=FLOW)

    assert again is None
    assert len(system.declaration()["connections"]) == 2


def test_an_authorisation_decides_which_connections_exist():
    system = muscadet.System(name="Authorised")
    system.add_component(name="Feed", cls="SysDecl001Feed")
    system.add_component(name="Dry", cls="SysDecl001Load")
    system.add_component(name="Wet", cls="SysDecl001Load", label="wet")

    created = system.auto_connect("Feed", "Dry|Wet")

    assert {(c["flow"], c["target"]) for c in created} == {
        ("power", "Dry"),
        ("power", "Wet"),
        ("water", "Wet"),
    }


def test_a_logic_component_is_fed_by_what_its_patterns_name():
    system = muscadet.System(name="Gate")
    system.add_component(name="S1", cls="Source")
    system.add_component(name="S2", cls="Source")

    system.add_logic_or("Any", ["S."])

    document = system.declaration()
    assert document["components"]["Any"]["source_cls"] == "LogicOr"
    assert {(c["source"], c["target"]) for c in document["connections"]} == {
        ("S1", "Any"),
        ("S2", "Any"),
    }


def test_a_mode_is_named_as_the_engine_names_it():
    system = series()

    system.add_component(
        cls="ObjFMExp",
        fm_name="common",
        targets=["Src", "Blk"],
        target_name="X",
        failure_param=[0.001, 0.0001],
        failure_effects={f"{FLOW}_fed_available_out": False},
    )
    alone = system.add_component(
        cls="ObjFMDelay", fm_name="late", targets="Blk", failure_param=4.0
    )

    assert "X__common" in system.comp
    # Nothing said of the repair: repaired at zero at every order, as the
    # class of the mode fills it in.
    assert system.comp["X__common"]["repair_param"] == [[0], [0]]
    assert alone.name() == "Blk__late"
    assert alone["failure_param"] == [4.0]
    check_system_spec(system.declaration())


def test_an_indicator_is_declared_by_its_exact_name():
    system = series()
    (declared,) = system.add_indicator_var(
        component="^Tgt$", var=f"^{FLOW}_fed_in$", stats=["mean"]
    )

    (indicator,) = system.declaration()["indicators"]

    assert indicator == declared
    assert indicator == {
        "kind": "PycVarIndicator",
        "name": f"Tgt_{FLOW}_fed_in",
        "label": f"Tgt_{FLOW}_fed_in",
        "description": f"Tgt_{FLOW}_fed_in",
        "component": "Tgt",
        "var": f"{FLOW}_fed_in",
        "stats": ["mean"],
    }


@pytest.mark.parametrize(
    "request_",
    [
        dict(component=".*", var=f"^{FLOW}_fed_in$"),
        dict(component="Tgt", var=f"{FLOW}_fed_in"),
        dict(component="Tgt", var=".*"),
        dict(component="Tgt"),
    ],
)
def test_an_indicator_asked_by_pattern_is_refused_by_name(request_):
    """A pattern is resolved on what an engine holds, which a declaration does not."""
    system = series()

    with pytest.raises(SystemSpecError, match="names each indicator exactly"):
        system.add_indicator_var(**request_)
    assert system.declaration()["indicators"] == []


def test_an_indicator_is_declared_once_and_on_a_component_already_there():
    system = series()
    system.add_indicator_state(component="Tgt", state="^some_state$")

    with pytest.raises(SystemSpecError, match="already declares an indicator"):
        system.add_indicator_state(component="Tgt", state="^some_state$")
    with pytest.raises(SystemSpecError, match="holds no component 'Later'"):
        system.add_indicator_var(component="Later", var="^x$")


def test_a_second_mode_of_a_name_is_refused():
    system = series()
    mode = dict(cls="ObjFMExp", fm_name="f", targets="Blk", failure_param=0.1)
    system.add_component(**mode)

    with pytest.raises(ValueError, match="Blk__f already exists"):
        system.add_component(**dict(mode, failure_param=0.9))
    assert system.comp["Blk__f"]["failure_param"] == [0.1]


def test_a_mode_its_document_cannot_carry_is_refused_where_it_is_added():
    system = series()

    with pytest.raises(muscadet.ComponentSpecError):
        system.add_component(cls="ObjFMExp", fm_name="f", targets="Blk", no_such_key=1)
    assert "Blk__f" not in system.comp


def test_two_boxes_are_wired_once():
    system = series()
    system.connect("Src", "extra_out", "Tgt", "extra_in")

    with pytest.raises(ValueError, match="already connected"):
        system.connect("Src", "extra_out", "Tgt", "extra_in")


def test_reading_the_engine_system_is_refused_naming_the_live_class():
    system = series()

    with pytest.raises(AttributeError, match="live_system.System"):
        system.currentTime()
    with pytest.raises(AttributeError, match="is a declaration"):
        system.deleteSys()


def test_a_class_the_engine_defines_is_refused_naming_the_live_system():
    system = muscadet.System(name="Foreign")

    with pytest.raises(TypeError, match="NoSuchClass.*live system"):
        system.add_component(name="C", cls="NoSuchClass")


def test_a_second_component_of_a_name_is_not_added():
    system = series()

    with pytest.warns(UserWarning, match="already exists"):
        assert system.add_component(name="Src", cls="Source") is None


def test_the_generated_indicators_travel_in_the_document():
    system = muscadet.System(name="Quiet", generated_indicators=False)

    assert system.declaration()["generated_indicators"] is False
    with pytest.raises(SystemSpecError):
        system.generated_indicators = "yes"
