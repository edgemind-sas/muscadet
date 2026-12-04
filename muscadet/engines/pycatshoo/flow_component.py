"""
Muscadet Object Flow Module

This module provides the core classes for modeling components in stochastic flow
systems, discrete and continuous alike. It defines the fundamental building
blocks for creating complex system models with flows, transformation rules,
capacities, automata and failure modes.

A component declares two families of flow, and may carry both at once:

- **discrete** flows, boolean signals combined by ``and`` / ``or`` logic and
  gated by a production condition;
- **continuous** flows, real-valued rates that the PDMP solver integrates.

What a component does with its continuous flows is declared on the component
itself, in three independent layers (KD14): **rules** transform inputs into
outputs at a scale set by the scarcest of them, **capacities** buffer a flow
upstream or downstream of those rules, and **measurement links** let another
component read a capacity's level without exchanging any quantity. A component
declaring no rule at all transfers each continuous input to the output of the
same name (R31).

What this module carries is the DECLARATION of all that, and the component
class it hangs on. Two blocks that behave like standalone algorithms over a
component live in modules of their own, as functions, and are bound here as
methods of the same names -- so ``comp.compute_demand()``,
``comp.add_derating(...)`` and every override point they carry are unchanged:

- ``muscadet.evaluation`` -- the two-sweep evaluation, demand upstream then
  production downstream;
- ``muscadet.derating`` -- what the failure modes bearing on a continuous
  output leave of its rate.

A failure mode declared as a component of its own -- several targets, a
common cause -- is a ``cod3s.ObjFM*`` (``ObjFMExp``, ``ObjFMDelay``,
``ObjFMInst``) or a ``cod3s.ObjMode2S``, naming its targets' variables by their
exact basename. muscadet's own ``ObjFailureMode*`` façades were removed in
6.0.0; :mod:`muscadet.engines.pycatshoo.mode_signals` publishes what such a mode reads and writes
for the loop analysis.

Main Classes
------------
ObjFlow : cod3s.PycComponent
    The primary component class for modeling flow-based systems. Supports
    discrete and continuous input/output flows, transformation rules,
    capacities, measurement links, automata and failure modes, with rich
    visualization capabilities.

FailureModeExp : cod3s.ObjCOD3S
    Pydantic model for exponential failure modes providing structured representation
    with validation, serialization, and colored visualization capabilities.

Key Features
------------
- Flow-based component modeling with input/output flows, discrete (boolean) and
  continuous (real-valued)
- Transformation rules with guards, selected through a watched mode automaton so
  a threshold is crossed exactly rather than at the following step (KD7, R12)
- Capacities: a volume held over one or more continuous flows, upstream or
  downstream of the rules, which buffers, throttles and fills (R7, R35, R36)
- Measurement links: a read-only export of a capacity's level, which carries no
  quantity and enters no allocation (R33)
- Two-sweep evaluation -- demand upstream, then production downstream -- ordered
  automatically from the connection graph, so no model ever writes an equation
  order down (R8, R30)
- Allocation policies splitting what an output delivers among its consumers,
  declared or overridden in Python (R16, R17)
- Derating: what the failure modes bearing on a continuous output leave of its
  rate, the minimum over their per-mode variables (R18, R20)
- Automata-based state management and transitions
- Multiple failure mode types (exponential, delay-based)
- Rich colored console output for debugging and visualization
- Pydantic integration for data validation and serialization
- Support for complex production conditions and flow logic
- Extensible architecture for custom component types

Usage Example
-------------
>>> import muscadet
>>> system = muscadet.engines.pycatshoo.System("MySystem")
>>>
>>> # Create a custom component
>>> class Pump(muscadet.ObjFlow):
...     def add_flows(self, **kwargs):
...         super().add_flows(**kwargs)
...         self.add_flow_in(name="power", logic="and")
...         self.add_flow_out(name="water", var_prod_default=True)
...
>>> # Add component to system
>>> system.add_component(name="pump1", cls=Pump)
>>>
>>> # Add failure mode
>>> system.add_component(
...     name="pump_failure",
...     cls="ObjFMExp",
...     fm_name="failure",
...     targets=["pump1"],
...     failure_param=[0.001],  # lambda
...     repair_param=[0.1],     # mu
...     failure_effects={"water_fed_available_out": False}
... )

Dependencies
------------
- Pycatshoo: Backend simulation engine
- cod3s: Component-Oriented Design for Stochastic System Simulation
- pydantic: Data validation and serialization
- colored: Terminal color output
- typing: Type hints support

Notes
-----
This module follows the project's coding conventions including:
- Snake_case for variables and functions
- CamelCase for classes
- Comprehensive docstrings with parameter descriptions
- Type hints for all public methods
- Colored output for enhanced user experience
"""

import copy
import itertools
import re
import typing
import warnings

import cod3s
import Pycatshoo as pyc
import pydantic
from colored import attr, fg

# The two standalone algorithms over a component, bound as methods of ObjFlow
# further down: the two-sweep evaluation and the derating engine. Imported as
# modules rather than by name so the binding block reads as what it is.
from . import capability, derating, evaluation
from .capacity import (
    Capacity,
    MeasurementIn,
    MeasurementOut,
    allocate_capacity_equation_order,
)
from muscadet.common import copy_declaration
from .flow import (
    FlowDiscreteIn,
    FlowDiscreteOut,
    FlowDiscreteOutOnTrigger,
    FlowDiscreteOutTempo,
    FlowIn,
    FlowOut,
    FlowOutOnTrigger,
    FlowOutTempo,
)
from .flow_continuous import (
    NOMINAL_RATE,
    FlowContinuous,
    FlowContinuousIn,
    FlowContinuousOut,
)
from .initial_state import RANK_EFFECT, register_initial_evaluation
from .mixture import MixtureIn
from muscadet.profile import ProfileEligibilityError, build_profile
from muscadet.rules import (
    Rule,
    RuleSet,
    normalise_boolean_operand,
    validate_operand_shape,
)
from .rule_mode import RuleMode
from .transfer import TransferPair, build_transfer

#: How the operand-pairing message names a comparison on the discrete
#: production-condition side. The rule-guard side says "a numeric operand"
#: (``muscadet.rules.GUARD_COMPARISON_KIND``); the rule itself is one
#: implementation, shared (R-5).
PROD_COND_COMPARISON_KIND = "a comparison against a continuous quantity"


def _filter_continuous(flows):
    """The continuous entries of a flow dict, in declaration order."""
    return {
        name: flow for name, flow in flows.items() if isinstance(flow, FlowContinuous)
    }


