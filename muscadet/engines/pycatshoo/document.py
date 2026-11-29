"""A live PyCATSHOO system read back as a declaration, and built from one.

The document itself, and every check of it, is :mod:`muscadet.declare`. What
is here touches a live object: reading a component or a system the engine
holds back into data, and building the component or the system a document
describes.
"""

import cod3s.specs.mode_law
import pydantic
import re

from muscadet.common import copy_declaration
from muscadet.ctrl_grammar import CTRL_IN_SERVICE, CTRL_OUT_BOOL, CTRL_OUT_VALUE, CtrlRepublish
from muscadet.profile import PROFILE_CLASSES, Profile
from muscadet.declare import (
    _as_data,
    _checked_declaration,
    _checked_document,
    _ctrl_emit_spec,
    _declared_object_spec,
    _entries,
    _INDICATOR_COMMON_KEYS,
    _INDICATOR_KINDS,
    _is_serialisable,
    _law_order_value,
    _matrix_at,
    _mode_class,
    _mode_logic_name,
    check_controller_spec,
    check_failure_mode_spec,
    check_logic_gate_spec,
    check_spec,
    check_system_spec,
    checked_generated_indicators,
    component_build_order,
    component_kind,
    COMPONENT_KIND_CONTROLLER,
    COMPONENT_KIND_FLOW,
    COMPONENT_KIND_KEY,
    COMPONENT_KIND_LOGIC_GATE,
    COMPONENT_KIND_TWO_STATE_MODE,
    COMPONENT_REFERENCE_KEYS,
    ComponentSpecError,
    CONSTRUCTOR_KEYS,
    CONTROLLER_SECTIONS,
    DECLARATION_SECTIONS,
    GENERATED_INDICATORS,
    generated_indicators,
    GENERATED_INDICATORS_DEFAULT,
    MODE_LOGIC,
    MODE_OPERATORS,
    mode_vocabulary,
    POST_SET_FLOWS_SECTIONS,
    SOURCE_CLS_KEY,
    SYSTEM_SPEC_VERSION,
    SystemSpecError,
)

#: The field of a BOOLEAN output holding the PyCATSHOO variable it writes, and
#: the one runtime handle of the library that :data:`RUNTIME_FIELD_PREFIXES`
#: does not catch: ``"var".startswith("var_")`` is False, where its neighbour
#: ``var_available`` falls through. Named here, and handed to the ``skip``
#: parameter :func:`_declaration_fields` carries for precisely this, rather
#: than by either mechanism that looks like the right one:
#:
#: - NOT by widening the prefix tuple to ``"var"``, which would swallow every
#:   declaration field whose name merely begins with those three letters;
#: - NOT by :data:`DERIVED_EXCLUDED_FIELDS`, which is consulted by field name
#:   ALONE, without looking at the class. ``var`` carries two opposite meanings
#:   in this module and the collision is not a future risk: on
#:   ``CtrlSignalOut`` it is the live engine handle to drop, while a few
#:   hundred lines below :data:`_INDICATOR_KINDS` makes ``var`` the SUBJECT a
#:   variable indicator observes, carried in the clear and without which the
#:   indicator does not rebuild.
#:
#: The exclusion therefore stays borne by the class that justifies it, which is
#: how a capacity's ``serve_cond`` is already handled.
CTRL_SIGNAL_RUNTIME_FIELDS = ("var",)

#: Field-name prefixes a RUNTIME HANDLE may carry: the PyCATSHOO variables and
#: references a flow is wired to at ``set_flows()``, and the sensitive methods
#: bound with them. They hold engine objects, they are rebuilt on every
#: construction, and they are dropped from a spec rather than refused. Anything
#: else that will not serialise is refused instead, because it is then a
#: declaration being silently lost.
#:
#: **The prefix alone does not tell the two apart**, and reading it as if it did
#: is the mistake to avoid: ``var_prod_default``, ``var_fed_default``,
#: ``var_type`` and ``var_in_default`` all carry this prefix and are all
#: declarations a spec must keep. What separates them is the VALUE. A handle is
#: an engine object, or ``None`` before ``set_flows()`` has wired it; a
#: declaration is data. :data:`RUNTIME_HANDLE_PREFIXES` is the narrower set that
#: never holds a declaration at all.
RUNTIME_FIELD_PREFIXES = ("var_", "sm_")

#: Prefixes whose fields are ALWAYS plumbing, never a declaration: a sensitive
#: method's name and the bound function itself. The name is recomputed from the
#: flow's own name at every construction (``flow.py``, ``add_mb``), so a spec
#: carrying one says nothing and goes stale the moment a generated model renames
#: a flow -- verified: renaming ``f`` to ``g`` in the data rebuilds
#: ``set_g_fed_out`` and ignores what the spec held.
RUNTIME_HANDLE_PREFIXES = ("sm_",)

#: Fields carrying ``exclude=True`` that are DERIVED, and are therefore dropped
#: from a spec like a runtime handle. Everything else excluded is treated as a
#: declaration and must survive or be refused -- which is the safe default,
#: because ``model_dump`` does not show an excluded field at all and a
#: declaration hidden that way would otherwise vanish without a trace. That is
#: not hypothetical: ``allocation_fun`` and ``combine_fun`` are excluded, and a
#: spec that dropped one would rebuild a component splitting an insufficient
#: supply by a different policy.
#:
#: ``comp_name`` is written at wiring, ``allocated`` / ``demand_required`` are
#: per-evaluation state, ``derating`` holds the engine variables the deratings
#: allocated on an output -- recreated by the mode declared ON the component
#: that allocated each, or replayed from the component's ``deratings`` section
#: when a mode outside it did (#13) -- ``automaton`` / ``state_empty``
#: / ``state_full`` are a capacity's built bound automaton and
#: ``constituent_automata`` its per-flow held/depleted ones, ``mode`` is the
#: automaton a rule set's guards compile into, and ``flow`` is the object a
#: guard operand resolved onto. ``mixture_draws`` holds the bindings the pre-run step
#: writes on a volume from its CONSUMER's ``mixtures`` section, so a system read
#: back after a run gives the spec it gave before. Every one is rebuilt by the
#: declaration it comes from.
DERIVED_EXCLUDED_FIELDS = frozenset(
    {
        "comp_name",
        "demand_required",
        "allocated",
        "derating",
        "automaton",
        "state_empty",
        "state_full",
        "constituent_automata",
        "mode",
        "flow",
        "mixture_draws",
    }
)


def _prod_cond_spec(comp, groups, negates, compares):
    """The DECLARATION form of a resolved condition.

    ``postprocess_flow_specs`` RESOLVES a condition as it is declared: the
    operand names are replaced by the flow (or measurement channel) objects
    themselves, and the negation and the comparison are lifted out into two
    parallel matrices beside them. What the flow then holds is not a
    declaration and cannot be re-declared: fed back as it stands, an operand
    reads as a mapping with a ``name`` and no ``op``, and the resolution refuses
    it -- a boolean operand never resolves onto a measurement channel, since a
    level carries no state to read, so a sensor's threshold comes back as
    ``Flow store does not exist as input nor output flow``.

    This walks the three fields back to the canonical
    ``{name, port, negate, op, value}`` operands. ``port`` is written
    explicitly for a flow, because the resolution that produced this one
    searched the inputs first and a component carrying the same name on both
    sides would otherwise come back resolved to the other side. It is
    deliberately NOT written for a measurement channel: that branch of the
    resolution is only reachable with no ``port`` at all.

    Takes the three matrices rather than the object holding them: a flow spells
    them ``var_prod_cond*`` and a capacity ``serve_cond*`` (R49), and one
    walk-back serves both.
    """
    groups = groups or []
    negates = negates or []
    compares = compares or []

    spec = []
    for row, group in enumerate(groups):
        operands = []
        for column, operand in enumerate(group):
            name = operand.name
            entry = {"name": name}

            if name in comp.measurements_in and comp.measurements_in[name] is operand:
                pass  # no port: the measurement branch needs it absent
            elif comp.flows_in.get(name) is operand:
                entry["port"] = "in"
            elif comp.flows_out.get(name) is operand:
                entry["port"] = "out"

            if _matrix_at(negates, row, column):
                entry["negate"] = True

            compare = _matrix_at(compares, row, column)
            if compare:
                entry["op"] = compare["op"]
                entry["value"] = compare["value"]

            operands.append(entry)
        spec.append(operands)

    return spec


