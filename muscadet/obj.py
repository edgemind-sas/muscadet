"""The flow component, as a declaration.

``muscadet.ObjFlow`` describes a component: the flows it carries, its
capacities, its measurement channels, its rules, its transfers, its mixture
groups, and the automata and failure modes declared on it. It builds nothing
and loads no engine. ``system.add_component(cls="ItsName")`` writes the
document of the class and hands it to the engine, which builds the live
component (:mod:`muscadet.engines.pycatshoo.flow_component`).

A class of a model derives ``ObjFlow`` and writes its declaration in
``add_flows``, exactly as it always did::

    class Pump(muscadet.ObjFlow):
        def add_flows(self, **kwargs):
            super().add_flows(**kwargs)
            self.add_flow_in(name="power")
            self.add_flow_out(name="water", var_prod_cond=["power"])

    system.add_component(name="P1", cls="Pump")

Every ``add_*`` method records one entry of the document, in the order the
class calls them. What is declared once the flows are set (an automaton, a
failure mode, a derating) is written in ``set_flows``, after
``super().set_flows(**kwargs)``.

Such a class declares; it cannot change how a component behaves. A class that
does (an equation method of its own, an override of the evaluation) derives
from the live class of the engine translator, and one written on this class is
refused where it is defined: the engine would build a plain component and drop
what the class added, in silence.
"""

from .common import copy_declaration

#: The declaration kind of a flow component, as :mod:`muscadet.declare` reads it.
KIND = "flow"

#: The class name a flow component declaration carries.
CLS = "ObjFlow"

#: The flow classes a ``flows`` entry may name on the input side. Every other
#: one is an output.
INPUT_FLOW_CLASSES = frozenset({"FlowIn", "FlowDiscreteIn", "FlowContinuousIn"})

#: The flow class each ``add_flow_*`` method declares.
FLOW_METHODS = {
    "add_flow_in": "FlowIn",
    "add_flow_out": "FlowOut",
    "add_flow_out_tempo": "FlowOutTempo",
    "add_flow_out_on_trigger": "FlowOutOnTrigger",
    "add_flow_continuous_in": "FlowContinuousIn",
    "add_flow_continuous_out": "FlowContinuousOut",
}

#: The sections written before the flows are set, in document order.
SECTIONS = (
    "measurements_in",
    "flows",
    "capacities",
    "measurements_out",
    "rules",
    "transfers",
    "mixtures",
)

#: The sections written once the flows are set, in document order.
POST_SECTIONS = ("deratings", "automata", "failure_modes")

#: The members of the live flow component a class of a model cannot define:
#: the engine builds a plain component and would never call them. Kept equal
#: to the live class by ``tests/engines_pycatshoo/test_flow_component.py``.
LIVE_ONLY_MEMBERS = frozenset(
    {
        "_resolve_command",
        "_resolve_rule_flow",
        "_resolve_transfer_flow",
        "add_automaton_flow",
        "allocate_derating",
        "allocate_output",
        "apply_capability",
        "apply_consumption",
        "apply_demand",
        "apply_prod_cond",
        "apply_production",
        "capacities_in",
        "capacities_out",
        "check_input_profiles",
        "check_mixture_flows",
        "check_publication_before_prerun",
        "class_name_bkd",
        "compile_rule_mode",
        "component_spec",
        "compute_capability",
        "compute_capacities",
        "compute_demand",
        "compute_effects_tuples",
        "compute_measurements",
        "compute_production",
        "continuous_endpoint_names",
        "continuous_flow_is_connected",
        "current_time",
        "deliver_output",
        "derating_vars_of",
        "draw_from_capacity",
        "evaluate_capability",
        "evaluate_demand",
        "evaluate_production",
        "evaluation_time",
        "fill_input_capacities",
        "flows_continuous_in",
        "flows_continuous_out",
        "forget_sink_input_flows",
        "freeze_continuous_flows",
        "get_active_rule",
        "get_capacity_of_flow",
        "get_demand_scale",
        "get_identity_transfer_flows",
        "get_input_available",
        "get_input_capability",
        "get_input_delivered",
        "get_input_required_demand",
        "get_input_transferred",
        "get_output_consumer_demand",
        "get_output_demand",
        "get_output_request",
        "get_production_factor",
        "get_supply_scale",
        "get_transferable_flows",
        "get_uptake_factor",
        "input_profile_refusal",
        "is_connected_to",
        "match_continuous_outputs",
        "needs_measurement_equation",
        "output_capability",
        "output_capacity_claims_demand",
        "output_carries_demand",
        "output_constrains_demand",
        "output_production_factor",
        "pat_to_var_value_list",
        "postprocess_flow_specs",
        "prepare_flow_out_params",
        "publish_transfers",
        "recorded_demand_scale",
        "refresh_continuous_inputs",
        "register_capacity",
        "register_measurement_equation",
        "release_deratings",
        "release_input_surplus",
        "release_output",
        "release_unused_supply",
        "repr__class_name_fmt",
        "resolve_capacity",
        "resolve_mode_effects",
        "resolve_rule_set",
        "resolve_run_cond",
        "resolve_serve_cond",
        "seed_published_measurements",
        "sink_input_flows",
        "str__flows_in_header_fmt",
        "str__flows_out_header_fmt",
        "transfer_named_flows",
    }
)