class ObjFlow(cod3s.PycComponent):
    """
    A class to represent a component in a discrete stochastic flow system.

    Attributes
    ----------
    name : str
        The name of the component.
    label : str, optional
        The label of the component.
    description : str, optional
        The description of the component.
    metadata : dict, optional
        Metadata associated with the component.

    Methods
    -------
    is_connected_to(target, flow):
        Checks if the component is connected to a target component via a specified flow.
    add_flows(**kwargs):
        Adds flows to the component. To be overloaded by subclasses.
    add_flow_in(**params):
        Adds an input flow to the component.
    add_flow_io(**params):
        Adds an input/output flow to the component.
    add_flow_out(**params):
        Adds an output flow to the component.
    add_flow_out_tempo(**params):
        Adds a temporized output flow to the component.
    add_flow_out_on_trigger(**params):
        Adds an output flow that is triggered by an input flow.
    add_flow_continuous_in(**params):
        Adds a continuous (real-valued) input flow to the component.
    add_flow_continuous_out(**params):
        Adds a continuous (real-valued) output flow to the component.
    add_rules(name, rules):
        Declares an ordered set of transformation rules on the component.
    add_capacity(name, flow/flows, capacity, side, content_init):
        Declares a volume held over one or more continuous flows.
    add_measurement_in(name):
        Declares the importing side of a capacity's measurement link.
    set_flows(**kwargs):
        Sets up the flows for the component.
    pat_to_var_value(*pat_value_list):
        Converts pattern-value pairs to variable-value pairs.
    add_automaton_flow(aut):
        Adds an automaton to the component.
    compute_effects_tuples(effects_str=None):
        Computes the effects tuples from a string.
    add_derating(mode_name, flow_name):
        Allocates and declares the derating variable of a mode outside the component.
    allocate_derating(mode_name, flow_name):
        Allocates the derating variable a mode owns on a continuous output.
    derating_vars_of(mode_name):
        Returns the derating variables a mode owns, keyed by basename.
    resolve_mode_effects(mode_name, effects):
        Resolves a mode's effects, rewriting deratings onto its own variables.
    add_atm2states(name, st1="absent", st2="present", init_st2=False, cond_occ_12=True, occ_law_12={"cls": "delay", "time": 0}, occ_interruptible_12=True, effects_12=[], cond_occ_21=True, occ_law_21={"cls": "delay", "time": 0}, occ_interruptible_21=True, effects_21=[]):
        Adds a two-state automaton to the component.
    add_exp_failure_mode(name, failure_cond=True, failure_rate=0, failure_effects=[], failure_param_name="lambda", repair_cond=True, repair_rate=0, repair_effects=[], repair_param_name="mu"):
        Adds an exponential failure mode to the component.
    add_delay_failure_mode(name, failure_cond=True, failure_time=0, failure_effects=[], failure_param_name="ttf", repair_cond=True, repair_time=0, repair_effects=[], repair_param_name="ttr"):
        Adds a delay failure mode to the component.
    """

    def __init__(
        self,
        name,
        label=None,
        description=None,
        partial_init=False,
        create_default_out_automata=False,
        metadata={},
        **kwargs,
    ):

        super().__init__(
            name, label=label, description=description, metadata=metadata, **kwargs
        )

        self.flows_in = {}
        self.flows_out = {}

        # Transformation rule sets, keyed by rule set name, in declaration
        # order. Declared with add_rules; consumed by the evaluation and the
        # guard-compilation layers.
        self.rule_sets = {}

        # Capacities, keyed by capacity name, in declaration order. Declared
        # with add_capacity, INDEPENDENTLY of the rules (KD14).
        self.capacities = {}

        # Transfer pairs, keyed by pair name, in declaration order. Declared
        # with add_transfer. The order is the order the sweeps spend the shared
        # per-input budget in, after the rule sets (KTD2).
        self.transfers = {}

        # The same capacities, keyed by (held flow name, side): the index
        # get_capacity_of_flow answers KTD13's counterparty substitution from.
        # Built by register_capacity, at declaration time.
        self._capacity_index = {}

        # Mixture groups this component draws, keyed by group name, in
        # declaration order (R51). Declared with add_mixture_in; bound to the
        # volume that composes for them at the pre-run step, by
        # muscadet.mixture.resolve_mixture_groups.
        self.mixtures = {}

        # Measurement links this component imports, keyed by channel name.
        self.measurements_in = {}

        # Measurement readings this component PUBLISHES, keyed by channel name
        # (R37). What lets an instrument sit between the level and whoever votes
        # on it -- redundancy is several instruments, not several observations.
        self.measurements_out = {}

        # What each two-state mode automaton READS and WRITES, keyed by mode
        # name: ``{"conditions": [variable basename], "effects": [basename]}``.
        # Recorded at declaration time by add_atm2states, because the condition
        # a transition is given is handed straight to the engine and is not
        # readable back from the automaton afterwards. Consumed by
        # ``muscadet.engines.pycatshoo.ordering``, which has to follow a threshold through the
        # memory that holds it -- a deadband is exactly a mode reading one
        # discrete output and clamping the availability of another.
        self.mode_signals = {}

        # The two-state automata and the failure modes this component was
        # DECLARED with, keyed by name and holding the arguments they were
        # declared with. Written by ``add_atm2states`` and by the two
        # ``add_*_failure_mode`` methods; the automata muscadet derives itself
        # -- a discrete output's default ok/nok pair, a sensor's deadband, the
        # pair a failure mode builds -- pass ``derived=True`` and stay out.
        # This is what ``muscadet.engines.pycatshoo.document.component_spec`` reads back: an
        # automaton cannot be reconstructed from ``automata_d``, whose entries
        # are built objects carrying no record of what asked for them, and
        # emitting a derived one beside the declaration that generates it would
        # build the automaton twice.
        self.declared_automata = {}
        self.declared_failure_modes = {}

        # The (mode, continuous output) pairs whose derating variable was
        # allocated through the public ``add_derating``, for a mode declared
        # OUTSIDE this component. Keyed by the pair, valued None: an ordered
        # set. What ``muscadet.engines.pycatshoo.document.component_spec`` writes into the
        # ``deratings`` section, since nothing else would recreate the
        # variable on a rebuild (#13). A mode declared ON the component
        # allocates through ``allocate_derating`` and stays out.
        self.declared_deratings = {}

        # The (mode, continuous output) pairs a mode declared ON this component
        # allocated while resolving its effects. Such a mode recreates its
        # variable when rebuilt, so a pair in both collections -- pre-allocated
        # by the platform importer, then reused by the mode -- is NOT written
        # into the declaration: the spec writes the difference.
        self.mode_owned_deratings = set()

        # True once ``compute_capacities`` was registered as a PDMP equation
        # method for this component: one registration covers every capacity.
        self._capacity_equation_registered = False

        # The same, for ``compute_measurements``: one registration covers every
        # published measurement that declares a source (R37). Written at the
        # PRE-RUN step (R45), by :meth:`register_measurement_equation`: the
        # integer comes from the signal graph, which does not exist while a
        # component is still being declared.
        self._measurement_equation_registered = False

        # And for the instant-0 seed of those same publications, which takes
        # its RANK from that same derivation. Kept apart from the flag above
        # because the seed is owed even by a component the equation gate skips
        # on a second engine system.
        self._measurement_seed_registered = False

        # Demand bounds read by the demand sweep, for the production sweep of
        # the SAME evaluation to reuse. Emptied at the head of compute_demand;
        # see get_output_request for why the two sweeps may share a reading.
        self._demand_bound = {}

        # The scale each rule set was sized at by the demand sweep, as
        # ``{rule set key: (rule, scale)}``, for the production sweep of the
        # SAME evaluation to cap itself by. Emptied at the head of
        # compute_demand and NOT at the end of the production sweep, so a
        # call made outside a solver step reads the last evaluation's answer
        # rather than an uncapped one; see recorded_demand_scale.
        self._demand_scale = {}

        # What each continuous output's production is scaled by -- its time
        # profile times what its failure modes left of it -- and the instant
        # the profiles are functions of. Both emptied at the head of
        # compute_production and filled on first read, so the draw and the
        # delivery of one evaluation are sized on ONE reading (R-13); see
        # muscadet.evaluation.get_production_factor.
        self._production_factor = {}
        self._evaluation_time = None

        self.params = {}
        self.has_default_out_automata = create_default_out_automata

        if partial_init:
            # In this cas you need to explicitly call add_flow and set_flows to
            # Create complete the object creation
            pass
        else:
            kwargs.update(metadata=metadata)

            self.add_flows(**kwargs)

            self.set_flows(**kwargs)

    @property
    def class_name_bkd(self):
        """The class a connection authorisation matches this component by.

        The class of the model that declared it, when a declaration class did:
        the engine builds every such component as a plain ``ObjFlow``, and an
        authorisation names the class the modeller wrote.
        """
        return getattr(self, "declared_source_cls", None) or type(self).__name__

    def repr__class_name_fmt(self) -> str:
        """Return the color formatting for class name. Can be overridden in subclasses."""
        return f"{attr('bold')}{fg('medium_orchid_1a')}"

    # def get_component_name_color(self) -> str:
    #     """Return the color formatting for component name. Can be overridden in subclasses."""
    #     return f"{fg('white')}"

    def str__flows_in_header_fmt(self) -> str:
        """Return the color formatting for 'Input Flows' label. Can be overridden in subclasses."""
        return f"{attr('bold')}{fg('orange_1')}"

    def str__flows_out_header_fmt(self) -> str:
        """Return the color formatting for 'Output Flows' label. Can be overridden in subclasses."""
        return f"{attr('bold')}{fg('steel_blue_1a')}"

    def __repr__(self) -> str:
        """Return a concise representation showing flow counts."""
        # Count flows by type for flows_in
        flows_in_counts = {}
        for flow in self.flows_in.values():
            flow_type = flow.__class__.__name__
            flows_in_counts[flow_type] = flows_in_counts.get(flow_type, 0) + 1

        # Count flows by type for flows_out
        flows_out_counts = {}
        for flow in self.flows_out.values():
            flow_type = flow.__class__.__name__
            flows_out_counts[flow_type] = flows_out_counts.get(flow_type, 0) + 1

        # Format flows_in counts with colors
        flows_in_parts = []
        for flow_type, count in flows_in_counts.items():
            # Get the flow class and use its formatting method
            flow_class = globals().get(flow_type)
            if flow_class and hasattr(flow_class, "get_format_class_name"):
                color = flow_class.get_format_class_name()
            else:
                color = f"{fg('white')}"
            flows_in_parts.append(f"{color}{count} {flow_type}{attr('reset')}")

        # Format flows_out counts with colors
        flows_out_parts = []
        for flow_type, count in flows_out_counts.items():
            # Get the flow class and use its formatting method
            flow_class = globals().get(flow_type)
            if flow_class and hasattr(flow_class, "get_format_class_name"):
                color = flow_class.get_format_class_name()
            else:
                color = f"{fg('white')}"
            flows_out_parts.append(f"{color}{count} {flow_type}{attr('reset')}")

        # Build the final representation
        flows_in_str = ", ".join(flows_in_parts) if flows_in_parts else "0"
        flows_out_str = ", ".join(flows_out_parts) if flows_out_parts else "0"

        return (
            f"{self.repr__class_name()} {self.repr__instance_name()}: "
            f"[in: {flows_in_str}, out: {flows_out_str}]"
        )

    def __str__(self) -> str:
        """Return a detailed representation showing all flows."""
        lines = [f"{self.str__class_name()} {self.str__instance_name()}"]

        # Add input flows first
        lines.append(f"{self.str__flows_in_header_fmt()}Input Flows:{attr('reset')}")
        if self.flows_in:
            for flow in self.flows_in.values():
                flow_lines = repr(flow).split("\n")
                lines.extend([f"  {line}" for line in flow_lines])

        # Add output flows
        lines.append(f"{self.str__flows_out_header_fmt()}Output Flows:{attr('reset')}")
        if self.flows_out:
            for flow in self.flows_out.values():
                flow_lines = repr(flow).split("\n")
                lines.extend([f"  {line}" for line in flow_lines])

        lines.append(self.str__cnct())

        # cnct_info = self.get_cnct_info()

        # # Add connection information if there are any connections
        # if cnct_info:
        #     lines.append(f"{attr('bold')}{fg('cyan')}Connections:{attr('reset')}")
        #     for mb_name, info in cnct_info.items():
        #         count = info.get("count", 0)
        #         targets = info.get("targets", [])

        #         if count > 0:
        #             lines.append(f"  {fg('white')}{mb_name}{attr('reset')}")
        #             for target in targets:
        #                 lines.append(
        #                     f"    ⟷  {fg('wheat_1')}{target['obj']}{attr('reset')}.{fg('white')}{target['cnct']}{attr('reset')}"
        #                 )
        #     else:
        #         lines.append(f"  {fg('white')}{mb_name}{attr('reset')}: no connection")

        return "\n".join(lines)

    def is_connected_to(self, target, flow):
        """
        Checks if the component is connected to a target component via a specified flow.

        Parameters
        ----------
        target : str
            The name of the target component.
        flow : str
            The name of the flow.

        Returns
        -------
        bool
            True if the component is connected to the target via the specified flow, False otherwise.
        """

        msg_box_out = self.messageBox(f"{flow}_out")

        for cnx in range(msg_box_out.cnctCount()):

            comp_target = msg_box_out.cnct(cnx).parent()
            if target == comp_target.basename():
                return True

        return False

    # def report_status(self):
    #     sys = self.system()
    #     comp_status = []
    #     comp_status.append(f"{self.name} at t={sys.currentTime()}")

    #     for flow_name, flow in self.flow_fed.items():
    #         comp_status.append(f"Flow {flow_name} fed = {flow.value()}")

    #     comp_status_str = "\n".join(comp_status)
    #     return comp_status_str

    def add_flows(self, **kwargs):
        """
        Adds flows to the component. To be overloaded by subclasses.

        Parameters
        ----------
        **kwargs : dict
            Additional parameters for adding flows.
        """
        # TO BE OVERLOADED
        pass

    # def add_flow_in(self, flow_specs):
    #     """
    #     Adds an input flow to the component.

    #     Parameters
    #     ----------
    #     **params : dict
    #         Parameters for the input flow.
    #     """
    #     if isinstance(flow_specs, FlowIn):
    #         flow_name = flow_specs.name
    #     else:
    #         flow_name = flow_specs.get("name")
    #     if not (flow_name in self.flows_in):
    #         self.flows_in[flow_name] = (
    #             flow_specs if isinstance(flow_specs, FlowIn) else FlowIn(**flow_specs)
    #         )
    #     else:
    #         raise ValueError(f"Input flow {flow_name} already exists")

    def apply_prod_cond(self, flow_specs):
        """Resolve a declared production condition into the form a flow stores.

        Split out of :meth:`postprocess_flow_specs` because the KWARGS door of
        a continuous output needs THIS and nothing else. Routing that door
        through the whole of ``postprocess_flow_specs`` looked equivalent and
        is not: it opens with a ``copy.deepcopy`` of the declaration, and a
        deep copy of a BOUND METHOD copies its ``__self__``, so a legitimate
        ``profile=muscadet.Profile(self.a_curve, continuous=True)`` or
        ``allocation_fun=self.my_split`` stopped building with a pickling error
        naming neither the parameter nor the flow, and a shared Profile object
        lost its identity in silence.

        Mutates ``flow_specs`` in place and returns it: the callers own the
        mapping they pass (``postprocess_flow_specs`` has just copied it, the
        kwargs door passes a shallow copy of its own kwargs), and rebinding
        three keys needs no copy of its own.
        """
        if var_prod_cond := flow_specs.get("var_prod_cond"):

            def _resolve_operand(op):
                # A production-condition operand is either a plain string flow
                # name (non-negated, input-first -- the historical form) or a
                # mapping ``{"name": str, "negate"?: bool, "port"?: "in"|"out",
                # "op"?: str, "value"?: float}`` -- the very vocabulary a rule
                # guard operand uses (muscadet.rules.RuleOperand), so ONE
                # comparison syntax serves both directions of the
                # discrete/continuous interoperation.
                # ``port`` disambiguates a name carried by BOTH an input and an
                # output flow of this component: "in"/"out" force that side,
                # absent keeps the historical input-first resolution.
                # ``op`` / ``value`` make the operand a COMPARISON of the
                # quantity that name carries against a threshold (R22) instead
                # of a read of its boolean state.
                # Returns the ``(source_object, negate_bool, compare_or_None)``
                # triple (``port`` only selects which object, it does not
                # survive into the matrices).
                if isinstance(op, str):
                    name, negate, port = op, False, None
                    compare_op, compare_value = None, None
                elif isinstance(op, dict):
                    name = op.get("name")
                    negate = bool(op.get("negate", False))
                    port = op.get("port")
                    compare_op = op.get("op")
                    compare_value = op.get("value")
                    where = f"Object {self.name()}: production condition operand"
                    if not isinstance(name, str):
                        raise ValueError(
                            f"{where} mapping must carry a string 'name' : {op}"
                        )
                    if port not in (None, "in", "out"):
                        raise ValueError(
                            f"{where} 'port' must be 'in' or 'out', got {port!r}"
                        )
                    # The three shape rules of a comparison operand, from the
                    # very implementation RuleOperand validates itself with, so
                    # a rule tightened there tightens this direction too (R-5).
                    # Only the label and the phrase naming a comparison differ.
                    validate_operand_shape(
                        f"{where} {name!r}",
                        compare_op,
                        compare_value,
                        negate,
                        PROD_COND_COMPARISON_KIND,
                    )
                    if compare_op is not None:
                        try:
                            compare_value = float(compare_value)
                        except (TypeError, ValueError):
                            raise ValueError(
                                f"{where} {name!r}: 'value' must be a number, "
                                f"got {compare_value!r}"
                            )
                else:
                    raise ValueError(
                        f"Bad format for production condition operand : {op}"
                    )

                compare = (
                    None
                    if compare_op is None
                    else {"op": compare_op, "value": compare_value}
                )

                if port == "in":
                    fcond = self.flows_in.get(name)
                    kind = "input"
                elif port == "out":
                    fcond = self.flows_out.get(name)
                    kind = "output"
                else:  # historical: input first, then output
                    fcond = self.flows_in.get(name) or self.flows_out.get(name)
                    kind = "input nor output"
                    if fcond is None and compare is not None:
                        # A comparison may also read a MEASUREMENT link: what a
                        # sensor thresholds is the capacity level it observes
                        # (R22, R33). A boolean operand never resolves there --
                        # a level carries no state to read.
                        fcond = self.measurements_in.get(name)
                if fcond is not None:
                    # A BOOLEAN operand naming a CONTINUOUS flow says what it
                    # does (R46): it becomes ``!= 0``, and a negated one becomes
                    # ``== 0`` with the flag consumed. Refusing the shape
                    # instead would have broken the parity R-5 pins, so the two
                    # vocabularies normalise together, through one function that
                    # ``resolve_rule_set`` calls as well.
                    #
                    # The TEST is unchanged -- ``bool(x)`` and ``x != 0`` agree
                    # on every float -- but three things around it are not, and
                    # a reader chasing a behaviour change needs all three:
                    #
                    # * the operand moves off ``_prod_cond_state_reader``, which
                    #   reads ``var_fed`` -- a MIRROR a sensitive method
                    #   refreshes between integration steps -- onto
                    #   ``live_value()``, which ``FlowContinuousIn`` overrides
                    #   onto the allocated share read live from the connections.
                    #   So the condition stops lagging one step behind the
                    #   quantity it watches, which is what R12 asks of a
                    #   comparison and what a boolean operand never got;
                    # * the crossing becomes WATCHED, since
                    #   ``add_prod_cond_threshold_automata`` builds an automaton
                    #   for every comparison on a continuous quantity. That is
                    #   one more automaton per operand, and it fires at t=0, so
                    #   an INTERACTIVE driver sees one extra step before the
                    #   first dated transition it used to reach;
                    # * the operand becomes visible to the loop-detection seeds,
                    #   which collect comparisons only. That is the measured
                    #   hole this exists to close, and it is why a model gating
                    #   a producer on a boolean read of an arriving rate is now
                    #   refused at its first start.
                    #
                    # AFTER the resolution above, and that order is load
                    # bearing: normalising earlier would turn a boolean operand
                    # into a comparison, and a comparison is precisely what is
                    # allowed to resolve onto a MEASUREMENT channel. A boolean
                    # ``{"name": "tank"}`` would then start resolving onto a
                    # level that carries no state to read.
                    compare_op, compare_value, negate = normalise_boolean_operand(
                        fcond, compare_op, compare_value, negate
                    )
                    if compare_op is not None:
                        compare = {"op": compare_op, "value": compare_value}
                    return fcond, negate, compare
                raise ValueError(
                    f"Object {self.name()}: Flow {name} does not exist as {kind} flow (you must create it before using it in a FlowOut condition)"
                )

            # Normalise a bare operand (string or mapping) to the canonical
            # outer-list-of-groups form so a single unified pass resolves it.
            if isinstance(var_prod_cond, (str, dict)):
                var_prod_cond = [[var_prod_cond]]
            if not isinstance(var_prod_cond, (list, set, tuple)):
                raise ValueError(
                    f"Bad format for main conjonctive format of production condition : {var_prod_cond}"
                )

            # Prepare production condition structure in conjonctive way
            # [(C11 or C12 or ... or C1_k1) and (C21 or ... C2_k2) and ...
            # and (Cn1 or ... or Cn_kn)]
            var_prod_cond_tiny = []
            var_prod_cond_negate = []
            var_prod_cond_compare = []
            for flow_disj in var_prod_cond:
                if isinstance(flow_disj, (str, dict)):
                    operands = [flow_disj]
                elif isinstance(flow_disj, (list, set, tuple)):
                    operands = list(flow_disj)
                else:
                    raise ValueError(
                        f"Bad format for production condition structure : {flow_disj}"
                    )
                flow_disj_tiny = []
                negate_disj = []
                compare_disj = []
                for op in operands:
                    fcond, negate, compare = _resolve_operand(op)
                    flow_disj_tiny.append(fcond)
                    negate_disj.append(negate)
                    compare_disj.append(compare)
                var_prod_cond_tiny.append(flow_disj_tiny)
                var_prod_cond_negate.append(negate_disj)
                var_prod_cond_compare.append(compare_disj)

            flow_specs["var_prod_cond"] = var_prod_cond_tiny
            # Attach the negation matrix only when at least one operand is
            # negated, so the common (non-negated) case leaves the FlowOut
            # ``var_prod_cond_negate`` at its empty default -> byte-identical
            # evaluation to pre-negation muscadet.
            if any(any(row) for row in var_prod_cond_negate):
                flow_specs["var_prod_cond_negate"] = var_prod_cond_negate
            # Same gating for the comparison matrix: a condition carrying no
            # comparison leaves it empty, and the evaluation stays the purely
            # boolean one it has always been.
            if any(entry is not None for row in var_prod_cond_compare for entry in row):
                flow_specs["var_prod_cond_compare"] = var_prod_cond_compare

        return flow_specs

    def postprocess_flow_specs(self, flow_specs):
        """
        Processes and prepares flow specifications, particularly handling production conditions.

        This method is crucial for converting user-friendly flow condition specifications into
        the internal format required by the simulation engine. It performs several key transformations:

        1. Converts string-based flow references to actual flow objects
        2. Normalizes condition structures into conjunctive normal form (CNF)
        3. Validates that referenced flows exist in the component
        4. Processes occurrence distribution specifications

        The production condition format follows this logic:
        - Single string: Simple condition on one flow
        - List of strings: Disjunctive (OR) condition
        - List of lists: Conjunctive normal form [(A OR B) AND (C OR D)]

        Parameters
        ----------
        flow_specs : dict
            Flow specifications dictionary containing parameters for the flow.
            Key parameters processed:
            - var_prod_cond: Production condition specification
            - occ_enable_flow: Occurrence distribution for flow enabling

        Returns
        -------
        dict
            A deep copy of the input flow_specs with processed parameters.
            The var_prod_cond is converted into a normalized format where:
            - Outer list represents AND conditions (conjunctive)
            - Inner lists represent OR conditions (disjunctive)
            - Each condition references the actual flow object instead of its name

        Raises
        ------
        ValueError
            If referenced flows don't exist or if condition format is invalid

        Examples
        --------
        >>> # Single condition
        >>> specs = {"var_prod_cond": "flow1"}
        >>> # Becomes: [["flow1_object"]]

        >>> # OR condition
        >>> specs = {"var_prod_cond": ["flow1", "flow2"]}
        >>> # Becomes: [["flow1_object", "flow2_object"]]

        >>> # AND of ORs condition
        >>> specs = {"var_prod_cond": [["flow1", "flow2"], ["flow3"]]}
        >>> # Becomes: [["flow1_object", "flow2_object"], ["flow3_object"]]

        >>> # A comparison against a continuous quantity (R22)
        >>> specs = {"var_prod_cond": [{"name": "level", "op": ">=", "value": 10}]}
        >>> # Becomes: [["level_object"]] plus the aligned comparison matrix
        """
        flow_specs = copy.deepcopy(flow_specs)

        flow_specs = self.apply_prod_cond(flow_specs)

        # Normalise tempo occurrence-law SHORT forms to the long class names so
        # ``ObjCOD3S.from_dict`` (called next in ``add_flow``) can resolve them
        # into concrete OccurrenceDistributionModel subclasses:
        #   "delay" -> "DelayOccDistribution", "exp" -> "ExpOccDistribution",
        #   "inst"  -> "InstOccDistribution".
        # BOTH the enable and disable laws are handled. A previous version
        # normalised only ``occ_enable_flow``, so a short-form ``occ_disable_flow``
        # crashed ``from_dict`` with "delay is not a subclass of ObjCOD3S".
        for _occ_key in ("occ_enable_flow", "occ_disable_flow"):
            occ = flow_specs.get(_occ_key)
            if isinstance(occ, dict):
                occ_clsname = occ.get("cls")
                if occ_clsname and "OccDistribution" not in occ_clsname:
                    occ["cls"] = occ_clsname.capitalize() + "OccDistribution"

        # A declared time profile is resolved HERE, for the opposite reason to
        # the occurrence laws above: those are normalised so ``from_dict`` can
        # resolve them, this one is resolved so ``from_dict`` never tries.
        # ``from_dict`` recurses into every nested mapping and resolves any
        # ``cls`` it finds against the ObjCOD3S registry, and a Profile is not
        # an ObjCOD3S -- it is muscadet's own declared-continuous wrapper. So
        # ``{"cls": "SinusoidalProfile", ...}``, the mapping form the rest of
        # the declaration API uses and which muscadet documents as working
        # wherever the object does, was refused outright with "SinusoidalProfile
        # is not a subclass of ObjCOD3S". That hit a hand-written flow mapping
        # as much as one read back by ``muscadet.declare``, which is why
        # SourceSinusoidalContinuous -- a shipped component -- had no round trip.
        # Resolved to the object, it is a leaf ``from_dict`` passes through, and
        # ``FlowContinuousOut.profile`` is typed ``Any`` and takes it as it is.
        if "profile" in flow_specs:
            flow_specs["profile"] = build_profile(
                flow_specs["profile"], flow_specs.get("name")
            )

        return flow_specs

    def add_flow(self, flow_specs):
        """
        Adds a flow to the component using dictionary specifications.

        This method provides a flexible way to add flows using dictionary-based
        specifications. It automatically determines the flow type from the 'cls'
        attribute and handles the complete flow creation process including
        preprocessing and validation.

        Parameters
        ----------
        flow_specs : dict
            Flow specification dictionary that must contain:
            - cls: Flow class name, canonical ("FlowDiscreteIn",
              "FlowDiscreteOut", "FlowDiscreteOutTempo",
              "FlowDiscreteOutOnTrigger") or legacy ("FlowIn", "FlowOut",
              "FlowOutTempo", "FlowOutOnTrigger"), or continuous
              ("FlowContinuousIn", "FlowContinuousOut")
            - name: Flow name
            - Additional parameters specific to the flow type

        Raises
        ------
        ValueError
            If 'cls' attribute is missing, flow name already exists, or
            flow type is not supported

        Examples
        --------
        >>> comp.add_flow({
        ...     "cls": "FlowIn",
        ...     "name": "power",
        ...     "logic": "and"
        ... })

        >>> comp.add_flow({
        ...     "cls": "FlowOut",
        ...     "name": "output",
        ...     "var_prod_cond": ["input1", "input2"]
        ... })
        """
        if "cls" not in flow_specs:
            raise ValueError(
                "Please add provide a cls attribute to indicate the class of the flow to be added"
            )
        flow_specs = self.postprocess_flow_specs(flow_specs)
        flow = cod3s.ObjCOD3S.from_dict(flow_specs)

        # NOTE: the continuous family is parallel to the discrete one (both
        # derive from FlowModel, neither from the other), so the branch order
        # below carries no precedence -- the four tests are mutually exclusive.
        if isinstance(flow, (FlowDiscreteIn, FlowContinuousIn)):
            if flow.name in self.flows_in:
                raise ValueError(f"Input flow {flow.name} already exists")
            else:
                self.flows_in[flow.name] = flow
        elif isinstance(flow, (FlowDiscreteOut, FlowContinuousOut)):
            if flow.name in self.flows_out:
                raise ValueError(f"Output flow {flow.name} already exists")
            else:
                self.flows_out[flow.name] = flow
        else:
            raise ValueError(f"Flow of type {type(flow)} unsupported")

    def add_flow_in(self, **params):
        """
        Adds an input flow to the component.

        Parameters
        ----------
        **params : dict
            Parameters for the input flow.
        """
        flow_name = params.get("name")
        if not (flow_name in self.flows_in):
            self.flows_in[flow_name] = FlowIn(**params)
        else:
            raise ValueError(f"Input flow {flow_name} already exists")

    # DEPRECATED
    def prepare_flow_out_params(self, **params):
        """
        Prepares the parameters for an output flow.

        Parameters
        ----------
        **params : dict
            Parameters for the output flow.

        Returns
        -------
        dict
            The prepared parameters for the output flow.
        """
        warnings.warn(
            "prepare_flow_out_params() is deprecated and will be removed in a future version, use add_flow method instead",
            DeprecationWarning,
            stacklevel=2,
        )
        var_prod_cond = params.get("var_prod_cond")
        if var_prod_cond:
            if isinstance(var_prod_cond, str):
                var_prod_cond = [[var_prod_cond]]
            elif isinstance(var_prod_cond, (list, set, tuple)):
                # Prepare production condition structure in conjonctive way
                # [(C11 or C12 or ... or C1_k1) and (C21 or ... C2_k2) and ...
                # and (Cn1 or ... or Cn_kn)]
                var_prod_cond_tiny = []
                for flow_disj in var_prod_cond:
                    # Get input flow associated to production conditions
                    if isinstance(flow_disj, str):
                        flow_disj_tiny = [self.flows_in[flow_disj]]
                    elif isinstance(flow_disj, (list, set, tuple)):
                        flow_disj_tiny = [
                            self.flows_in[flow_name] for flow_name in list(flow_disj)
                        ]
                    else:
                        raise ValueError(
                            f"Bad format for production condition structure : {flow_disj}"
                        )
                    var_prod_cond_tiny.append(flow_disj_tiny)
            else:
                raise ValueError(
                    f"Bad format for main conjonctive format of production condition : {var_prod_cond}"
                )

            params["var_prod_cond"] = var_prod_cond_tiny

        return params

    def add_flow_out(self, **params):
        """
        Adds an output flow to the component.

        Parameters
        ----------
        **params : dict
            Parameters for the output flow.
        """
        params = self.prepare_flow_out_params(**params)

        flow_name = params.get("name")

        if not (flow_name in self.flows_out):
            self.flows_out[flow_name] = FlowOut(**params)
        else:
            raise ValueError(f"Output flow {flow_name} already exists")

    def add_flow_out_tempo(self, **params):
        """
        Adds a temporized output flow to the component.

        Parameters
        ----------
        **params : dict
            Parameters for the temporized output flow.
        """

        params = self.prepare_flow_out_params(**params)

        flow_name = params.get("name")

        if not (flow_name in self.flows_out):
            self.flows_out[flow_name] = FlowOutTempo(**params)
        else:
            raise ValueError(f"Output flow {flow_name} already exists")

        # if var_prod_logic:
        # sm_flow_prod_available_fun = \
        #     self.flows[flow_name].create_sensitive_set_flow_prod_available()
        # sm_flow_prod_available_name = f"set_{self.name}_prod_available"

        # addSensitiveMethod(
        #     sm_flow_fed_name, sm_flow_prod_available_fun)

    def add_flow_out_on_trigger(self, **params):
        """
        Adds an output flow that is triggered by an input flow.

        Parameters
        ----------
        **params : dict
            Parameters for the triggered output flow.
        """
        params = self.prepare_flow_out_params(**params)

        flow_name = params.get("name")

        if not (flow_name in self.flows_out):
            self.flows_out[flow_name] = FlowOutOnTrigger(**params)
        else:
            raise ValueError(f"Output (on trigger) flow {flow_name} already exists")

    # ------------------------------------------------------------------
    # Continuous flow declaration (U2, R5, R16)
    # ------------------------------------------------------------------

    def add_flow_continuous_in(self, **params):
        """
        Adds a continuous (real-valued) input flow to the component.

        The flow is stored in ``flows_in`` alongside the discrete input flows,
        so that ``auto_connect`` / ``connect_flow`` keep finding it by name; use
        ``flows_continuous_in`` to enumerate only the continuous ones.

        A continuous input aggregates its connections by SUM -- each producer
        contributing the share it allocated to this consumer, not the total it
        publishes (R16) -- and publishes a demand back over those same
        connections (R5).

        Parameters
        ----------
        name : str
            Flow name. Must be unique among the component's input flows, and is
            what ``connect_flow`` matches an output of the same name against.
        var_in_default : float, optional
            What the flow reads while nothing is connected to it. Defaults to
            ``0.0``.
        var_demand_default : float, optional
            The demand this input claims when the component derives none for it
            -- the DECLARED demand of a pure consumer, which has no output to
            map a demand back from (R34). Also what is published before the
            first demand sweep has run. Defaults to ``0.0``.
        profile : muscadet.Profile or dict, optional
            A time profile the declared demand is multiplied by, published on
            ``{name}_in_profile``. Only a pure consumer's input takes one: see
            :meth:`check_input_profiles`, run at the pre-run step.
        component_authorized : list of dict, optional
            Connection authorization patterns, as on a discrete flow.
        **params : dict
            Any other :class:`~muscadet.flow_continuous.FlowContinuousIn`
            field.

        Raises
        ------
        ValueError
            If an input flow of that name already exists.
        """
        flow_name = params.get("name")
        if not (flow_name in self.flows_in):
            self.flows_in[flow_name] = FlowContinuousIn(**params)
        else:
            raise ValueError(f"Input flow {flow_name} already exists")

    def input_profile_refusal(self, flow_name):
        """Why the continuous input ``flow_name`` cannot carry a profile, or None.

        A profile scales the demand an input was DECLARED with, so it only
        applies to a pure consumer's input: one whose demand no other mechanism
        of this component decides. Mirrors the branches of
        :func:`muscadet.evaluation.evaluate_demand` that come before the
        declared demand.

        Returns
        -------
        str or None
            The reason, phrased to follow "but"; None when the input is a pure
            consumer's.
        """
        for set_key, rule_set in (self.rule_sets or {}).items():
            if flow_name in rule_set.consumed_flows:
                return (
                    f"rule set {set_key!r} consumes it: its demand follows from "
                    f"what that rule is asked to produce"
                )

        for pair in (self.transfers or {}).values():
            if flow_name in pair.flows:
                return (
                    f"transfer pair {pair.name!r} names it: its demand follows "
                    f"from what that transfer moves"
                )

        for group in (self.mixtures or {}).values():
            if flow_name in group.flows:
                return (
                    f"mixture group {group.name!r} draws it: its demand is the "
                    f"group's volumetric rate"
                )

        if flow_name in self.get_transferable_flows():
            return (
                "the output of the same name relays it: its demand is what "
                "that output's consumers ask for"
            )

        return None

    def check_input_profiles(self):
        """Refuse a profile on a continuous input that is not a pure consumer's.

        Run at the pre-run step, before anything is registered: the rules,
        transfers and mixture groups that decide an input's demand are declared
        after its flows, so declaration time cannot tell.

        Raises
        ------
        muscadet.profile.ProfileEligibilityError
            Naming the input and the mechanism that decides its demand.
        """
        for flow_name, flow in self.flows_continuous_in.items():
            if getattr(flow, "profile", None) is None:
                continue
            reason = self.input_profile_refusal(flow_name)
            if reason is not None:
                raise ProfileEligibilityError(
                    f"Component {self.name()!r}: input flow {flow_name!r} "
                    f"carries a time profile, but {reason}. A profile scales "
                    f"the declared demand of a pure consumer only; profile the "
                    f"mechanism that decides this demand instead, or remove "
                    f"the profile"
                )

    def add_flow_continuous_out(self, **params):
        """
        Adds a continuous (real-valued) output flow to the component.

        A declared ``var_prod_cond`` is normalised HERE, through the same
        :meth:`apply_prod_cond` the dict door ``add_flow`` goes through (R44).
        Without it this door left an operand the string it was written as, and
        the gate read nothing -- the defect being in the call and not in the
        function, which is why the two doors are tested together rather than
        separately. That method and NOT the whole of
        ``postprocess_flow_specs``: the latter deep-copies the declaration,
        which a bound method passed as a profile or an allocation function does
        not survive.

        One variable is exported to every connection, so it carries the TOTAL
        delivered and the split among the consumers is held on the flow. How
        that split is computed is declared here, with the allocation keys below
        (R16) or with a Python rule of the component's own (R17).

        Parameters
        ----------
        name : str
            Flow name. Must be unique among the component's output flows.
        var_fed_default : float, optional
            The rate the output can produce when no rule and no transfer names
            it -- i.e. what makes it a pure SOURCE. Defaults to ``0.0``.
        var_demand_in_default : float, optional
            Aggregated demand read while no consumer is connected. Defaults to
            ``0.0``; note that an output with NO connection at all is unbounded
            rather than this value, and throttles nothing.
        allocation : str, optional
            How an insufficient supply is split among the consumers (R16):
            ``"proportional"`` to their demands (the default), ``"shares"`` at
            the fixed shares of ``allocation_shares``, or ``"priority"`` in the
            order of ``allocation_priorities``.
        allocation_shares : dict, optional
            ``{consumer component name: share}`` of the ``"shares"`` policy.
            Must sum to 1; a consumer no share is declared for takes none.
        allocation_priorities : dict, optional
            ``{consumer component name: priority}`` of the ``"priority"``
            policy. The lowest number is served first, consumers sharing a
            priority split their allotment proportionally to their demands, and
            a consumer no priority is declared for is served last.
        allocation_fun : callable, optional
            The Python extension point of R17: ``split(available, demands) ->
            {consumer: quantity}``, used in PREFERENCE to the declared policy.
            It proposes a split and inherits the surplus redistribution, so it
            never has to reimplement the convergence.
        profile : muscadet.Profile or dict, optional
            A declared CONTINUOUS function of simulation time this output's
            production is multiplied by -- a solar curve, a daily cycle. Given
            either as a :class:`muscadet.Profile` (``muscadet.Profile(fun,
            continuous=True)``, ``muscadet.SinusoidalProfile(...)``) or as the
            ``{"cls": "SinusoidalProfile", ...}`` mapping form. A **bare
            callable is refused**: the ``continuous`` flag is an attestation
            muscadet cannot make for the modeller, and a discontinuous profile
            would need a watched transition at every breakpoint that muscadet
            does not derive.

            It composes with the derating rate by **product**, never by
            minimum: ``produced = rule x profile(t) x min(out_rate, deratings)
            x gate``. An output at 0.3 of its profile that is also derated to
            0.5 produces 0.15, and nothing at all while its production
            condition fails.
        var_prod_cond : list, optional
            A production condition (R44), in the very vocabulary a discrete
            output accepts: an operand is a flow name, or a mapping ``{name,
            port, negate, op, value}`` comparing a quantity against a
            threshold. It gates the output as a THIRD factor, so a condition
            that fails gives a rate of zero rather than a boolean channel of
            its own. Normalised here, which the deprecated
            ``prepare_flow_out_params`` never did.
        component_authorized : list of dict, optional
            Connection authorization patterns, as on a discrete flow.
        **params : dict
            Any other :class:`~muscadet.flow_continuous.FlowContinuousOut`
            field.

        Raises
        ------
        ValueError
            If an output flow of that name already exists, if the declared
            allocation policy cannot be applied -- an unknown policy name, or a
            share map that does not sum to 1 -- or if the declared profile is
            not a :class:`muscadet.Profile` attested continuous.
        """
        params = self.apply_prod_cond(dict(params))
        flow_name = params.get("name")
        if not (flow_name in self.flows_out):
            self.flows_out[flow_name] = FlowContinuousOut(**params)
        else:
            raise ValueError(f"Output flow {flow_name} already exists")

    @property
    def flows_continuous_in(self):
        """Continuous input flows only, in declaration order.

        Frozen by :meth:`freeze_continuous_flows`, filtered on the fly while
        the component is still declaring its flows.
        """
        cached = getattr(self, "_flows_continuous_in", None)
        return _filter_continuous(self.flows_in) if cached is None else cached

    @property
    def flows_continuous_out(self):
        """Continuous output flows only, in declaration order.

        Frozen by :meth:`freeze_continuous_flows`, filtered on the fly while
        the component is still declaring its flows.
        """
        cached = getattr(self, "_flows_continuous_out", None)
        return _filter_continuous(self.flows_out) if cached is None else cached

    def freeze_continuous_flows(self):
        """Filter the continuous-flow views once, at the end of declaration.

        Both views are read several times per component per equation
        evaluation -- i.e. on every integration step of every sequence of every
        run -- and what they filter is closed by then: every declaration entry
        point (:meth:`add_flow` and the ``add_flow_*`` helpers) refuses a name
        already present, so a flow is never added twice nor replaced, and a
        flow declared after :meth:`set_flows` would carry no backend variable
        at all. Filtering once here is what keeps ``isinstance`` over every
        declared flow off the hot path.

        Called at the end of :meth:`set_flows`, which is the one point both
        construction paths go through: the constructor's own call, and the
        explicit call a ``partial_init=True`` caller makes once it has added
        its flows.
        """
        self._flows_continuous_in = _filter_continuous(self.flows_in)
        self._flows_continuous_out = _filter_continuous(self.flows_out)
        self.forget_sink_input_flows()

    def forget_sink_input_flows(self):
        """Drop the memo of :meth:`sink_input_flows`.

        Called by everything that changes what the memo is computed from: the
        freeze of the flow views, and the declaration of a rule set, of a
        transfer pair or of a mixture group. The next read computes it again.
        """
        self._sink_input_flows = None

    # ------------------------------------------------------------------
    # Capacity declaration (KD14, R28, R33)
    # ------------------------------------------------------------------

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
        """
        Declares a capacity: a volume held over one or more continuous flows.

        A capacity is declared INDEPENDENTLY of the component's transformation
        rules (KD14), so a buffer can be added to an existing model without
        touching its transformation logic. It integrates one level per held
        flow plus a total, reports the raw quantity and the weighted fill of
        each, and publishes its level over a measurement link.

        The flows it holds must already be declared, so call this method AFTER
        the ``add_flow_continuous_*`` calls of ``add_flows``.

        Parameters
        ----------
        name : str
            Capacity name. Must be unique on the component.
        flow : str or dict, optional
            Short form for the common single-flow case: a flow name, or a
            mapping carrying ``name`` and ``weight``.
        flows : list, optional
            General form: a list of flow names or of mappings carrying ``name``
            and ``weight``. ``weight`` defaults to 1 and expresses how much
            volume one unit of that flow occupies. Mutually exclusive with
            ``flow``.
        capacity : float
            The volume the held flows SHARE. A single scalar, strictly
            positive.
        side : str, optional
            ``"in"`` places the whole capacity upstream of the component's
            rules, ``"out"`` downstream. Left out, the side is resolved from
            the held flows and defaults to ``"in"`` for a flow carried by both
            sides. Every held flow must resolve to the same side.
        content_init : dict, optional
            Initial raw quantity per held flow. An omitted flow starts empty.
        **params : dict
            Additional capacity parameters, among them ``transmits``: whether
            the volume passes on what it does not hold back. It defaults to
            True, which is what every capacity did before the field existed,
            and muscadet's own solver takes that branch from the wiring rather
            than from the key -- it is declared so that an engine reading the
            exported document can see it, ``side`` being unable to tell a
            buffer from a reservoir. Declare it False only of a volume nothing
            crosses, since the solver will transit one that something does
            whatever the key says: this is the level at which a component
            declaring RULES states a route its ports do not show, and
            ``CapacityContinuous`` derives it instead of accepting it.

        Returns
        -------
        muscadet.capacity.Capacity
            The declared, validated and resolved capacity.

        Raises
        ------
        ValueError
            If the capacity name is already used, if the declaration is
            malformed, if a held flow does not exist, is not continuous or does
            not resolve to the capacity's side, if the held flows resolve to
            different sides, or if another capacity already holds one of them
            on the same side.

        Examples
        --------
        >>> comp.add_capacity(name="cuve", flow="H2O", capacity=1000)  # doctest: +SKIP

        >>> comp.add_capacity(                                        # doctest: +SKIP
        ...     name="cuve",
        ...     flows=[{"name": "H2O", "weight": 1},
        ...            {"name": "additif", "weight": 2}],
        ...     capacity=1000,
        ...     side="in",
        ...     content_init={"H2O": 0, "additif": 0},
        ... )
        """
        if name in self.capacities:
            raise ValueError(f"Capacity {name} already exists")

        if name in self.measurements_out:
            raise ValueError(
                f"Object {self.name()}: cannot declare capacity {name}: a "
                f"published measurement {name} already exports a level under "
                "that name"
            )

        if flow is not None and flows is not None:
            raise ValueError(
                f"Object {self.name()}: capacity {name}: give either 'flow' "
                "(the single-flow short form) or 'flows', not both"
            )
        flows_specs = flows if flows is not None else flow
        if flows_specs is None:
            raise ValueError(
                f"Object {self.name()}: capacity {name}: declare the flows it "
                "holds with 'flow' or 'flows'"
            )
        if capacity is None:
            raise ValueError(
                f"Object {self.name()}: capacity {name}: 'capacity', the "
                "volume the held flows share, is required"
            )

        capacity_obj = Capacity(
            name=name,
            flows=copy.deepcopy(flows_specs),
            capacity=capacity,
            side=side if side is not None else "in",
            content_init=copy.deepcopy(content_init) if content_init else {},
            **params,
        )

        self.resolve_capacity(capacity_obj, side_declared=side)
        self.resolve_serve_cond(capacity_obj)

        capacity_obj.add_variables(self)
        capacity_obj.add_mb(self)
        capacity_obj.add_automaton(self)
        capacity_obj.add_constituent_automata(self)

        self.capacities[name] = capacity_obj

        self.register_capacity(capacity_obj)

        return capacity_obj

    def resolve_serve_cond(self, capacity):
        """Resolve a capacity's discharge command, if it declared one (R49).

        Routed through :meth:`apply_prod_cond`, the very function a production
        condition goes through, so the two vocabularies cannot drift: same
        operand shapes, same input-first resolution, same ``port``
        disambiguation, same refusal naming the flow that does not exist. What
        that function reads and writes is a MAPPING rather than a flow, which
        is what makes it reusable here without a line of its own.

        Called after :meth:`resolve_capacity` and therefore after the flows and
        the measurement channels are declared, which is the order
        ``muscadet.declare.DECLARATION_SECTIONS`` writes down for the same
        reason: an operand names something that has to exist first.
        """
        return self._resolve_command(capacity, "serve_cond")

    def _resolve_command(self, carrier, field):
        """Resolve the command stored under ``field`` on ``carrier``, in place.

        One body for the discharge command and the machine command (R49, R52),
        which store the same three fields under two prefixes.
        """
        if not getattr(carrier, field):
            return carrier

        resolved = self.apply_prod_cond({"var_prod_cond": getattr(carrier, field)})

        setattr(carrier, field, resolved["var_prod_cond"])
        setattr(carrier, f"{field}_negate", resolved.get("var_prod_cond_negate", []))
        setattr(carrier, f"{field}_compare", resolved.get("var_prod_cond_compare", []))

        return carrier

    def resolve_capacity(self, capacity, side_declared=None):
        """
        Resolves a capacity's held flows against the declared continuous flows.

        Each held flow is looked up on both sides. A flow carried by a single
        side resolves to it; a flow carried by both is disambiguated by
        ``side_declared``, falling back to the documented ``"in"`` default. The
        resolved side is written back into each flow entry and into the
        capacity, and every entry must agree: a capacity sits ENTIRELY upstream
        or ENTIRELY downstream of the component's rules (R4).

        Parameters
        ----------
        capacity : muscadet.capacity.Capacity
            The capacity to resolve, updated in place.
        side_declared : str, optional
            The side the caller explicitly asked for, or None.

        Raises
        ------
        ValueError
            If a held flow does not exist, is discrete, does not exist on the
            declared side, if the held flows resolve to different sides, or if
            another capacity already holds one of them on the same side.
        """
        where = f"capacity {capacity.name}"

        for entry in capacity.flows:
            sides = [
                side
                for side, flow in (
                    ("in", self.flows_in.get(entry.name)),
                    ("out", self.flows_out.get(entry.name)),
                )
                if flow is not None
            ]
            if not sides:
                raise ValueError(
                    f"Object {self.name()}: {where}: flow {entry.name} does not "
                    "exist as input nor output flow (you must create it before "
                    "holding it in a capacity)"
                )

            if side_declared is not None:
                if side_declared not in sides:
                    kind = "input" if side_declared == "in" else "output"
                    raise ValueError(
                        f"Object {self.name()}: {where} is declared on side "
                        f"{side_declared!r} but flow {entry.name} does not "
                        f"exist as {kind} flow"
                    )
                entry.side = side_declared
            else:
                # A flow carried by both sides keeps the documented default.
                entry.side = "in" if "in" in sides else "out"

        resolved_sides = {entry.side for entry in capacity.flows}
        if len(resolved_sides) > 1:
            detail = ", ".join(
                f"{entry.name}->{entry.side}" for entry in capacity.flows
            )
            raise ValueError(
                f"Object {self.name()}: {where} holds flows resolving to "
                f"different sides ({detail}): a capacity sits entirely "
                "upstream (side='in') or entirely downstream (side='out') of "
                "the component's rules"
            )

        capacity.side = resolved_sides.pop()

        flows_on_side = self.flows_in if capacity.side == "in" else self.flows_out
        for entry in capacity.flows:
            flow = flows_on_side[entry.name]
            if not isinstance(flow, FlowContinuous):
                raise ValueError(
                    f"Object {self.name()}: {where}: flow {entry.name} is a "
                    f"discrete flow ({type(flow).__name__}); a capacity holds "
                    "continuous flows only"
                )

        for other in self.capacities.values():
            if other.side != capacity.side:
                # The same flow may be buffered upstream AND downstream of the
                # rules: those are two distinct hops (KTD13).
                continue
            clash = sorted(set(capacity.flow_names) & set(other.flow_names))
            if clash:
                raise ValueError(
                    f"Object {self.name()}: {where} claims flow "
                    f"{', '.join(clash)} on side {capacity.side!r}, already "
                    f"held by capacity {other.name}: a flow is buffered by at "
                    "most one capacity per side"
                )

        return capacity

    def register_capacity(self, capacity):
        """
        Registers a capacity's variables, equation and bound transitions.

        The levels become ODE variables, the fills explicit ones, and the
        empty/full transitions are registered as WATCHED so a bound is crossed
        exactly rather than at the next integration step (R7). One equation
        method covers every capacity of the component.

        This is also where the ``(flow, side)`` index :meth:`get_capacity_of_flow`
        answers from is built: ``resolve_capacity`` has settled the capacity's
        side and its held flows by now, and neither changes afterwards.
        """
        for flow_name in capacity.flow_names:
            self._capacity_index[(flow_name, capacity.side)] = capacity

        system = self.system()

        capacity.register(system)

        # The two transit hooks are written by the sweeps, i.e. from inside an
        # equation method, and PyCATSHOO refuses ``setValue`` on a variable its
        # solver does not know about while the differential system is being
        # resolved. Declared EXPLICIT here, alongside the fills, they can be
        # written at each integration step -- which is what makes an interposed
        # capacity the counterparty of the rules (KTD13).
        for flow_name in capacity.flow_names:
            system.pdmp_add_explicit_variable(capacity.var_inflow[flow_name])
            system.pdmp_add_explicit_variable(capacity.var_outflow[flow_name])

        # Registered here rather than beside the empty/full automaton, because
        # a watched transition needs the system and this is where it is read.
        capacity.add_serve_cond_automata(self)

        if not self._capacity_equation_registered:
            system.pdmp_add_equation_method(
                "compute_capacities",
                self,
                allocate_capacity_equation_order(system),
            )
            self._capacity_equation_registered = True

        return capacity

    def compute_capacities(self):
        """PDMP equation: integrate every declared capacity of this component."""
        for capacity in self.capacities.values():
            capacity.compute()

    @property
    def capacities_in(self):
        """Capacities sitting upstream of the rules, in declaration order."""
        return {
            name: capacity
            for name, capacity in self.capacities.items()
            if capacity.side == "in"
        }

    @property
    def capacities_out(self):
        """Capacities sitting downstream of the rules, in declaration order."""
        return {
            name: capacity
            for name, capacity in self.capacities.items()
            if capacity.side == "out"
        }

    def get_capacity_of_flow(self, flow_name, side):
        """The capacity buffering ``flow_name`` on ``side``, or None.

        This is the lookup KTD13's counterparty substitution rests on: with a
        capacity interposed, the rules face it instead of the flow.

        Answered from the index :meth:`register_capacity` builds rather than by
        scanning the declared capacities: both sweeps reach here several times
        per flow per equation evaluation.
        """
        return self._capacity_index.get((flow_name, side))

    def add_mixture_in(self, name, flows=None, flow_rate=None, **params):
        """
        Declares that several continuous inputs are drawn together, as a
        mixture, at ONE volumetric rate (R51).

        This is the declaration a ventilation extractor, a pump on a line
        carrying a mixture or a compressor is written with. What leaves the
        volume per constituent is NOT declared here and cannot be: it is
        ``R . m_f / sum_g (m_g . w_g)``, fixed by the composition of the volume
        drawn from. Declaring two independent per-flow demands instead gives a
        model two degrees of freedom where the physics has one, which is the
        defect of issue #4.

        The flows must already be declared, so call this AFTER the
        ``add_flow_continuous_in`` calls of ``add_flows``.

        **Nothing is resolved here.** Which volume composes for the group is a
        property of the CONNECTIONS, so it is settled at the pre-run step by
        :func:`muscadet.mixture.resolve_mixture_groups`, which refuses by name a
        group whose flows do not all arrive from one capacity of one producer.

        Parameters
        ----------
        name : str
            Group name. Must be unique on the component.
        flows : list or str
            The continuous input flows drawn together. A group of one is
            legitimate and means ``out = R / w``.
        flow_rate : float
            ONE rate for the whole group, and a VOLUME per unit of time rather
            than a quantity. **Not a rate per flow**: ``flow_rate=50`` over two
            flows moves 50 of the mixture, not 50 of each. With every ``weight``
            at 1 a volume rate and a quantity rate coincide numerically, so the
            difference only surfaces the day a weight differs -- which is also
            the day it matters. Zero means a stopped machine; it must be finite,
            an unbounded volumetric draw composing as ``inf * share``, which is
            ``NaN`` on a constituent standing at zero.

        Returns
        -------
        muscadet.mixture.MixtureIn
            The declared group, also kept on :attr:`mixtures`.

        Raises
        ------
        ValueError
            If the group name is already taken, if a named flow is not a
            continuous input of this component, or if a named flow is already
            spoken for by a rule set, a transfer pair, a capacity or another
            group of this component.
        """
        if name in self.mixtures:
            raise ValueError(f"Mixture group {name} already declared on {self.name()}")

        group = MixtureIn(name=name, flows=flows, flow_rate=flow_rate, **params)

        self.check_mixture_flows(group)
        self.resolve_run_cond(group)

        group.add_variables(self)
        group.add_run_cond_automata(self)

        self.mixtures[name] = group
        self.forget_sink_input_flows()

        return group

    def resolve_run_cond(self, group):
        """Resolve a mixture group's on/off command, if it declared one (R52).

        Routed through :meth:`apply_prod_cond`, exactly as a discharge command
        is (:meth:`resolve_serve_cond`), so the three vocabularies cannot drift:
        same operand shapes, same input-first resolution, same refusal naming
        an operand that does not exist.
        """
        return self._resolve_command(group, "run_cond")

    def check_mixture_flows(self, group):
        """Refuse a mixture group naming something it cannot draw (R51).

        Four refusals, and each of them is a declaration that would otherwise be
        silently inert or silently doubled:

        * a flow that is not a continuous INPUT of this component. A discrete
          flow carries no quantity, a measurement channel carries a reading, and
          an output is not drawn;
        * a flow another group already names. Two volumetric rates over one flow
          have no composition to share;
        * a flow a rule set CONSUMES or a transfer pair names. The group already
          claims the whole of that input, so the second claim would be served
          out of a budget nothing arbitrates;
        * a flow a capacity of THIS component buffers on the way in. The group's
          demand is what the volume upstream is asked for, and a second volume
          on the near side of it is a claim of its own;
        * a flow this component also carries as a continuous OUTPUT. A machine
          that draws a mixture and passes it on destroys matter the moment its
          outlet asks for less than it draws, and nothing in this release bounds
          the volumetric rate by what the machine can place: closing that needs
          the machine's downstream demand to reach the volume that holds the
          composition, which is a mechanism of its own. Measured before the
          refusal landed, a pump at rate 50 behind a load asking 5 drew 49.16 of
          air, delivered 5, and 44.16 per unit of time entered no balance.
        """
        where = f"mixture group {group.name} of {self.name()}"

        for flow_name in group.flows:
            flow = self.flows_continuous_in.get(flow_name)

            if flow is None:
                raise ValueError(
                    f"{where}: {flow_name} is not a continuous input flow. A "
                    f"mixture is drawn over continuous inputs; a discrete flow "
                    f"carries no quantity and a measurement channel no matter."
                )

            for other in self.mixtures.values():
                if flow_name in other.flows:
                    raise ValueError(
                        f"{where}: {flow_name} is already drawn by group "
                        f"{other.name}. One input is drawn at one rate."
                    )

            for set_key, rule_set in self.rule_sets.items():
                if flow_name in rule_set.consumed_flows:
                    raise ValueError(
                        f"{where}: {flow_name} is consumed by rule set "
                        f"{set_key}. A mixture group claims the whole of its "
                        f"input, so a rule consuming it too would be served out "
                        f"of a budget nothing arbitrates."
                    )

            for pair in self.transfers.values():
                if flow_name in (pair.source, pair.target):
                    raise ValueError(
                        f"{where}: {flow_name} is named by transfer pair "
                        f"{pair.name}, for the same reason a rule may not "
                        f"consume it."
                    )

            if flow_name in self.flows_continuous_out:
                raise ValueError(
                    f"{where}: {flow_name} is also a continuous OUTPUT of this "
                    f"component. A machine drawing a mixture and carrying it "
                    f"onward destroys matter as soon as its outlet asks for "
                    f"less than it draws: the group draws the whole volumetric "
                    f"rate, while what leaves is capped by the demand "
                    f"downstream, and nothing bounds the one by the other. "
                    f"Measured on a pump at rate 50 behind a load asking 5: "
                    f"44.16 per unit of time recorded by no balance. Declare a "
                    f"terminal extractor instead."
                )

            if self.get_capacity_of_flow(flow_name, "in") is not None:
                raise ValueError(
                    f"{where}: {flow_name} is buffered by a capacity of this "
                    f"component on the way in. A group asks the volume it draws "
                    f"FROM; a second volume on the near side claims on its own."
                )

    def add_measurement_in(self, name, **params):
        """
        Declares the importing side of a measurement link (R33, R37).

        The observing component reads through PyCATSHOO references, which carry
        no setter: the link is read-only by construction, exchanges no quantity
        and enters no allocation. Connect it with ``system.connect(holder,
        f"{name}_level_out", observer, f"{name}_level_in")``.

        ``kind="rate"`` observes what a continuous OUTPUT delivers instead of a
        capacity level (R38), over the box pair ``{name}_rate_out`` /
        ``{name}_rate_in`` that output publishes beside its transport box. Same
        observer, same read-only construction, and the same "an observer is not
        a consumer" guarantee: the rate box carries no demand alias, so watching
        a producer takes no share of what it produces. Read it with
        ``get_rate()``; there is no fill and no constituent behind a rate.

        ``kind="ratio"`` observes the SHARE one constituent is of what a volume
        holds, over the level box, and its ``flows`` names that one constituent.
        Read it with ``get_ratio()``. It exists so that a threshold can be put
        on a composition without anything having to divide: the volume publishes
        the quotient (:func:`muscadet.capacity.ratio_alias`), which is what lets
        a controller band on a fraction although its output grammar carries no
        arithmetic at all (R42).

        The channel observes exactly ONE publisher unless ``combine`` (or
        ``combine_fun``) says how several readings reduce to one (R37):
        ``combine="median"`` over three redundant instruments is a vote that a
        single stuck or wild reading cannot move, which is the whole reason the
        redundancy is there. There is no way to reach many-to-one without
        stating the policy.

        A measurement is NOT a flow: it carries no quantity, so no combination
        policy can be declared on a continuous input and none of these names may
        appear in a rule's ``cons`` or ``prod`` map.

        Parameters
        ----------
        name : str
            Measurement channel name. Matches the observed publisher's name,
            which is what makes the exported and imported aliases line up.
        **params : dict
            Additional measurement parameters: ``kind``, ``flows``,
            ``level_default``, ``fill_default``, ``rate_default``, ``combine``,
            ``combine_fun``.

            ``kind`` is what the channel reads: ``"level"`` -- the default, and
            what muscadet has always carried -- or ``"rate"`` (R38).

            ``flows`` names constituents of the observed volume to read
            individually, beside the total. It is what an intensive property
            is formed from: a tank holding water and heat has a temperature of
            ``heat / water``, and the total is their weighted sum, which is
            neither term and cannot be divided back into them. Read one with
            ``get_level(flow)`` / ``get_fill(flow)`` / ``get_ratio(flow)``, the
            last being the share of the total raw quantity the volume itself
            computes. A constituent the publisher does not hold is refused at
            ``connect``. On a ``kind="ratio"`` channel the same key names the
            one constituent the channel reads, and is required.

        Returns
        -------
        muscadet.capacity.MeasurementIn
            The declared measurement import.
        """
        if name in self.measurements_in:
            raise ValueError(f"Measurement link {name} already exists")

        measurement = MeasurementIn(name=name, **params)
        measurement.add_variables(self)
        measurement.add_mb(self)

        self.measurements_in[name] = measurement

        return measurement

    def add_transfer(self, name, flows=None, equation=None):
        """
        Declares a transfer pair: a computed quantity moving between two flows.

        MUSCADET otherwise transports quantities pulled by DEMAND, which is the
        wrong vehicle for one that moves because a gradient makes it move. A
        pair is that second vehicle: the equation returns a **signed** quantity
        and the library routes the sign, so a model never writes a direction
        clamp.

        The flows it names must already be declared, so call this AFTER the
        ``add_flow_continuous_*`` calls of ``add_flows``.

        Parameters
        ----------
        name : str
            Pair name. Must be unique on the component.
        flows : sequence of str
            Exactly two continuous flow names, source first: a positive
            quantity moves from the first to the second. Naming the **same**
            flow twice is the metered conduit, where what crosses the component
            is the computed quantity.
        equation : muscadet.Transfer or dict
            The declared equation, or the ``{"cls": ...}`` mapping form. A bare
            callable is refused: see :mod:`muscadet.transfer` for why the
            continuity attestation cannot be inferred.

        Returns
        -------
        muscadet.transfer.TransferPair

        Raises
        ------
        ValueError
            If the name is taken, if ``flows`` does not name exactly two
            continuous flows of this component, or if the equation is not a
            declared transfer.
        """
        if name in self.transfers:
            raise ValueError(
                f"Object {self.name()}: transfer pair {name} already exists"
            )

        flows = list(flows or [])
        pair = TransferPair(
            name=name, flows=flows, equation=build_transfer(equation, name)
        )

        for flow_name in dict.fromkeys(flows):
            self._resolve_transfer_flow(flow_name, name, conduit=pair.is_conduit)

        pair.add_variables(self)
        self.transfers[name] = pair
        self.forget_sink_input_flows()

        return pair

    def _resolve_transfer_flow(self, flow_name, pair_name, conduit=False):
        """Check one transfer flow name, or refuse it where it was written.

        A pair writes to BOTH balances, and a balance is written on the output
        side, so every named flow needs a continuous output. A **conduit**
        additionally needs the input side: it meters a transit, and there is no
        transit to meter without one.

        A capacity name and a measurement-channel name are refused for the
        reasons :meth:`_resolve_rule_flow` refuses them in a ``cons`` map. A
        measurement carries a reading and no quantity, and its channel may
        combine several publishers by median, which conserves nothing: letting
        one name a transfer balance is exactly how a non-conserved estimator
        would leak into a mass balance.
        """
        where = f"transfer pair {pair_name}"

        if conduit and flow_name in evaluation.rule_named_flows(self):
            raise ValueError(
                f"Object {self.name()}: {where} meters {flow_name}, which a "
                "rule set already consumes or produces. A conduit REPLACES "
                "what crosses the component, so the flow would cross twice -- "
                "once by the rule and once by the pair. Meter a flow the rules "
                "leave alone, or express the metering in the rule itself"
            )

        if flow_name in self.measurements_in or flow_name in self.measurements_out:
            raise ValueError(
                f"Object {self.name()}: {where} names measurement channel "
                f"{flow_name}, which is not a flow: a measurement carries a "
                "READING and no quantity -- its channel may combine several "
                "publishers by mean or median, which conserves nothing -- so "
                "no quantity can be moved into or out of it. Read it as a "
                "POTENTIAL from the equation instead"
            )

        if flow_name in self.capacities:
            raise ValueError(
                f"Object {self.name()}: {where} names capacity {flow_name}, "
                "which is not a flow: an interposed capacity replaces the flow "
                "it buffers automatically, so a pair names flows, never "
                "capacities"
            )

        if flow_name not in self.flows_continuous_out:
            raise ValueError(
                f"Object {self.name()}: {where} names {flow_name}, which is "
                "not a continuous OUTPUT of this component. A pair writes to "
                "both balances, and a balance is written on the output side"
            )

        if conduit and flow_name not in self.flows_continuous_in:
            raise ValueError(
                f"Object {self.name()}: {where} names {flow_name} twice, which "
                "meters that flow's transit -- but it is not a continuous "
                "INPUT of this component, so there is no transit to meter"
            )

    def add_measurement_out(self, name, **params):
        """
        Declares a measurement reading this component PUBLISHES (R37).

        The counterpart of :meth:`add_measurement_in`, and what makes a
        redundant sensor set expressible: redundancy is several *instruments*,
        each able to fail on its own, and an instrument is a component. The
        exported box and aliases are byte-identical to a capacity's, so an
        observer cannot tell a republisher from a capacity.

        With ``source`` naming a capacity or a measurement channel of this same
        component, the published reading follows that level at every integration
        step. Without it, ``{name}_level`` is simply a writable variable of this
        component. Either way ``{name}_level_gain`` -- created at 1, public,
        never written by muscadet -- multiplies what is published: it is the
        endpoint a failure mode clamps to make one instrument lie, exactly as
        ``{flow}_out_rate`` is for a continuous output.

        Parameters
        ----------
        name : str
            Published channel name.
        **params : dict
            ``source``, ``flows``, ``level_default``, ``fill_default``,
            ``gain_default``. ``source`` names a capacity, a measurement
            channel or a continuous OUTPUT of this same component; the last of
            the three republishes that output's delivered rate (R38).

            ``flows`` republishes those constituents of the source beside its
            total -- their levels, their fills and their shares -- so an
            instrument standing between a multi-constituent volume and a voter
            carries what the volume publishes. An observer cannot tell a
            capacity from a republisher, and this is what keeps that true. One
            gain covers every reading, the shares included: a mode that kills
            the instrument kills all of them.

        Returns
        -------
        muscadet.capacity.MeasurementOut
            The declared publication.

        Raises
        ------
        ValueError
            If the name is already published, or already used by a capacity of
            this component -- the two publish the same variable names.
        """
        if name in self.measurements_out:
            raise ValueError(f"Published measurement {name} already exists")

        if name in self.capacities:
            raise ValueError(
                f"Object {self.name()}: cannot publish measurement {name}: "
                f"capacity {name} already publishes a level under that name"
            )

        measurement = MeasurementOut(name=name, **params)
        measurement.check_source_carries(self)

        # BEFORE a single variable or message box exists, and before the
        # publication is stored: a refused declaration must leave nothing
        # behind, or a caller catching the refusal keeps a half-built
        # publication that the equation of this component -- already
        # registered, and iterating over every entry it holds -- goes on
        # refreshing outside the derived order and without an instant-0 seed.
        self.check_publication_before_prerun(measurement, name)

        measurement.add_variables(self)
        measurement.add_mb(self)

        self.measurements_out[name] = measurement

        # Only a SOURCED publication needs the solver: the equation refreshes it
        # at every integration step, and a variable written from inside an
        # equation must be declared explicit first. A publication nothing
        # refreshes stays a plain variable, so a purely discrete model that
        # declares one never gains a PDMP manager.
        if measurement.source is not None:
            system = self.system()

            # Every published variable, constituents included: PyCATSHOO
            # refuses setValue on one its solver does not know about, and the
            # refusal lands at the first integration step rather than here.
            for var in measurement.every_variable():
                system.pdmp_add_explicit_variable(var)

            # The equation refreshing this publication, and the start method
            # seeding it at instant 0, are BOTH registered at the pre-run step
            # (R45), by ``muscadet.engines.pycatshoo.ordering``: their integer and their rank
            # come from a topological sort of the signal graph, which does not
            # exist while a component is still being declared. See
            # :meth:`register_measurement_equation`.

        return measurement

    def check_publication_before_prerun(self, measurement, name):
        """Refuse a sourced publication declared after the pre-run step (R37).

        That step is one-shot and it is where a publication takes its place in
        the signal order, so one arriving afterwards has no place at all. What
        happens to it depends on what the component already carried, and
        neither outcome is acceptable:

        * on a component publishing nothing sourced yet, no equation is ever
          registered and the publication reports its declared default for the
          whole run, in silence;
        * on a component that already had one, the equation is registered and
          iterates over every entry, so this publication IS refreshed -- but
          outside the derived order, and with no instant-0 seed, so it reports
          its default at the start of every Monte Carlo sequence and lags
          whatever it reads.

        The same rule the controller unit already applies to its own late
        republication, and for the same reason: an order derived once cannot
        take a latecomer.

        A publication declaring **no source** is untouched and always was: it
        is a plain writable variable, nothing refreshes it, and a purely
        discrete model that declares one still never gains a PDMP manager.

        Raises
        ------
        ValueError
            When the system's pre-run step has already run.
        """
        if measurement.source is None:
            return

        if not getattr(self.system(), "prerun_done", False):
            return

        raise ValueError(
            f"Object {self.name()}: published measurement {name!r} declares a "
            "source, and both the equation refreshing it and the start method "
            "seeding it at instant 0 are registered at the pre-run step (R45), "
            "which has already run on this system. That step derives the order "
            "of the publications from the whole signal graph and runs once, so "
            "this publication would take no place in it: it would report its "
            "declared default at the start of every sequence, and lag whatever "
            "it reads or never be refreshed at all, with nothing raised to say "
            "so. Declare every instrument before the first simulate() / "
            "isimu_start()"
        )

    def needs_measurement_equation(self) -> bool:
        """True when this component has a publication equation left to register.

        A component publishing nothing sourced has nothing for the solver to
        evaluate. It may still be a node of the signal graph -- it reads
        publications -- in which case it constrains the nodes around it and
        simply takes no integer, exactly as a controller carrying only boolean
        outputs does.
        """
        return (
            any(
                measurement.source is not None
                for measurement in self.measurements_out.values()
            )
            and not self._measurement_equation_registered
        )

    def register_measurement_equation(self, system, order):
        """Register :meth:`compute_measurements` at the derived order (R45).

        Called from :func:`muscadet.engines.pycatshoo.ordering.register_controller_equations` at
        the pre-run step, once every connection exists and the signal graph has
        been sorted. One registration covers every publication of the
        component, as ``compute_controls`` does on a controller.

        **The integer comes from the signal band, shared with the
        controllers.** A published reading used to take one from a band of its
        own, below theirs and allocated in declaration order at declaration
        time; an instrument reading a controller was therefore refreshed before
        it whatever the wiring said, and two instruments in a row ran in the
        order they were written in. One sorted band answers both.
        """
        system.pdmp_add_equation_method("compute_measurements", self, order)
        self._measurement_equation_registered = True

    def compute_measurements(self):
        """PDMP equation: refresh every published measurement of this component."""
        for measurement in self.measurements_out.values():
            measurement.compute(self)

    def seed_published_measurements(self):
        """Publish every sourced measurement at t = 0 of every sequence (R37).

        The equation is what keeps a republication current, and the engine does
        not run it at instant 0: it samples that instant first and evaluates
        afterwards. So an instrument standing in front of a full tank announced
        its declared default there, and a regulation reading that instrument
        stayed idle until the level crossed a threshold it had already crossed
        before the run began. Silent, and repeated identically at the start of
        every Monte Carlo sequence.

        The same fault as the one
        :meth:`muscadet.ObjCtrl.seed_emitted_outputs` answers on a controller's
        value output: a republication is written twice in this library, and the
        shipped ``SensorContinuous`` compiles its ``publish`` channel to THIS
        one. A capacity has never had the fault,
        :meth:`muscadet.Capacity.add_variables` giving its levels, fills and
        shares their starting values at declaration for this reason and in
        those words. An observer is not supposed to be able to tell a capacity
        from a republisher, and this is what keeps that true at instant 0.

        The same call the equation makes, so one path, one gain and one set of
        readings: seeding around :meth:`muscadet.MeasurementOut.publish` would
        leave a mode that kills an instrument a no-op for exactly one instant.

        **Registered at the pre-run step, in the signal order**, by
        :func:`muscadet.engines.pycatshoo.ordering.register_controller_seeds`, and that is what
        makes a mixed chain settle whole. PyCATSHOO calls start methods in
        registration order; registered where the instrument is declared, this
        one ran before every controller whatever the graph said, so a shipped
        sensor reading a controller observed the right number and reported its
        default at the very same instant.

        Returns
        -------
        list
            The publications seeded by this call, in registration order. Empty
            on a component publishing nothing sourced, and on a second call.
        """
        seeded = [
            name
            for name, measurement in self.measurements_out.items()
            if measurement.source is not None
        ]

        if not seeded or self._measurement_seed_registered:
            return []

        self.addStartMethod(
            f"seed_{self.name()}_measurements", self.compute_measurements
        )
        self._measurement_seed_registered = True

        return seeded

    # ------------------------------------------------------------------
    # Rule declaration (KD7, R12, R13, R14)
    # ------------------------------------------------------------------

    def add_rules(self, name, rules=None, **params):
        """
        Declares an ordered set of transformation rules on the component.

        A rule set is declared on the COMPONENT and not on an output flow: a
        reaction with correlated outputs cannot be stated one output at a time.
        Each rule carries a guard (``cond``), a ``cons`` map of consumed input
        coefficients and a ``prod`` map of produced output coefficients; an
        omitted coefficient defaults to 1. A rule declared without a guard is
        the default rule of its set and applies when no other rule matches.

        The flows the rules refer to must already be declared, so call this
        method AFTER the ``add_flow_*`` calls of ``add_flows``.

        Parameters
        ----------
        name : str
            Rule set name. Must be unique on the component.
        rules : list
            Ordered rules, each a mapping (or a :class:`~muscadet.rules.Rule`)
            carrying ``cond``, ``cons`` and ``prod``. A guard may be given as a
            list of operands or as an expression string such as
            ``"F4 and F1 >= 10"``; only the structured form is stored.
        **params : dict
            Additional rule set parameters.

        Returns
        -------
        muscadet.rules.RuleSet
            The declared, validated and resolved rule set.

        Raises
        ------
        ValueError
            If the rule set name is already used, if a rule is malformed, if
            more than one rule is declared without a guard, or if a name used
            in a guard / ``cons`` / ``prod`` does not resolve to a declared
            flow.

        Examples
        --------
        >>> comp.add_rules(                                  # doctest: +SKIP
        ...     name="X",
        ...     rules=[
        ...         dict(cond=[{"name": "F4", "negate": True}],
        ...              cons={"F3": 3, "F2": 2}, prod={"X": 2}),
        ...         dict(cond="F4 and F1 >= 10",
        ...              cons={"F1": 3}, prod={"X": 0.5}),
        ...     ],
        ... )
        """
        if name in self.rule_sets:
            raise ValueError(f"Rule set {name} already exists")

        if rules is None:
            rules = []
        if isinstance(rules, (dict, Rule)):
            rules = [rules]

        # Work on independent specifications so that declaring the same rules on
        # two components -- or re-declaring a dumped rule set -- never shares
        # (nor deep-copies) the flow objects bound during resolution.
        rules_specs = [
            rule.model_dump() if isinstance(rule, Rule) else copy.deepcopy(rule)
            for rule in rules
        ]

        rule_set = RuleSet(name=name, rules=rules_specs, **params)

        self.resolve_rule_set(rule_set)

        self.rule_sets[name] = rule_set
        self.forget_sink_input_flows()

        self.compile_rule_mode(rule_set)

        return rule_set

    def compile_rule_mode(self, rule_set):
        """
        Compiles a rule set's guards into a watched mode automaton (KD7, R12).

        One state per rule -- plus a state meaning "no rule applies" when the
        set declares no default (R14) -- and a transition between every pair of
        states, conditioned on the guards. The transitions carry an
        instantaneous law and are registered as WATCHED, so a threshold is
        crossed exactly rather than at the following integration step: a guard
        like ``F1 >= 10`` would otherwise fire late, and by an amount that
        depends on the step size.

        The automaton's ACTIVE STATE -- and not a live guard evaluation -- is
        what selects the coefficient maps :meth:`evaluate_production` reads.
        That freeze within a mode is what breaks the algebraic coupling between
        demand and production the two topological sweeps rest on.

        Called by :meth:`add_rules`, at declaration time: the conditions are
        closures over the flow objects, so they need no variable to exist yet.

        Parameters
        ----------
        rule_set : muscadet.rules.RuleSet
            The rule set to compile, updated in place through its ``mode``.

        Returns
        -------
        muscadet.engines.pycatshoo.rule_mode.RuleMode or None
            None when the set carries no guard at all: its default rule needs
            no automaton, and a model that declares none never gains one.
        """
        if not rule_set.guarded_rules:
            return None

        mode = RuleMode(rule_set, self)
        mode.build()
        mode.register(self.system())

        rule_set.mode = mode

        return mode

    def resolve_rule_set(self, rule_set):
        """
        Resolves every flow name used by a rule set against the declared flows.

        Guard operands follow the discrete production-condition resolution:
        ``port`` forces a side, its absence resolves the input first. The
        resolved side is written back into the operand ``port`` and the flow
        object into its ``flow`` attribute, so the evaluation and the
        guard-compilation layers do not resolve names again.

        ``cons`` names are consumed and therefore resolved against the input
        flows, ``prod`` names are produced and resolved against the output
        flows.

        Parameters
        ----------
        rule_set : muscadet.rules.RuleSet
            The rule set to resolve, updated in place.

        Raises
        ------
        ValueError
            If a name does not resolve to a declared flow. The message names
            the offending name.
        """
        for index, rule in enumerate(rule_set.rules):
            where = f"rule set {rule_set.name}, {rule_set.rule_label(index)}"

            for operand in rule.cond:
                operand.flow, operand.port = self._resolve_rule_flow(
                    operand.name, operand.port, where, "rule guard"
                )
                # A boolean operand naming a CONTINUOUS flow says what it does
                # (R46). Here and not in a validator of RuleOperand: the flow
                # is only bound on the line above, so nothing knew its family
                # any earlier. The production-condition direction normalises
                # through the very same function (R-5).
                operand.op, operand.value, operand.negate = normalise_boolean_operand(
                    operand.flow, operand.op, operand.value, operand.negate
                )

            for flow_name in rule.cons:
                self._resolve_rule_flow(flow_name, "in", where, "rule 'cons' map")

            for flow_name in rule.prod:
                self._resolve_rule_flow(flow_name, "out", where, "rule 'prod' map")

        return rule_set

    def _resolve_rule_flow(self, flow_name, port, where, role):
        """Resolve one rule flow name, returning the ``(flow, port)`` pair.

        A name that designates a declared capacity is refused here (R29): a
        guard reading a level its own rule fills is the mode-chattering case,
        and forbidding it removes that class of instability by construction
        (KD15). Threshold control over production goes through a sensor
        component that reads the capacity and drives a control port.

        A name that designates a MEASUREMENT channel is refused for the same
        reason on a guard, and for a stronger one on a coefficient map (R37): a
        measurement carries a reading, not a quantity, and its channel may
        combine several publishers by mean or median. Letting one appear in
        ``cons`` or ``prod`` is exactly how a non-conserved estimator would leak
        into a mass balance, so the name never resolves there at all.
        """
        if flow_name in self.measurements_in or flow_name in self.measurements_out:
            if role == "rule guard":
                raise ValueError(
                    f"Object {self.name()}: {where}: {role} references "
                    f"measurement channel {flow_name}: a rule guard cannot read "
                    "a measurement. Gate production on a reading through a "
                    "sensor component that reads it and drives a control port, "
                    "then guard on that control port"
                )
            raise ValueError(
                f"Object {self.name()}: {where}: {role} references measurement "
                f"channel {flow_name}, which is not a flow: a measurement "
                "carries a READING and no quantity -- its channel may combine "
                "several publishers by mean or median, which conserves nothing "
                "-- so it can neither be consumed nor produced"
            )

        if flow_name in self.capacities:
            if role == "rule guard":
                raise ValueError(
                    f"Object {self.name()}: {where}: {role} references "
                    f"capacity {flow_name}: a rule guard cannot read a "
                    "capacity level. Gate production on a level through a "
                    "sensor component that reads the capacity and drives a "
                    "control port, then guard on that control port"
                )
            raise ValueError(
                f"Object {self.name()}: {where}: {role} references capacity "
                f"{flow_name}, which is not a flow: an interposed capacity "
                "replaces the flow it buffers automatically, so rules name "
                "flows, never capacities"
            )

        if port == "in":
            flow, kind = self.flows_in.get(flow_name), "input"
        elif port == "out":
            flow, kind = self.flows_out.get(flow_name), "output"
        else:
            # Historical resolution order: input first, then output.
            flow = self.flows_in.get(flow_name)
            if flow is not None:
                port, kind = "in", "input"
            else:
                flow = self.flows_out.get(flow_name)
                if flow is not None:
                    port, kind = "out", "output"
                else:
                    port, kind = None, "input nor output"

        if flow is None:
            raise ValueError(
                f"Object {self.name()}: {where}: flow {flow_name} does not exist "
                f"as {kind} flow (you must create it before using it in a {role})"
            )

        return flow, port

    # ------------------------------------------------------------------
    # Two-sweep evaluation (R5, R7, R8, R15, R31, R34)
    # ------------------------------------------------------------------
    #
    # The algorithm itself lives in ``muscadet.evaluation``, as functions over a
    # component: it is a standalone algorithm rather than a property of the
    # class, and this release established that shape in the sibling units. Each
    # is bound here under its own name, so ``comp.compute_demand()``,
    # ``super().evaluate_production()`` and every other override point behave
    # exactly as they did when the bodies sat in this file.
    #
    # ``muscadet.engines.pycatshoo.ordering`` looks ``compute_capability``, ``compute_demand`` and
    # ``compute_production`` up BY NAME, which is the reason the bindings must
    # keep those names.

    # -- Capability, the forward sweep that runs first (R-20)
    compute_capability = capability.compute_capability
    evaluate_capability = capability.evaluate_capability
    apply_capability = capability.apply_capability
    output_capability = capability.output_capability
    get_input_capability = capability.get_input_capability
    get_supply_scale = capability.get_supply_scale

    # -- Demand, the reverse sweep
    compute_demand = evaluation.compute_demand
    evaluate_demand = evaluation.evaluate_demand
    get_demand_scale = evaluation.get_demand_scale
    recorded_demand_scale = evaluation.recorded_demand_scale
    get_output_demand = evaluation.get_output_demand
    get_output_consumer_demand = evaluation.get_output_consumer_demand
    output_constrains_demand = evaluation.output_constrains_demand
    output_capacity_claims_demand = evaluation.output_capacity_claims_demand
    output_carries_demand = evaluation.output_carries_demand
    apply_demand = evaluation.apply_demand
    get_input_required_demand = evaluation.get_input_required_demand

    # -- Production, the forward sweep
    current_time = evaluation.current_time
    evaluation_time = evaluation.evaluation_time
    output_production_factor = evaluation.output_production_factor
    get_production_factor = evaluation.get_production_factor
    get_uptake_factor = evaluation.get_uptake_factor
    compute_production = evaluation.compute_production
    fill_input_capacities = evaluation.fill_input_capacities
    refresh_continuous_inputs = evaluation.refresh_continuous_inputs
    evaluate_production = evaluation.evaluate_production
    get_active_rule = evaluation.get_active_rule
    get_input_delivered = evaluation.get_input_delivered
    get_input_available = evaluation.get_input_available
    get_input_transferred = evaluation.get_input_transferred
    get_identity_transfer_flows = evaluation.get_identity_transfer_flows
    get_transferable_flows = evaluation.get_transferable_flows
    transfer_named_flows = evaluation.transfer_named_flows
    publish_transfers = evaluation.publish_transfers
    continuous_flow_is_connected = staticmethod(evaluation.continuous_flow_is_connected)
    apply_consumption = evaluation.apply_consumption
    release_unused_supply = evaluation.release_unused_supply
    sink_input_flows = evaluation.sink_input_flows
    release_input_surplus = evaluation.release_input_surplus
    release_output = evaluation.release_output
    apply_production = evaluation.apply_production
    get_output_request = evaluation.get_output_request
    draw_from_capacity = evaluation.draw_from_capacity
    deliver_output = evaluation.deliver_output
    allocate_output = evaluation.allocate_output

    def set_flows(self, **kwargs):
        """
        Finalizes flow setup by configuring variables, message boxes, and automata.

        This method completes the flow initialization process by:
        1. Adding backend variables for each flow
        2. Setting up message boxes for inter-component communication
        3. Configuring sensitive methods for automatic updates
        4. Creating flow-specific automata
        5. Optionally adding default failure automata for output flows

        The method processes all flows (input and output) and ensures they are
        properly integrated with the simulation backend. For output flows with
        default automata enabled, it creates a basic failure mode with extremely
        low failure rates.

        Parameters
        ----------
        **kwargs : dict
            Additional parameters for flow setup (currently unused but reserved
            for future extensions)

        Notes
        -----
        This method should be called after all flows have been added to the
        component. It's typically called automatically during component
        initialization unless partial_init=True is specified.

        The default automata feature (has_default_out_automata) creates a
        basic ok/nok state machine for each output flow with negligible
        failure rates (1e-100), primarily for testing and demonstration purposes.
        """
        flow_list = list(self.flows_in.values()) + list(self.flows_out.values())

        for flow in flow_list:
            # Complete flow setup process
            flow.add_variables(self)
            flow.add_mb(self)
            flow.update_sensitive_methods(self)
            flow.add_automata(self)

            if isinstance(flow, FlowContinuous):
                # A continuous flow's value is written from inside an equation
                # method -- by the production sweep on an output, by the
                # aggregating sensitive method on an input. PyCATSHOO refuses
                # ``setValue`` on a variable its solver does not know about
                # while the differential system is being resolved, so both
                # endpoints are declared EXPLICIT: computed alongside the ODE
                # system, exactly like a capacity's fill. Discrete flows never
                # register -- a purely discrete model must stay what it was,
                # PDMP manager included.
                self.system().pdmp_add_explicit_variable(flow.var_fed)

            if isinstance(flow, FlowContinuousIn):
                # Same reason, for the same solver: the demand sweep writes the
                # demand an input publishes upstream. Only an INPUT holds a
                # demand variable -- an output holds a reference on the demands
                # its consumers publish, and a reference is never written.
                self.system().pdmp_add_explicit_variable(flow.var_demand)

            if getattr(flow, "var_profile", None) is not None:
                # Same reason again: the production sweep (on an output) or the
                # demand sweep (on an input) publishes the profile factor it
                # applied. Only a flow that DECLARES a profile carries the
                # variable, so an unprofiled model registers nothing new.
                self.system().pdmp_add_explicit_variable(flow.var_profile)

            # Add default failure automata for output flows if enabled
            if self.has_default_out_automata and isinstance(flow, FlowDiscreteOut):
                self.add_atm2states(
                    flow.name,
                    st1="ok",
                    st2="nok",
                    init_st2=False,
                    cond_occ_12=True,
                    occ_law_12={"cls": "exp", "rate": 1e-100},
                    occ_interruptible_12=True,
                    effects_12=[(flow.var_fed_available.basename(), False)],
                    cond_occ_21=True,
                    occ_law_21={"cls": "exp", "rate": 1e-100},
                    occ_interruptible_21=True,
                    effects_21=[],
                    derived=True,
                )

        # Declaration is over: the two sweeps may now read the continuous-flow
        # views without filtering the flow dicts again on every evaluation.
        self.freeze_continuous_flows()

    def add_automaton_flow(self, aut):
        """
        Adds an automaton to the component.

        Parameters
        ----------
        aut : dict
            The automaton to add.
        """

        aut_bis = cod3s.PycAutomaton(**aut)
        aut_bis.update_bkd(self)

        self.automata_d[aut_bis.name] = aut_bis

    def compute_effects_tuples(self, effects_str=None):
        """
        Computes the effects tuples from a string.

        Two forms of entry, comma-separated:

        * **boolean** -- ``"f1"`` sets every matching variable True, ``"!f1"``
          sets it False. Resolved against the component's variable basenames,
          exactly as in 1.x.
        * **numeric** -- ``"X=0.5"`` carries the value 0.5 (R18). Resolved
          against the CONTINUOUS OUTPUT flow names first, since a number
          declared against a flow is a derating declaration and
          :meth:`resolve_mode_effects` rewrites it onto the declaring mode's own
          derating variable; a pattern matching no continuous output falls back
          to the variable basenames, so a numeric parameter stays reachable.

        Parameters
        ----------
        effects_str : str, optional
            The effects string.

        Returns
        -------
        list of tuples
            The effects tuples, ``(pattern or variable basename, value)``.
        """
        if not effects_str:
            return []

        effects_strlist = effects_str.split(",")

        effects_tuplelist = []
        for effects in effects_strlist:
            pattern, sep, value_str = effects.partition("=")

            if sep:
                pattern = pattern.strip()
                try:
                    effects_val = float(value_str)
                except ValueError:
                    raise ValueError(
                        f"Object {self.name()}: effect {effects!r} declares a "
                        f"non-numeric value {value_str.strip()!r}; the "
                        "'pattern=value' form carries a number (a derating "
                        "rate), the boolean form is written 'pattern' or "
                        "'!pattern'"
                    )

                effects_tuplelist_cur = [
                    (flow_name, effects_val)
                    for flow_name in self.flows_continuous_out
                    if re.search(pattern, flow_name)
                ]

                if not effects_tuplelist_cur:
                    effects_tuplelist_cur = [
                        (var.basename(), effects_val)
                        for var in self.variables()
                        if re.search(pattern, var.basename())
                    ]

                effects_tuplelist += effects_tuplelist_cur
                continue

            effects_val = not effects.startswith("!")
            effects_bis = effects.replace("!", "")
            effects_tuplelist_cur = [
                (var.basename(), effects_val)
                for var in self.variables()
                if re.search(effects_bis, var.basename())
            ]

            effects_tuplelist += effects_tuplelist_cur

        return effects_tuplelist

    # ------------------------------------------------------------------
    # Derating: what a failure mode leaves of a continuous output (R18-R20)
    # ------------------------------------------------------------------
    #
    # The engine lives in ``muscadet.derating``, as functions over a component,
    # and is bound here under its own names: ``add_derating`` in particular is
    # public API, called by a caller holding a mode declared OUTSIDE the
    # component (see ``muscadet.derating.add_derating``).

    match_continuous_outputs = derating.match_continuous_outputs
    add_derating = derating.add_derating
    allocate_derating = derating.allocate_derating
    derating_vars_of = derating.derating_vars_of
    continuous_endpoint_names = derating.continuous_endpoint_names
    pat_to_var_value_list = derating.pat_to_var_value_list
    resolve_mode_effects = derating.resolve_mode_effects
    release_deratings = derating.release_deratings

    def add_atm2states(
        self,
        name,
        st1="absent",
        st2="present",
        init_st2=False,
        cond_occ_12=True,
        occ_law_12=None,
        occ_interruptible_12=True,
        effects_12=[],
        cond_occ_21=True,
        occ_law_21=None,
        occ_interruptible_21=True,
        effects_21=[],
        derived=False,
    ):
        """
        Adds a two-state automaton to the component.

        Parameters
        ----------
        name : str
            The name of the automaton.
        st1 : str, optional
            The name of the first state (default is "absent").
        st2 : str, optional
            The name of the second state (default is "present").
        init_st2 : bool, optional
            Indicates if the initial state is the second state (default is False).
        cond_occ_12 : bool or str, optional
            The condition for the transition from the first state to the second state (default is True).
        occ_law_12 : dict, optional
            The occurrence law for the transition from the first state to the second state (default is {"cls": "delay", "time": 0}).
        occ_interruptible_12 : bool, optional
            Indicates if the transition from the first state to the second state is interruptible (default is True).
        effects_12 : list of tuples, optional
            The effects of the transition from the first state to the second state (default is []).
        cond_occ_21 : bool or str, optional
            The condition for the transition from the second state to the first state (default is True).
        occ_law_21 : dict, optional
            The occurrence law for the transition from the second state to the first state (default is {"cls": "delay", "time": 0}).
        occ_interruptible_21 : bool, optional
            Indicates if the transition from the second state to the first state is interruptible (default is True).
        effects_21 : list of tuples, optional
            The effects of the transition from the second state to the first state (default is []).
        derived : bool, optional
            Internal. ``True`` marks an automaton muscadet builds ITSELF from
            another declaration -- a discrete output's default ok/nok pair, a
            sensor's deadband, the pair a failure mode builds -- so that it is
            kept out of :attr:`declared_automata` and therefore out of the spec
            :func:`muscadet.engines.pycatshoo.document.component_spec` reads back. Emitting it
            there would build it twice, once from the declaration that
            generates it and once from the copy.

        Notes
        -----
        An effect naming a CONTINUOUS OUTPUT is a **derating** declaration
        (R18): ``effects_12=[("X", 0.5)]`` leaves half of what ``X`` produces
        while the mode holds. It is rewritten onto the variable this mode owns
        on that output, ``{name}_derating_X``, so two modes derating ``X``
        compose by minimum (R20) instead of overwriting one another. The
        opposite state returns the variable to 1 unless it declares a value of
        its own -- see :meth:`release_deratings`.

        Everything else keeps the 1.x resolution: a regex over the component's
        variable basenames, and a boolean clamped while the state holds.
        """

        # What the caller declared, captured HERE because the occurrence laws
        # are consumed below, and recorded at the end of the method beside the
        # other bookkeeping, so that an automaton refused halfway leaves no
        # record of itself. Kept for ``muscadet.engines.pycatshoo.document.component_spec``, which
        # cannot recover it from the built automaton.
        declaration = (
            None
            if derived
            else copy_declaration(
                dict(
                    name=name,
                    st1=st1,
                    st2=st2,
                    init_st2=init_st2,
                    cond_occ_12=cond_occ_12,
                    occ_law_12=occ_law_12,
                    occ_interruptible_12=occ_interruptible_12,
                    effects_12=effects_12,
                    cond_occ_21=cond_occ_21,
                    occ_law_21=occ_law_21,
                    occ_interruptible_21=occ_interruptible_21,
                    effects_21=effects_21,
                )
            )
        )

        # Normalise the occurrence-law sentinels, exactly as
        # ``cod3s.PycComponent.add_aut2st`` does. They MUST be rebuilt on every
        # call: ``TransitionModel.sanitize_occ_law`` rewrites their ``cls``
        # entry in place and ``ObjCOD3S.from_dict`` then pops it, so a shared
        # default mapping is emptied by its first use and the second defaulted
        # call raises "Missing attribute 'cls'".
        #
        # A law the CALLER supplies is consumed the same way, and that is not a
        # theoretical concern: a declaration held in data -- a spec built once
        # and used to raise two systems, which is what
        # :func:`muscadet.engines.pycatshoo.document.build_component` and the COD3S Platform
        # importer both do -- is emptied by its first use and refused on its
        # second with the same "Missing attribute 'cls'". The copy below is
        # what keeps a declaration reusable; the underlying rewrite lives in
        # ``cod3s.pycatshoo.automaton.TransitionModel.sanitize_occ_law``.
        if occ_law_12 is None:
            occ_law_12 = {"cls": "delay", "time": 0}
        else:
            occ_law_12 = copy_declaration(occ_law_12)
        if occ_law_21 is None:
            occ_law_21 = {"cls": "delay", "time": 0}
        else:
            occ_law_21 = copy_declaration(occ_law_21)

        st1_name = f"{name}_{st1}"
        st2_name = f"{name}_{st2}"

        aut = cod3s.PycAutomaton(
            name=f"{self.name()}_{name}",
            states=[st1_name, st2_name],
            init_state=st2_name if init_st2 else st1_name,
            transitions=[
                {
                    "name": f"{name}_{st1}_{st2}",
                    "source": f"{st1_name}",
                    "target": f"{st2_name}",
                    "is_interruptible": occ_interruptible_12,
                    "occ_law": occ_law_12,
                },
                {
                    "name": f"{name}_{st2}_{st1}",
                    "source": f"{st2_name}",
                    "target": f"{st1_name}",
                    "is_interruptible": occ_interruptible_21,
                    "occ_law": occ_law_21,
                },
            ],
        )

        aut.update_bkd(self)

        # Jump 1 -> 2
        # -----------
        # Conditions
        trans_name_12 = f"{name}_{st1}_{st2}"
        if isinstance(cond_occ_12, bool):
            aut.get_transition_by_name(trans_name_12)._bkd.setCondition(cond_occ_12)

        elif isinstance(cond_occ_12, str):
            aut.get_transition_by_name(trans_name_12)._bkd.setCondition(
                self.variable(cond_occ_12)
            )
        else:
            raise ValueError(
                f"Condition '{cond_occ_12}' for transition {trans_name_12} not supported"
            )

        # Effects
        #
        # Both directions are resolved BEFORE either is wired: an effect naming
        # a continuous output allocates the derating variable this mode owns on
        # it (R18), and the mode must then return that variable to nominal on
        # its other state -- see ``release_deratings`` below.
        var_value_list_12 = self.resolve_mode_effects(name, effects_12)
        var_value_list_21 = self.resolve_mode_effects(name, effects_21)
        self.release_deratings(name, var_value_list_12, var_value_list_21)

        st2_bkd = aut.get_state_by_name(st2_name)._bkd
        if len(var_value_list_12) > 0:

            def sensitive_method_12():
                if st2_bkd.isActive():
                    [var.setValue(value) for var, value in var_value_list_12]

            # setattr(comp._bkd, method_name, sensitive_method)
            method_name_12 = f"effect_{self.name()}_{trans_name_12}"
            aut._bkd.addSensitiveMethod(method_name_12, sensitive_method_12)
            [
                var.addSensitiveMethod(method_name_12, sensitive_method_12)
                for var, value in var_value_list_12
            ]

            # The effect of the state the automaton STARTS in belongs to the
            # initial fixpoint (#12). Wired to state changes alone, a mode
            # declared in its second state never applied it: starting in a
            # state is not a change, and the system started as if healthy.
            # Guarded by the state, so it is inert while the mode is in st1.
            #
            # Only the SECOND state needs it. The effects of st1 restore the
            # nominal values the variables are created at, and replaying them
            # at start would let a mode at rest overwrite, by evaluation order
            # alone, a gate another mode starting failed has just cleared.
            register_initial_evaluation(
                self,
                sensitive_method_12,
                [var for var, _ in var_value_list_12],
                RANK_EFFECT,
                start_name=f"init_{method_name_12}",
            )

        # Jump 2 -> 1
        # -----------
        # Conditions
        trans_name_21 = f"{name}_{st2}_{st1}"
        if isinstance(cond_occ_21, bool):
            aut.get_transition_by_name(trans_name_21)._bkd.setCondition(cond_occ_21)

        elif isinstance(cond_occ_21, str):
            aut.get_transition_by_name(trans_name_21)._bkd.setCondition(
                self.variable(cond_occ_21)
            )
        else:
            raise ValueError(
                f"Condition '{cond_occ_21}' for transition {trans_name_21} not supported"
            )
        # Effects
        st1_bkd = aut.get_state_by_name(st1_name)._bkd
        if len(var_value_list_21) > 0:

            def sensitive_method_21():
                if st1_bkd.isActive():
                    [var.setValue(value) for var, value in var_value_list_21]

            # setattr(comp._bkd, method_name, sensitive_method)
            method_name_21 = f"effect_{self.name()}_{trans_name_21}"
            aut._bkd.addSensitiveMethod(method_name_21, sensitive_method_21)
            [
                var.addSensitiveMethod(method_name_21, sensitive_method_21)
                for var, value in var_value_list_21
            ]

        # Update automata dict
        # --------------------
        self.automata_d[aut.name] = aut

        if declaration is not None:
            self.declared_automata[name] = declaration

        # What this mode reads and what it writes, for the loop analysis of
        # ``muscadet.engines.pycatshoo.ordering``. A boolean condition reads nothing.
        self.mode_signals[name] = {
            "conditions": [
                cond for cond in (cond_occ_12, cond_occ_21) if isinstance(cond, str)
            ],
            "effects": [
                var.basename()
                for var, _ in list(var_value_list_12) + list(var_value_list_21)
            ],
        }

    def add_exp_failure_mode(
        self,
        name,
        failure_state="occ",
        failure_cond=True,
        failure_rate=0,
        failure_effects=[],
        failure_param_name="lambda",
        repair_state="rep",
        repair_cond=True,
        repair_rate=0,
        repair_effects=[],
        repair_param_name="mu",
    ):
        """
        Adds an exponential failure mode to the component.

        Parameters
        ----------
        name : str
            The name of the failure mode.
        failure_cond : bool, optional
            The condition for the failure (default is True).
        failure_rate : float, optional
            The rate of failure (default is 0).
        failure_effects : list of tuples, optional
            The effects of the failure (default is []).
        failure_param_name : str, optional
            The name of the failure parameter (default is "lambda").
        repair_cond : bool, optional
            The condition for the repair (default is True).
        repair_rate : float, optional
            The rate of repair (default is 0).
        repair_effects : list of tuples, optional
            The effects of the repair (default is []).
        repair_param_name : str, optional
            The name of the repair parameter (default is "mu").

        Notes
        -----
        ``failure_effects=[("X", 0.5)]`` on a continuous output ``X`` derates it
        (R18): see :meth:`add_atm2states`, which this funnels through.
        """

        # What the caller declared, for ``muscadet.engines.pycatshoo.document.component_spec``:
        # the built automaton carries the RATES but not the mode that asked for
        # them, so a spec read back from ``automata_d`` would rebuild a bare
        # automaton and lose the two parameter variables downstream indicators
        # reference by name.
        self.declared_failure_modes[name] = copy_declaration(
            dict(
                cls="exp",
                name=name,
                failure_state=failure_state,
                failure_cond=failure_cond,
                failure_rate=failure_rate,
                failure_effects=failure_effects,
                failure_param_name=failure_param_name,
                repair_state=repair_state,
                repair_cond=repair_cond,
                repair_rate=repair_rate,
                repair_effects=repair_effects,
                repair_param_name=repair_param_name,
            )
        )

        # Create lambda/mu parameter for failure mode name
        failure_rate_name = f"{name}_{failure_param_name}"
        self.params[failure_rate_name] = self.addVariable(
            failure_rate_name, pyc.TVarType.t_double, failure_rate
        )
        repair_rate_name = f"{name}_{repair_param_name}"
        self.params[repair_rate_name] = self.addVariable(
            repair_rate_name, pyc.TVarType.t_double, repair_rate
        )

        self.add_atm2states(
            name=name,
            st1=repair_state,
            st2=failure_state,
            init_st2=False,
            cond_occ_12=failure_cond,
            occ_law_12={"cls": "exp", "rate": self.params[failure_rate_name]},
            occ_interruptible_12=True,
            effects_12=failure_effects,
            cond_occ_21=repair_cond,
            occ_law_21={"cls": "exp", "rate": self.params[repair_rate_name]},
            occ_interruptible_21=True,
            effects_21=repair_effects,
            derived=True,
        )

    def add_delay_failure_mode(
        self,
        name,
        failure_state="occ",
        failure_cond=True,
        failure_time=0,
        failure_effects=[],
        failure_param_name="ttf",
        repair_state="rep",
        repair_cond=True,
        repair_time=0,
        repair_effects=[],
        repair_param_name="ttr",
    ):
        """
        Add a delay failure mode to the component.

        Parameters
        ----------
        name : str
            The name of the failure mode.
        failure_cond : bool, optional
            The condition for the failure (default is True).
        failure_time : float, optional
            The time to failure (default is 0).
        failure_effects : list of tuples, optional
            The effects of the failure (default is []).
        failure_param_name : str, optional
            The name of the failure parameter (default is "ttf").
        repair_cond : bool, optional
            The condition for the repair (default is True).
        repair_time : float, optional
            The time to repair (default is 0).
        repair_effects : list of tuples, optional
            The effects of the repair (default is []).
        repair_param_name : str, optional
            The name of the repair parameter (default is "ttr").

        Notes
        -----
        ``failure_effects=[("X", 0.5)]`` on a continuous output ``X`` derates it
        (R18): see :meth:`add_atm2states`, which this funnels through.
        """

        # Same as the exponential mode above, and for the same reason.
        self.declared_failure_modes[name] = copy_declaration(
            dict(
                cls="delay",
                name=name,
                failure_state=failure_state,
                failure_cond=failure_cond,
                failure_time=failure_time,
                failure_effects=failure_effects,
                failure_param_name=failure_param_name,
                repair_state=repair_state,
                repair_cond=repair_cond,
                repair_time=repair_time,
                repair_effects=repair_effects,
                repair_param_name=repair_param_name,
            )
        )

        # Create lambda/mu parameter for failure mode name
        failure_time_name = f"{name}_{failure_param_name}"
        self.params[failure_time_name] = self.addVariable(
            failure_time_name, pyc.TVarType.t_double, failure_time
        )
        repair_time_name = f"{name}_{repair_param_name}"
        self.params[repair_time_name] = self.addVariable(
            repair_time_name, pyc.TVarType.t_double, repair_time
        )

        self.add_atm2states(
            name=name,
            st1=repair_state,
            st2=failure_state,
            init_st2=False,
            cond_occ_12=failure_cond,
            occ_law_12={"cls": "delay", "time": self.params[failure_time_name]},
            occ_interruptible_12=True,
            effects_12=failure_effects,
            cond_occ_21=repair_cond,
            occ_law_21={"cls": "delay", "time": self.params[repair_time_name]},
            occ_interruptible_21=True,
            effects_21=repair_effects,
            derived=True,
        )


