"""The boolean fragments of muscadet's native library, run on the engine.

Written in muscadet. These tests lived in RAICHU's own suite while the engine
shipped the library (``std_boolean.rs``, RAICHU 0.148.0); they came here with
it, on the same documents, horizons and expected values. Each plant is
written as a library applying ``muscadet.<fragment>``, expanded with
muscadet's library supplied, and read through its indicators.

Oracle-free: the expected values are those of the semantics each fragment
states (an input's default, a production condition, a k-of-n vote, a
temporised or triggered output).
"""

from __future__ import annotations

import pyraichu
import pytest
from raichu_helpers import with_muscadet

from muscadet.engines.raichu.native_library import native_library

BINDING = {"name": "demo", "version": "1.0.0"}


def mu(fragment: str, **with_) -> dict:
    return {"fragment": f"muscadet.{fragment}", "with": with_}


def library(types: list, name: str = "demo", imports=("muscadet",)) -> dict:
    return {
        "raichu_library": {"format": 1},
        "library": {
            "name": name,
            "version": "1.0.0",
            "imports": list(imports),
            "types": types,
        },
    }


def system(body: dict) -> dict:
    return {"raichu_system": {"format": 1}, "system": body}


def study(modes: list) -> dict:
    return {
        "raichu_study": {"format": 1},
        "study": {"name": "st", "system": "s", "modes": modes},
    }


def delay(time: float) -> dict:
    return {"distrib": "delay", "time": time}


def watch(name: str, component: str, attribute: str) -> dict:
    return {
        "name": name,
        "target": "attribute",
        "attr": {"component": component, "attribute": attribute},
    }


def fails(attribute: str) -> list:
    return [
        {
            "name": "fail",
            "nature": "failure",
            "effects": [{"attribute": attribute, "value": False}],
        }
    ]


def expand(lib: dict, sys: dict, modes: list | None = None) -> dict:
    """The expanded model of `sys`, muscadet's library supplied."""
    documents = with_muscadet([lib])
    st = None if modes is None else study(modes)
    return pyraichu.expand_documents(sys, documents, st)["model"]


def run(lib: dict, sys: dict, modes: list | None, t_max: float):
    """Indicator change-points over a run to `t_max`."""
    model = pyraichu.load_model(expand(lib, sys, modes))
    return pyraichu.simulate(model, t_max=t_max).indicators


def witness_library() -> dict:
    """Sources a, b, c, a consumer whose output `out` is produced under
    `[[a_fed_in, b_fed_in], [c_fed_in]]`, a k-of-n gate and a server with a
    dormant service and a dormant availability gate."""
    return library(
        [
            {
                "name": "Source",
                "parameters": [{"name": "on", "kind": "bool", "default": True}],
                "uses": [mu("bool_source_out", name="x", prod_init={"$param": "on"})],
                "modes": fails("x_fed_available_out"),
            },
            {
                "name": "Consumer",
                "uses": [
                    mu("bool_flow_in", name="a"),
                    mu("bool_flow_in", name="b"),
                    mu("bool_flow_in", name="c"),
                    mu(
                        "bool_flow_out",
                        name="out",
                        prod_cond=[["a_fed_in", "b_fed_in"], ["c_fed_in"]],
                    ),
                ],
            },
            {"name": "Vote", "uses": [mu("logic_gate", name="two_of", logic="k", k=2)]},
            {
                "name": "Lonely",
                "uses": [
                    mu("bool_flow_in", name="p", logic="and"),
                    mu("bool_flow_in", name="q", logic="or", default=True),
                ],
            },
            {
                "name": "Server",
                "uses": [
                    mu("bool_source_out", name="f_service", prod_init=False),
                    mu("bool_source_out", name="srv_veh", fed_available_init=False),
                ],
                "modes": [
                    {
                        "name": "mdc_b",
                        "nature": "compromise",
                        "effects": [
                            {"attribute": "f_service_prod_available", "value": True}
                        ],
                    },
                    {
                        "name": "mc_priv2",
                        "nature": "compromise",
                        "effects": [
                            {"attribute": "srv_veh_fed_available_out", "value": True}
                        ],
                    },
                ],
            },
        ]
    )