def _declaration_fields(obj, where, skip=()):
    """The declaration fields of one pydantic declaration object.

    ``skip`` names fields the CALLER rebuilds itself and must therefore not be
    refused here. A capacity's ``serve_cond`` is the case it exists for: stored
    resolved, it holds flow objects no mapping can carry, and unlike the flow
    side's ``var_prod_cond`` it carries no ``var_`` prefix to fall through the
    runtime-handle branch on. Naming it explicitly is what that prefix does by
    accident, and says so.

    Drops the runtime handles (see :data:`RUNTIME_FIELD_PREFIXES`), serialises a
    declared profile or transfer equation through its registry, and REFUSES
    anything else that will not serialise, naming the field. The refusal is the
    point: an ``allocation_fun`` or a ``combine_fun`` is a real declaration that
    a mapping cannot carry, and a spec that quietly dropped it would rebuild a
    component splitting its supply by a different policy.
    """
    from .transfer import TRANSFER_CLASSES, Transfer

    fields = {}

    def classify(key, value):
        # An unset handle serialises -- it is ``None`` until ``set_flows()``
        # wires it -- and a sensitive method's name serialises as the string it
        # is, so neither is caught by the refusal below. Both are plumbing, and
        # writing them into a spec fills every flow with four keys that say
        # nothing and that the next build recomputes anyway.
        if key.startswith(RUNTIME_HANDLE_PREFIXES) or (
            value is None and key.startswith(RUNTIME_FIELD_PREFIXES)
        ):
            return

        if _is_serialisable(value):
            fields[key] = value
            return

        if isinstance(value, (Profile, Transfer)):
            registry = (
                PROFILE_CLASSES if isinstance(value, Profile) else TRANSFER_CLASSES
            )
            fields[key] = _declared_object_spec(value, registry, f"{where}.{key}")
            return

        if key.startswith(RUNTIME_FIELD_PREFIXES):
            return

        raise ComponentSpecError(
            f"{where}: field {key!r} holds {type(value).__name__}, which "
            f"cannot be written to a spec. A Python callable is a declaration "
            f"no mapping can carry -- declare the equivalent shape instead, or "
            f"keep this component a subclass"
        )

    dumped = obj.model_dump()

    # A field DECLARED as a union with a model base, but HOLDING a subclass of
    # it, is serialised by the parent through the declared member: pydantic
    # dumps ``FlowOutTempo.occ_enable_flow``, typed ``Union[dict,
    # OccurrenceDistributionModel]``, through that base -- which carries no
    # fields -- so ``DelayOccDistribution(time=7)`` came out ``{"cls":
    # "DelayOccDistribution"}`` and rebuilt at ``time=0``. A seven-unit
    # temporisation became instantaneous, with nothing in the spec pointing at
    # the loss. Dumping such a value from the object it actually is restores
    # what it declares. The dict spelling of the same law was never affected,
    # which is what made this narrow enough to go unnoticed.
    for key, value in list(dumped.items()):
        live = getattr(obj, key, None)
        if isinstance(live, pydantic.BaseModel) and isinstance(value, dict):
            dumped[key] = live.model_dump()

    for key, value in dumped.items():
        if key in skip:
            continue
        classify(key, value)

    # The dump shows no excluded field at all, so a declaration carrying
    # ``exclude=True`` -- ``allocation_fun``, ``combine_fun``, ``profile`` --
    # has to be read off the object itself. Everything excluded that is not
    # listed as derived is treated as a declaration, so a field added later
    # trips the refusal above instead of disappearing.
    for key, field in type(obj).model_fields.items():
        if not field.exclude or key in fields or key in skip:
            continue
        if key.startswith(RUNTIME_FIELD_PREFIXES) or key in DERIVED_EXCLUDED_FIELDS:
            continue
        value = getattr(obj, key, None)
        if value is not None:
            classify(key, value)

    return fields


def build_component(system, spec):
    """Build one component from a declaration held in data.

    Parameters
    ----------
    system : muscadet.engines.pycatshoo.live_system.System
        The system the component is added to.
    spec : dict
        The declaration. A ``kind`` of :data:`COMPONENT_KIND_TWO_STATE_MODE`
        sends it to :func:`build_failure_mode_component` and one of
        :data:`COMPONENT_KIND_CONTROLLER` to
        :func:`build_controller_component`; absent or
        :data:`COMPONENT_KIND_FLOW`, it is an ``ObjFlow``, where ``name`` is
        required, ``cls`` defaults to ``"ObjFlow"``, ``params`` is the
        declaration of the named class itself -- ``rate``, ``capacity``,
        ``activate`` and so on -- and the sections listed in
        :data:`DECLARATION_SECTIONS` and :data:`POST_SET_FLOWS_SECTIONS` are
        added on top of what that class declared.

    Returns
    -------
    muscadet.ObjFlow or cod3s.ObjFM
        The built component, ``set_flows()`` already called on an ``ObjFlow``,
        ready to connect.

    Raises
    ------
    ComponentSpecError
        For a missing ``name``, an unknown key, a section that is not a list, or
        ``params`` on a class that reads none.

    Notes
    -----
    The component is built with ``partial_init=True`` and ``set_flows()`` is
    called here, once, after every section that needs to precede it. That is why
    a spec never carries ``partial_init``: a caller who set it would either get
    a component built twice or one never wired to the engine.
    """
    kind = component_kind(spec)

    if kind == COMPONENT_KIND_LOGIC_GATE:
        return build_logic_gate_component(system, spec)

    if kind == COMPONENT_KIND_TWO_STATE_MODE:
        return build_failure_mode_component(system, spec)

    if kind == COMPONENT_KIND_CONTROLLER:
        return build_controller_component(system, spec)

    name = check_spec(spec)
    clsname = spec.get("cls", "ObjFlow")
    params = spec.get("params") or {}

    if params and clsname == "ObjFlow":
        raise ComponentSpecError(
            f"Component {name}: 'params' names the declaration of a component "
            f"CLASS, and ObjFlow reads none -- its add_flows does nothing. The "
            f"keys {', '.join(sorted(params))} would be silently dropped. "
            f"Declare them in the sections instead, or name a class that reads "
            f"them"
        )

    return _build_declared_flow_component(system, name, spec, clsname, params)


