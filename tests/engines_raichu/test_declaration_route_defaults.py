"""A declaration leaves out what it does not say, and both translators read
the same thing into the gap.

Since 6.13.0 ``muscadet.System`` is a declaration: its document holds the keys
the modeller wrote and no other. The read-back of a live system, which the
RAICHU translator was written against, wrote every key, at its default too.
Two readings of the terse document parted from the reference there, and are
pinned here on RAICHU, against a closed form and against what the library
classes say they do, then on both engines, each declaration run on the
reference and on RAICHU. The second half needs PyCATSHOO and skips without
it, so the module still runs under ``--no-engine``.

- **A capacity that leaves ``transmits`` out has a through-path.** The
  reference reads the absent key as ``True`` (its ``Capacity`` model, and
  ``muscadet.declare`` says the key carries that default). The translator read
  ``False``, the default of its own authoring method: a ventilated room
  extracted nothing and filled at the supply rate.
- **A guard is written in muscadet's guard grammar.** ``NAME``, ``not NAME``
  and ``NAME <op> NUMBER``, joined by ``and``, are strings a rule carries
  (``muscadet.rules.parse_guard_expression``). The translator read a bare
  name alone and refused the idle rule of every controlled source of the
  standard library (``cond="not fill"``).
"""

import copy
import json

import pytest

import muscadet
import muscadet.kb.continuous  # noqa: F401  (registers the library classes)
from muscadet.engines.raichu import declare

pytest.importorskip("pyraichu")

SCHEDULE = [0.5, 1.0, 2.0, 4.0]

#: The room: 90 of air, fed 50 of air and 2 of hydrogen, extracted at 50 of
#: the mixture.
V = 90.0
Q = 50.0
QH2 = 2.0


def air_in_the_room(t: float) -> float:
    """Closed form of the air held by the room.

    The total grows at the hydrogen rate, ``N = V + QH2 t``, and the air obeys
    ``A' = Q - Q A / N``, a linear equation whose integrating factor is
    ``N ** (Q / QH2)``.
    """
    total = V + QH2 * t
    plateau = Q / (Q + QH2)
    return plateau * total + (V - plateau * V) * (V / total) ** (Q / QH2)


