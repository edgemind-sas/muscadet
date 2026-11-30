"""The continuous fragments of muscadet's native library, against closed forms.

Written in muscadet. These tests lived in RAICHU's own suite while the engine
shipped the library (``std_continuous.rs``, ``muscadet_pooled.rs`` and
``muscadet_ring.rs``, RAICHU 0.148.0); they came here with it, on the same
documents, horizons and expected values. The agreement of each fragment with
the plugin route is characterised bench by bench in
``test_library_std_continuous.py``; this file pins what needs no plugin: the
fragments describe themselves, and a plant built from them meets a closed
form.
"""

from __future__ import annotations

import pyraichu
import pytest
from raichu_helpers import with_muscadet

from muscadet.engines.raichu.native_library import native_library

#: The continuous fragments the library held when it left the engine.
CONTINUOUS = [
    "continuous_flow_out",
    "continuous_flow_in",
    "surplus_release",
    "continuous_source",
    "continuous_sink",
    "rate_publisher",
    "pass_through",
    "volume_flow",
    "volume_outlet",
    "volume_stock",
    "volume_total",
    "rule_set",
    "rule_consumes",
    "rule_produces",
    "shared_output",
    "rule_cascade",
    "tap",
]

PLANT = {"name": "plant", "version": "1.0.0"}


def mu(fragment: str, **with_) -> dict:
    return {"fragment": f"muscadet.{fragment}", "with": with_}


def attribute(name: str, component: str, attribute: str) -> dict:
    return {
        "name": name,
        "target": "attribute",
        "attr": {"component": component, "attribute": attribute},
    }


def expand(types: list, system: dict) -> dict:
    """The expanded model of `system`, a library `plant` holding `types`,
    muscadet's library supplied."""
    library = {
        "raichu_library": {"format": 1},
        "library": {**PLANT, "imports": ["muscadet"], "types": types},
    }
    document = {"raichu_system": {"format": 1}, "system": {"library": PLANT, **system}}
    return pyraichu.expand_documents(document, with_muscadet([library]))["model"]


def run_plant(types: list, system: dict, t_max: float, samples=None):
    model = pyraichu.load_model(expand(types, system))
    return pyraichu.simulate(model, t_max=t_max, samples=samples)


def fired(result, suffix: str) -> list[float]:
    return [e.time for e in result.events if e.transition.endswith(suffix)]


def source(name: str, flow: str, rate: float) -> dict:
    return {
        "name": name,
        "uses": [
            mu("continuous_flow_out", name=flow),
            mu("continuous_source", name=flow, rate=rate),
        ],
    }


def sink(name: str, flow: str, demand: float) -> dict:
    return {
        "name": name,
        "uses": [
            mu("continuous_flow_in", name=flow, demand=demand),
            mu("continuous_sink", name=flow, demand=demand),
        ],
    }


def test_every_continuous_fragment_is_in_the_library_and_says_what_it_does():
    fragments = {f["name"]: f for f in native_library()["library"]["fragments"]}
    for name in CONTINUOUS:
        assert name in fragments, f"the library has no fragment `{name}`"
        description = fragments[name].get("description") or ""
        assert len(description) > 40, f"`{name}` is not described"


def test_a_store_fills_at_its_feed_rate_and_reaches_its_bound_on_time():
    """A source of 2 per hour feeding a store of capacity 10 that nobody
    draws from: the store asks its nominal demand of 2, receives it, and its
    content is 2 t until it is full, at t = 5 exactly."""
    types = [
        source("Source", "Q", 2.0),
        {
            "name": "Store",
            "uses": [
                mu("continuous_flow_in", name="Q", demand=2.0),
                mu("volume_flow", volume="tank", flow="Q", capacity=10.0, demand=2.0),
                mu(
                    "volume_outlet",
                    volume="tank",
                    flow="Q",
                    rate=2.0,
                    empty_automaton="tank_bounds",
                ),
                mu(
                    "continuous_flow_out",
                    name="Q",
                    held=True,
                    empty_automaton="tank_bounds",
                ),
                mu("volume_total", volume="tank", flows=["Q"], capacity=10.0),
            ],
        },
    ]
    system = {
        "name": "fill",
        "instances": [{"name": "S", "type": "Source"}, {"name": "T", "type": "Store"}],
        "connections": [{"from": "S.Q_out", "to": "T.Q_in"}],
        "indicators": [attribute("content", "T", "tank_content")],
    }
    body = pyraichu.model_body(expand(types, system))
    assert body.get("evaluation_order") is not None, "a continuous plant gets an order"
    result = run_plant(types, system, 8.0)
    full = fired(result, "tank_reach_full")
    assert len(full) == 1, result.events
    assert abs(full[0] - 5.0) < 1e-9
    assert result.indicators["content"]
    for t, value in result.indicators["content"]:
        assert abs(value - min(2.0 * t, 10.0)) < 1e-9, (t, value)