def _build_declared_flow_component(system, name, spec, clsname, params):
    """Have the engine build the flow component a document declares.

    muscadet declares a flow component and builds none: the component comes
    from the builder the engine registered for the kind. Where there is none,
    the refusal names what is missing.

    A document may name a class of the library, with the declaration keys of
    that class under ``params``. A declaration class is expanded here, onto
    ``ObjFlow``: what it declares comes first, the sections of the document on
    top. A class that is not a declaration is a live class of the engine, and
    the engine is handed its name.
    """
    from muscadet.engine import REFERENCE_ENGINE, EngineError, component_builder
    from muscadet.declared_classes import declared_component_class

    declared = declared_component_class(clsname) if clsname != "ObjFlow" else None
    if declared is not None:
        spec = _expanded_onto_objflow(spec, name, declared, params)

    try:
        builder = component_builder(REFERENCE_ENGINE, COMPONENT_KIND_FLOW)
    except EngineError as error:
        raise type(error)(
            f"Component {name}: muscadet declares a flow component and the "
            f"{REFERENCE_ENGINE!r} engine builds it, and {error}. "
            f"{_engine_distribution_advice(error)}"
        ) from error

    try:
        comp = builder(system, spec)
    except Exception:
        left = system.comp.get(name)
        if left is not None and declared is not None:
            left.declared_source_cls = declared.__name__
        raise

    # A component built from a class the document names reads back under that
    # class, as it did when the class was live. A document that only CARRIES
    # a ``source_cls`` is read back under the class the engine built: the
    # provenance then says the build came from a document.
    if declared is not None:
        comp.declared_source_cls = declared.__name__
    return comp


def _expanded_onto_objflow(spec, name, declared, params):
    """The document of ``spec``, with the declaration of its class written out."""
    reserved = sorted(set(params) & (set(CONSTRUCTOR_KEYS) | {"partial_init"}))
    if reserved:
        raise ComponentSpecError(
            f"Component {name}: 'params' carries {', '.join(reserved)}, which "
            f"the document states beside it and not among the declaration "
            f"keys of {declared.__name__}"
        )

    described = declared(
        name=name,
        label=spec.get("label"),
        description=spec.get("description"),
        metadata=spec.get("metadata", {}),
        create_default_out_automata=spec.get("create_default_out_automata", False),
        **params,
    ).declaration()

    expanded = {key: value for key, value in spec.items() if key != "params"}
    expanded["cls"] = "ObjFlow"
    expanded[SOURCE_CLS_KEY] = described[SOURCE_CLS_KEY]
    for section in [s for s, _ in DECLARATION_SECTIONS] + list(POST_SET_FLOWS_SECTIONS):
        entries = list(described.get(section, [])) + list(spec.get(section) or [])
        if entries:
            expanded[section] = entries
    return expanded


def build_logic_gate_component(system, spec):
    """Have the engine build a portable gate, once its sources exist.

    muscadet declares a gate and builds none: the component comes from the
    builder the engine registered for the kind. Where there is none, the
    refusal names what is missing -- no engine, an engine whose discovery
    failed, or an engine that builds no gate.
    """
    name = check_logic_gate_spec(spec)
    if name in system.comp:
        raise ComponentSpecError(f"Logic gate {name}: component already exists")
    from muscadet.engine import REFERENCE_ENGINE, EngineError, component_builder

    try:
        builder = component_builder(REFERENCE_ENGINE, COMPONENT_KIND_LOGIC_GATE)
    except EngineError as error:
        raise type(error)(
            f"Logic gate {name}: muscadet declares a gate and the "
            f"{REFERENCE_ENGINE!r} engine builds it, and {error}. "
            f"{_engine_distribution_advice(error)}"
        ) from error
    return builder(system, copy_declaration(spec))


def _engine_distribution_advice(error):
    """What to do about a builder the reference engine did not give.

    Three situations, three answers: installing the distribution only helps
    when it is absent.
    """
    from muscadet.engine import REFERENCE_ENGINE, ComponentBuilderMissingError
    from muscadet.engine import discovery_failure

    if isinstance(error, ComponentBuilderMissingError):
        return (
            "Check what registered under that name: muscadet's own translator "
            "(muscadet.engines.pycatshoo) builds this kind of component."
        )
    if discovery_failure(REFERENCE_ENGINE) is not None:
        return (
            "muscadet carries the translator (muscadet.engines.pycatshoo): "
            "what has to be repaired is what kept it from registering."
        )
    return (
        "muscadet advertises its translator (muscadet.engines.pycatshoo) "
        "through its own entry point: reinstall muscadet if its installed "
        "metadata predates it."
    )


def logic_gate_component_spec(comp):
    """Read retained gate declarations, never resolved engine handles."""
    spec = {
        "name": comp.basename(),
        "kind": COMPONENT_KIND_LOGIC_GATE,
        "cls": "ObjLogicGate",
        "source_cls": type(comp).__name__,
        "logic_kind": comp.logic_kind,
        "k": comp.logic_k,
        "cond": copy_declaration(comp.declared_cond),
        "out_elements": list(comp.declared_out_elements),
    }
    if comp.label != comp.basename():
        spec["label"] = comp.label
    if comp.description != comp.label:
        spec["description"] = comp.description
    if comp.metadata:
        spec["metadata"] = _checked_declaration(
            comp.metadata, f"Logic gate {comp.basename()}"
        )
    check_logic_gate_spec(spec)
    return spec


def component_spec(comp):
    """Read a live component back into a declaration, whatever kind it is.

    A system holds more than one kind of component, and the difference is not
    cosmetic: an ``ObjFlow`` is described by its flows, a standalone mode has
    none at all. So this reads what the object IS, rather than assuming what it
    has:

    ==================================  ======================================
    ``muscadet.ObjFlow``                :func:`flow_component_spec`
    ``cod3s.ObjMode2S`` and subclasses  :func:`failure_mode_component_spec`
    ``muscadet.ObjCtrl``                :func:`controller_component_spec`
    anything else                       refused, by name
    ==================================  ======================================

    **The refusal is the point of the last row.** Iterating ``flows_in`` on
    whatever a system happens to hold reported an ``AttributeError`` naming a
    class the caller never wrote down, from inside a dict comprehension, before
    any engine saw anything -- which is exactly what a document checked on the
    way out exists to avoid. A component muscadet has no declaration form for
    says so, and says which one it is. ``cod3s.ObjDegMode`` is in that last
    row today, deliberately: see :data:`MODE_VOCABULARIES`.

    Parameters
    ----------
    comp : muscadet.ObjFlow, cod3s.ObjMode2S or a live controller

    Returns
    -------
    dict
        A spec :func:`build_component` accepts.

    Raises
    ------
    ComponentSpecError
        When a declaration holds something no mapping can carry, or when the
        component is of a kind no declaration describes.
    """
    # A gate and a controller say which declaration kind they are read back
    # as. Read on that, never on the class: the class may be the engine's.
    declared_kind = getattr(comp, "declared_kind", None)

    if declared_kind == COMPONENT_KIND_LOGIC_GATE:
        return logic_gate_component_spec(comp)

    if isinstance(comp, cod3s.ObjMode2S):
        return failure_mode_component_spec(comp)

    # Before the flow test rather than after it, though the two cannot both
    # answer: an ``ObjCtrl`` is a PEER of ``ObjFlow`` (R39) and carries no flow
    # collection at all. Read on what the object IS, so a subclass of it that
    # happened to grow a ``flows_in`` would still be declared as the controller
    # it is, rather than through a collection that describes none of its
    # interfaces.
    if declared_kind == COMPONENT_KIND_CONTROLLER:
        return controller_component_spec(comp)

    if hasattr(comp, "flows_in") and hasattr(comp, "flows_out"):
        return flow_component_spec(comp)

    raise ComponentSpecError(
        f"Component {comp.basename()} is of class {type(comp).__name__}, which "
        f"no component declaration describes. A declaration is written for an "
        f"ObjFlow, which is read from its flows; for a standalone mode of the "
        f"cod3s.ObjMode2S family, which is read from its occurrence law and "
        f"its effects; or for an ObjCtrl, which is read from its observation "
        f"inputs and the grammar its outputs emit. Keep this component out of "
        f"a system whose declaration has to leave muscadet, or give its kind a "
        f"declaration form"
    )