class Recorded(dict):
    """One entry a class of a model declared, as the document carries it.

    A plain mapping to every reader. It remembers two things a document has
    no place for, so that the engine builds a class of a model exactly as it
    did when that class was live: the ``door`` the entry was declared through
    (a keyword door such as ``add_flow_out`` hands its arguments over as they
    are, where the mapping door normalises a copy of them), and the ``order``
    it was declared in. A copy of the document loses both and is built as any
    document is.
    """

    door = None
    order = 0


class ObjFlow:
    """A flow component: what it carries, written as a declaration.

    Parameters
    ----------
    name : str
        Component name.
    label, description, metadata
        As on every component.
    create_default_out_automata : bool, optional
        Whether each discrete output gets its default ok/nok automaton.
    partial_init : bool, optional
        Skip the call to ``add_flows`` and ``set_flows``: the caller declares
        through the ``add_*`` methods itself.
    **kwargs
        The declaration keys of the class, handed to ``add_flows`` and to
        ``set_flows``.
    """

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        behaviour = sorted(set(vars(cls)) & LIVE_ONLY_MEMBERS)
        if behaviour:
            raise TypeError(
                f"{cls.__name__} derives from muscadet.ObjFlow, which is a "
                f"declaration, and defines {', '.join(behaviour)}. A class of "
                "a model writes what the component carries in add_flows, and "
                "what is declared once the flows are set in set_flows: the "
                "engine builds the component and would never call the rest. "
                "A class that changes how a component behaves derives from "
                "the live class of the engine translator "
                "(muscadet.engines.pycatshoo.flow_component.ObjFlow)."
            )

    def __init__(
        self,
        name,
        label=None,
        description=None,
        partial_init=False,
        create_default_out_automata=False,
        metadata=None,
        **kwargs,
    ):
        self._name = name
        self.label = label
        self.description = description
        self.metadata = copy_declaration(metadata or {})
        self.has_default_out_automata = bool(create_default_out_automata)
        self._sections = {section: [] for section in SECTIONS + POST_SECTIONS}
        self._recorded = 0

        if not partial_init:
            kwargs.update(metadata=self.metadata)
            self.add_flows(**kwargs)
            self.set_flows(**kwargs)

    def __getattr__(self, attribute):
        # Reached only for a name this class does not carry: a model class
        # reading the live component (a variable, an automaton, the system).
        raise AttributeError(
            f"{type(self).__name__} is a declaration (muscadet.ObjFlow) and "
            f"has no {attribute!r}: it describes a component and holds no "
            "engine object. A class that reads or drives the live component "
            "derives from the live class of the engine translator "
            "(muscadet.engines.pycatshoo.flow_component.ObjFlow)."
        )

    # ------------------------------------------------------------------
    # What a class of a model may read while it declares
    # ------------------------------------------------------------------

    def name(self):
        """The component name, as the live component answers it."""
        return self._name

    def basename(self):
        """The component name, as the live component answers it."""
        return self._name

    def _flows(self, inputs):
        return {
            entry.get("name"): entry
            for entry in self._sections["flows"]
            if (entry.get("cls") in INPUT_FLOW_CLASSES) == inputs
        }

    @property
    def flows_in(self):
        """The input flows declared so far, by name."""
        return self._flows(True)

    @property
    def flows_out(self):
        """The output flows declared so far, by name."""
        return self._flows(False)

    def _named(self, section):
        return {entry.get("name"): entry for entry in self._sections[section]}

    @property
    def capacities(self):
        """The capacities declared so far, by name."""
        return self._named("capacities")

    @property
    def measurements_in(self):
        """The measurement channels imported so far, by name."""
        return self._named("measurements_in")

    @property
    def measurements_out(self):
        """The measurement channels published so far, by name."""
        return self._named("measurements_out")

    @property
    def rule_sets(self):
        """The rule sets declared so far, by name."""
        return self._named("rules")

    @property
    def transfers(self):
        """The transfer pairs declared so far, by name."""
        return self._named("transfers")

    @property
    def mixtures(self):
        """The mixture groups declared so far, by name."""
        return self._named("mixtures")

    # ------------------------------------------------------------------
    # The two hooks a class of a model writes
    # ------------------------------------------------------------------

    def add_flows(self, **kwargs):
        """Declare what the component carries. A class of a model overrides it."""

    def set_flows(self, **kwargs):
        """Declare what needs the flows set. A class of a model may extend it."""

    # ------------------------------------------------------------------
    # Declarations
    # ------------------------------------------------------------------

    def _record(self, section, entry, door=None):
        bound = _bound_to(self, entry)
        if bound:
            raise TypeError(
                f"{type(self).__name__} declares {bound} as a method of its "
                "own. It is a declaration (muscadet.ObjFlow): the engine "
                "builds another object, which that method would never see. A "
                "class that hands the component one of its methods derives "
                "from the live class of the engine translator "
                "(muscadet.engines.pycatshoo.flow_component.ObjFlow)."
            )
        recorded = Recorded(entry)
        recorded.door = door
        recorded.order = self._recorded
        self._recorded += 1
        self._sections[section].append(recorded)

    def add_flow(self, flow_specs, door=None):
        """Declare one flow from its mapping, ``cls`` naming its class."""
        if "cls" not in flow_specs:
            raise ValueError(
                "Please add provide a cls attribute to indicate the class of the flow to be added"
            )
        entry = dict(flow_specs)
        inputs = entry["cls"] in INPUT_FLOW_CLASSES
        if entry.get("name") in self._flows(inputs):
            side = "Input" if inputs else "Output"
            raise ValueError(f"{side} flow {entry.get('name')} already exists")
        self._record("flows", entry, door=door)

    def add_flow_in(self, **params):
        """Declare a discrete input flow."""
        self.add_flow(dict(params, cls=FLOW_METHODS["add_flow_in"]), door="add_flow_in")

    def add_flow_out(self, **params):
        """Declare a discrete output flow."""
        self.add_flow(
            dict(params, cls=FLOW_METHODS["add_flow_out"]), door="add_flow_out"
        )

    def add_flow_out_tempo(self, **params):
        """Declare a timed discrete output flow."""
        self.add_flow(
            dict(params, cls=FLOW_METHODS["add_flow_out_tempo"]),
            door="add_flow_out_tempo",
        )

    def add_flow_out_on_trigger(self, **params):
        """Declare a discrete output flow raised by a trigger."""
        self.add_flow(
            dict(params, cls=FLOW_METHODS["add_flow_out_on_trigger"]),
            door="add_flow_out_on_trigger",
        )

    def add_flow_continuous_in(self, **params):
        """Declare a continuous input flow."""
        self.add_flow(
            dict(params, cls=FLOW_METHODS["add_flow_continuous_in"]),
            door="add_flow_continuous_in",
        )

    def add_flow_continuous_out(self, **params):
        """Declare a continuous output flow."""
        self.add_flow(
            dict(params, cls=FLOW_METHODS["add_flow_continuous_out"]),
            door="add_flow_continuous_out",
        )

    def add_capacity(
        self,
        name,
        flow=None,
        flows=None,
        capacity=None,
        side=None,
        content_init=None,
        **params,
    ):
        """Declare a capacity."""
        self._record(
            "capacities",
            _entry(
                params,
                name=name,
                flow=flow,
                flows=flows,
                capacity=capacity,
                side=side,
                content_init=content_init,
            ),
        )

    def add_mixture_in(self, name, flows=None, flow_rate=None, **params):
        """Declare a mixture group."""
        self._record(
            "mixtures", _entry(params, name=name, flows=flows, flow_rate=flow_rate)
        )

    def add_measurement_in(self, name, **params):
        """Declare an imported measurement channel."""
        self._record("measurements_in", _entry(params, name=name))

    def add_measurement_out(self, name, **params):
        """Declare a published measurement channel."""
        self._record("measurements_out", _entry(params, name=name))

    def add_transfer(self, name, flows=None, equation=None):
        """Declare a transfer pair."""
        self._record("transfers", _entry({}, name=name, flows=flows, equation=equation))

    def add_rules(self, name, rules=None, **params):
        """Declare a rule set."""
        self._record("rules", _entry(params, name=name, rules=rules))

    # What is declared once the flows are set.

    def add_derating(self, mode_name, flow_name):
        """Declare the derating of an output by a mode declared outside."""
        self._record("deratings", {"mode": mode_name, "flow": flow_name})

    def add_atm2states(self, name, *args, **params):
        """Declare a two-state automaton."""
        self._record(
            "automata", _positional("add_atm2states", _ATM2STATES, name, args, params)
        )

    def add_exp_failure_mode(self, name, *args, **params):
        """Declare a failure mode with exponential laws."""
        entry = _positional(
            "add_exp_failure_mode", _EXP_FAILURE_MODE, name, args, params
        )
        self._record("failure_modes", dict(entry, cls="exp"))

    def add_delay_failure_mode(self, name, *args, **params):
        """Declare a failure mode with fixed delays."""
        entry = _positional(
            "add_delay_failure_mode", _DELAY_FAILURE_MODE, name, args, params
        )
        self._record("failure_modes", dict(entry, cls="delay"))

    # ------------------------------------------------------------------
    # The document
    # ------------------------------------------------------------------

    def declaration(self):
        """The component as a declaration, for :func:`muscadet.engines.pycatshoo.document.build_component`."""
        spec = {"name": self._name, "cls": CLS}
        if type(self) is not ObjFlow:
            spec["source_cls"] = type(self).__name__
        for section in SECTIONS + POST_SECTIONS:
            if self._sections[section]:
                spec[section] = list(self._sections[section])
        if self.label is not None:
            spec["label"] = self.label
        if self.description is not None:
            spec["description"] = self.description
        if self.metadata:
            spec["metadata"] = self.metadata
        if self.has_default_out_automata:
            spec["create_default_out_automata"] = True
        return spec