def test_a_bus_hands_on_what_arrives_and_asks_what_it_is_asked():
    """A source of 2 feeding a sink asking 5 through a bus: the bus asks the
    sink's 5, receives the 2 there is and hands them on."""
    types = [
        source("Source", "Q", 2.0),
        {
            "name": "Bus",
            "uses": [
                mu("continuous_flow_in", name="Q"),
                mu("pass_through", name="Q"),
                mu("continuous_flow_out", name="Q", available="produced"),
            ],
        },
        sink("Sink", "Q", 5.0),
    ]
    system = {
        "name": "bus",
        "instances": [
            {"name": "S", "type": "Source"},
            {"name": "B", "type": "Bus"},
            {"name": "K", "type": "Sink"},
        ],
        "connections": [
            {"from": "S.Q_out", "to": "B.Q_in"},
            {"from": "B.Q_out", "to": "K.Q_in"},
        ],
        "indicators": [
            attribute("asked", "B", "Q_demand_in"),
            attribute("received", "K", "Q_fed_in"),
        ],
    }
    result = run_plant(types, system, 1.0)
    assert result.indicators["asked"] and result.indicators["received"]
    assert {v for _, v in result.indicators["asked"]} == {5.0}
    assert {v for _, v in result.indicators["received"]} == {2.0}


def test_an_unbounded_fill_takes_the_whole_supply():
    """A source of 4 feeding a store of capacity 10 with an unbounded fill
    and no consumer: the store takes all 4 and is full at t = 2.5."""
    types = [
        source("Source", "Q", 4.0),
        {
            "name": "Store",
            "uses": [
                mu("continuous_flow_in", name="Q"),
                mu(
                    "volume_flow",
                    volume="tank",
                    flow="Q",
                    capacity=10.0,
                    fill_unbounded=True,
                    outlet=False,
                ),
                mu("volume_total", volume="tank", flows=["Q"], capacity=10.0),
            ],
        },
    ]
    system = {
        "name": "fill",
        "instances": [{"name": "S", "type": "Source"}, {"name": "T", "type": "Store"}],
        "connections": [{"from": "S.Q_out", "to": "T.Q_in"}],
        "indicators": [attribute("content", "T", "tank_content")],
    }
    result = run_plant(types, system, 4.0)
    full = fired(result, "tank_reach_full")
    assert len(full) == 1, result.events
    assert abs(full[0] - 2.5) < 1e-9
    assert result.indicators["content"]
    for t, value in result.indicators["content"]:
        assert abs(value - min(4.0 * t, 10.0)) < 1e-9, (t, value)


def test_an_always_on_rule_runs_at_the_scale_its_supply_allows():
    """A source of 4 feeding a rule always on that turns 2 of water into 3
    of gas, for a consumer asking 9: the rule runs at the supply's scale, 2,
    and delivers 6, with no mode automaton."""
    types = [
        source("Source", "W", 4.0),
        {
            "name": "Machine",
            "uses": [
                mu("continuous_flow_in", name="W"),
                mu(
                    "rule_set",
                    name="work",
                    active="go",
                    idle="none",
                    consumes=["W"],
                    produces=["G"],
                    always_on=True,
                ),
                mu(
                    "rule_consumes",
                    rule_set="work",
                    active="go",
                    flow="W",
                    rate=2.0,
                    always_on=True,
                ),
                mu(
                    "rule_produces",
                    rule_set="work",
                    active="go",
                    flow="G",
                    rate=3.0,
                    always_on=True,
                ),
                mu("continuous_flow_out", name="G", available="produced"),
            ],
        },
        sink("Sink", "G", 9.0),
    ]
    system = {
        "name": "steady",
        "instances": [
            {"name": "S", "type": "Source"},
            {"name": "M", "type": "Machine"},
            {"name": "K", "type": "Sink"},
        ],
        "connections": [
            {"from": "S.W_out", "to": "M.W_in"},
            {"from": "M.G_out", "to": "K.G_in"},
        ],
        "indicators": [attribute("gas", "K", "G_fed_in")],
    }
    result = run_plant(types, system, 2.0)
    assert not result.events, result.events
    assert {v for _, v in result.indicators["gas"]} == {6.0}


