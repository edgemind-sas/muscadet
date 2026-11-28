"""``muscadet.ObjFlow`` is a declaration: it records, and builds nothing.

Read without an engine: a class of a model is instantiated here as what it
is, a description, and its document is read off it.
"""

import pytest

import muscadet
import muscadet.kb.rbd


class FlowDeclaration001Pump(muscadet.ObjFlow):
    def add_flows(self, rate=1.0, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_in(name="power")
        self.add_flow_out(name="water", var_prod_cond=["power"])
        self.add_capacity("tank", flow="water", capacity=rate)

    def set_flows(self, **kwargs):
        super().set_flows(**kwargs)
        self.add_exp_failure_mode("stuck", failure_rate=0.1, repair_rate=0.5)


def test_a_model_class_writes_its_document():
    document = FlowDeclaration001Pump("P1", rate=3.0, label="Pump").declaration()

    assert document == {
        "name": "P1",
        "cls": "ObjFlow",
        "source_cls": "FlowDeclaration001Pump",
        "label": "Pump",
        "flows": [
            {"name": "power", "cls": "FlowIn"},
            {"name": "water", "var_prod_cond": ["power"], "cls": "FlowOut"},
        ],
        "capacities": [{"name": "tank", "flow": "water", "capacity": 3.0}],
        "failure_modes": [
            {"name": "stuck", "failure_rate": 0.1, "repair_rate": 0.5, "cls": "exp"}
        ],
    }


def test_the_document_is_one_muscadet_checks():
    assert muscadet.check_spec(FlowDeclaration001Pump("P1").declaration()) == "P1"


def test_a_class_reads_what_it_declared_so_far():
    pump = FlowDeclaration001Pump("P1")

    assert list(pump.flows_in) == ["power"]
    assert list(pump.flows_out) == ["water"]
    assert list(pump.capacities) == ["tank"]
    assert pump.name() == pump.basename() == "P1"


def test_a_flow_declared_twice_is_refused_where_it_is_declared():
    pump = FlowDeclaration001Pump("P1")

    with pytest.raises(ValueError, match="Input flow power already exists"):
        pump.add_flow_in(name="power")
    with pytest.raises(ValueError, match="Output flow water already exists"):
        pump.add_flow({"cls": "FlowDiscreteOut", "name": "water"})


def test_positional_arguments_are_named_in_the_document():
    component = muscadet.ObjFlow("C", partial_init=True)
    component.add_atm2states("mode", "off", "on", True)
    component.add_derating("mode", "water")

    document = component.declaration()
    assert document["automata"] == [
        {"name": "mode", "st1": "off", "st2": "on", "init_st2": True}
    ]
    assert document["deratings"] == [{"mode": "mode", "flow": "water"}]
    with pytest.raises(TypeError, match="unexpected keyword argument 'rate'"):
        component.add_exp_failure_mode("stuck", rate=1.0)


def test_a_class_that_changes_a_behaviour_is_refused_where_it_is_defined():
    with pytest.raises(TypeError) as refusal:

        class FlowDeclaration001Eager(muscadet.ObjFlow):
            def compute_production(self):
                return None

    message = str(refusal.value)
    assert "FlowDeclaration001Eager" in message and "compute_production" in message
    assert "muscadet.engines.pycatshoo.flow_component.ObjFlow" in message


def test_reading_the_live_component_is_refused_by_name():
    with pytest.raises(AttributeError) as refusal:
        FlowDeclaration001Pump("P1").addVariable

    assert "is a declaration" in str(refusal.value)
    assert "addVariable" in str(refusal.value)


def test_the_shipped_library_is_made_of_declarations():
    assert issubclass(muscadet.kb.rbd.Source, muscadet.ObjFlow)
    assert muscadet.kb.rbd.Source("S").declaration()["flows"]
    assert issubclass(muscadet.LogicOr, muscadet.ObjFlow)


def test_a_method_of_the_declaration_handed_to_the_component_is_refused():
    class FlowDeclaration001Splitter(muscadet.ObjFlow):
        def add_flows(self, **kwargs):
            super().add_flows(**kwargs)
            self.add_flow_continuous_out(name="q", allocation_fun=self.split)

        def split(self, *args):
            return {}

    with pytest.raises(TypeError) as refusal:
        FlowDeclaration001Splitter("S")

    assert "allocation_fun" in str(refusal.value)
    assert "muscadet.engines.pycatshoo.flow_component.ObjFlow" in str(refusal.value)


def test_an_entry_remembers_the_door_and_the_order_it_was_declared_in():
    component = muscadet.ObjFlow("C", partial_init=True)
    component.add_flow_in(name="a")
    component.add_flow({"cls": "FlowOut", "name": "b"})
    component.add_exp_failure_mode("stuck")
    component.add_atm2states("memory")

    document = component.declaration()
    assert [entry.door for entry in document["flows"]] == ["add_flow_in", None]
    assert document["failure_modes"][0].order < document["automata"][0].order
    # A plain mapping to every reader.
    assert document["flows"][0] == {"name": "a", "cls": "FlowIn"}