def flow_component_spec(comp):
    """Read a live ``ObjFlow`` back into a declaration.

    What a spec can hold, it holds: the flows with their declaration fields, the
    capacities, the measurement channels, the rule sets, the transfer pairs, and
    the automata and failure modes the component was DECLARED with.

    Two things it deliberately does not hold, and both are absences worth
    knowing about:

    - the automata muscadet DERIVES -- a discrete output's default ok/nok pair,
      a sensor's deadband, the pair a failure mode builds. They are recreated by
      the declaration that generates them, so emitting them here would build
      each one twice. This is why ``ObjFlow.declared_automata`` exists rather
      than reading ``automata_d``, whose entries carry no record of what asked
      for them;
    - anything holding a Python callable, which is refused rather than dropped
      (see :func:`_declaration_fields`).

    The spec is always expanded onto ``ObjFlow``: reading back a
    ``SensorContinuous`` gives its three discrete outputs and its measurement
    channel, not the five parameters it was declared with. The class name is
    kept under :data:`SOURCE_CLS_KEY` for a caller that wants to show it.

    Parameters
    ----------
    comp : muscadet.ObjFlow

    Returns
    -------
    dict
        A spec :func:`build_component` accepts.

    Raises
    ------
    ComponentSpecError
        When a declaration holds something no mapping can carry.
    """
    return comp.component_spec()


def _mode_operator_name(comp, where):
    """The comparison spelling of an event, from the function it compiled to.

    ``ObjEvent`` keeps ``get_operator_function(cond_operator)`` and drops the
    string, which is what made an event look unreadable. It is not: the six
    functions are ``operator`` module singletons, so identity gives the
    spelling back exactly. Anything else is a function of the caller's own and
    is refused, like every other live object here.
    """
    compiled = getattr(comp, "_event_cond_operator_fun", None)

    for spelling, function in MODE_OPERATORS.items():
        if compiled is function:
            return spelling

    raise ComponentSpecError(
        f"{where}: its comparison is {compiled!r}, which is not one of "
        f"{sorted(MODE_OPERATORS)}. A document carries the SPELLING of a "
        f"comparison, never the function it compiled to"
    )


def _mode_tempo(comp, direction):
    """The tempo an event was built with, from the delay law it became.

    ``ObjEvent`` turns ``tempo_occ`` into ``occ_law={"cls": "delay", "time":
    ...}`` and keeps only the law, so the tempo is read from there. Nothing
    else can hold a tempo on an event: the engine has no other way to carry it.
    """
    law = getattr(comp, f"{direction}_law", None)
    return getattr(law, "time", None)


def _mode_law_spec(law, params, where):
    """A declared occurrence law, as data, or a refusal.

    ``ModeLaw`` is a pydantic model rather than a mapping, so it is dumped and
    not walked: ``parse_mode_law`` takes the dump back, which is what makes a
    law-driven mode rebuildable at all.

    **The parameter written is the one the mode RUNS ON, not the one it was
    handed.** ``ObjMode2S`` keeps the law spec exactly as it was given and
    builds its parameter variables from the paired order vector, which wins
    whenever it is as long as the targets. So a mode built from ``occ_law:
    {"cls": "delay", "time": [5.0]}`` and ``occ_param: [4.0]`` occurs at 4,
    and dumping the law it was handed would write a document claiming 5 --
    a document that reads back identical and describes another system, which
    is the one failure the round trip exists to catch. The nature of the law
    comes from the spec, its numbers from ``params``, and the two writings
    then say the same thing by construction.

    ``params`` empty is not a disagreement and derives nothing: a self-hosted
    mode builds no parameter variable at all (``targets=None``), and its law
    is the only writing it has.
    """
    if law is None:
        return None

    try:
        dump = law.model_dump()
    except AttributeError as err:  # pragma: no cover - cod3s laws are pydantic
        raise ComponentSpecError(
            f"{where}: holds {type(law).__name__}, which is not an occurrence "
            f"law a mapping can carry"
        ) from err

    if params:
        fields = getattr(law, "param_fields", (law.param_field,))
        for index, field in enumerate(fields):
            dump[field] = [_law_order_value(entry, index) for entry in params]

    return _checked_declaration(dump, where)


def _self_hosted_automaton_name(comp):
    """The ``aut_name`` of a self-hosted mode, when it is not the mode's own.

    Not stored: ``ObjMode2S`` builds its single automaton under
    ``aut_name or mode_name`` and keeps only the automaton. So it is read back
    from there, and written only when the two differ -- which is the only case
    where omitting it would rebuild the automaton under another name and lose
    every indicator that named it.

    Only a self-hosted mode has one. A targeted mode left with a single
    combination also shows one automaton named otherwise than the mode
    (``<mode>__cc_1_2`` for a pure common cause over two targets), and the
    engine refuses an ``aut_name`` on a targeted mode, so reading that suffix
    as one would make the document impossible to build back.
    """
    if not getattr(comp, "_self_hosted", False):
        return None

    names = list(getattr(comp, "automata_d", None) or {})

    if len(names) == 1 and names[0] != comp.mode_name:
        return names[0]

    return None


def _drop_inactive_automata_spec(comp):
    """``{"drop_inactive_automata": False}`` when a rebuild needs it, else ``{}``.

    The one construction parameter of a mode that the built mode does not keep.
    ``ObjMode2S`` consults it while building -- it decides whether a common
    cause order whose law is inactive gets an automaton anyway -- and stores
    nothing, so it cannot be read back the way every other field here is.

    What the built mode DOES show is the RESULT, and that is enough to write a
    value which rebuilds the same automata. A mode over ``n`` targets has one
    automaton per non-empty combination, ``2**n - 1`` of them, when nothing was
    dropped:

    - fewer than that, and something was dropped, which only ``True`` does. It
      is the default, so nothing is written and the rebuild drops it again;
    - all of them, and ``False`` rebuilds them all whether or not an order is
      inactive -- whereas the default would drop any that is. So ``False`` is
      written, and it is right in both cases.

    Only for a mode over more than one target. At order 1 there is a single
    combination and the flag decides between a mode and a mode with no
    automaton at all, which is not a model anyone writes; leaving the key out
    keeps it off every ordinary mode declaration.
    """
    targets = list(getattr(comp, "targets", None) or [])

    if len(targets) < 2:
        return {}

    if len(getattr(comp, "automata_d", None) or {}) == 2 ** len(targets) - 1:
        return {"drop_inactive_automata": False}

    return {}