def test_an_input_side_volume_takes_the_supply_until_full_then_the_need():
    """A source of 4 feeding a hopper of 10 upstream of a rule always on
    that draws 1 for a consumer asking 1: the hopper fills without bound, so
    it takes all 4 and fills at 3 until it is full at t = 10/3, then asks
    the rule's need alone."""
    types = [
        source("Source", "F", 4.0),
        {
            "name": "Feeder",
            "uses": [
                mu("continuous_flow_in", name="F"),
                mu(
                    "volume_flow",
                    volume="hopper",
                    flow="F",
                    capacity=10.0,
                    fill_unbounded=True,
                    side="in",
                    empty_automaton="hopper_bounds",
                ),
                mu("volume_total", volume="hopper", flows=["F"], capacity=10.0),
                mu(
                    "rule_set",
                    name="burn",
                    active="go",
                    idle="none",
                    consumes=[],
                    from_volume=["F"],
                    produces=["H"],
                    always_on=True,
                ),
                mu(
                    "rule_consumes",
                    rule_set="burn",
                    active="go",
                    flow="F",
                    rate=1.0,
                    always_on=True,
                    from_volume=True,
                ),
                mu(
                    "rule_produces",
                    rule_set="burn",
                    active="go",
                    flow="H",
                    rate=1.0,
                    always_on=True,
                ),
                mu("continuous_flow_out", name="H", available="produced"),
            ],
        },
        sink("Sink", "H", 1.0),
    ]
    system = {
        "name": "hopper",
        "instances": [
            {"name": "S", "type": "Source"},
            {"name": "F", "type": "Feeder"},
            {"name": "K", "type": "Sink"},
        ],
        "connections": [
            {"from": "S.F_out", "to": "F.F_in"},
            {"from": "F.H_out", "to": "K.H_in"},
        ],
        "indicators": [
            attribute("content", "F", "hopper_content"),
            attribute("heat", "K", "H_fed_in"),
        ],
    }
    result = run_plant(types, system, 5.0)
    full = fired(result, "hopper_reach_full")
    assert full, result.events
    assert abs(full[0] - 10.0 / 3.0) < 1e-9
    assert result.indicators["content"]
    for t, value in result.indicators["content"]:
        assert abs(value - min(3.0 * t, 10.0)) < 1e-6, (t, value)
    assert {v for _, v in result.indicators["heat"]} == {1.0}


def test_a_cascade_asks_the_second_rule_set_what_the_first_leaves():
    """Two rules always on produce one exhaust for a consumer asking 3: the
    first, fed 2, is asked the whole demand and makes 2; the second, fed 5,
    is asked only the 1 left, so it draws 1 and the consumer receives 3."""

    def rule(rule_set: str, flow: str, cascaded: bool) -> list:
        produces, cascade = ([], ["X"]) if cascaded else (["X"], [])
        return [
            mu("continuous_flow_in", name=flow),
            mu(
                "rule_set",
                name=rule_set,
                active="go",
                idle="none",
                consumes=[flow],
                produces=produces,
                cascaded=cascade,
                always_on=True,
            ),
            mu(
                "rule_consumes",
                rule_set=rule_set,
                active="go",
                flow=flow,
                rate=1.0,
                always_on=True,
            ),
            mu(
                "rule_produces",
                rule_set=rule_set,
                active="go",
                flow="X",
                rate=1.0,
                always_on=True,
                shared=True,
            ),
        ]

    uses = rule("first", "W1", False) + rule("second", "W2", True)
    uses += [
        mu("rule_cascade", rule_set="second", flow="X", before=["first"]),
        mu("shared_output", flow="X", producers=["first", "second"]),
        mu("continuous_flow_out", name="X", available="produced"),
    ]
    types = [
        source("Source1", "W1", 2.0),
        source("Source2", "W2", 5.0),
        {"name": "Vent", "uses": uses},
        sink("Sink", "X", 3.0),
    ]
    system = {
        "name": "cascade",
        "instances": [
            {"name": "S1", "type": "Source1"},
            {"name": "S2", "type": "Source2"},
            {"name": "V", "type": "Vent"},
            {"name": "K", "type": "Sink"},
        ],
        "connections": [
            {"from": "S1.W1_out", "to": "V.W1_in"},
            {"from": "S2.W2_out", "to": "V.W2_in"},
            {"from": "V.X_out", "to": "K.X_in"},
        ],
        "indicators": [
            attribute("exhaust", "K", "X_fed_in"),
            attribute("second_draw", "V", "W2_demand_in"),
        ],
    }
    result = run_plant(types, system, 2.0)
    assert {v for _, v in result.indicators["exhaust"]} == {3.0}
    assert {v for _, v in result.indicators["second_draw"]} == {1.0}


