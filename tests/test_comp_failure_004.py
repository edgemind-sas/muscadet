import cod3s
import pytest

import muscadet


@pytest.fixture(scope="module")
def the_system():

    class CompC(muscadet.ObjFlow):

        def add_flows(self, **kwargs):

            super().add_flows(**kwargs)

            self.add_flow(
                dict(
                    cls="FlowOut",
                    name="c1",
                    var_prod_default=True,
                )
            )
            self.add_flow(
                dict(
                    cls="FlowOut",
                    name="c2",
                    var_prod_default=True,
                )
            )

    class CompT(muscadet.ObjFlow):

        def add_flows(self, **kwargs):

            super().add_flows(**kwargs)

            self.add_flow(
                dict(
                    cls="FlowIn",
                    name="c1",
                    logic="and",
                )
            )
            self.add_flow(
                dict(
                    cls="FlowIn",
                    name="c2",
                    logic="and",
                )
            )

            self.add_flow(
                dict(
                    cls="FlowOut",
                    name="f1",
                    var_prod_cond=[
                        "c1",
                        "c2",
                    ],
                )
            )
            self.add_flow(
                dict(
                    cls="FlowOut",
                    name="f2",
                    var_prod_cond=[
                        "c1",
                        "c2",
                    ],
                )
            )
            self.add_flow(
                dict(
                    cls="FlowOut",
                    name="f3",
                    var_prod_cond=[
                        "c1",
                        "c2",
                    ],
                )
            )

    system = muscadet.engines.pycatshoo.System(name="Sys")

    system.add_component(name="CA", cls="CompC")
    system.add_component(name="CB", cls="CompC")

    system.add_component(name="T1", cls="CompT")
    system.add_component(name="T2", cls="CompT")
    system.add_component(name="T3", cls="CompT")
    system.add_component(name="T4", cls="CompT")

    system.auto_connect("CA", "T1|T2")
    system.auto_connect("CB", "T3|T4")

    system.add_component(
        cls="ObjFMExp",
        fm_name="frun",
        targets=["CA", "CB"],
        failure_effects={"c1_fed_available_out": False, "c2_fed_available_out": False},
        failure_param=[0.1, 0.2],
        repair_param=[0.1, 0.1],
    )

    system.add_component(
        cls="ObjFMExp",
        fm_name="frun",
        targets=["T1", "T2", "T3", "T4"],
        target_name="TXX",
        failure_effects={"f1_fed_available_out": False, "f2_fed_available_out": False},
        failure_param=[0.1, 0.01, 0.001, 0.0001],
        failure_cond=[
            [{"attr": "c1_fed_in", "value": True}, {"attr": "c2_fed_in", "value": True}]
        ],
        repair_param=[0.0001, 0.001, 0.01, 0.1],
    )

    return system


def test_system(the_system):

    assert "TXX__frun" in the_system.comp
    assert len(the_system.comp["TXX__frun"].automata()) == 15
    # Run simulation
    the_system.isimu_start()

    for cname in ["CA", "CB"]:
        for fname in ["c1", "c2"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is True

    for cname in ["T1", "T2", "T3", "T4"]:
        for fname in ["f1", "f2", "f3"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is True

    # Ensure transitions are valid before proceeding
    transitions = the_system.isimu_fireable_transitions()
    assert len(transitions) == 18

    the_system.isimu_set_transition("CX__frun.occ__cc_1")
    trans_fired = the_system.isimu_step_forward()
    assert len(trans_fired) == 1
    tf = trans_fired[0]
    assert tf.end_time == 0
    assert tf._bkd.distLaw().parameter(0) == 0.1
    assert tf._bkd.target(0).basename() == "occ__cc_1"
    assert tf._bkd.parent().name() == "CX__frun"
    for cname in ["CA"]:
        for fname in ["c1", "c2"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is False
    for cname in ["CB"]:
        for fname in ["c1", "c2"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is True

    transitions = the_system.isimu_fireable_transitions()

    assert the_system.currentTime() == 0
    assert len(transitions) == 6

    for cname in ["T1", "T2"]:
        for fname in ["f1", "f2", "f3"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is False

    for cname in ["T3", "T4"]:
        for fname in ["f1", "f2", "f3"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is True

    the_system.isimu_set_transition("TXX__frun.occ__cc_4")
    trans_fired = the_system.isimu_step_forward()

    transitions = the_system.isimu_fireable_transitions()
    assert len(transitions) == 6

    for cname in ["T1", "T2", "T4"]:
        for fname in ["f1", "f2"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is False

    for cname in ["T4"]:
        for fname in ["f1", "f2"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is False
        for fname in ["f3"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is True
    for cname in ["T3"]:
        for fname in ["f1", "f2", "f3"]:
            assert the_system.comp[cname].flows_out[fname].var_fed.value() is True


def test_delete(the_system):

    the_system.deleteSys()
    cod3s.terminate_session()