def failure_mode_component_spec(comp):
    """Read a live standalone failure mode back into a declaration.

    A standalone mode is a component of its own: it holds no flow, it names the
    components it affects rather than owning them, and nothing on those
    components records it. So it is read here, into an entry of the system's
    ``components``, and that entry is what the model IS -- drop it and a
    compromise cascade becomes a system where nothing ever fails.

    **Spelled the way its own constructor takes it**, which is why the
    vocabulary follows the class: a ``cod3s.ObjFM`` writes ``failure_*`` /
    ``repair_*`` and a plain ``cod3s.ObjMode2S`` writes ``occ_*`` /
    ``not_occ_*``, and ``cls(**spec)`` is the whole of the rebuild. See
    :class:`ModeVocabulary` for why there are two.

    Only what someone decided is written. A field left at the value the
    vocabulary records as its default is omitted, so an ordinary mode declares
    its law, its targets and its effects, and nothing else.

    What is refused rather than dropped, and why it has to be
    --------------------------------------------------------
    A ``trans_name_prefix_fun``, a callable condition, a ``step`` object: they
    build a mode and do not survive being written out. They go through
    :func:`_checked_declaration`, which names the field and says so, because a
    mode quietly missing its naming function rebuilds with different automaton
    names and every indicator that named one is silently gone.

    Two exceptions, both deliberate. The condition-logic fields are callables
    too, but a mode composes its condition groups with one of exactly two of
    them, so the document carries the NAME (:data:`MODE_LOGIC`); anything else
    there is the caller's own function and is refused like the rest. And an
    occurrence law is a pydantic model rather than a mapping, so it is dumped
    (:func:`_mode_law_spec`) rather than refused.

    An occurrence law is also the one field NOT read back as the mode holds
    it: its numbers come from the paired parameter vector, which is what the
    mode runs on. See :attr:`ModeVocabulary.law_fields` for why the two
    writings exist and :func:`_mode_law_spec` for what that changes.

    Parameters
    ----------
    comp : cod3s.ObjFM or cod3s.ObjMode2S

    Returns
    -------
    dict
        A spec :func:`build_component` accepts.

    Raises
    ------
    ComponentSpecError
        When a declaration holds something no mapping can carry, or when the
        mode class has no declaration form.
    """
    where = f"Failure mode {comp.basename()}"
    vocabulary = mode_vocabulary(type(comp), where)
    law_params = dict(vocabulary.law_fields)

    spec = {
        "name": comp.basename(),
        COMPONENT_KIND_KEY: COMPONENT_KIND_TWO_STATE_MODE,
        "cls": type(comp).__name__,
    }

    for key, attribute in vocabulary.fields:
        if key == "name":
            # An event's own name IS a constructor argument, where every other
            # mode's is derived from its targets; it therefore appears in the
            # fields as well as in the entry's own ``name``.
            value = comp.basename()
        elif key == "cond_operator":
            value = _mode_operator_name(comp, where)
        elif key == "tempo_occ":
            value = _mode_tempo(comp, "occ")
        elif key == "tempo_not_occ":
            value = _mode_tempo(comp, "not_occ")
        elif key == "aut_name":
            value = _self_hosted_automaton_name(comp)
        elif key == "targets" and getattr(comp, "_self_hosted", False):
            # ``targets=None`` is what puts a mode in its SELF-HOSTED shape --
            # one automaton on the component itself, no common-cause machinery
            # -- and the engine normalises it to ``[]`` right after reading it.
            # The two spellings are a different model, so the distinction is
            # read from the flag rather than from what is left of the list.
            value = None
        elif key in law_params:
            value = _mode_law_spec(
                getattr(comp, attribute, None),
                getattr(comp, law_params[key], None) or (),
                f"{where}, {key}",
            )
        else:
            value = getattr(comp, attribute, None)

        if key in vocabulary.defaults and value == vocabulary.defaults[key]:
            continue

        spec[key] = _checked_declaration(value, f"{where}, {key}")

    for key, attribute, default in vocabulary.logic_fields:
        value = getattr(comp, attribute, default)

        if value is not default:
            spec[key] = _mode_logic_name(value, key, where)

    spec.update(_drop_inactive_automata_spec(comp))

    # Same rule as an ObjFlow spec: written only when it says something.
    # ``label`` defaults to the name the engine derived from the targets and
    # the mode, and ``description`` to the label, so emitting them
    # unconditionally would fill every mode declaration with its own name.
    if comp.label != comp.basename():
        spec["label"] = comp.label
    if comp.description != comp.label:
        spec["description"] = comp.description
    if comp.metadata:
        spec["metadata"] = _checked_declaration(comp.metadata, f"{where}, metadata")

    return spec


def build_failure_mode_component(system, spec):
    """Build one standalone failure mode from a declaration held in data.

    ``cls`` names the class that carries the occurrence law and every other key
    is a constructor keyword, so the build is the constructor: nothing here
    reorders anything, because a mode has no ``set_flows()`` and therefore none
    of the ordering that makes :func:`build_component` what it is.

    For a mode with targets, the component's own name is DERIVED by the engine,
    ``{target_name}__{fm_name}``, and is therefore not a constructor keyword. A
    declaration carries it all the same -- it is the key the document files the
    mode under, and what a connection or an indicator would name -- so it is
    checked against what the engine derived rather than dropped: a document
    whose key does not name the component it builds is a document whose other
    entries point at nothing. An event is self-hosted and its name IS a
    constructor argument, so there the check is trivially satisfied and the key
    is passed on rather than dropped.
    """
    name = check_failure_mode_spec(spec)
    _cls, vocabulary = _mode_class(spec.get("cls"), f"Failure mode {name}")

    # ``name`` is dropped, being the key the document files the mode under and
    # not a constructor argument -- EXCEPT for an event, which is self-hosted
    # and whose constructor takes it. The vocabulary decides, so neither case
    # is a special case written here.
    dropped = {COMPONENT_KIND_KEY}
    if "name" not in {key for key, _ in vocabulary.fields}:
        dropped.add("name")

    keywords = {
        key: value
        for key, value in copy_declaration(spec).items()
        if key not in dropped
    }

    for key, _attribute, _default in vocabulary.logic_fields:
        if key in keywords:
            keywords[key] = MODE_LOGIC[keywords[key]]

    # See :attr:`ModeVocabulary.order_vectors`: an order's parameters are a
    # tuple to the engine and a list in a document, and handing the list over
    # makes PyCATSHOO refuse a value it prints as ``list`` without naming a
    # field.
    for key in vocabulary.order_vectors:
        entries = keywords.get(key)
        if isinstance(entries, list):
            keywords[key] = [
                tuple(entry) if isinstance(entry, list) else entry for entry in entries
            ]

    comp = system.add_component(**keywords)

    if comp is None:
        raise ComponentSpecError(
            f"Failure mode {name}: the system already holds a component of "
            f"that name. A declaration builds a NEW mode; give this one a "
            f"distinct {vocabulary.name_key!r} or 'target_name'"
        )

    declared_name = spec.get("name")
    if declared_name and comp.basename() != declared_name:
        raise ComponentSpecError(
            f"Failure mode {declared_name}: the engine names this mode "
            f"{comp.basename()!r}, from its 'target_name' and its "
            f"{vocabulary.name_key!r}. "
            f"A declaration naming it otherwise files it under a name nothing "
            f"else in the document can reach"
        )

    return comp


# ---------------------------------------------------------------------------
# The CONTROLLER: read, checked, and built in one constructor call
# ---------------------------------------------------------------------------