# --- pooled serving and mixture groups -----------------------------------------


def held(flow: str, content: float, available: str, **pooled) -> list:
    """One flow held by the room of 100, served out of the pooled draw."""
    stock = f"room_stock_{flow}"
    return [
        mu("continuous_flow_in", name=flow),
        mu(
            "volume_flow",
            volume="room",
            flow=flow,
            capacity=100.0,
            content_init=content,
        ),
        mu(
            "volume_stock",
            volume="room",
            flow=flow,
            capacity=100.0,
            initial="stocked",
        ),
        mu(
            "volume_outlet",
            volume="room",
            flow=flow,
            rate=50.0,
            empty_automaton=stock,
        ),
        mu("volume_pooled_flow", volume="room", flow=flow, **pooled),
        mu(
            "continuous_flow_out",
            name=flow,
            available=available,
            held=True,
            empty_automaton=stock,
        ),
    ]


ROOM_TOTAL = mu(
    "volume_total",
    volume="room",
    flows=["H2", "AIR"],
    capacity=100.0,
    initial="full",
    ratio_flows=["H2", "AIR"],
)


def series(result, name: str) -> list[float]:
    return [value for _, value in result.samples[name]]


def test_the_excess_is_shared_in_proportion_to_the_raw_contents():
    """A full room of 1 hydrogen in 99 of air, hydrogen asked 2 and air 3.
    Nothing transits it, so the excess is the whole request, 5: hydrogen
    leaves at 5 h/(h+a), air at its request of 3 (its share, 5 a/(h+a),
    stays above it), and both run out together."""
    room = [ROOM_TOTAL, *held("H2", 1.0, "pooled"), *held("AIR", 99.0, "pooled")]
    room.append(mu("volume_pooled", volume="room", flows=["H2", "AIR"]))
    types = [
        {"name": "Room", "uses": room},
        sink("SinkH2", "H2", 2.0),
        sink("SinkAIR", "AIR", 3.0),
    ]
    system = {
        "name": "mixed",
        "instances": [
            {"name": "R", "type": "Room"},
            {"name": "CH", "type": "SinkH2"},
            {"name": "CA", "type": "SinkAIR"},
        ],
        "connections": [
            {"from": "R.H2_out", "to": "CH.H2_in"},
            {"from": "R.AIR_out", "to": "CA.AIR_in"},
        ],
        "indicators": [
            attribute("h", "R", "room_content_H2"),
            attribute("a", "R", "room_content_AIR"),
            attribute("served_h", "CH", "H2_fed_in"),
            attribute("served_a", "CA", "AIR_fed_in"),
        ],
    }
    instants = [1.0, 5.0, 10.0, 20.0, 30.0]
    result = run_plant(types, system, 30.0, samples=instants)
    h, a = series(result, "h"), series(result, "a")
    served_h, served_a = series(result, "served_h"), series(result, "served_a")
    assert len(h) == 5, h
    for i, t in enumerate(instants):
        assert abs(served_h[i] - 5.0 * h[i] / (h[i] + a[i])) < 1e-9, t
        assert abs(served_a[i] - 3.0) < 1e-9, t