#: The positional parameters of the three declarations that take some, after
#: ``name``, in the order the live component takes them.
_ATM2STATES = (
    "st1",
    "st2",
    "init_st2",
    "cond_occ_12",
    "occ_law_12",
    "occ_interruptible_12",
    "effects_12",
    "cond_occ_21",
    "occ_law_21",
    "occ_interruptible_21",
    "effects_21",
    "derived",
)
_EXP_FAILURE_MODE = (
    "failure_state",
    "failure_cond",
    "failure_rate",
    "failure_effects",
    "failure_param_name",
    "repair_state",
    "repair_cond",
    "repair_rate",
    "repair_effects",
    "repair_param_name",
)
_DELAY_FAILURE_MODE = (
    "failure_state",
    "failure_cond",
    "failure_time",
    "failure_effects",
    "failure_param_name",
    "repair_state",
    "repair_cond",
    "repair_time",
    "repair_effects",
    "repair_param_name",
)


def _entry(params, **named):
    """One entry: the named arguments that were given, then the free ones."""
    entry = {key: value for key, value in named.items() if value is not None}
    entry.update(params)
    return entry


def _positional(method, names, name, args, params):
    """One entry of a declaration whose arguments may be given by position."""
    if len(args) > len(names):
        raise TypeError(
            f"{method}() takes at most {len(names) + 1} positional arguments "
            f"({len(args) + 1} given)"
        )
    entry = {"name": name}
    for key, value in zip(names, args):
        if key in params:
            raise TypeError(f"{method}() got multiple values for argument {key!r}")
        entry[key] = value
    unknown = sorted(set(params) - set(names))
    if unknown:
        raise TypeError(f"{method}() got an unexpected keyword argument {unknown[0]!r}")
    entry.update(params)
    return entry


def _bound_to(declaration, value, where=""):
    """Where ``value`` holds a method bound to ``declaration``, or ``""``."""
    if getattr(value, "__self__", None) is declaration and callable(value):
        return where or "a value"
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, (list, tuple, set)):
        items = ((None, item) for item in value)
    else:
        return ""
    for key, item in items:
        found = _bound_to(declaration, item, where if key is None else str(key))
        if found:
            return found
    return ""
