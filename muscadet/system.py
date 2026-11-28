import copy
import re
import warnings

import cod3s

from muscadet.engines.pycatshoo.capacity import (
    MEASUREMENT_LEVEL,
    MEASUREMENT_RATE,
    MEASUREMENT_RATIO,
)
from .declare import (
    GENERATED_INDICATORS_DEFAULT,
    checked_generated_indicators,
    declared_occurrence_state,
    removed_mode_class_message,
)
from .engine import (
    is_reference_engine,
    isimu_start_on,
    system_declaration,
    run_targets,
    simulate_on,
)
from muscadet.engines.pycatshoo.flow_continuous import (
    RATE_OBSERVATION_IN_SUFFIX,
    RATE_OBSERVATION_OUT_SUFFIX,
    FlowContinuous,
)
from .initial_state import initial_fixpoint_refusal, register_initial_settle
from muscadet.engines.pycatshoo.mixture import (
    MixtureGroupError,
    resolve_mixture_groups,
)  # noqa: F401
from .mode_signals import publish_mode_signals
from .controller import ObjCtrl as ControllerDeclaration
from .logic_gate import ObjLogicGate as LogicGateDeclaration
from .obj import ObjFlow as FlowDeclaration
from .engines.pycatshoo import flow_component as _live_flow_component  # noqa: F401
from .obj_logic import LogicAnd, LogicOr
from .ordering import (
    CAPACITY_ORDER_BASE,
    EquationRegistration,
    build_continuous_flow_graph,
    component_is_continuous,
    register_equation_order,
)
from .profile import register_noise_seed

#: The component classes that are DECLARATIONS, by the ``cls`` name a model
#: writes. A system adding one of them hands its declaration to
#: :func:`muscadet.declare.build_component`, which reaches the engine's
#: component builder, instead of searching a live class by that name.
DECLARED_COMPONENT_CLASSES = {
    "ObjLogicGate": LogicGateDeclaration,
    "ObjCtrl": ControllerDeclaration,
}

#: The declarations a model may derive a class of its own from, found by the
#: name of that class. A gate has no such use: its whole declaration is its
#: arguments.
DERIVABLE_DECLARATIONS = (ControllerDeclaration, FlowDeclaration)


def declared_component_class(name):
    """The declaration class a model writes as ``cls=name``, or ``None``.

    One of :data:`DECLARED_COMPONENT_CLASSES`, or a class a model derived from
    one of :data:`DERIVABLE_DECLARATIONS`: such a class fixes part of the
    declaration in its constructor and is found by its name, as a class of the
    model always was. It is looked up before the live classes, and a model
    keeps the names of its classes distinct: of two carrying the same name,
    which one is returned is not specified.
    """
    declared = DECLARED_COMPONENT_CLASSES.get(name)
    if declared is not None or not isinstance(name, str):
        return declared

    found = None
    pending = list(DERIVABLE_DECLARATIONS)
    while pending:
        for derived in pending.pop().__subclasses__():
            if derived.__name__ == name:
                found = derived
            pending.append(derived)
    return found


#: Name of the single PDMP manager a muscadet system owns. Every continuous
#: declaration registers on *this* manager, which is what makes PyCATSHOO
#: sequence equation methods of *different* components against each other
#: (verified: flipping the order integers flips the observed call sequence).
PDMP_MANAGER_NAME = "muscadet_pdmp"

#: Message-box suffixes an OUTPUT flow exports, longest first so that
#: ``{f}_available_out`` resolves to ``f`` rather than to ``f_available``. A
#: name matching none of them belongs to no flow -- a measurement link
#: (``{c}_level_out``), a logic gate's export -- and is left alone.
FLOW_OUT_SUFFIXES = ("_available_out", "_out")

#: Same for the boxes an INPUT side offers. ``_trigger_in`` is the third
#: channel of a discrete trigger flow, whose flow object lives in ``flows_out``
#: on the receiving component -- see :meth:`System.flow_behind_message_box`.
FLOW_IN_SUFFIXES = ("_available_in", "_trigger_in", "_in")

#: The box a capacity or a republishing instrument exports its level on, and the
#: import that reads it (R33). The rate counterparts live in
#: :mod:`muscadet.flow_continuous`, beside the output that publishes them.
LEVEL_OUT_SUFFIX = "_level_out"
LEVEL_IN_SUFFIX = "_level_in"


class ModelChangedAfterPrerunError(ValueError):
    """The continuous model grew after the pre-run step registered its equations.

    The pre-run step runs **once**, at the start of the first run: it derives
    the evaluation order from the whole connection graph and registers the two
    sweep equations of every continuous component on the PDMP manager. A
    continuous component -- or a continuous connection -- appearing after that
    is never registered, and there is no way to register it correctly
    afterwards:

    * PyCATSHOO **refuses** to register an equation the manager already holds
      (``[E]L'ODE <comp>.<method> appartient déjà au PDMP muscadet_pdmp``), and
      ``IPDMPManager`` exposes no removal counterpart. The equation set of a
      manager is append-only;
    * the order is derived **globally** from the graph, so a late component
      does not merely add equations, it renumbers existing ones -- and those
      are exactly the registrations that cannot be redone. Appending the new
      equations above every order already taken is all that is left, and it
      puts a demand equation above production equations, breaking the band
      separation :meth:`muscadet.ObjFlow.get_output_request` relies on.

    Left undiagnosed, the late component runs **inert**: its rules never
    evaluate, its outputs hold their declared defaults, and the demand it
    should have published upstream is missing -- so the components feeding it
    silently produce less too. The acyclicity check of R30 is skipped along
    with the rest, so a loop closed after the first run is not refused either.

    Raised from :meth:`muscadet.System.prerun`, which both run entry points go
    through, so it fires at ``simulate()`` / ``isimu_start()`` -- before any
    result exists to be wrong.
    """


def describe_model_change(before, after):
    """Describe how a system's continuous graph changed, as a list of phrases.

    Parameters
    ----------
    before, after : tuple
        Signatures as returned by :meth:`muscadet.System.model_signature`:
        ``(node names, continuous connections)``.

    Returns
    -------
    list of str
        Empty when the two signatures agree.
    """
    nodes_before, cnx_before = before
    nodes_after, cnx_after = after

    changes = []

    added = [name for name in nodes_after if name not in set(nodes_before)]
    if added:
        changes.append(f"components added since: {', '.join(added)}")

    removed = [name for name in nodes_before if name not in set(nodes_after)]
    if removed:
        changes.append(f"components removed since: {', '.join(removed)}")

    def label(cnct):
        return f"{cnct.source}.{cnct.flow}_out -> {cnct.target}.{cnct.flow}_in"

    # Only over the components present on BOTH sides: a connection to a
    # component already reported as added says nothing more.
    common = set(nodes_before) & set(nodes_after)

    def between_common(connections):
        return [
            cnct
            for cnct in connections
            if cnct.source in common and cnct.target in common
        ]

    kept_before = between_common(cnx_before)
    kept_after = between_common(cnx_after)

    new_cnx = [cnct for cnct in kept_after if cnct not in set(kept_before)]
    if new_cnx:
        changes.append(
            "connections added since: " + ", ".join(label(c) for c in new_cnx)
        )

    gone_cnx = [cnct for cnct in kept_before if cnct not in set(kept_after)]
    if gone_cnx:
        changes.append(
            "connections removed since: " + ", ".join(label(c) for c in gone_cnx)
        )

    return changes