def test_a_mixture_group_draws_its_rate_at_the_composition():
    """A mixture group drawing 5 of volume per unit of time out of a full
    room of 1 hydrogen in 99 of air that nothing feeds: each constituent
    leaves at 5 times its share of the content, so the shares stay put and
    the room loses exactly 5 per unit of time."""
    room = [
        ROOM_TOTAL,
        *held("H2", 1.0, "mixture", drawn=True),
        *held("AIR", 99.0, "mixture", drawn=True),
    ]
    fan = [
        mu("continuous_flow_in", name="H2"),
        mu("continuous_flow_in", name="AIR"),
        mu("mixture_in", name="extraction", flows=["H2", "AIR"], flow_rate=5.0),
    ]
    types = [{"name": "Room", "uses": room}, {"name": "Fan", "uses": fan}]
    system = {
        "name": "ventilated",
        "instances": [{"name": "R", "type": "Room"}, {"name": "F", "type": "Fan"}],
        "connections": [
            {"from": "R.H2_out", "to": "F.H2_in"},
            {"from": "R.AIR_out", "to": "F.AIR_in"},
        ],
        "indicators": [
            attribute("h", "R", "room_content_H2"),
            attribute("a", "R", "room_content_AIR"),
            attribute("out_h", "F", "H2_fed_in"),
            attribute("out_a", "F", "AIR_fed_in"),
        ],
    }
    instants = [1.0, 5.0, 10.0]
    result = run_plant(types, system, 10.0, samples=instants)
    h, a = series(result, "h"), series(result, "a")
    out_h, out_a = series(result, "out_h"), series(result, "out_a")
    for i, t in enumerate(instants):
        assert abs(h[i] + a[i] - (100.0 - 5.0 * t)) < 1e-9, t
        assert abs(h[i] / (h[i] + a[i]) - 0.01) < 1e-12, t
        assert abs(out_h[i] - 0.05) < 1e-12, t
        assert abs(out_a[i] - 4.95) < 1e-12, t


# --- a recirculation ring through a transmitting volume ------------------------


def ring_types(torn: list) -> list:
    """A room of 100 holding 90 of air with a through-path, a fan renewing
    the air (it draws 25, exhausts 25 and blows 25 back), an atmosphere
    asking for 50 of exhaust."""
    room = [
        mu(
            "volume_total",
            volume="room",
            flows=["AIR"],
            capacity=100.0,
            initial="partial",
        ),
        mu("continuous_flow_in", name="AIR"),
        mu(
            "volume_flow",
            volume="room",
            flow="AIR",
            capacity=100.0,
            content_init=90.0,
            fill_unbounded=True,
            transmits=True,
        ),
        mu(
            "volume_outlet",
            volume="room",
            flow="AIR",
            rate=0.0,
            empty_automaton="room_bounds",
            transmits=True,
        ),
        mu("continuous_flow_out", name="AIR", held=True, empty_automaton="room_bounds"),
    ]
    renewal = {"rule_set": "renewal", "active": "go", "always_on": True}
    fan = [
        mu("continuous_flow_in", name="AIR"),
        mu(
            "rule_set",
            name="renewal",
            active="go",
            idle="none",
            consumes=["AIR"],
            produces=["exhaust", "AIR"],
            always_on=True,
            torn=torn,
        ),
        mu("rule_consumes", flow="AIR", rate=25.0, **renewal),
        mu("rule_produces", flow="exhaust", rate=25.0, **renewal),
        mu("rule_produces", flow="AIR", rate=25.0, **renewal),
        mu("continuous_flow_out", name="exhaust", available="produced"),
        mu("continuous_flow_out", name="AIR", available="produced"),
    ]
    return [
        {"name": "Room", "uses": room},
        {"name": "Fan", "uses": fan},
        sink("Atmosphere", "exhaust", 50.0),
    ]


RING = {
    "name": "ring",
    "instances": [
        {"name": "ROOM", "type": "Room"},
        {"name": "FAN", "type": "Fan"},
        {"name": "SKY", "type": "Atmosphere"},
    ],
    "connections": [
        {"from": "ROOM.AIR_out", "to": "FAN.AIR_in"},
        {"from": "FAN.AIR_out", "to": "ROOM.AIR_in"},
        {"from": "FAN.exhaust_out", "to": "SKY.exhaust_in"},
    ],
}


def test_an_untorn_ring_is_refused_naming_its_instances_and_the_parameter():
    with pytest.raises(pyraichu.ModelError) as refused:
        expand(ring_types([]), RING)
    message = str(refused.value)
    for name in ("`ROOM`", "`FAN`", "`FAN.renewal`"):
        assert name in message, name
    # The engine names the parameter, and no longer the library's fragment.
    assert "in the `torn` parameter of the rule set" in message
    # The atmosphere only reads the ring's exhaust.
    assert "`SKY`" not in message


def test_a_torn_ring_expands_and_runs():
    run_plant(ring_types(["AIR"]), RING, 10.0)