def test_the_boolean_fragments_come_first_and_the_witness_checks():
    names = [fragment["name"] for fragment in native_library()["library"]["fragments"]]
    assert names[:6] == [
        "bool_flow_in",
        "bool_flow_out",
        "bool_source_out",
        "bool_flow_out_tempo",
        "bool_flow_out_trigger",
        "logic_gate",
    ]
    report = pyraichu.check_library(witness_library(), [native_library()])
    assert report and all(entry["status"] == "valid" for entry in report), report


def test_an_input_reads_its_default_while_unconnected_and_follows_its_source():
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": [
                {"name": "L", "type": "Lonely"},
                {"name": "A", "type": "Source"},
                {"name": "C", "type": "Consumer"},
            ],
            "connections": [{"from": "A.x_out", "to": "C.a_in"}],
            "indicators": [
                watch("p", "L", "p_fed_in"),
                watch("q", "L", "q_fed_in"),
                watch("a", "C", "a_fed_in"),
            ],
        }
    )
    result = run(witness_library(), sys, None, 1.0)
    assert result["p"] == [(0.0, False)]
    assert result["q"] == [(0.0, True)]
    assert result["a"] == [(0.0, True)]


def test_an_output_is_produced_when_any_group_of_its_condition_holds():
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": [
                {"name": "A", "type": "Source", "parameters": {"on": False}},
                {"name": "B", "type": "Source"},
                {"name": "Cs", "type": "Source"},
                {"name": "C", "type": "Consumer"},
            ],
            "connections": [
                {"from": "A.x_out", "to": "C.a_in"},
                {"from": "B.x_out", "to": "C.b_in"},
                {"from": "Cs.x_out", "to": "C.c_in"},
            ],
            "indicators": [watch("out", "C", "out_fed_out")],
        }
    )
    modes = [{"mode": "fail", "instances": ["Cs"], "occurrence": delay(2.0)}]
    result = run(witness_library(), sys, modes, 5.0)
    # a is off, so only the group [c] produces; c fails at 2.
    assert result["out"] == [(0.0, True), (2.0, False)]


def test_a_k_of_n_gate_switches_at_the_kth_fed_input():
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": [
                {"name": "S1", "type": "Source"},
                {"name": "S2", "type": "Source"},
                {"name": "S3", "type": "Source"},
                {"name": "V", "type": "Vote"},
            ],
            "connections": [
                {"from": "S1.x_out", "to": "V.two_of_in"},
                {"from": "S2.x_out", "to": "V.two_of_in"},
                {"from": "S3.x_out", "to": "V.two_of_in"},
            ],
            "indicators": [watch("vote", "V", "two_of_fed_in")],
        }
    )
    modes = [
        {"mode": "fail", "instances": ["S1"], "occurrence": delay(1.0)},
        {"mode": "fail", "instances": ["S2"], "occurrence": delay(2.0)},
    ]
    result = run(witness_library(), sys, modes, 5.0)
    assert result["vote"] == [(0.0, True), (2.0, False)]


def test_a_dormant_service_is_fed_only_while_its_compromise_mode_is_occurred():
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": [{"name": "Srv", "type": "Server"}],
            "indicators": [
                watch("service", "Srv", "f_service_fed_out"),
                watch("veh", "Srv", "srv_veh_fed_out"),
            ],
        }
    )
    modes = [
        {
            "mode": "mdc_b",
            "instances": ["Srv"],
            "occurrence": delay(1.0),
            "repair": delay(2.0),
        },
        {
            "mode": "mc_priv2",
            "instances": ["Srv"],
            "occurrence": delay(4.0),
            "repair": delay(10.0),
        },
    ]
    result = run(witness_library(), sys, modes, 3.5)
    assert result["service"] == [(0.0, False), (1.0, True), (3.0, False)]
    result = run(witness_library(), sys, modes, 6.0)
    assert result["veh"] == [(0.0, False), (4.0, True)]