def controller_component_spec(comp):
    """Read a live :class:`muscadet.ObjCtrl` back into a declaration.

    Two sections and nothing else, in the order
    :data:`CONTROLLER_SECTIONS` derives from :data:`DECLARATION_SECTIONS`: the
    observation inputs, then the outputs with the grammar each emits (R42).
    Everything else a controller holds -- the automata its grammar compiled to,
    the crossing automata of an aggregating input, the threshold variables, the
    forcing and blinding endpoints -- is DERIVED from those two sections and is
    rebuilt by them, exactly as an ``ObjFlow``'s derived automata are.

    Read on ``ObjCtrl`` rather than on a subclass of it
    --------------------------------------------------
    ``cls`` is written as ``ObjCtrl`` and the class actually read is kept under
    :data:`SOURCE_CLS_KEY`, which is the arbitration
    :func:`flow_component_spec` already makes for an ``ObjFlow``. Here it is
    more than a convention: a subclass declaring its own interfaces does so in
    its constructor, so rebuilding as that subclass AND handing it the sections
    read back would declare every interface twice, and ``ObjCtrl.claim_name``
    would refuse the second. Expanding onto the peer class is the shape that
    rebuilds.

    Two translations the read makes, and why each is not a dump
    -----------------------------------------------------------
    * an input's aggregation. The interface says ``aggregate`` and the
      measurement channel underneath says ``combine``; ``add_control_in``
      translates one into the other, and this translates it back. Left as
      ``combine``, the rebuild is refused by name -- the channel's own two keys
      are deliberately kept out of a controller declaration (R40);
    * a republication's gain. ``emit_gain_params`` folds it into
      ``gain_default``, which is the initial value of ``{name}_level_gain``:
      ONE number, ONE spelling, and ``add_control_out`` REFUSES a declaration
      carrying both. Written back unfiltered, a controller that builds today
      would refuse to rebuild from its own declaration.

    What is NOT read back
    ---------------------
    A threshold tuned by writing its variable after the build
    (``comp.variable("run_threshold").setValue(2.0)``, R44) is engine state and
    not a declaration, so it is no more read here than any other variable
    written by hand. Nothing is lost on the path this exists for: the COD3S
    Platform importer folds an instance's threshold overrides into the emission
    grammar at the PARSE layer, so what the node holds is already the tuned
    value.

    Parameters
    ----------
    comp : a live controller, as the engine builds it

    Returns
    -------
    dict
        A spec :func:`build_component` accepts.

    Raises
    ------
    ComponentSpecError
        When a declaration holds something no mapping can carry.
    """
    from .capacity import MeasurementOut

    where = f"Controller {comp.basename()}"

    controls_in = []
    for iface_name, channel in comp.controls_in.items():
        fields = _declaration_fields(channel, f"{where}, input {iface_name}")
        fields.pop("cls", None)
        name = fields.pop("name", iface_name)
        aggregate = fields.pop("combine", None)
        controls_in.append({"name": name, **fields, "aggregate": aggregate})

    # A service input carries nothing but its nature: no aggregation, no
    # constituent, no default. It is written after the measurement inputs,
    # which is where the rebuild puts it back, so the read is stable.
    for iface_name in getattr(comp, "controls_service_in", {}):
        controls_in.append({"name": iface_name, "kind": CTRL_IN_SERVICE})

    controls_out = []
    for iface_name, interface in comp.controls_out.items():
        node = comp.controls_emit.get(iface_name)
        fields = _declaration_fields(
            interface,
            f"{where}, output {iface_name}",
            skip=CTRL_SIGNAL_RUNTIME_FIELDS,
        )
        fields.pop("cls", None)
        name = fields.pop("name", iface_name)

        if isinstance(interface, MeasurementOut):
            kind = CTRL_OUT_VALUE

            # A publication's SOURCE names the capacity it reads, and a
            # controller has none: what a value output publishes comes from its
            # grammar, which is why ``CONTROL_OUT_VALUE_KEYS`` leaves the key
            # out. It is None on every controller output there is -- no door
            # sets it -- and writing it back would be refused by name at the
            # rebuild.
            fields.pop("source", None)

            if isinstance(node, CtrlRepublish):
                fields.pop("gain_default", None)
        else:
            kind = CTRL_OUT_BOOL

        entry = {"name": name, "kind": kind, **fields}

        emit = _ctrl_emit_spec(node)
        if emit is not None:
            entry["emit"] = emit

        controls_out.append(entry)

    read = {"controls_in": controls_in, "controls_out": controls_out}

    spec = _as_data(
        {
            "name": comp.basename(),
            COMPONENT_KIND_KEY: COMPONENT_KIND_CONTROLLER,
            "cls": "ObjCtrl",
            SOURCE_CLS_KEY: getattr(comp, "declared_source_cls", None)
            or type(comp).__name__,
            **{section: read[section] for section in CONTROLLER_SECTIONS},
        }
    )

    # Same rule as the other two shapes: written only when it says something.
    # ``label`` defaults to the name and ``description`` to the label, so
    # emitting them unconditionally would fill every spec with its own name
    # twice. ``metadata`` is where the platform importer attaches what it knows
    # about the instance, the threshold overrides it applied included.
    if comp.label != comp.basename():
        spec["label"] = comp.label
    if comp.description != comp.label:
        spec["description"] = comp.description
    if comp.metadata:
        spec["metadata"] = _checked_declaration(comp.metadata, f"{where}, metadata")

    return _checked_document(spec, f"controller {comp.basename()}")


def build_controller_component(system, spec):
    """Build one controller from a declaration held in data.

    The constructor is the whole of the build, as it is for a standalone mode
    and for the same reason: a controller has no ``set_flows()``, so it carries
    none of the ordering that makes :func:`build_component` what it is. It owns
    the ``ObjFlow`` lifecycle (``partial_init``, ``add_flows``, one
    ``set_flows()``) that a PEER class does not have, which is why a controller
    is built here rather than there -- ``ObjLogicGate`` stands outside it for
    exactly the same reason.

    What this does read from :data:`DECLARATION_SECTIONS`, through
    :data:`CONTROLLER_SECTIONS`, is WHICH sections a controller carries. The
    order between them is then the constructor's own: ``ObjCtrl.__init__``
    declares every input before every output, because an output's grammar names
    an input and the name has to resolve.

    Parameters
    ----------
    system : muscadet.engines.pycatshoo.live_system.System
    spec : dict
        A declaration of kind :data:`COMPONENT_KIND_CONTROLLER`.

    Returns
    -------
    The live controller, as the engine builds it.

    Raises
    ------
    ComponentSpecError
        For a missing ``name``, an unknown key, a section that is not a list of
        named mappings, an emission grammar the closed operator list does not
        carry, or a name the system already holds.
    """
    name = check_controller_spec(spec)
    clsname = spec.get("cls", "ObjCtrl")

    # ``copy_declaration`` rather than the mapping itself: a spec is data the
    # caller keeps and may build twice, and ``add_control_in`` hands its
    # entries to a pydantic constructor that keeps what it is given.
    sections = {
        section: [copy_declaration(entry) for entry in _entries(spec, section, name)]
        for section in CONTROLLER_SECTIONS
    }

    if clsname == "ObjCtrl":
        return _build_declared_controller(system, name, spec, sections)

    # A class of the model's own, searched by name as it always was: among
    # the declarations derived from ``muscadet.ObjCtrl``, then among the live
    # classes an engine distribution carries.
    comp = system.add_component(
        cls=clsname,
        name=name,
        label=spec.get("label"),
        description=spec.get("description"),
        metadata=spec.get("metadata", {}),
        **sections,
    )

    # ``cod3s.PycSystem.add_component`` WARNS on a name the system already
    # holds and returns None, so a caller reading the result back would get
    # ``'NoneType' object has no attribute ...`` naming neither the spec nor
    # the name that collided. Same refusal as :func:`build_component`, for the
    # same input: a duplicate instance name is the likeliest defect of a
    # platform export or a generated study.
    if comp is None:
        raise ComponentSpecError(
            f"Controller {name}: the system already holds a component of that "
            f"name. A declaration builds a NEW controller; give this one a "
            f"distinct 'name', or read the existing one back with "
            f"component_spec"
        )

    return comp