class DrSupply(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_continuous_out(
            name=kwargs["flow"], var_fed_default=kwargs["rate"]
        )


class DrRoom(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        for flow in ("AIR", "H2"):
            self.add_flow_continuous_in(name=flow)
            self.add_flow_continuous_out(name=flow)
        # `transmits` is left out on purpose: that is the whole of the case.
        self.add_capacity(
            name="room",
            flows=["AIR", "H2"],
            side="out",
            capacity=1e5,
            content_init={"AIR": V},
            fill_rate="inf",
        )


class DrFan(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        for flow in ("AIR", "H2"):
            self.add_flow_continuous_in(name=flow)
        self.add_mixture_in(name="extraction", flows=["AIR", "H2"], flow_rate=Q)


class DrCommand(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow(dict(cls="FlowOut", name="fill", var_prod_default=kwargs["on"]))


def as_stored(system) -> dict:
    """The document of ``system``, through strict JSON as a store writes it."""
    return json.loads(json.dumps(system.declaration(), allow_nan=False))


def ventilated_room() -> dict:
    system = muscadet.System(name="DrVentilatedRoom")
    system.add_component(name="S_AIR", cls="DrSupply", flow="AIR", rate=Q)
    system.add_component(name="S_H2", cls="DrSupply", flow="H2", rate=QH2)
    system.add_component(name="ROOM", cls="DrRoom")
    system.add_component(name="FAN", cls="DrFan")
    for flow in ("AIR", "H2"):
        system.connect_flow(source=f"S_{flow}", target="ROOM", flow_name=flow)
        system.connect_flow(source="ROOM", target="FAN", flow_name=flow)
    system.add_indicator_var(
        component="^ROOM$", var="^room_qty_AIR$", stats=["mean"]
    )
    return as_stored(system)


AIR = "ROOM_room_qty_AIR"


def controlled_source(on: bool) -> dict:
    """A library source gated on ``fill``, whose idle rule is ``not fill``."""
    system = muscadet.System(name="DrControlledSource")
    system.add_component(name="CMD", cls="DrCommand", on=on)
    system.add_component(
        name="SRC", cls="SourceContinuous", flow="q", rate=7.0, control="fill"
    )
    system.add_component(name="SNK", cls="ConsumerContinuous", flow="q", demand=5.0)
    system.connect_flow(source="CMD", target="SRC", flow_name="fill")
    system.connect_flow(source="SRC", target="SNK", flow_name="q")
    system.add_indicator_var(component="^SNK$", var="^q_fed_in$", stats=["mean"])
    return as_stored(system)


DELIVERED = "SNK_q_fed_in"


def on_raichu(document: dict, indicator: str) -> list:
    result = muscadet.simulate_declaration_on(
        "raichu", document, {"nb_runs": 1, "schedule": list(SCHEDULE), "seed": 1}
    )
    return list(result.indicators[indicator].mean)


def room_capacity(document: dict) -> dict:
    (capacity,) = document["components"]["ROOM"]["capacities"]
    return capacity


# --- a capacity that leaves `transmits` out ---------------------------------


def test_the_declaration_leaves_transmits_out():
    """The premise: were the key written, this module would pin nothing."""
    assert "transmits" not in room_capacity(ventilated_room())


def test_a_capacity_without_transmits_has_a_through_path():
    air = on_raichu(ventilated_room(), AIR)
    assert air == pytest.approx([air_in_the_room(t) for t in SCHEDULE], rel=1e-4)


@pytest.mark.parametrize("fill_rate", ["inf", None])
def test_the_absent_key_reads_as_the_key_written_true(fill_rate):
    terse = ventilated_room()
    room_capacity(terse)["fill_rate"] = fill_rate
    written = copy.deepcopy(terse)
    room_capacity(written)["transmits"] = True
    assert on_raichu(terse, AIR) == on_raichu(written, AIR)


def test_a_capacity_declared_a_pure_store_stays_one():
    """The default moved, the key did not: ``False`` still shuts the path."""
    store = ventilated_room()
    room_capacity(store)["transmits"] = False
    air = on_raichu(store, AIR)
    assert air == pytest.approx([V + Q * t for t in SCHEDULE], rel=1e-9)


TANK_ENTRY = {"name": "tank", "flow": "q", "capacity": 10.0}


def test_the_declaration_reader_supplies_the_default():
    _method, keywords = declare.entry_call(
        "capacities", TANK_ENTRY, where="TANK", declared=True
    )
    assert keywords["transmits"] is True


def test_the_authoring_layer_and_its_plugin_documents_keep_their_own():
    """The default moved for a muscadet declaration and for nothing else: a
    model written against the authoring layer, in Python or as a plugin
    section, reads as it always did."""
    import inspect

    from muscadet.engines.raichu.model import ObjFlow

    signature = inspect.signature(ObjFlow.add_capacity)
    assert signature.parameters["transmits"].default is False

    _method, keywords = declare.entry_call("capacities", TANK_ENTRY, where="TANK")
    assert "transmits" not in keywords


def test_transmits_is_the_one_default_the_declaration_reader_fills_in():
    """What the reader reads into a terse capacity is what muscadet's
    packaging layer records as the default of that key, and no other key of
    a capacity is defaulted differently by the two layers."""
    from muscadet.package_declaration import DECLARATION_DEFAULTS

    _method, keywords = declare.entry_call(
        "capacities", TANK_ENTRY, where="TANK", declared=True
    )
    filled = {key: value for key, value in keywords.items() if key not in TANK_ENTRY}
    assert filled == {"transmits": DECLARATION_DEFAULTS["Capacity"]["transmits"]}


# --- a guard written as a string --------------------------------------------


def test_the_library_source_writes_its_idle_rule_as_a_negated_name():
    """The premise again: the document carries the string, not a mapping."""
    (rule_set,) = controlled_source(True)["components"]["SRC"]["rules"]
    assert [rule["cond"] for rule in rule_set["rules"]] == ["fill", "not fill"]


@pytest.mark.parametrize("on, delivered", [(True, 5.0), (False, 0.0)])
def test_a_controlled_source_runs_from_its_declaration(on, delivered):
    assert on_raichu(controlled_source(on), DELIVERED) == pytest.approx(
        [delivered] * len(SCHEDULE)
    )


def guarded(cond) -> dict:
    """A machine whose one rule is guarded by ``cond``, as a component document."""
    from muscadet.engines.raichu.model import ObjFlow

    machine = ObjFlow("M")
    machine.add_flow_in("go")
    machine.add_flow_in("stop")
    machine.add_flow_continuous_in("level")
    machine.add_flow_continuous_out("q")
    machine.add_rule_set(
        "r", rules=[{"cond": cond, "prod": {"q": 1.0}}, {"prod": {"q": 0.0}}]
    )
    (rule_set,) = machine.rule_sets
    return [
        (operand.name, operand.negate, operand.op, operand.value)
        for operand in rule_set.rules[0].cond
    ]


@pytest.mark.parametrize(
    "written, read",
    [
        ("go", [("go", False, None, None)]),
        ("not go", [("go", True, None, None)]),
        ("!go", [("go", True, None, None)]),
        ("level > 3", [("level", False, ">", 3.0)]),
        (
            "go and not stop and level <= 2.5",
            [
                ("go", False, None, None),
                ("stop", True, None, None),
                ("level", False, "<=", 2.5),
            ],
        ),
        (
            ["go", "not stop"],
            [("go", False, None, None), ("stop", True, None, None)],
        ),
        (
            ["go and not stop", {"name": "level", "op": ">", "value": 3}],
            [
                ("go", False, None, None),
                ("stop", True, None, None),
                ("level", False, ">", 3),
            ],
        ),
    ],
)
def test_a_guard_string_reads_as_muscadet_reads_it(written, read):
    assert guarded(written) == read


@pytest.mark.parametrize("written", ["not go", "level > 3", "go and not stop"])
def test_a_guard_string_reads_as_its_mapping_form(written):
    """One grammar: the string is the operands muscadet's own parser makes of
    it, so the two spellings of one guard cannot drift apart."""
    from muscadet.rules import parse_guard_expression

    assert guarded(written) == guarded(parse_guard_expression(written))


@pytest.mark.parametrize("written", ["go or stop", "(go)", "level > high", "not level > 3"])
def test_a_string_outside_the_grammar_is_refused_by_the_grammar(written):
    with pytest.raises(ValueError, match="Bad guard expression"):
        guarded(written)


# --- the two engines, on one declaration -------------------------------------


def on_reference(document: dict, indicator: str) -> list:
    pytest.importorskip("Pycatshoo")
    from muscadet.engines.pycatshoo.system import build_system, drop_system

    live = build_system(document)
    try:
        live.simulate({"nb_runs": 1, "schedule": list(SCHEDULE), "seed": 1})
        table = live.indicators[indicator].values
        return table[table["stat"] == "mean"]["values"].to_list()
    finally:
        drop_system(live)


def test_the_reference_reads_the_absent_key_as_a_through_path():
    """The reference is what the default is taken from, so it is held to the
    closed form too: single precision, hence the tolerance."""
    air = on_reference(ventilated_room(), AIR)
    assert air == pytest.approx([air_in_the_room(t) for t in SCHEDULE], rel=1e-4)


def test_the_two_engines_agree_on_the_ventilated_room():
    document = ventilated_room()
    assert on_raichu(document, AIR) == pytest.approx(
        on_reference(document, AIR), rel=1e-4
    )


@pytest.mark.parametrize("on", [True, False])
def test_the_two_engines_agree_on_the_controlled_source(on):
    document = controlled_source(on)
    assert on_raichu(document, DELIVERED) == pytest.approx(
        on_reference(document, DELIVERED), abs=1e-6
    )


def test_the_reference_model_defaults_what_the_reader_fills_in():
    """The default is the reference's own field default, read off its model
    rather than copied: were it to move, this is what says so."""
    pytest.importorskip("Pycatshoo")
    from muscadet.engines.pycatshoo.capacity import Capacity

    (vocabulary,) = [
        vocabulary
        for section, (_method, vocabulary) in declare.PLAIN_SECTIONS.items()
        if section == "capacities"
    ]
    assert vocabulary.defaults == {
        key: Capacity.model_fields[key].default for key in vocabulary.defaults
    }
    # And no other key of the reference model is defaulted apart by the
    # authoring method the reader calls.
    import inspect

    from muscadet.engines.raichu.model import ObjFlow

    parameters = inspect.signature(ObjFlow.add_capacity).parameters
    unbounded = float("inf")
    apart = {}
    for key, field in Capacity.model_fields.items():
        if key not in parameters or key in ("name", "flows", "capacity", "side"):
            continue
        theirs = field.get_default(call_default_factory=True)
        ours = parameters[key].default
        # `None` is how this layer spells "left out": an unbounded ceiling,
        # an empty mapping or list, the reference's own inner mode.
        same = (
            ours == theirs
            or (ours is None and theirs in ({}, [], unbounded, "or"))
        )
        if not same:
            apart[key] = (ours, theirs)
    assert set(apart) == set(vocabulary.defaults), apart


def test_delete():
    try:
        import Pycatshoo  # noqa: F401
    except ImportError:
        return
    import cod3s

    cod3s.terminate_session()