def test_a_gate_starting_unavailable_resolves_to_any_activates():
    """A mode cutting a gate that starts unavailable is refused: the rule
    resolved from `fed_available_init: false` is `any_activates`."""
    lib = library(
        [
            {
                "name": "Server",
                "uses": [mu("bool_source_out", name="srv", fed_available_init=False)],
                "modes": [
                    {
                        "name": "cut",
                        "nature": "failure",
                        "effects": [
                            {"attribute": "srv_fed_available_out", "value": False}
                        ],
                    }
                ],
            }
        ]
    )
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": [{"name": "Srv", "type": "Server"}],
        }
    )
    modes = [{"mode": "cut", "instances": ["Srv"], "occurrence": delay(1.0)}]
    with pytest.raises(pyraichu.ModelError, match="`any_activates`"):
        expand(lib, sys, modes)


# --- temporised outputs ------------------------------------------------------


def tempo_library(**with_) -> dict:
    return library(
        [
            {
                "name": "Source",
                "uses": [mu("bool_source_out", name="x")],
                "modes": fails("x_fed_available_out"),
            },
            {
                "name": "Backup",
                "uses": [
                    mu("bool_flow_in", name="x"),
                    mu("bool_flow_out_tempo", **with_),
                ],
            },
        ]
    )


def backup_system(indicators: list | None = None) -> dict:
    body = {
        "name": "s",
        "library": BINDING,
        "instances": [{"name": "S", "type": "Source"}, {"name": "B", "type": "Backup"}],
        "connections": [{"from": "S.x_out", "to": "B.x_in"}],
    }
    if indicators is not None:
        body["indicators"] = indicators
    return system(body)


def tempo_automaton(lib: dict) -> dict:
    """The automaton `y_tempo` of the backup, as the expanded model writes it."""
    body = pyraichu.model_body(expand(lib, backup_system()))
    backup = next(c for c in body["components"] if c["name"] == "B")
    return next(a for a in backup["automata"] if a["name"] == "y_tempo")


def test_a_temporised_output_enables_and_disables_after_its_delays():
    lib = tempo_library(
        name="y", prod_cond=[["x_fed_in"]], enable_value=3.0, disable_value=2.0
    )
    sys = backup_system([watch("y", "B", "y_fed_out")])
    modes = [{"mode": "fail", "instances": ["S"], "occurrence": delay(10.0)}]
    result = run(lib, sys, modes, 20.0)
    # Produced from 0, enabled after 3; the source fails at 10 and the
    # output keeps feeding until the disable delay ends at 12.
    assert result["y"] == [(0.0, False), (3.0, True), (12.0, False)]


def test_a_temporised_output_may_start_enabled_and_draw_its_waits():
    tempo = tempo_automaton(
        tempo_library(
            name="y",
            prod_cond=[["x_fed_in"]],
            init_enable=True,
            disable_law="exp",
            disable_value=0.5,
        )
    )
    assert tempo["init"] == "enabled"
    assert [t["name"] for t in tempo["transitions"]] == ["y_enable", "y_disable"]
    disable = tempo["transitions"][1]
    assert disable["distrib"] == "exp" and disable["rate"] == 0.5


def test_a_temporised_output_may_draw_its_waits_uniformly():
    tempo = tempo_automaton(
        tempo_library(
            name="y",
            prod_cond=[["x_fed_in"]],
            enable_law="uniform",
            enable_low=1.0,
            enable_high=4.0,
            disable_law="uniform",
            disable_low=0.5,
            disable_high=2.0,
        )
    )
    assert [t["name"] for t in tempo["transitions"]] == ["y_enable", "y_disable"]
    enable, disable = tempo["transitions"]
    assert (enable["distrib"], enable["low"], enable["high"]) == ("uniform", 1.0, 4.0)
    assert (disable["distrib"], disable["low"], disable["high"]) == (
        "uniform",
        0.5,
        2.0,
    )