#: The declaration kind this module builds, as :mod:`muscadet.declare` reads it.
KIND = "flow"


def build(system, spec):
    """Build a flow component from its declaration.

    The builder the ``pycatshoo`` engine registers for the ``flow`` kind
    (:mod:`muscadet.engines.pycatshoo.components`). ``spec`` is the document
    :func:`muscadet.engines.pycatshoo.document.build_component` checked: ``cls`` names the live
    class to build, ``ObjFlow`` unless the document names another live class
    of the model, ``params`` is the declaration of that class, and the
    sections are added on top of what the class declared.

    The component is built with ``partial_init=True`` and ``set_flows()`` is
    called here, once, after every section that needs to precede it.
    """
    from muscadet.declare import (
        DECLARATION_SECTIONS,
        POST_SET_FLOWS_SECTIONS,
        ComponentSpecError,
        _entries,
        _failure_mode_method,
        check_spec,
    )

    name = check_spec(spec)
    clsname = spec.get("cls", "ObjFlow")
    params = spec.get("params") or {}

    comp = system.add_component(
        cls=clsname,
        name=name,
        label=spec.get("label"),
        description=spec.get("description"),
        metadata=spec.get("metadata", {}),
        create_default_out_automata=spec.get("create_default_out_automata", False),
        partial_init=True,
    )

    # ``cod3s.PycSystem.add_component`` WARNS on a name the system already
    # holds and returns None, so every line below dereferenced None and the
    # caller got ``'NoneType' object has no attribute 'metadata'`` -- a
    # traceback naming neither the spec nor the name that collided. A duplicate
    # instance name is the single most likely defect in a platform export or a
    # generated study, which is the input this module exists for, so it is the
    # one shape that has to name itself.
    if comp is None:
        raise ComponentSpecError(
            f"Component {name}: the system already holds a component of that "
            f"name. A spec builds a NEW component; give this one a distinct "
            f"'name', or read the existing one back with component_spec"
        )

    # The named class's own declaration. ``partial_init`` skipped the
    # constructor's call, so it is made here instead, which is what lets a
    # shipped class serve as a template the spec then adds to. ``metadata`` is
    # passed back the way ``ObjFlow.__init__`` passes it, since the continuous
    # KB accepts it as a declaration key.
    class_params = dict(params, metadata=comp.metadata)
    comp.add_flows(**class_params)

    for section, method_name in DECLARATION_SECTIONS:
        entries = _entries(spec, section, name)

        # Resolved only for a section the spec actually carries. Looked up for
        # every section, an entry of :data:`DECLARATION_SECTIONS` that a given
        # component class does not build -- the controller sections, which
        # belong to a PEER of ``ObjFlow`` (R39) -- made EVERY build of EVERY
        # component fail on a missing attribute, and the failure named a method
        # rather than a section.
        if not entries:
            continue

        method = getattr(comp, method_name, None)

        if method is None:
            raise ComponentSpecError(
                f"Component {name}: section {section!r} is declared, but "
                f"{clsname} has no {method_name}() to build it. A section a "
                f"spec may carry and the component cannot build is a "
                f"declaration silently lost"
            )

        for entry in entries:
            # ``add_flow`` takes the whole mapping positionally, the others take
            # it as keywords. A spec is data the caller keeps and may build
            # twice, so nothing here may write through it -- and ``add_flow``
            # needs no copy from us, ``postprocess_flow_specs`` opening with one
            # of its own. Copying twice cost a walk per flow on every build.
            #
            # An entry a class of a model declared says which door it came
            # through, and is handed over as that class handed it: a keyword
            # door takes its arguments as they are, shared objects included.
            door = getattr(entry, "door", None)
            recorded = hasattr(entry, "order")
            if section == "flows" and door is not None:
                getattr(comp, door)(
                    **{key: value for key, value in entry.items() if key != "cls"}
                )
            elif section == "flows":
                method(entry)
            elif recorded:
                method(**entry)
            else:
                method(**copy_declaration(entry))

    # The SAME arguments ``add_flows`` was given, exactly as
    # ``ObjFlow.__init__`` hands them to both. A class may override
    # ``set_flows`` and read its own declaration keys there:
    # ``SensorContinuous`` builds its deadband automaton in that override,
    # because the automaton reads state variables only ``set_flows`` creates.
    # Called bare, the override finds no ``activate`` in its kwargs, returns
    # early, and the sensor is built without the memory that holds its output
    # inside the band -- a component that thresholds but chatters.
    comp.set_flows(**class_params)

    # Driven from :data:`POST_SET_FLOWS_SECTIONS` rather than written out twice,
    # so the constant is what decides. Hardcoded, a third name added to it would
    # be admitted by ``COMPONENT_KEYS``, accepted by ``check_spec`` and then
    # silently ignored here -- the exact class of dead declaration this module
    # refuses everywhere else. The ``else`` below is what makes that impossible.
    #
    # ``copy_declaration``, not ``copy.deepcopy``, and this is the section where
    # the difference bites: an occurrence law legitimately holds the PyCATSHOO
    # variable its rate lives in -- ``{"cls": "exp", "rate": <IVariable>}``,
    # which is what ``add_exp_failure_mode`` writes so an indicator can name the
    # rate -- and deep-copying that raises ``Pickling of "Pycatshoo.IVariable"
    # instances is not enabled``. Sharing the leaves is also the correct
    # semantics, not merely the one that runs: an engine handle is one variable.
    post = [
        (section, entry)
        for section in POST_SET_FLOWS_SECTIONS
        for entry in _entries(spec, section, name)
    ]
    # What a class of a model declared once its flows were set is replayed in
    # the order the class wrote it: an automaton declared after a failure mode
    # resolves its effects on the variables that mode created.
    if post and all(hasattr(entry, "order") for _, entry in post):
        post.sort(key=lambda item: item[1].order)

    for section, entry in post:
        entry = dict(entry) if hasattr(entry, "order") else copy_declaration(entry)
        if section == "deratings":
            # Through the public door, so the rebuilt component records the
            # pair again and reads back into the declaration it came from.
            try:
                comp.add_derating(entry["mode"], entry["flow"])
            except ValueError as exc:
                raise ComponentSpecError(
                    f"Component {name}: 'deratings' entry for mode "
                    f"{entry['mode']!r} names flow {entry['flow']!r}: {exc}"
                ) from exc
        elif section == "automata":
            comp.add_atm2states(**entry)
        elif section == "failure_modes":
            method_name = _failure_mode_method(entry, name)
            entry.pop("cls", None)
            getattr(comp, method_name)(**entry)
        else:
            raise ComponentSpecError(
                f"Component {name}: section {section!r} is declared in "
                f"POST_SET_FLOWS_SECTIONS but build_component does not "
                f"build it. A section a spec may carry and nothing builds "
                f"is a declaration silently lost"
            )

    return comp