class System(cod3s.PycSystem):
    """A muscadet system.

    Beyond the connection helpers, this class owns the two pieces the
    continuous layer needs and that its ``cod3s`` base does not provide.

    PDMP manager ownership (KTD5)
    -----------------------------
    The system owns **one** PDMP manager, created lazily on the first
    continuous declaration and reached by components through
    ``self.system().get_or_create_pdmp_manager()``. A system whose components
    declare only discrete flows never creates one, which is what keeps purely
    discrete models identical to 1.x.

    The pre-run step (KTD14)
    ------------------------
    muscadet has no build step: the modeller adds components, connects them,
    then simulates. The only moment where every connection exists and no
    equation has run yet is the *start of a run* -- and the two run entry
    points do not converge in ``cod3s``: :meth:`simulate` goes through
    ``prepare_simu``, while :meth:`isimu_start` calls the engine directly.
    Both are overridden here so they call :meth:`prerun` first.

    :meth:`prerun` is the idempotent driver; :meth:`prerun_step` derives the
    evaluation order from the connection graph and registers the sweep
    equations. ``prerun_done`` / ``prerun_count`` are the inspection accessors,
    and ``equation_order`` is the derived order itself.

    The step is one-shot **per engine system**, and cannot be otherwise:
    PyCATSHOO refuses to register an equation its PDMP manager already holds
    and offers no way to remove one, while the order is derived globally, so a
    late component renumbers registrations that can no longer be redone. A
    continuous component or connection appearing after the step is therefore
    refused at the next entry point, by
    :meth:`check_model_unchanged_since_prerun`, rather than left to run inert.
    ``model_signature`` is what the two states are compared through, and it is
    empty on a purely discrete system -- such a system keeps growing between
    runs exactly as it did in 1.x.

    Equation ordering (R8, R30)
    ---------------------------
    The order is never declared by a model author: :mod:`muscadet.ordering`
    reads the topology back from the engine, sorts it, and hands every equation
    a distinct integer. Those integers are banded -- the demand sweep from 0,
    the production sweep straight after, and the capacity equations from
    :data:`~muscadet.ordering.CAPACITY_ORDER_BASE`, so they integrate last.
    ``_capacity_equation_order_next`` below is what makes the capacity unit's
    provisional counter draw from that top band instead of from 0.

    What the model wants observed
    -----------------------------
    :attr:`generated_indicators` is the one thing a system says about its own
    observation rather than about its behaviour: whether an engine reading its
    declaration emits the indicator set it generates, one per observable
    variable, beside the indicators the system declares. It is model scale, so
    it travels IN the document
    (:data:`muscadet.declare.GENERATED_INDICATORS`), where a target -- a
    property of one run -- travels beside it.
    """

    #: Read by ``muscadet.capacity.allocate_capacity_equation_order`` at
    #: capacity *declaration* time, long before any graph exists. Starting it at
    #: the capacity band is how the ordering module's allocation supersedes that
    #: provisional counter: capacity equations stay distinct from one another
    #: AND from every graph-derived order, and they run after both sweeps.
    #: Read here resolves to the class attribute; the first allocation writes an
    #: instance attribute, so systems never share a counter.
    _capacity_equation_order_next = CAPACITY_ORDER_BASE

    # ------------------------------------------------------------------
    # What the model wants OBSERVED
    # ------------------------------------------------------------------

    def __init__(
        self, name, generated_indicators=GENERATED_INDICATORS_DEFAULT, **kwrds
    ):
        """A system, and what it wants observed.

        ``generated_indicators`` is the model-scale intention
        (:data:`muscadet.declare.GENERATED_INDICATORS`): whether an engine
        reading this system's declaration emits the indicator set it GENERATES,
        one per observable variable, beside the ones the system declares
        itself. :func:`muscadet.declare.system_spec` writes it into every
        document, so it travels to whichever engine runs the model.

        **This override exists because a keyword is otherwise lost in
        silence.** ``cod3s.PycSystem.__init__(self, name, **kwrds)`` accepts
        and drops every keyword it does not know, so ``System(name="S",
        generated_indicators=False)`` would look like an API, do nothing, and
        say nothing -- the exact failure mode this key was introduced to close,
        reproduced in the surface meant to close it.
        """
        super().__init__(name, **kwrds)
        self.generated_indicators = generated_indicators

    @property
    def generated_indicators(self):
        """Whether this system wants the generated indicator set.

        A property rather than a plain attribute so the refusal lands where the
        mistake is made: ``system.generated_indicators = "false"`` is a string
        Python reads as true and its author reads as false, and caught at the
        assignment it names the line that wrote it, where caught at export time
        it names a document nobody typed.
        """
        return getattr(self, "_generated_indicators", GENERATED_INDICATORS_DEFAULT)

    @generated_indicators.setter
    def generated_indicators(self, value):
        self._generated_indicators = checked_generated_indicators(value)

    # ------------------------------------------------------------------
    # PDMP manager ownership
    # ------------------------------------------------------------------

    @property
    def pdmp_manager(self):
        """The system's PDMP manager, or ``None`` while it is purely discrete.

        Deliberately read-only and lazily backed: a discrete-only system must
        never carry one, and no ``__init__`` override is needed to hold it.
        """
        return getattr(self, "_pdmp_manager", None)

    def get_or_create_pdmp_manager(self):
        """Return the system's PDMP manager, creating it on first need.

        This is the entry point components use, through ``self.system()``,
        when a declaration needs the continuous solver.
        """
        manager = self.pdmp_manager
        if manager is None:
            manager = self.addPDMPManager(PDMP_MANAGER_NAME)
            self._pdmp_manager = manager
        return manager

    @staticmethod
    def component_has_continuous_flow(comp):
        """True when ``comp`` declares at least one continuous flow.

        Delegates to :func:`muscadet.ordering.component_is_continuous` so that
        "this component is continuous" has ONE definition: a component could
        otherwise count as continuous for the PDMP manager created here and as
        discrete for the equation graph, or the reverse.
        """
        return component_is_continuous(comp)

    def add_component(self, **comp_specs):
        """Add a component, creating the PDMP manager on the first continuous one.

        This is where "lazily created on the first continuous declaration"
        actually happens: a component carrying a continuous flow is the first
        thing that makes the system continuous.
        """
        message = removed_mode_class_message(comp_specs.get("cls"))
        if message is not None:
            raise TypeError(message)

        declared = declared_component_class(comp_specs.get("cls"))
        if declared is not None:
            comp = self._add_declared_component(declared, comp_specs)
            if comp is not None and issubclass(declared, FlowDeclaration):
                # Read back, and matched by a connection authorisation, under
                # the class the model wrote.
                comp.declared_source_cls = declared.__name__
                if self.component_has_continuous_flow(comp):
                    self.get_or_create_pdmp_manager()
            return comp

        comp = super().add_component(**comp_specs)

        if comp is not None and self.component_has_continuous_flow(comp):
            self.get_or_create_pdmp_manager()

        return comp

    def _add_declared_component(self, declared, comp_specs):
        """Add a component whose class is a declaration.

        The class describes; :func:`muscadet.declare.build_component` checks
        the description and has the component built.
        """
        from .declare import build_component

        name = comp_specs.get("name")
        if name in self.comp:
            warnings.warn(f"Component {name} already exists", UserWarning)
            return None
        params = {
            key: value
            for key, value in comp_specs.items()
            if key not in ("cls", "logger")
        }
        if params.get("partial_init") and issubclass(declared, FlowDeclaration):
            raise TypeError(
                f"Component {name}: partial_init builds a component its caller "
                f"then declares by hand, and {declared.__name__} is a "
                "declaration (muscadet.ObjFlow): the engine builds a plain "
                "component, on which add_flows declares nothing. Add a plain "
                'component (cls="ObjFlow", partial_init=True) and declare on '
                "it, or derive the class from the live class of the engine "
                "translator (muscadet.engines.pycatshoo.flow_component.ObjFlow)."
            )
        document = declared(**params).declaration()
        try:
            return build_component(self, document)
        except Exception:
            # A refusal met while the engine was building leaves what it had
            # built so far in the system, as a refused class always did. It
            # answers to the class the model wrote.
            left = self.comp.get(name)
            if left is not None and issubclass(declared, FlowDeclaration):
                left.declared_source_cls = declared.__name__
            raise

    # ------------------------------------------------------------------
    # PDMP registration helpers
    # ------------------------------------------------------------------
    #
    # PyCATSHOO does NOT freeze registration at component construction:
    # ``addODEVariable`` / ``addExplicitVariable`` / ``addEquationMethod`` /
    # ``addWatchedTransition`` all accept calls made long after the components
    # exist -- including from the pre-run step, on both the batch and the
    # interactive path. That is what makes the graph-derived ordering possible.

    def pdmp_add_ode_variable(self, var):
        """Register ``var`` as a variable integrated by the ODE solver."""
        manager = self.get_or_create_pdmp_manager()
        manager.addODEVariable(self._unwrap_bkd(var))
        return manager

    def pdmp_add_explicit_variable(self, var):
        """Register ``var`` as a variable computed alongside the ODE system."""
        manager = self.get_or_create_pdmp_manager()
        manager.addExplicitVariable(self._unwrap_bkd(var))
        return manager

    def pdmp_add_equation_method(self, method_name, comp, order):
        """Register ``comp.method_name`` as an equation method at ``order``.

        ``order`` is mandatory and must be an ``int``: PyCATSHOO falls back to
        alphabetical equation-name order when two equations share an order
        value, so a derived evaluation order only holds if every equation gets
        a distinct integer (KTD3). The caller owns that allocation.
        """
        if not isinstance(order, int) or isinstance(order, bool):
            raise TypeError(
                f"PDMP equation order must be an int, got {type(order).__name__} "
                f"for {method_name!r}"
            )
        manager = self.get_or_create_pdmp_manager()
        manager.addEquationMethod(method_name, comp, order)

        # Recorded here rather than at each call site: this is the one funnel
        # every equation goes through -- the two graph-derived sweeps, the
        # capacity equations, and anything a model registers by hand -- so it is
        # the only place where "no two equations share an order" is checkable.
        self.equation_registrations.append(
            EquationRegistration(comp=comp.basename(), method=method_name, order=order)
        )

        return manager

    @property
    def equation_registrations(self):
        """Every PDMP equation registered on this system, in registration order.

        A list of :class:`~muscadet.ordering.EquationRegistration`. Cleared by
        :meth:`deleteSys`, like everything else bound to the engine system.
        """
        if not hasattr(self, "_equation_registrations"):
            self._equation_registrations = []
        return self._equation_registrations

    def pdmp_add_watched_transition(self, transition):
        """Register ``transition`` as a stop condition of the integration.

        Accepts either a ``cod3s.PycTransition`` wrapper or the raw backend
        transition, mirroring what ``PycComponent.add_aut2st`` does with its
        ``pdmp_managers`` parameter.
        """
        manager = self.get_or_create_pdmp_manager()
        manager.addWatchedTransition(self._unwrap_bkd(transition))
        return manager

    def pdmp_add_watched_automaton(self, automaton):
        """Register EVERY transition of ``automaton`` as a stop condition.

        The three automata muscadet builds to catch a crossing -- a rule set's
        mode automaton (R12), a capacity's empty/full bounds (R7) and the
        threshold automaton of a discrete production condition (R22) -- differ
        in shape but register identically: all of their transitions are
        watched, so the solver stops the integration AT the crossing instead of
        noticing it at the following step.

        Returns
        -------
        The PDMP manager, or None for an automaton carrying no transition --
        which registers nothing and therefore creates no manager either.
        """
        manager = None
        for transition in automaton.transitions:
            manager = self.pdmp_add_watched_transition(transition)
        return manager

    @staticmethod
    def _unwrap_bkd(obj):
        """Return the PyCATSHOO backend object behind a cod3s wrapper."""
        bkd = getattr(obj, "_bkd", None)
        return obj if bkd is None else bkd

    # ------------------------------------------------------------------
    # The shared pre-run step
    # ------------------------------------------------------------------

    @property
    def prerun_done(self):
        """True once the pre-run step has run for the current engine system."""
        return getattr(self, "_prerun_done", False)

    @property
    def prerun_count(self):
        """How many times :meth:`prerun_step` was actually invoked.

        Purely diagnostic, and therefore *not* reset by :meth:`deleteSys`: it
        is what a test asserts on to prove the step ran exactly once across a
        restart or a second run.
        """
        return getattr(self, "_prerun_count", 0)

    def model_signature(self):
        """The continuous-flow model as the pre-run step sees it.

        ``(node names, continuous connections)``, read back from the engine
        rather than from anything muscadet caches, so it reflects exactly what
        :meth:`prerun_step` would derive an order from. Empty on a purely
        discrete system, which is what keeps such a system free to grow after
        a run exactly as it did in 1.x.
        """
        graph = build_continuous_flow_graph(self)

        return (tuple(graph.nodes), tuple(graph.connections))

    def check_model_unchanged_since_prerun(self):
        """Refuse a run whose continuous model grew after the pre-run step.

        The pre-run step is **one-shot per engine system**, and it has to be:
        PyCATSHOO refuses to re-register an equation its manager already holds
        and offers no way to remove one, while the order is derived globally
        and a late component renumbers existing equations. So a second pass
        cannot register a late component *correctly*, and registering it
        incorrectly is worse than not registering it at all.

        What is left is to say so. Without this, a component added after the
        first run cycle runs inert -- no rule evaluated, no demand published,
        its outputs frozen at their declared defaults -- and the acyclicity
        check of R30 never sees the connections that arrived with it. Both are
        silent: the run completes and every number it produces is wrong.

        A purely discrete system is untouched: its signature is empty on both
        sides however many components it gains, so 1.x models keep growing
        between runs.

        Raises
        ------
        ModelChangedAfterPrerunError
            Naming what appeared or disappeared since the pre-run step.
        """
        before = getattr(self, "_prerun_signature", None)

        if before is None:
            return

        changes = describe_model_change(before, self.model_signature())

        if not changes:
            return

        raise ModelChangedAfterPrerunError(
            f"System {self.name()}: the continuous-flow model changed after "
            f"the pre-run step ({'; '.join(changes)}). That step runs once, at "
            "the start of the first run: it derives the evaluation order from "
            "the whole connection graph and registers the sweep equations of "
            "every continuous component. It cannot run again -- PyCATSHOO "
            "refuses to re-register an equation its PDMP manager already "
            "holds, and the order is derived globally, so a late component "
            "renumbers equations that can no longer be renumbered. Anything "
            "added since would therefore run inert, contributing nothing and "
            "publishing no demand upstream. Assemble the whole system -- every "
            "component and every connection -- before the first simulate() / "
            "isimu_start()"
        )

    def prerun(self):
        """Run the pre-run step once, before either run entry point starts.

        Idempotent: a second run, or a restart after a stop, is a no-op --
        provided the model is still the one the step ran on. A model that grew
        since is refused by :meth:`check_model_unchanged_since_prerun` rather
        than run with the late part inert.

        A pre-run that RAISED did not run: the flag is set once
        :meth:`prerun_step` has returned, never before it is called. A model
        error is raised by :func:`muscadet.ordering.compute_equation_order`,
        which derives the whole order before a single equation is registered,
        so a refused step leaves the manager exactly as it found it and the
        next entry point re-derives from scratch and reports the same error
        again.

        Setting the flag first made the failure **one-shot instead of the step**:
        a script catching the model error and running again -- which is what a
        notebook, a study driver and an interactive session all do -- got a run
        that completed with no diagnostic at all and zero sweep equations
        registered, presenting the declared defaults as results.

        Returns
        -------
        bool
            True when :meth:`prerun_step` was invoked by this call, False when
            it had already run.

        Raises
        ------
        ModelChangedAfterPrerunError
            When a continuous component or connection appeared since.
        """
        if self.prerun_done:
            self.check_model_unchanged_since_prerun()
            self.check_controller_crossings_unchanged()
            return False

        # Counted per ATTEMPT, which is what it says: a step that raised was
        # invoked, and a model refused twice is honestly reported as two.
        self._prerun_count = self.prerun_count + 1

        self.prerun_step()

        # Both recorded AFTER the step, and only once it has not raised: a
        # system whose pre-run raised -- on a cycle (R30), or on a rate
        # comparison loop -- registered nothing, so it has not run and there is
        # no baseline for a later run to be compared against either.
        self._prerun_done = True
        self._prerun_signature = self.model_signature()

        return True

    @property
    def equation_order(self):
        """The order derived at the pre-run step, or None before it ran.

        A :class:`~muscadet.ordering.EquationOrder`: the graph it was derived
        from, the two sweep sequences, and what each equation was registered
        with. This is the inspection surface -- the derived order is asserted
        directly rather than inferred from simulation output.
        """
        return getattr(self, "_equation_order", None)

    def prerun_step(self):
        """Derive the evaluation order and register the sweep equations.

        Runs once, at the start of the first run: every connection exists and
        no equation has run yet. The continuous-flow graph is read back from
        the engine, sorted twice -- demand in reverse-topological order,
        production in topological order -- and each sweep equation is
        registered with a distinct increasing integer.

        A purely discrete system reaches this too and stays a no-op there: an
        empty graph registers nothing and never creates a PDMP manager.

        Raises
        ------
        muscadet.ordering.ContinuousFlowCycleError
            When the continuous-flow graph is cyclic (R30). Measurement links
            and the discrete control flows built on them are not continuous
            flows and never take part in the check.
        muscadet.mixture.MixtureGroupError
            When a declared mixture group's flows do not all arrive from one
            capacity of one producer (R51).
        muscadet.profile.ProfileEligibilityError
            When a continuous input that is not a pure consumer's carries a
            time profile.
        """
        # A profile on an input whose demand a rule, a same-name output, a
        # transfer pair or a mixture group decides scales nothing: refused
        # first, before anything is resolved or registered, so the refusal is
        # the same at every entry point.
        for comp in self.comp.values():
            check = getattr(comp, "check_input_profiles", None)
            if check is not None:
                check()

        # What each standalone cod3s mode reads and writes on its targets, for
        # the loop analysis ``register_equation_order`` runs. Every mode exists
        # by now, and publishing registers nothing, so a retried step publishes
        # the same entries again.
        publish_mode_signals(self)

        # BEFORE any equation is registered, and that ordering is load bearing:
        # PyCATSHOO refuses to register an equation its manager already holds and
        # offers no removal, so a step that raises after registering could never
        # be retried. ``resolve_mixture_groups`` registers nothing, so a model
        # refused here is refused identically at the next entry point (R51).
        self._mixture_bindings = resolve_mixture_groups(self)

        self._equation_order = register_equation_order(self)

        # After the equation order, and for one reason: a kink automaton is
        # registered as a WATCHED transition, which creates the PDMP manager if
        # it does not exist. Running it second means a purely discrete system
        # has already been left alone by ``register_equation_order`` and is
        # left alone here too -- see the gate at the head of the method below.
        self.register_controller_crossings()

        # The replica seed of the noisy profiles, drawn once per sequence; and
        # nothing at all on a model without noise, which keeps its draws. Its
        # place among the start methods changes no initial value: the noise is
        # 0 at instant 0 on every replica.
        register_noise_seed(self)

        # Last, so the settle is the last start method of the last component
        # and closes the initial fixpoint after every other one has run (#12).
        # Registers no equation and raises nothing, so a step refused above is
        # retried without it having been registered twice.
        register_initial_settle(self)

        return self._equation_order

    def register_controller_crossings(self):
        """Declare every controller's aggregation kinks to the solver (R41).

        Called from the pre-run step, which is the only moment that satisfies
        both ends of the problem: every connection exists, so the source count
        of an aggregating input is known, and no integration has started, so a
        watched transition still registers.

        **A purely discrete system registers nothing**, and the gate is not a
        precaution: with nothing integrated there is no step to overshoot, a
        reading only changes at an event that announces itself, and creating a
        PDMP manager here would drag such a system onto the continuous solver
        for no gain at all.

        Returns
        -------
        list
            Every crossing automaton built, over every controller.
        """
        if self.pdmp_manager is None:
            return []

        built = []

        for comp in self.comp.values():
            declare = getattr(comp, "add_crossing_automata", None)

            if declare is None:
                continue

            built.extend(declare(self))

        return built

    def check_controller_crossings_unchanged(self):
        """Refuse a re-entered run whose controllers gained sources since.

        The counterpart, for the kinks of R41, of
        :meth:`check_model_unchanged_since_prerun`: the pre-run step is
        one-shot, so a publisher wired after it gets no crossing automaton and
        its kinks are stepped over in silence.

        Raises
        ------
        ValueError
            Raised by the controller, naming the input and both counts.
        """
        for comp in self.comp.values():
            check = getattr(comp, "check_crossings_unchanged", None)

            if check is None:
                continue

            check()

    # ------------------------------------------------------------------
    # Run entry points -- both must go through the pre-run step
    # ------------------------------------------------------------------

    @property
    def run_declaration(self):
        """The document the last run on this live system was read from, or ``None``.

        What PyCATSHOO received, kept so that it can be COMPARED: the seam
        hands a registered engine its document and that document is observable
        from the engine's side, while a live system is the engine's system
        itself and would otherwise leave nothing to diff. Two engines given one
        model yield two documents, and a divergence shows on a diff rather
        than on a campaign (ADR decision 3).

        ``None`` means no run has happened on this system. A run always leaves
        its document here: a model no document describes does not run (see
        :meth:`emit_run_declaration`).

        A run handed to a REGISTERED engine through :meth:`simulate` leaves
        ``None`` too, and that is not the same statement: the document that run
        handed over is the engine's, observable where the engine received it.
        """
        return getattr(self, "_run_declaration", None)

    def emit_run_declaration(self):
        """Emit the document this run is read from, and keep it.

        The single emission point of a run on this live system. Runs on every
        such run, target or no target: the claim is that the document
        describes what PyCATSHOO ran, and a document emitted only when someone
        asked for a target would be a claim about a minority of runs.

        **Every run means all THREE doors**, which is the part that has to be
        written down rather than trusted: :meth:`simulate` and
        :meth:`isimu_start` reach this through :meth:`declare_run_targets`, and
        :meth:`startInteractive` -- the engine primitive the TUI and
        ``isimu_start_cli`` drive, which goes through neither wrapper -- calls
        it itself. A hook on the wrappers alone leaves the door a demonstration
        is given through emitting nothing, which is the trap :meth:`prerun`
        already fell into once and is documented under.

        **A model no document describes is refused here, and does not run.**
        The declaration does not cover a model holding a live Python object --
        an ``allocation_fun``, a ``Profile`` whose factor is a function, a
        ``Transfer`` with no mapping form, a condition built on an engine
        variable -- and refuses it by field and by component. That refusal used
        to be caught and the run configured without a document: one engine then
        ran a model no other engine could be handed. It now propagates, before
        any engine is reached, so that a model either has a document every
        engine can read, or does not run.

        Returns
        -------
        dict
            The declaration, also kept on :attr:`run_declaration`.

        Raises
        ------
        muscadet.declare.ComponentSpecError, muscadet.declare.SystemSpecError
            When this model holds something no document carries.
        """
        self._run_declaration = None
        spec = system_declaration(self)
        self._run_declaration = spec
        return spec

    def declare_run_targets(self, targets):
        """Declare a run's sequence targets on this live system.

        The live path's half of :data:`~muscadet.engine.RUN_TARGETS`, and the
        one place a run on this system is configured -- so it is also where the
        document is emitted (:meth:`emit_run_declaration`), whether or not this
        run stops at anything.

        **The names are read against the DOCUMENT, like the seam's.** Both
        paths resolve a target through :func:`muscadet.engine.run_targets`,
        against the very declaration the run hands over, and what is left here
        is the translation only PyCATSHOO can spell: ``addTarget`` on a state,
        which is what ``cod3s.PycSystem.add_targets`` does for an ``ObjEvent``
        and the only shape of target this vocabulary names.

        **The occurrence state comes from the document too**
        (:func:`muscadet.declare.declared_occurrence_state`). An event names its
        own states and cod3s' own helper hard codes ``occ``: a modeller who
        renamed the state would get a target on a state that does not exist,
        which is the silent campaign this whole vocabulary exists to stop.

        Parameters
        ----------
        targets : sequence of str, or None
            The events this run stops at, by name.

        Returns
        -------
        tuple of str
            What was declared, empty for a free-cycling run.

        Raises
        ------
        muscadet.engine.RunTargetError
            When a name designates no event of this system.
        """
        spec = self.emit_run_declaration()
        names = run_targets(spec, targets)

        for name in names:
            state = declared_occurrence_state(spec, name)
            self.addTarget(name, f"{name}.{state}", "ST")

        return names

    def simulate(self, *args, engine=None, targets=None, **kwargs):
        """Batch (Monte Carlo) run, preceded by the pre-run step.

        ``engine`` is where the run happens. Saying nothing, or naming
        :data:`~muscadet.engine.REFERENCE_ENGINE`, runs on PyCATSHOO, which is
        muscadet's own system. Any other name is looked up in the registry of
        :mod:`muscadet.engine`, which muscadet fills from registrations rather
        than from imports: the model is read back as a declaration and handed
        over, and everything else -- ``simu_params`` included -- travels beside
        it, untouched.

        **Both paths emit the declaration**, and that is what makes the
        document the semantics rather than an export towards one engine: a
        run on this system reads its own configuration off the document
        (:meth:`declare_run_targets`) and leaves it on
        :attr:`run_declaration`, so what the two engines received compares on a
        diff. A model the declaration refuses does not run, on either path:
        see :meth:`emit_run_declaration`.

        ``targets`` names the feared events this run stops at, and it is the
        one run parameter muscadet spells itself
        (:data:`~muscadet.engine.RUN_TARGETS`). It is honoured on BOTH paths,
        which is what makes it a vocabulary rather than a hole shaped like one
        engine: the reference path declares each target on its own system
        (:meth:`declare_run_targets`), the seam hands the names over beside the
        document, and both resolve them against that document. Saying nothing
        runs the free-cycling campaign this method has always run.

        The pre-run step runs whatever the engine, and that is deliberate: what
        it derives is muscadet's semantics, not PyCATSHOO's, down to the cycle
        refusals of :mod:`muscadet.ordering`. Skipping it for a foreign engine
        would let that engine receive a declaration muscadet itself refuses to
        run, which is the divergence the whole seam exists to prevent.
        """
        self.prerun()
        if is_reference_engine(engine):
            self.declare_run_targets(targets)
            with initial_fixpoint_refusal(self):
                return super().simulate(*args, **kwargs)
        return simulate_on(engine, self, *args, targets=targets, **kwargs)

    def isimu_start(self, *args, engine=None, targets=None, **kwargs):
        """Interactive session start, preceded by the pre-run step.

        ``cod3s.PycSystem.isimu_start`` never touches ``prepare_simu``, so a
        step wired only into :meth:`simulate` would silently do nothing here.

        ``engine`` selects where the session opens, exactly as in
        :meth:`simulate`. Step-by-step and Monte Carlo take the same
        declaration on purpose: a model that behaved differently one step at a
        time than in bulk is a divergence nothing would report, and a
        demonstration is given interactively.

        ``targets`` is read and declared here exactly as in :meth:`simulate`,
        for the same reason: a keyword accepted by one entry point and refused
        by the other would make a demonstration and a campaign disagree about
        what the run is. What a stepped session then DOES with a target is the
        engine's own -- a target ends a trajectory, and a session that is
        stepped by hand has no trajectory to end.
        """
        self.prerun()
        if is_reference_engine(engine):
            self.declare_run_targets(targets)
            return super().isimu_start(*args, **kwargs)
        return isimu_start_on(engine, self, *args, targets=targets, **kwargs)

    def startInteractive(self, *args, **kwargs):
        """Enter interactive mode, preceded by the pre-run step.

        The engine primitive, and the real entry point of the interactive
        path: ``cod3s.pycatshoo.isimu.engine.ISimuEngine.start`` -- which is
        what ``isimu_start_cli`` and the TUI drive -- calls
        ``system.startInteractive()`` directly and never goes through
        :meth:`isimu_start`. Hooked only onto the two wrappers, the pre-run
        step silently did not run there: no equation was registered, every
        sweep was inert, and a Src -> Tank chain reported a level of 0 while
        its source advertised its full rate, with no exception and no
        diagnostic.

        Overriding the primitive rather than adding a third wrapper is what
        makes the hook independent of which of the two an entry point happens
        to call: :meth:`isimu_start` reaches it through
        ``PycSystem.isimu_start``, and :meth:`prerun` is idempotent, so the
        second call is a no-op.

        **The declaration is emitted here for exactly the same reason**, and
        it was left out at first -- the same trap, one layer up. Hooked onto
        the two wrappers alone, a session opened by the TUI or by
        ``isimu_start_cli`` was a reference run with NO document: nothing to
        compare with what the other engine received, on the very path a
        demonstration is given, and ``run_declaration`` at ``None`` -- which it
        is not allowed to mean after a run.

        **Emitting unconditionally rather than once**, which the wrapper path
        makes visible: it emits, then reaches here and emits again, for one
        extra read of the model (35 ms on a 300-component system). The two
        documents are the same, which is asserted rather than assumed
        (``tests/test_engine_declaration_every_entry_001.py``). The alternative
        -- caching the first one -- buys that read back and pays for it with a
        staleness rule nobody can reset, since a run has no end hook and
        ``ISimuEngine.start`` is deliberately restartable: re-emitting is what
        keeps the document describing the system as it stands at each restart.
        """
        self.prerun()
        self.emit_run_declaration()
        with initial_fixpoint_refusal(self):
            return super().startInteractive(*args, **kwargs)

    def deleteSys(self, *args, **kwargs):
        """Delete the engine system and release everything bound to it.

        Dropping the manager handle, the pre-run flag, the derived order and
        the equation registry is what lets a following test module build a
        clean system in the same process.

        The document of the last run goes with them, for a sharper reason than
        tidiness: it describes components this call is destroying, so a reader
        finding it on a deleted system would be handed a description of
        something that no longer exists and nothing would say so.
        """
        self._pdmp_manager = None
        self._prerun_done = False
        self._prerun_signature = None
        self._equation_order = None
        self._equation_registrations = []
        self._run_declaration = None
        return super().deleteSys(*args, **kwargs)

    # ------------------------------------------------------------------
    # Connection type checking (AE19)
    # ------------------------------------------------------------------

    def flow_behind_message_box(self, comp_name, mb_name, port):
        """Return the flow object a message-box name designates, or None.

        The resolution the type check of AE19 rests on when it is applied to a
        RAW connection -- :meth:`connect`, which takes message-box names and
        knows nothing about flows. It is deliberately conservative: a box that
        does not resolve to a declared flow of the right direction answers
        None, and a check between two Nones refuses nothing.

        That is what keeps the three legitimate raw connections working:

        * a **measurement link** (``{c}_level_out`` / ``{c}_level_in``, the
          wiring the README prescribes) resolves to no flow at all -- the
          stripped name is ``{c}_level``, which is not a flow key -- so it is
          never judged. A measurement carries a reading, not a quantity, and
          it belongs to neither family;
        * a **logic gate**'s export, which no flow object stands behind;
        * a **trigger** (``{f}_trigger_in``), whose flow object lives in the
          receiving component's ``flows_out`` -- it is an output activated by
          the incoming signal, not an input flow -- and is looked up there.

        Parameters
        ----------
        comp_name : str
            Key of the component in ``self.comp``.
        mb_name : str
            Message-box name, e.g. ``"q_out"`` or ``"q_trigger_in"``.
        port : str
            ``"out"`` for the sending side, ``"in"`` for the receiving one.

        Returns
        -------
        muscadet.flow.FlowModel or None
        """
        comp = self.comp.get(comp_name)

        if comp is None or not mb_name:
            return None

        outgoing = port == "out"
        suffixes = FLOW_OUT_SUFFIXES if outgoing else FLOW_IN_SUFFIXES
        flows = getattr(comp, "flows_out" if outgoing else "flows_in", None) or {}

        for suffix in suffixes:
            if not mb_name.endswith(suffix):
                continue

            flow_name = mb_name[: -len(suffix)]
            flow = flows.get(flow_name)

            if flow is None and suffix == "_trigger_in":
                # The trigger channel of a FlowDiscreteOutOnTrigger: the flow
                # it belongs to is an OUTPUT of the receiving component.
                flow = (getattr(comp, "flows_out", None) or {}).get(flow_name)

            return flow

        return None

    def check_flow_families(
        self,
        source,
        source_flow_name,
        source_flow,
        target,
        target_flow_name,
        target_flow,
    ):
        """Refuse a connection joining a continuous flow to a discrete one (AE19).

        The single implementation of the rule, so that every route into a
        connection reports it identically: the flow layer
        (:meth:`connect_flow`, :meth:`auto_connect`, :meth:`connect_trigger`)
        and the raw :meth:`connect` the README prescribes for measurement links
        and that four shipped examples use for everything else.

        Checked only when BOTH sides resolve to a declared flow. A name
        designating nothing on one side is not a mismatch -- it is a
        measurement link, a logic gate's export, or a connection a model
        author is free to make outside the flow vocabulary.

        Raises
        ------
        ValueError
            Naming both components, both flows and both runtime classes.
        """
        if source_flow is None or target_flow is None:
            return

        source_is_continuous = isinstance(source_flow, FlowContinuous)
        target_is_continuous = isinstance(target_flow, FlowContinuous)

        if source_is_continuous == target_is_continuous:
            return

        source_kind = "continuous" if source_is_continuous else "discrete"
        target_kind = "continuous" if target_is_continuous else "discrete"

        raise ValueError(
            f"Cannot connect {source}.{source_flow_name} "
            f"({source_kind} {type(source_flow).__name__}) to "
            f"{target}.{target_flow_name} "
            f"({target_kind} {type(target_flow).__name__}): "
            "continuous and discrete flows cannot be connected"
        )

    def connect(
        self,
        component_source,
        interface_source,
        component_target,
        interface_target,
        *args,
        **kwargs,
    ):
        """Wire two message boxes, refusing a continuous/discrete mismatch.

        The base-class connection, and the one the README, the shipped examples
        and the measurement-link wiring all use. The type check of AE19 lived
        only inside :meth:`connect_flow`, so this route accepted a discrete
        output feeding a continuous input **silently** -- and a boolean signal
        then reads as a mass flow of one unit per unit time, feeding every
        downstream balance, capacity level and indicator with a quantity
        nothing produced.

        Everything that is not a flow-to-flow connection is untouched: see
        :meth:`flow_behind_message_box` for how a measurement link, a logic
        gate's export and a trigger stay outside the judgement.
        """
        self.check_flow_families(
            component_source,
            interface_source,
            self.flow_behind_message_box(component_source, interface_source, "out"),
            component_target,
            interface_target,
            self.flow_behind_message_box(component_target, interface_target, "in"),
        )

        self.check_measurement_constituents(
            component_source,
            interface_source,
            component_target,
            interface_target,
        )

        self.check_controller_crossing_cap(component_target, interface_target)

        return super().connect(
            component_source,
            interface_source,
            component_target,
            interface_target,
            *args,
            **kwargs,
        )

    def check_controller_crossing_cap(self, component_target, interface_target):
        """Refuse the connection that takes an aggregation past its cap (R41).

        An EARLY refusal, and it names the connection that broke the ceiling,
        which the guard at the pre-run step cannot: by then the wiring is done
        and all that is left to report is a total. Both exist for that reason
        alone -- the guard is what a model cannot get past, whatever route its
        connections took.

        Everything that is not a controller input is untouched: a component
        with no such interface answers nothing to ask.
        """
        comp = self.comp.get(component_target)
        check = getattr(comp, "check_incoming_crossing_cap", None)

        if check is None:
            return

        check(interface_target)

    def measurement_publisher(self, component, interface):
        """What publishes a reading behind an observation box, or None.

        Two box shapes, and they are disjoint by construction: a capacity or a
        republishing instrument exports a LEVEL on ``{name}_level_out``, a
        continuous output exports its delivered RATE on ``{flow}_rate_out``
        (R38). Both answer :meth:`published_flows`, which is all
        :meth:`check_measurement_constituents` asks of a publisher.

        The collections are read DEFENSIVELY, like the flow dicts of
        :meth:`flow_behind_message_box` and for the same reason: a component
        need not be an ``ObjFlow``. A peer class -- a logic gate, a controller
        (R39) -- carries no capacities and no continuous flows at all, and a
        box of its own whose name happens to end in one of these two suffixes
        must answer "no publisher here" rather than abort the connection on a
        missing attribute.
        """
        comp = self.comp.get(component)
        if comp is None:
            return None

        if interface.endswith(LEVEL_OUT_SUFFIX):
            name = interface[: -len(LEVEL_OUT_SUFFIX)]
            capacities = getattr(comp, "capacities", None) or {}
            published = getattr(comp, "measurements_out", None) or {}

            return capacities.get(name) or published.get(name)

        if interface.endswith(RATE_OBSERVATION_OUT_SUFFIX):
            name = interface[: -len(RATE_OBSERVATION_OUT_SUFFIX)]
            outputs = getattr(comp, "flows_continuous_out", None) or {}

            return outputs.get(name)

        return None

    def measurement_observer(self, component, interface):
        """The measurement import behind a ``{name}_level_in`` / ``_rate_in`` box.

        The channel's declared nature has to AGREE with the suffix the box was
        named for: one class serves the three natures (R38), so a channel named
        ``q`` and declared ``kind="rate"`` imports on ``q_rate_in`` and on
        nothing else. Resolving ``q_level_in`` onto it would hand
        :meth:`check_measurement_constituents` an observer that is not on the
        wire being checked.

        **Two natures share the level box**, and that is not a laxity: a RATIO
        is published by whoever publishes the level it is derived from, on that
        same export, so a ratio channel imports on ``{c}_level_in`` exactly as a
        level channel does. Both must resolve here, or the constituent a ratio
        channel names would reach the engine unchecked and fail there on a
        missing alias rather than being told which constituents the volume
        actually holds.

        A :class:`muscadet.ObjCtrl` answers here too, and deliberately: its
        observation inputs ARE measurement channels, and it exposes them under
        this name so the constituent diagnostic reaches a controller instead of
        leaving it to fail at the engine on a missing alias (R39).
        """
        comp = self.comp.get(component)
        if comp is None:
            return None

        for suffix, kinds in (
            (LEVEL_IN_SUFFIX, (MEASUREMENT_LEVEL, MEASUREMENT_RATIO)),
            (RATE_OBSERVATION_IN_SUFFIX, (MEASUREMENT_RATE,)),
        ):
            if not interface.endswith(suffix):
                continue

            observed = getattr(comp, "measurements_in", None) or {}
            channel = observed.get(interface[: -len(suffix)])

            return channel if channel is not None and channel.kind in kinds else None

        return None

    def check_measurement_constituents(
        self, component_source, interface_source, component_target, interface_target
    ):
        """Refuse a measurement link asking for a constituent nobody publishes.

        The engine already refuses it, but on two counts unhelpfully: the
        message names the missing alias and not the volume's actual contents,
        and the refusal is **atomic**, so the observer loses the total it would
        otherwise have read. Caught here, the modeller is told which
        constituents exist.

        Covers the RATE link of R38 under the same two resolutions, and it has
        to: a rate publishes no constituent at all, so an observer declaring one
        is asking a number for a decomposition it cannot have. Left out of this
        check, that link would reach the engine and fail on the missing alias
        alone, and the modeller would be told a box does not export
        ``q_water_level`` rather than that a rate holds nothing.

        Silent on everything that is not a measurement-to-measurement link, and
        silent when either end is unknown: this is a diagnostic ahead of the
        engine, never a second authority on what may connect.
        """
        observer = self.measurement_observer(component_target, interface_target)
        if observer is None or not observer.flows:
            return

        publisher = self.measurement_publisher(component_source, interface_source)
        if publisher is None:
            return

        published = publisher.published_flows()
        missing = [name for name in observer.flows if name not in published]

        if not missing:
            return

        plural = "s" if len(missing) > 1 else ""
        available = ", ".join(published) if published else "none"
        raise ValueError(
            f"Measurement link {component_source}.{interface_source} -> "
            f"{component_target}.{interface_target}: the observer reads "
            f"constituent{plural} {', '.join(repr(n) for n in missing)}, which "
            f"{component_source} does not publish; it publishes {available}. "
            "A constituent is published by the flows a capacity HOLDS, or by "
            "the flows= list of a republished measurement, and every one of "
            "them carries a level, a fill and a share; a continuous output's "
            "rate is one number and publishes none"
        )

    def auto_connect(
        self,
        source,
        target,
        available_connect=False,
        logger=None,
    ):

        obj_source_list = [
            obj for obj in self.comp.keys() if re.search(f"^({source})$", obj)
        ]

        conn_list = []
        for src in obj_source_list:

            conn_list += [
                {
                    "source": src,
                    "target": obj,
                }
                for obj in self.comp.keys()
                if re.search(f"^({source})({target})$", src + obj)
            ]

        connections_created = []

        for conn in conn_list:
            # Test to ensure source is different from target
            # Could happen with regex
            if conn["source"] != conn["target"]:
                conn_created_cur = self.auto_connect_flows(
                    source=conn["source"],
                    target=conn["target"],
                    available_connect=available_connect,
                    logger=logger,
                )
                connections_created.extend(conn_created_cur)

        return connections_created

    def auto_connect_flows(
        self,
        source,
        target,
        available_connect=False,
        logger=None,
    ):
        """
        Connects flows between a source and a target component.

        Args:
            source (str): The source component.
            target (str): The target component.
            available_connect (bool, optional): Whether to include an "_available" suffix in the flow name. Defaults to False.
            logger (logging.Logger, optional): Logger for debug messages. Defaults to None.

        Returns:
            list: A list of connections created.
        """

        connections_list = []

        available_suffix = "_available" if available_connect else ""

        for flow_out in self.comp[source].flows_out:

            if flow_out in self.comp[target].flows_in:
                flow_name = f"{flow_out}{available_suffix}"

                connection = self.connect_flow(
                    source=source,
                    target=target,
                    flow_name=flow_name,
                    flow_key=flow_out,
                    logger=logger,
                )
                if not (connection is None):
                    connections_list.append(connection)
        return connections_list

    def check_comp_attributes(self, comp_name, attr_cond_list):
        comp = self.comp[comp_name]

        return any(
            [
                all(
                    [
                        (
                            re.search(f"^{val}$", getattr(comp, attr))
                            if isinstance(val, str)
                            else getattr(comp, attr) == val
                        )
                        for attr, val in auth_cond.items()
                    ]
                )
                for auth_cond in attr_cond_list
            ]
        )

    def connect_flow(
        self,
        source,
        target,
        flow_name,
        out_suffix="_out",
        in_suffix="_in",
        check_authorization=True,
        flow_key=None,
        logger=None,
    ):
        """
        Connects a specific flow between a source and target component.

        Args:
            source (str): The source component.
            target (str): The target component.
            flow_name (str): The flow message-box prefix used to build the
                source/target message boxes (i.e. ``{flow_name}{out_suffix}``
                and ``{flow_name}{in_suffix}``). May carry an ``_available``
                suffix when wiring the availability channel.
            out_suffix (str): Source message-box suffix.
            in_suffix (str): Target message-box suffix.
            check_authorization (bool): When True, validate connection against
                ``component_authorized`` patterns declared on the flow.
            flow_key (str, optional): Key used to look up the flow definition
                in ``flows_out``/``flows_in`` for the authorization check.
                Defaults to ``flow_name`` (backward-compatible). Must be set
                explicitly when ``flow_name`` carries a suffix that is not a
                key in the flow dicts (e.g. ``"f1_available"``).
            logger (logging.Logger, optional): Logger for debug messages.

        Returns:
            dict or None: The connection details if created, otherwise None.
        """
        if flow_key is None:
            flow_key = flow_name

        connection = None
        if self.comp[source].is_connected_to(target, flow_name):
            if not (logger is None):
                logger.debug(f"!!! {source} -- {flow_name} --> {target} already exists")
        else:

            # The type check runs on EVERY route into connect_flow, whether or
            # not authorization is being checked: connect_trigger and the raw
            # System.connect() the README prescribes for measurement links wire
            # real quantities too, and a continuous/discrete mismatch is a model
            # error however the connection was declared.
            #
            # Resolved with .get() and checked only when BOTH sides resolve: a
            # flow key naming nothing on one side is not a mismatch, and this
            # lookup must not turn the "not authorized" case below -- which
            # returns None without ever looking at the target -- into a
            # KeyError. That was the 1.x contract for a denied connection.
            source_flow = self.comp[source].flows_out.get(flow_key)
            target_flow = self.comp[target].flows_in.get(flow_key)

            self.check_flow_families(
                source, flow_key, source_flow, target, flow_key, target_flow
            )

            if check_authorization:
                # Indexed, not .get(): a missing source flow raised here in 1.x
                # and must go on raising.
                source_flow_comp_auth_pat = (
                    self.comp[source].flows_out[flow_key].component_authorized
                )
                check_source_auth = self.check_comp_attributes(
                    target, source_flow_comp_auth_pat
                )
                if not check_source_auth:
                    if logger is not None:
                        logger.debug(
                            f"!!! {source} -- {flow_name} --> {target} not authorized by {source}"
                        )
                    return None

                # Indexed for the same reason, and reached only once the source
                # has authorized the target -- exactly where 1.x looked it up.
                target_flow_comp_auth_pat = (
                    self.comp[target].flows_in[flow_key].component_authorized
                )
                check_target_auth = self.check_comp_attributes(
                    source, target_flow_comp_auth_pat
                )
                if not check_target_auth:
                    if logger is not None:
                        logger.debug(
                            f"!!! {source} -- {flow_name} --> {target} not authorized by {target}"
                        )
                    return None

            self.connect(
                source, f"{flow_name}{out_suffix}", target, f"{flow_name}{in_suffix}"
            )
            connection = {
                "source": source,
                "flow": flow_name,
                "target": target,
            }

            if not (logger is None):
                logger.debug(f"{source} -- {flow_name} --> {target}")
        return connection

    def connect_trigger(
        self,
        source,
        target,
        flow_name,
        logger=None,
    ):
        """
        Connects output flow from the source component to the trigger_in flow of the target component.

        Args:
            source (str): The source component.
            target (str): The target component.
            flow_name (str): The name of the flow to connect.
            logger (logging.Logger, optional): Logger for debug messages. Defaults to None.
        """
        self.connect_flow(
            source=source,
            target=target,
            flow_name=flow_name,
            out_suffix="_out",
            in_suffix="_trigger_in",
            check_authorization=False,
        )

    def clean_comp_flow_specs(self, comp_flow_specs):
        # Scan input components
        comp_flow_specs_clean = copy.deepcopy(comp_flow_specs)
        if isinstance(comp_flow_specs_clean, list):
            comp_flow_specs_clean = {k: ".*" for k in comp_flow_specs_clean}
        elif isinstance(comp_flow_specs_clean, dict):
            pass
        else:
            raise ValueError(
                f"Component/flow specification {type(comp_flow_specs_clean)} not supported"
            )
        return comp_flow_specs_clean

    def get_comp_flow_in_from_specs(self, comp_flow_specs):

        comp_flow_specs_clean = self.clean_comp_flow_specs(comp_flow_specs)

        flows_in = []
        comp_in = []
        for comp_pat, flow_pat in comp_flow_specs_clean.items():
            comp_list = [
                obj for obj in self.comp.keys() if re.search(f"^({comp_pat})$", obj)
            ]
            for comp_name in comp_list:
                flows_in_new = [
                    flow
                    for flow in self.comp[comp_name].flows_out
                    if re.search(f"^({flow_pat})$", flow)
                ]

                if flows_in_new:
                    flows_in.extend(flows_in_new)
                    comp_in.append(comp_name)

        return list(set(comp_in)), list(set(flows_in))

    def add_logic_or(self, name, comp_in_specs, on_available=False, **params):
        """ """
        comp_in, flows_in = self.get_comp_flow_in_from_specs(comp_in_specs)

        # Set metadata from input comp if needed
        metadata = params.pop("metadata", {})
        if comp_in:
            for comp_in_name_cur in comp_in:
                comp_in_cur = self.comp[comp_in_name_cur]
                for key, val in comp_in_cur.metadata.items():
                    metadata.setdefault(key, val)

        self.add_component(
            cls="LogicOr",
            name=name,
            flows_in=flows_in,
            var_in_default=on_available,
            var_available_in_default=not on_available,
            metadata=metadata,
            **params,
        )

        for comp in comp_in_specs:
            self.auto_connect(comp, name, available_connect=on_available)

    def add_logic_and(self, name, comp_in_specs, on_available=False, **params):
        """ """
        comp_in, flows_in = self.get_comp_flow_in_from_specs(comp_in_specs)

        # Set metadata from input comp if needed
        metadata = params.pop("metadata", {})
        if comp_in:
            for comp_in_name_cur in comp_in:
                comp_in_cur = self.comp[comp_in_name_cur]
                for key, val in comp_in_cur.metadata.items():
                    metadata.setdefault(key, val)

        self.add_component(
            cls="LogicAnd",
            name=name,
            flows_in=flows_in,
            var_in_default=on_available,
            var_available_in_default=not on_available,
            metadata=metadata,
            **params,
        )

        for comp in comp_in_specs:
            self.auto_connect(comp, name, available_connect=on_available)