def test_a_temporised_output_may_draw_its_waits_from_a_truncated_normal_law():
    """`normal` is bounded on both sides; `normal_open` writes no upper bound,
    which the engine reads as none."""
    tempo = tempo_automaton(
        tempo_library(
            name="y",
            prod_cond=[["x_fed_in"]],
            enable_law="normal",
            enable_mu=3.0,
            enable_sigma=1.0,
            enable_low=1.0,
            enable_high=4.0,
            disable_law="normal_open",
            disable_mu=2.0,
            disable_sigma=0.5,
            disable_low=0.5,
        )
    )
    assert [t["name"] for t in tempo["transitions"]] == ["y_enable", "y_disable"]
    enable, disable = tempo["transitions"]
    assert (enable["distrib"], enable["mu"], enable["sigma"], enable["low"], enable["high"]) == (
        "normal",
        3.0,
        1.0,
        1.0,
        4.0,
    )
    assert (disable["distrib"], disable["mu"], disable["sigma"], disable["low"]) == ("normal", 2.0, 0.5, 0.5)
    assert disable.get("high") is None


def test_a_temporised_wait_restarts_when_the_condition_fails_before_it_ends():
    """The source is up on [0, 2), [3, 5), [6, 8): windows of 2, shorter
    than the 3-unit enable wait. A wait that restarts on each interruption
    never ends; one that kept its age would end at 4."""
    lib = tempo_library(name="y", prod_cond=[["x_fed_in"]], enable_value=3.0)
    sys = backup_system([watch("y", "B", "y_fed_out")])
    modes = [
        {
            "mode": "fail",
            "instances": ["S"],
            "occurrence": delay(2.0),
            "repair": delay(1.0),
        }
    ]
    result = run(lib, sys, modes, 8.0)
    assert result["y"] == [(0.0, False)]


def test_a_never_ending_wait_builds_no_transition():
    tempo = tempo_automaton(
        tempo_library(
            name="y", prod_cond=[["x_fed_in"]], init_enable=True, disable_law="never"
        )
    )
    assert [t["name"] for t in tempo["transitions"]] == ["y_enable"]


# --- negations -----------------------------------------------------------------


def test_a_negation_feeds_a_production_condition_while_its_source_is_false():
    """A backup produces only while the command does NOT arrive: the
    engine's `std.bool_not` publishes the negated input, and muscadet's
    output reads it in its production condition."""
    lib = library(
        [
            {
                "name": "Command",
                "uses": [mu("bool_source_out", name="ctrl")],
                "modes": fails("ctrl_fed_available_out"),
            },
            {
                "name": "Backup",
                "uses": [
                    mu("bool_flow_in", name="ctrl"),
                    {"fragment": "std.bool_not", "with": {"of": "ctrl_fed_in"}},
                    mu("bool_flow_out", name="elec", prod_cond=[["ctrl_fed_in_not"]]),
                ],
            },
        ],
        imports=("std", "muscadet"),
    )
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": [
                {"name": "C", "type": "Command"},
                {"name": "B", "type": "Backup"},
            ],
            "connections": [{"from": "C.ctrl_out", "to": "B.ctrl_in"}],
            "indicators": [watch("elec", "B", "elec_fed_out")],
        }
    )
    modes = [
        {
            "mode": "fail",
            "instances": ["C"],
            "occurrence": delay(4.0),
            "repair": delay(2.0),
        }
    ]
    # The command fails at 4, is repaired at 6 (and would fail again at 10).
    result = run(lib, sys, modes, 9.0)
    assert result["elec"] == [(0.0, False), (4.0, True), (6.0, False)]