def _build_declared_controller(system, name, spec, sections):
    """Have the engine build the controller ``ObjCtrl`` declares.

    muscadet declares a controller and builds none: the component comes from
    the builder the engine registered for the kind. Where there is none, the
    refusal names what is missing -- no engine, an engine whose discovery
    failed, or an engine that builds no controller.

    A component a class of the model declared is told so, and reads back
    under that class as :data:`SOURCE_CLS_KEY`. Only a declaration class is
    kept that way: a document naming any other class is read back under the
    class the engine built, which is the one that describes what runs.
    """
    if name in system.comp:
        raise ComponentSpecError(
            f"Controller {name}: the system already holds a component of that "
            f"name. A declaration builds a NEW controller; give this one a "
            f"distinct 'name', or read the existing one back with "
            f"component_spec"
        )

    from muscadet.engine import REFERENCE_ENGINE, EngineError, component_builder

    try:
        builder = component_builder(REFERENCE_ENGINE, COMPONENT_KIND_CONTROLLER)
    except EngineError as error:
        raise type(error)(
            f"Controller {name}: muscadet declares a controller and the "
            f"{REFERENCE_ENGINE!r} engine builds it, and {error}. "
            f"{_engine_distribution_advice(error)}"
        ) from error

    comp = builder(system, {**copy_declaration(spec), **sections})

    from muscadet.declared_classes import declared_component_class

    if declared_component_class(spec.get(SOURCE_CLS_KEY)) is not None:
        comp.declared_source_cls = spec[SOURCE_CLS_KEY]
    return comp


def _anchor(name):
    """``add_indicator`` matches on a regex: anchor so one name means one match.

    Unanchored, ``occ`` also matches ``not_occ`` and the rebuilt system gains an
    indicator the original never had. Same anchoring the COD3S Platform
    translator applies, and for the same reason.
    """
    return f"^{re.escape(str(name))}$"


def system_connections(system):
    """Every wired connection of ``system``, as data.

    Read from ``get_cnct_info()``, which is the engine's own view of what is
    wired, rather than from a log of what the modeller called: a system built
    by any route reads back the same way.

    Each entry carries the two message boxes, and ``flow`` when the pair
    follows the ``{flow}_out`` / ``{flow}_in`` convention AND that name really
    names a flow on both ends. That name is not decoration: rebuilding through
    :meth:`System.connect_flow` re-runs the family check that refuses a
    discrete output feeding a continuous input, which the raw ``connect`` route
    does not.

    **The box names alone are not enough to claim it, and that is measured.**
    A MEASUREMENT link follows the same convention by construction -- a
    capacity publishes a level on ``{name}_level_out`` and a channel imports it
    on ``{name}_level_in`` -- so a channel named ``tank`` was written out with
    ``flow: "tank_level"``, a flow nothing declares. ``connect_flow`` then
    indexes ``flows_out["tank_level"]`` for its authorization check and the
    rebuild died on a bare ``KeyError``; on a controller, whose ONLY wires are
    measurement links and whose class carries no flow collection at all (R39),
    it died one line earlier on ``'ObjCtrl' object has no attribute
    'flows_in'``. Asking the two components what they actually hold is what
    tells the two conventions apart, and it is what sends a measurement link
    back down the raw ``connect`` route the README prescribes for it.
    """
    components = getattr(system, "comp", None) or {}
    by_engine_name = {}
    for key, comp in components.items():
        by_engine_name[getattr(comp, "name", key)] = key
        by_engine_name.setdefault(key, key)

    out = []
    for key, comp in components.items():
        info = comp.get_cnct_info() or {}
        flows_out = getattr(comp, "flows_out", None) or {}
        for source_box, box_info in info.items():
            if not str(source_box).endswith("_out"):
                continue
            for target in (box_info or {}).get("targets", []) or []:
                target_key = by_engine_name.get(target.get("obj"), target.get("obj"))
                target_box = target.get("cnct")
                entry = {
                    "source": key,
                    "source_box": source_box,
                    "target": target_key,
                    "target_box": target_box,
                }
                flow = str(source_box)[: -len("_out")]
                flows_in = getattr(components.get(target_key), "flows_in", None) or {}
                if (
                    str(target_box) == f"{flow}_in"
                    and flow in flows_out
                    and flow in flows_in
                ):
                    entry["flow"] = flow
                out.append(entry)
    return sorted(
        out, key=lambda e: (e["source"], e["source_box"], e["target"], e["target_box"])
    )


def system_indicators(system):
    """Every indicator of ``system``, as data, concretely named."""
    out = []
    for indic in (getattr(system, "indicators", None) or {}).values():
        kind = type(indic).__name__
        if kind not in _INDICATOR_KINDS:
            raise SystemSpecError(
                f"indicator {getattr(indic, 'name', indic)!r} is a {kind}, which this "
                f"declaration cannot carry (known: {sorted(_INDICATOR_KINDS)})"
            )
        subject_key, _builder, extra = _INDICATOR_KINDS[kind]
        try:
            dumped = indic.model_dump()
        except AttributeError as err:  # pragma: no cover - cod3s always pydantic
            raise SystemSpecError(
                f"indicator {indic!r} cannot be read as data"
            ) from err
        keys = _INDICATOR_COMMON_KEYS + (subject_key,) + extra
        spec = {k: dumped[k] for k in keys if dumped.get(k) is not None}
        spec["kind"] = kind
        out.append(spec)
    return sorted(out, key=lambda s: str(s.get("name") or ""))


def system_spec(system):
    """Read a live system back as a declaration held in DATA.

    The counterpart of :func:`build_system`, and the system-scale sibling of
    :func:`component_spec`. What it adds over reading each component is the
    part no component knows: how they are wired, and what is observed.

    ``components`` holds every component of the system, whatever its kind: the
    ``ObjFlow`` components, the standalone two-state modes, and the
    controllers. The last two are components in their own right and are
    described nowhere else, so dropping either would not lose decoration but
    the model. Each entry says which it is (:data:`COMPONENT_KIND_KEY`).

    ``generated_indicators`` says what the model wants OBSERVED beyond the
    indicators it declares, and it belongs here for the reason a target does
    not: it is a property of the description, true of every run of this
    system, and two systems carrying the same declaration must observe the
    same things or the document is not what the seam claims it is. See
    :data:`GENERATED_INDICATORS` for the key and
    :data:`GENERATED_INDICATORS_DEFAULT` for what a system wants when nobody
    said.

    **It is written on every document, whatever its value**, exactly as
    ``transmits`` is on a capacity, and the alternative -- writing it only when
    it departs from the default -- was weighed and left.

    What that alternative would buy is smaller than it looks, and it was
    measured rather than assumed: **no document of this format is versioned
    anywhere in the platform that consumes it.** Searched 2026-09-17 across
    three platform trees, every JSON file outside the environments, for one
    carrying ``components`` beside ``connections``: none. What its reference
    corpus holds is the translator's own study files and the result tables
    beside them, and its two locks that touch the declaration do not see this
    key either -- one compares an export to its own re-export, which gains the
    key on both sides at once, the other an artefact map indexed by component,
    flow and mode, which a model-level key does not enter. So the key appears
    in documents produced on the fly, and in no file anyone has to re-bless.

    What the alternative would cost is the whole point of having a key: a
    document that says nothing forces its reader to a default it cannot see,
    which is precisely the silent divergence this key was introduced to close
    -- what a model observed used to depend on which route assembled it, and
    nothing in the document said so. The engine's own muscadet-compatible
    writer states the key on every document it writes, for that same reason; a
    format whose two writers disagree about when to speak would put the
    divergence back one level up.

    Deliberately NOT included: targets and simulation parameters. Those are the
    configuration of a RUN, handed to ``simulate()``, not the description of a
    system. Two systems carrying the same declaration are the same system,
    whatever one intends to compute on them. The COD3S Platform already draws
    this line, between its model export and its study.

    **Where a sequence target travels instead**, since "not here" was once the
    whole answer and left it nowhere at all: beside the document, as the run
    keyword :data:`muscadet.engine.RUN_TARGETS`, which names each target by the
    name of its event and is read against this declaration by
    :func:`muscadet.engine.run_targets`. :func:`declared_events` is the reader
    that says which names this document offers. The line is unchanged and the
    reason is now demonstrable rather than asserted: one system runs twice, a
    free-cycling campaign and a first-occurrence campaign, and it is one
    system -- so one document, and two sets of run parameters.

    **What comes back survives ``json.dumps``, and that is checked rather than
    intended.** Every section above has its own refusal and each names the
    declaration it read, which is what a modeller needs; none of them can say
    anything about the document as a whole, and the sections do not all go
    through the same gate -- the indicators are dumped by cod3s, the
    connections are read off the engine. :func:`_checked_document` is the one
    place that sees all of it at once, so the guarantee is stated there, once,
    instead of being the sum of what the parts happen to refuse.

    Raises
    ------
    ComponentSpecError
        Through :func:`component_spec`, when a component holds something no
        mapping can carry -- a Python callable, typically -- or when it is of a
        kind no declaration describes.
    SystemSpecError
        When what the whole declaration holds is not something a document
        carries: a mapping keyed by anything but a string, typically.
    """
    return _checked_document(
        {
            "version": SYSTEM_SPEC_VERSION,
            "name": (
                getattr(system, "name", lambda: None)()
                if callable(getattr(system, "name", None))
                else getattr(system, "name", None)
            ),
            "components": {
                name: component_spec(comp) for name, comp in (system.comp or {}).items()
            },
            "connections": system_connections(system),
            "indicators": system_indicators(system),
            GENERATED_INDICATORS: checked_generated_indicators(
                getattr(system, "generated_indicators", GENERATED_INDICATORS_DEFAULT)
            ),
        },
        "$",
        SystemSpecError,
    )