def component_spec(comp):
    """Read a live flow component back into a declaration.

    See :func:`muscadet.engines.pycatshoo.document.flow_component_spec`, which this serves.
    """
    import math

    from muscadet.declare import (
        PROD_COND_FIELDS,
        RUN_COND_FIELDS,
        SERVE_COND_FIELDS,
        SOURCE_CLS_KEY,
        _as_data,
        _checked_declaration,
        _checked_document,
        _declared_object_spec,
    )

    from .document import _declaration_fields, _prod_cond_spec

    from .transfer import TRANSFER_CLASSES

    where = f"Component {comp.basename()}"

    flows = []
    for side, flow_dict in (("in", comp.flows_in), ("out", comp.flows_out)):
        for flow_name, flow in flow_dict.items():
            fields = _declaration_fields(flow, f"{where}, flow {flow_name} {side}")

            # Generated timer state names are native plumbing, reconstructed
            # from the flow name. Exporting them as custom names makes other
            # engines reject an otherwise portable timed output.
            if isinstance(flow, FlowDiscreteOutTempo):
                for key, suffix in (
                    ("state_enable_name", "enabled"),
                    ("state_disable_name", "disabled"),
                ):
                    if fields.get(key) == f"{flow_name}_{suffix}":
                        fields.pop(key)

            # The production condition is stored resolved, so it is rebuilt
            # rather than dumped, and the two matrices derived from it are
            # dropped: ``postprocess_flow_specs`` recomputes them, and a stale
            # copy beside a rebuilt condition is worse than none.
            for field in PROD_COND_FIELDS:
                fields.pop(field, None)
            prod_cond = _prod_cond_spec(
                comp,
                getattr(flow, "var_prod_cond", None),
                getattr(flow, "var_prod_cond_negate", None),
                getattr(flow, "var_prod_cond_compare", None),
            )
            if prod_cond:
                fields["var_prod_cond"] = prod_cond

            # ``model_dump`` writes ``cls`` already, through the ObjCOD3S dump
            # hook; setting it explicitly keeps the spec correct if that ever
            # changes, and costs nothing.
            fields["cls"] = type(flow).__name__
            flows.append(fields)

    def dump_all(objects, kind, skip=()):
        out = []
        for obj_name, obj in objects.items():
            fields = _declaration_fields(obj, f"{where}, {kind} {obj_name}", skip=skip)
            fields.pop("cls", None)
            out.append(fields)
        return out

    # A discharge command is stored RESOLVED, exactly as a production condition
    # is, so it is rebuilt rather than dumped and the two matrices derived from
    # it are skipped: the rebuild recomputes them, and a stale copy beside a
    # rebuilt condition is worse than none.
    capacities = dump_all(comp.capacities, "capacity", skip=SERVE_COND_FIELDS)

    for entry, capacity in zip(capacities, comp.capacities.values()):
        serve_cond = _prod_cond_spec(
            comp,
            getattr(capacity, "serve_cond", None),
            getattr(capacity, "serve_cond_negate", None),
            getattr(capacity, "serve_cond_compare", None),
        )

        if serve_cond:
            entry["serve_cond"] = serve_cond
        else:
            # Without a condition the mode says nothing, and writing it would
            # change the bytes of every capacity spec ever stored -- the very
            # argument the infinite ceiling is popped on, just below.
            entry.pop("serve_cond_inner_mode", None)

        # A discharge ceiling of ``inf`` says nothing either, and writing it
        # would put the JSON literal ``Infinity`` into EVERY capacity spec,
        # including those of models declared before the field existed (R48).
        # ``fill_rate`` is the counter-example and stays: its default is 0.0,
        # so an infinite one is something a modeller wrote.
        if entry.get("serve_rate") == math.inf:
            entry.pop("serve_rate")

        # A closed volume says nothing about the atmosphere, and writing a null
        # would change the bytes of every capacity spec ever stored (R53).
        if entry.get("makeup_flow") is None:
            entry.pop("makeup_flow", None)

    # A machine's on/off command is stored RESOLVED too (R52), and handled as
    # the discharge command is just above, for the same two reasons.
    mixtures = dump_all(comp.mixtures, "mixture group", skip=RUN_COND_FIELDS)

    for entry, group in zip(mixtures, comp.mixtures.values()):
        run_cond = _prod_cond_spec(
            comp, group.run_cond, group.run_cond_negate, group.run_cond_compare
        )

        if run_cond:
            entry["run_cond"] = run_cond
        else:
            entry.pop("run_cond_inner_mode", None)

    transfers = []
    for pair_name, pair in comp.transfers.items():
        transfers.append(
            {
                "name": pair.name,
                "flows": list(pair.flows),
                "equation": _declared_object_spec(
                    pair.equation,
                    TRANSFER_CLASSES,
                    f"{where}, transfer {pair_name}",
                ),
            }
        )

    spec = _as_data(
        {
            "name": comp.basename(),
            "cls": "ObjFlow",
            SOURCE_CLS_KEY: getattr(comp, "declared_source_cls", None)
            or type(comp).__name__,
            "flows": flows,
            "capacities": capacities,
            "measurements_in": dump_all(comp.measurements_in, "measurement in"),
            "measurements_out": dump_all(comp.measurements_out, "measurement out"),
            "rules": dump_all(comp.rule_sets, "rule set"),
            "transfers": transfers,
            "mixtures": mixtures,
        }
    )

    # The deratings allocated for a mode declared OUTSIDE the component (#13),
    # bar those a mode declared ON it allocates as well: that mode recreates
    # its own variable. Written only when one is left, so the spec of every
    # component that carries none stays byte-identical to what it was before
    # the section.
    deratings = [
        {"mode": mode_name, "flow": flow_name}
        for mode_name, flow_name in comp.declared_deratings
        if (mode_name, flow_name) not in comp.mode_owned_deratings
    ]
    if deratings:
        spec["deratings"] = deratings

    # Declared verbatim rather than dumped, so they get their own gate -- see
    # :func:`_checked_declaration`.
    for section, declared, kind in (
        ("automata", comp.declared_automata, "automaton"),
        ("failure_modes", comp.declared_failure_modes, "failure mode"),
    ):
        spec[section] = [
            _checked_declaration(entry, f"{where}, {kind} {entry_name}")
            for entry_name, entry in declared.items()
        ]

    # The constructor's own declaration. Written only when it says something:
    # ``label`` defaults to the name and ``description`` to the label, so
    # emitting them unconditionally would fill every spec with its own name
    # twice. ``create_default_out_automata`` is the one that is BEHAVIOUR
    # rather than decoration -- dropped, the rebuilt component had no ok/nok
    # pair on its discrete outputs and any indicator naming one was silently
    # gone -- and ``metadata`` is where a platform export attaches what it
    # knows about an instance.
    if comp.label != comp.basename():
        spec["label"] = comp.label
    if comp.description != comp.label:
        spec["description"] = comp.description
    if comp.metadata:
        spec["metadata"] = _checked_declaration(comp.metadata, f"{where}, metadata")
    if getattr(comp, "has_default_out_automata", False):
        spec["create_default_out_automata"] = True

    return _checked_document(spec, f"component {comp.basename()}")


ObjFlow.component_spec = component_spec