def test_a_negated_output_delivers_the_negation_of_its_delivery():
    """A source whose gate a mode cuts feeds `true` while cut, and a negated
    relay feeds `false` while its input is fed. Production and availability
    are unchanged."""
    lib = library(
        [
            {
                "name": "Source",
                "uses": [mu("bool_source_out", name="x", negate=True)],
                "modes": fails("x_fed_available_out"),
            },
            {
                "name": "Plain",
                "uses": [mu("bool_source_out", name="y")],
                "modes": fails("y_fed_available_out"),
            },
            {
                "name": "Relay",
                "uses": [
                    mu("bool_flow_in", name="y"),
                    mu(
                        "bool_flow_out", name="z", prod_cond=[["y_fed_in"]], negate=True
                    ),
                ],
            },
        ],
        name="neg",
    )
    sys = system(
        {
            "name": "s",
            "library": {"name": "neg", "version": "1.0.0"},
            "instances": [
                {"name": "S", "type": "Source"},
                {"name": "P", "type": "Plain"},
                {"name": "R", "type": "Relay"},
            ],
            "connections": [{"from": "P.y_out", "to": "R.y_in"}],
            "indicators": [
                watch("x", "S", "x_fed_out"),
                watch("x_av", "S", "x_fed_available_out"),
                watch("z", "R", "z_fed_out"),
            ],
        }
    )
    modes = [
        {
            "mode": "fail",
            "instances": ["S"],
            "occurrence": delay(1.0),
            "repair": delay(10.0),
        },
        {
            "mode": "fail",
            "instances": ["P"],
            "occurrence": delay(5.0),
            "repair": delay(1.0),
        },
    ]
    result = run(lib, sys, modes, 7.0)
    assert result["x"] == [(0.0, False), (1.0, True)]
    assert result["x_av"] == [(0.0, True), (1.0, False)]
    assert result["z"] == [(0.0, False), (5.0, True), (6.0, False)]


# --- triggered outputs -------------------------------------------------------


def trigger_run(with_: dict, sources: int, wired: int, modes: list, t_max: float):
    """The series of `B.y_fed_out`: a backup whose output `y` is triggered,
    `sources` sources of which the first `wired` feed its trigger."""
    lib = library(
        [
            {
                "name": "Source",
                "uses": [mu("bool_source_out", name="x")],
                "modes": fails("x_fed_available_out"),
            },
            {"name": "Backup", "uses": [mu("bool_flow_out_trigger", **with_)]},
        ]
    )
    instances = [{"name": f"S{i}", "type": "Source"} for i in range(1, sources + 1)]
    instances.append({"name": "B", "type": "Backup"})
    connections = [
        {"from": f"S{i}.x_out", "to": "B.y_trigger_in"} for i in range(1, wired + 1)
    ]
    sys = system(
        {
            "name": "s",
            "library": BINDING,
            "instances": instances,
            "connections": connections,
            "indicators": [watch("y", "B", "y_fed_out")],
        }
    )
    return run(lib, sys, modes, t_max)["y"]


def test_a_triggered_output_feeds_while_its_trigger_has_been_absent_for_time_up():
    """The trigger inhibits: fed while the source does NOT feed it. The
    source fails at 5 (up after 2, at 7) and is repaired at 8 (down after
    1, at 9)."""
    y = trigger_run(
        {
            "name": "y",
            "conditioned": False,
            "prod_init": True,
            "logic": "or",
            "time_up": 2.0,
            "time_down": 1.0,
        },
        1,
        1,
        [
            {
                "mode": "fail",
                "instances": ["S1"],
                "occurrence": delay(5.0),
                "repair": delay(3.0),
            }
        ],
        9.5,
    )
    assert y == [(0.0, False), (7.0, True), (9.0, False)]


def test_an_armed_trigger_starts_up_and_an_unarmed_one_rises_after_time_up():
    armed = trigger_run(
        {
            "name": "y",
            "conditioned": False,
            "prod_init": True,
            "logic": "and",
            "armed": True,
        },
        0,
        0,
        [],
        3.0,
    )
    assert armed == [(0.0, True)]
    # `and` over an unconnected port inhibits nothing.
    rising = trigger_run(
        {
            "name": "y",
            "conditioned": False,
            "prod_init": True,
            "logic": "and",
            "time_up": 2.0,
        },
        0,
        0,
        [],
        3.0,
    )
    assert rising == [(0.0, False), (2.0, True)]


def test_a_k_out_of_n_trigger_inhibits_while_k_inputs_feed():
    """Two of three sources inhibit; the first failure at 4 leaves two."""
    y = trigger_run(
        {"name": "y", "conditioned": False, "prod_init": True, "logic": "k", "k": 2},
        3,
        3,
        [
            {"mode": "fail", "instances": ["S1"], "occurrence": delay(4.0)},
            {"mode": "fail", "instances": ["S2"], "occurrence": delay(6.0)},
        ],
        8.0,
    )
    assert y == [(0.0, False), (6.0, True)]