def build_system(spec, system=None):
    """Build a whole system from a declaration held in data.

    Components first, then the wiring, then what is observed: the order is not
    a preference. A connection needs both ends to exist, and an indicator
    resolves against components that are already there.

    **Among the components, the order is DERIVED and not read.** The key order
    of a JSON object carries no meaning, so a component whose declaration names
    another -- a mode conditioned on another mode, a mode acting on a target --
    is built after the one it names, whatever order the document happens to be
    written in. See :func:`component_build_order`.

    That is also what a standalone failure mode needs of its targets: a mode
    resolves every one of its effects against every target BEFORE creating a
    single variable -- cod3s does that deliberately, so a typo fails cleanly
    rather than leaving a half-built mode -- so a target built after the mode
    that affects it would be resolved against nothing.

    Parameters
    ----------
    spec : dict
        A declaration produced by :func:`system_spec`, or written by hand.
    system : muscadet.engines.pycatshoo.live_system.System, optional
        An existing system to fill. Given one, the caller owns its creation --
        which matters because PyCATSHOO forbids more than one system per
        process, so a caller comparing two declarations cannot let this
        function create either of them.

    Returns
    -------
    muscadet.engines.pycatshoo.live_system.System

    Raises
    ------
    SystemSpecError
        When the components' references form a cycle, and when a reference the
        derived order did not see leaves a component unbuilt: both name the
        components involved, where the engine names only a missing key.
    """
    check_system_spec(spec)

    from muscadet.system import System as SystemDeclaration

    if system is None:
        from .live_system import System

        system = System(name=spec.get("name") or "system")
    elif isinstance(system, SystemDeclaration):
        raise TypeError(
            f"build_system fills a live system of the engine, and was handed "
            f"{type(system).__module__}.{type(system).__qualname__}. "
            "muscadet.System is a declaration: build its document "
            "(build_system(system.declaration())), or hand over a "
            "muscadet.engines.pycatshoo.System"
        )

    # The DOCUMENT decides, including when it says nothing: a declaration
    # carrying no :data:`GENERATED_INDICATORS` means false, and a system
    # rebuilt from it must re-export false rather than the authoring default
    # of the class, which would quietly upgrade what an old document observes.
    system.generated_indicators = generated_indicators(spec)

    for name in component_build_order(spec["components"]):
        comp_spec = spec["components"][name]
        try:
            build_component(system, {**comp_spec, "name": comp_spec.get("name", name)})
        except KeyError as error:
            # The net under :data:`COMPONENT_REFERENCE_KEYS`. A reference key
            # muscadet does not know about yet is invisible to the derived
            # order, and the engine then resolves it through ``system.comp[...]``
            # and raises a bare ``KeyError`` naming one component and nothing
            # else -- not the document, not the component that referenced it,
            # not the fact that the two are declared a few keys apart. Named
            # here instead, and pointing at the one constant to extend.
            #
            # Narrow on purpose: the key has to name a component this document
            # declares AND that is not in the system yet. Anything else is a
            # KeyError of its own -- a rule naming a flow that does not exist,
            # say -- and rewriting that one would replace a true message by a
            # false diagnosis.
            missing = error.args[0] if error.args else None
            if not (
                isinstance(missing, str)
                and missing in spec["components"]
                and missing not in (getattr(system, "comp", None) or {})
            ):
                raise
            raise SystemSpecError(
                f"component {name!r} names component {missing!r}, which this "
                f"declaration carries but which is not built yet: the "
                f"reference sits under a key muscadet does not count as one "
                f"(known: {', '.join(sorted(COMPONENT_REFERENCE_KEYS))}). Add "
                f"that key to COMPONENT_REFERENCE_KEYS so the build order sees it"
            ) from error

    for entry in spec.get("connections") or []:
        flow = entry.get("flow")
        if flow:
            # Through ``connect_flow`` when the convention allows: it re-runs
            # the family check that refuses a discrete output feeding a
            # continuous input, which the raw route accepts in silence.
            #
            # Without asking the two flows whether they authorise each other:
            # a connection a document carries exists. The authorisations were
            # read when the model was written, against the classes it was
            # written with, and a flow component built from a document
            # answers to the class the engine built.
            system.connect_flow(
                source=entry["source"],
                target=entry["target"],
                flow_name=flow,
                check_authorization=False,
            )
        else:
            system.connect(
                entry["source"],
                entry["source_box"],
                entry["target"],
                entry["target_box"],
            )

    for entry in spec.get("indicators") or []:
        indic = dict(entry)
        subject_key, builder, _extra = _INDICATOR_KINDS[indic.pop("kind")]
        # The three builders DERIVE the name, the label and the description
        # from what they are HANDED, not from what the indicator turns out to
        # be: an already-derived name handed back gets derived a second time
        # (``Local_tank_qty_H2`` becomes ``Local_tank_qty_H2_tank_qty_H2_value``).
        # They are read back for a reader, and imposed here, because the
        # declaration is what says how an indicator is called.
        imposed = {
            k: indic.pop(k) for k in ("name", "label", "description") if k in indic
        }
        indic["component"] = _anchor(indic["component"])
        indic[subject_key] = _anchor(indic[subject_key])
        created = getattr(system, builder)(**indic) or []
        if imposed.get("name"):
            if len(created) != 1:
                raise SystemSpecError(
                    f"indicator {imposed['name']!r} resolved to {len(created)} indicators; "
                    "a declaration names exactly one"
                )
            built = created[0]
            system.indicators.pop(built.name, None)
            for key, value in imposed.items():
                setattr(built, key, value)
            system.indicators[built.name] = built

    return system
