"""A muscadet system, written as a declaration.

:class:`System` records what a model says: the components it adds, the
connections it draws between them and the indicators it asks for. It holds no
engine object and loads where no engine is installed. :meth:`System.declaration`
writes the document every engine reads, and a run hands that document to the
engine it names.

What it records is what DECIDES the document: which connections exist (an
authorisation that refuses one leaves it out, a second wire on the same flow is
not drawn twice) and which indicators a pattern designates. What it does not do
is build anything: a connection between a continuous and a discrete flow, a
measurement link reading a constituent nobody publishes, a cycle of rates are
refused by the engine that builds the system, when the run starts.

The live system of an engine is another class
(:class:`muscadet.engines.pycatshoo.live_system.System`): a model that reads a
variable, steps a session by hand or holds a component the engine class of the
modeller defines is written on it.
"""

import re
import sys
import warnings

from cod3s.specs.naming import factorize_target_names

from .common import copy_declaration
from .declare import (
    _INDICATOR_COMMON_KEYS,
    COMPONENT_KIND_KEY,
    COMPONENT_KIND_TWO_STATE_MODE,
    GENERATED_INDICATORS,
    GENERATED_INDICATORS_DEFAULT,
    MODE_LOGIC,
    SYSTEM_SPEC_VERSION,
    ComponentSpecError,
    SystemSpecError,
    _checked_document,
    _declared_object_spec,
    _mode_class,
    check_failure_mode_spec,
    check_system_spec,
    checked_generated_indicators,
    removed_mode_class_message,
)
from .declared_classes import declared_component_class
from .obj import ObjFlow as FlowDeclaration
from .obj import Recorded
from .profile import PROFILE_CLASSES, Profile

#: Where the live system of the reference engine lives, named in a refusal.
LIVE_SYSTEM = "muscadet.engines.pycatshoo.live_system.System"

#: The suffixes an output box and an input box of a flow carry.
OUT_SUFFIX = "_out"
IN_SUFFIX = "_in"

#: What each indicator door observes: the key naming it in the request, and
#: the kind the document writes.
INDICATOR_DOORS = {
    "add_indicator_var": ("var", "PycVarIndicator"),
    "add_indicator_state": ("state", "PycSTIndicator"),
}

_LOGIC_NAMES = {function: name for name, function in MODE_LOGIC.items()}


def _exact_name(pattern, plain):
    """The one name ``pattern`` designates, or ``None`` when it is a pattern.

    ``^`` + an escaped name + ``$`` is a name. So is a bare word where the
    engine reads the whole of it (``plain``): a component is matched in full,
    a variable is searched for, so that a bare word there is a pattern.
    """
    if not isinstance(pattern, str) or not pattern:
        return None
    if plain and re.fullmatch(r"\w+", pattern):
        return pattern
    if len(pattern) < 2 or pattern[0] != "^" or pattern[-1] != "$":
        return None
    inner = pattern[1:-1]
    name = re.sub(r"\\(.)", r"\1", inner)
    return name if name and re.escape(name) == inner else None


def _declarable_classes(value):
    """The classes ``value`` may be written as, or ``None`` for plain data.

    A profile is one of :data:`muscadet.profile.PROFILE_CLASSES`. A transfer
    equation is one of the classes its own module lists: the module is the
    engine translator's, already loaded since it built the object.
    """
    if isinstance(value, Profile):
        return PROFILE_CLASSES
    module = sys.modules.get(type(value).__module__)
    listed = getattr(module, "TRANSFER_CLASSES", None)
    if isinstance(listed, dict) and any(isinstance(value, cls) for cls in listed.values()):
        return listed
    base = getattr(module, "Transfer", None)
    if isinstance(base, type) and isinstance(value, base):
        return listed or {}
    return None


def _as_document(value, where):
    """``value`` as a document carries it: data, and nothing a copy would lose.

    A class of a model may hand a flow a profile, or a transfer pair its
    equation, as an OBJECT of muscadet. Such an object is written as the
    document writes it: its class and the parameters it was built with. An
    object holding a function has no such form and is refused by name.
    """
    if isinstance(value, dict):
        data = {key: _as_document(item, f"{where}.{key}") for key, item in value.items()}
        if isinstance(value, Recorded):
            # Still a plain mapping to every reader, and built by the engine
            # of this process through the door the class declared it by.
            kept = Recorded(data)
            kept.door, kept.order = value.door, value.order
            return kept
        return data
    if isinstance(value, (list, tuple)):
        return [_as_document(item, f"{where}[{index}]") for index, item in enumerate(value)]
    registry = _declarable_classes(value)
    if registry is not None:
        return _as_document(_declared_object_spec(value, registry, where), where)
    if callable(getattr(value, "model_dump", None)):
        # A law handed as an object of cod3s: written as it declares itself.
        return _as_document(value.model_dump(), where)
    return value


class ModeDeclaration(dict):
    """A two-state mode, an event or a failure mode: its document, as written.

    Such a component is declared whole by the keywords of ``add_component``.
    It is a mapping, and what a model changes on it before a run is in the
    document.
    """

    def name(self):
        """The component name, as the engine names it."""
        return self["name"]

    def basename(self):
        """The component name, as the engine names it."""
        return self["name"]

    def declaration(self):
        """The document of this component."""
        return dict(self)


class System:
    """A system: its components, its connections, its indicators.

    Parameters
    ----------
    name : str
        The system name.
    generated_indicators : bool, optional
        Whether an engine reading the declaration emits the indicator set it
        generates, one per observable variable, beside the indicators the
        system declares (:data:`muscadet.declare.GENERATED_INDICATORS`).

    Attributes
    ----------
    comp : dict
        The components added so far, by name. Each is the declaration the
        model wrote: declaring more on one of them (``system.comp["P"]
        .add_exp_failure_mode(...)``) is declaring it in the document.
    """

    def __init__(self, name, generated_indicators=GENERATED_INDICATORS_DEFAULT):
        self._name = name
        self.generated_indicators = generated_indicators
        self.comp = {}
        self._connections = {}
        self._indicators = {}

    def __getattr__(self, attribute):
        # Reached only for a name this class does not carry: a model reading
        # or driving the engine system (a variable, the clock, a session).
        raise AttributeError(
            f"muscadet.System is a declaration and has no {attribute!r}: it "
            "describes a system and holds no engine object. A model that reads "
            "or drives the engine system is written on the live system of an "
            f"engine translator ({LIVE_SYSTEM})."
        )

    def name(self):
        """The system name."""
        return self._name

    # ------------------------------------------------------------------
    # What the model wants observed
    # ------------------------------------------------------------------

    @property
    def generated_indicators(self):
        """Whether the declaration asks for the generated indicator set."""
        return self._generated_indicators

    @generated_indicators.setter
    def generated_indicators(self, value):
        self._generated_indicators = checked_generated_indicators(value)

    # ------------------------------------------------------------------
    # Components
    # ------------------------------------------------------------------

    def add_component(self, **comp_specs):
        """Add a component, declared by its class or by its keywords.

        ``cls`` names a declaration class (``ObjFlow``, ``ObjCtrl``,
        ``ObjLogicGate``, a class of the model or of a library derived from
        one), or a mode class of cod3s (``ObjMode2S``, ``ObjEvent``,
        ``ObjFMExp``...), whose keywords are its document.

        Returns
        -------
        The declaration added, or ``None`` when the system already holds a
        component of that name.
        """
        clsname = comp_specs.get("cls")
        message = removed_mode_class_message(clsname)
        if message is not None:
            raise TypeError(message)

        params = {
            key: value
            for key, value in comp_specs.items()
            if key not in ("cls", "logger")
        }
        declared = FlowDeclaration if clsname == "ObjFlow" else None
        declared = declared or declared_component_class(clsname)
        if declared is not None:
            name = params.get("name")
            if name in self.comp:
                warnings.warn(f"Component {name} already exists", UserWarning)
                return None
            comp = declared(**params)
        else:
            comp = self._mode_declaration(clsname, params)
            name = comp["name"]
            if name in self.comp:
                # As the engine does: a second mode of a name is an error,
                # where a second flow component is skipped with a warning.
                raise ValueError(
                    f"Component {name} already exists: a mode is named from "
                    "its target and its own name, and a system holds one of "
                    "each"
                )
            check_failure_mode_spec(_as_document(dict(comp), f"$.components.{name}"))

        self.comp[name] = comp
        return comp

    def _mode_declaration(self, clsname, params):
        """The document of a mode, from the keywords its class takes."""
        where = f"Component {params.get('name') or clsname}"
        try:
            _cls, vocabulary = _mode_class(clsname, where)
        except ComponentSpecError as error:
            raise TypeError(
                f"{where}: cls={clsname!r} is neither a declaration class of "
                "muscadet nor a mode class of cod3s, so a declaration cannot "
                "carry it. A component of a class the engine defines is added "
                f"to the live system of that engine ({LIVE_SYSTEM})."
            ) from error

        spec = {"cls": clsname, COMPONENT_KIND_KEY: COMPONENT_KIND_TWO_STATE_MODE}
        for key, value in params.items():
            if any(key == logic for logic, _, _ in vocabulary.logic_fields):
                value = _LOGIC_NAMES.get(value, value)
            spec[key] = copy_declaration(value, tuples_as_lists=True)

        # The two wire aliases a two-state mode still answers to.
        if vocabulary.name_key == "mode_name":
            for alias, key in (("fm_name", "mode_name"), ("failure_cond", "occ_cond")):
                if alias in spec:
                    if key in spec and spec[key] != spec[alias]:
                        raise TypeError(
                            f"{where}: both {key!r} and its alias {alias!r} are "
                            "set: set exactly one"
                        )
                    spec[key] = spec.pop(alias)

        # One parameter per order: a single value is the first order alone.
        for key in vocabulary.order_vectors:
            if key in spec and not isinstance(spec[key], list):
                spec[key] = [spec[key]]

        targets = spec.get("targets")
        if isinstance(targets, str):
            spec["targets"] = targets = [targets]

        # A failure mode that says nothing of its repair is repaired at rate
        # (or after a delay of) zero at every order, as its class fills it in.
        if vocabulary.name_key == "fm_name":
            repair = list(spec.get("repair_param") or [])
            spec["repair_param"] = repair + [[0]] * (len(targets or []) - len(repair))

        mode_name = spec.get(vocabulary.name_key)
        if vocabulary.name_key != "name" and "name" not in spec:
            field_keys = {key for key, _ in vocabulary.fields}
            self_hosted = targets is None and "aut_name" in field_keys
            target_name = spec.get("target_name")
            if target_name is None and targets and len(targets) == 1:
                target_name = targets[0]
            target_name = target_name or factorize_target_names(list(targets or []))
            spec["name"] = mode_name if self_hosted else f"{target_name}__{mode_name}"
        return ModeDeclaration(spec)

    # ------------------------------------------------------------------
    # Connections
    # ------------------------------------------------------------------

    def _flows(self, comp_name, inputs):
        """The flows of one side a component declares, by name."""
        comp = self.comp.get(comp_name)
        flows = getattr(comp, "flows_in" if inputs else "flows_out", None)
        return flows if isinstance(flows, dict) else {}

    def connect(
        self, component_source, interface_source, component_target, interface_target
    ):
        """Wire the box of a component to the box of another."""
        for name in (component_source, component_target):
            if name not in self.comp:
                raise KeyError(name)
        key = (component_source, interface_source, component_target, interface_target)
        if key in self._connections:
            raise ValueError(
                f"{component_source}.{interface_source} is already connected "
                f"to {component_target}.{interface_target}"
            )
        self._connections.setdefault(
            key,
            {
                "source": component_source,
                "source_box": interface_source,
                "target": component_target,
                "target_box": interface_target,
            },
        )

    def is_connected_to(self, source, target, flow_name):
        """Whether the output box of ``flow_name`` on ``source`` reaches ``target``."""
        box = f"{flow_name}{OUT_SUFFIX}"
        return any(
            key[0] == source and key[1] == box and key[2] == target
            for key in self._connections
        )

    def check_comp_attributes(self, comp_name, attr_cond_list):
        """Whether a component matches one of the authorisations of a flow."""
        comp = self.comp[comp_name]
        return any(
            all(
                (
                    re.search(f"^{value}$", self._attribute(comp, attribute))
                    if isinstance(value, str)
                    else self._attribute(comp, attribute) == value
                )
                for attribute, value in authorised.items()
            )
            for authorised in attr_cond_list
        )

    @staticmethod
    def _attribute(comp, attribute):
        """What an authorisation reads on a component."""
        if attribute == "class_name_bkd":
            return type(comp).__name__
        carried = comp if isinstance(comp, dict) else vars(comp)
        name = carried.get("name", carried.get("_name"))
        if attribute == "name":
            return name
        # As every component answers them: a label defaults to the name, a
        # description to the label.
        label = carried.get("label")
        label = name if label is None else label
        if attribute == "label":
            return label
        if attribute == "description":
            description = carried.get("description")
            return label if description is None else description
        if attribute not in carried:
            raise AttributeError(
                f"an authorisation reads {attribute!r}, which the declaration "
                f"of {type(comp).__name__} does not carry"
            )
        return carried[attribute]

    def connect_flow(
        self,
        source,
        target,
        flow_name,
        out_suffix=OUT_SUFFIX,
        in_suffix=IN_SUFFIX,
        check_authorization=True,
        flow_key=None,
        logger=None,
    ):
        """Connect the output flow of a component to the input flow of another.

        Returns
        -------
        dict or None
            The connection drawn, or ``None`` when the two components are
            already connected by that flow or when one of them does not
            authorise the other.
        """
        if flow_key is None:
            flow_key = flow_name

        for name in (source, target):
            if name not in self.comp:
                raise KeyError(name)

        if self.is_connected_to(source, target, flow_name):
            return None

        if check_authorization:
            source_flow = self._flows(source, inputs=False)[flow_key]
            if not self.check_comp_attributes(
                target, self._authorised(source_flow)
            ):
                return None
            target_flow = self._flows(target, inputs=True)[flow_key]
            if not self.check_comp_attributes(
                source, self._authorised(target_flow)
            ):
                return None

        self.connect(
            source, f"{flow_name}{out_suffix}", target, f"{flow_name}{in_suffix}"
        )
        return {"source": source, "flow": flow_name, "target": target}

    @staticmethod
    def _authorised(flow):
        """The authorisations a flow declares; every component when it says none."""
        authorised = flow.get("component_authorized")
        if authorised is None:
            return [{"class_name_bkd": ".*"}]
        return authorised

    def connect_trigger(self, source, target, flow_name, logger=None):
        """Connect an output flow to the trigger of an output of another component."""
        self.connect_flow(
            source=source,
            target=target,
            flow_name=flow_name,
            out_suffix=OUT_SUFFIX,
            in_suffix="_trigger_in",
            check_authorization=False,
        )

    def auto_connect(self, source, target, available_connect=False, logger=None):
        """Connect every component matching ``source`` to every one matching ``target``."""
        created = []
        for source_name in [name for name in self.comp if re.search(f"^({source})$", name)]:
            for target_name in list(self.comp):
                if source_name == target_name:
                    continue
                if not re.search(f"^({source})({target})$", source_name + target_name):
                    continue
                created.extend(
                    self.auto_connect_flows(
                        source=source_name,
                        target=target_name,
                        available_connect=available_connect,
                    )
                )
        return created

    def auto_connect_flows(self, source, target, available_connect=False, logger=None):
        """Connect the flows two components share, output to input."""
        suffix = "_available" if available_connect else ""
        created = []
        flows_in = self._flows(target, inputs=True)
        for flow_out in self._flows(source, inputs=False):
            if flow_out not in flows_in:
                continue
            connection = self.connect_flow(
                source=source,
                target=target,
                flow_name=f"{flow_out}{suffix}",
                flow_key=flow_out,
            )
            if connection is not None:
                created.append(connection)
        return created

    # ------------------------------------------------------------------
    # Logic components
    # ------------------------------------------------------------------

    def _inputs_from_specs(self, comp_flow_specs):
        if isinstance(comp_flow_specs, list):
            comp_flow_specs = {pattern: ".*" for pattern in comp_flow_specs}
        elif not isinstance(comp_flow_specs, dict):
            raise ValueError(
                f"Component/flow specification {type(comp_flow_specs)} not supported"
            )
        components, flows = [], []
        for comp_pattern, flow_pattern in comp_flow_specs.items():
            for name in [n for n in self.comp if re.search(f"^({comp_pattern})$", n)]:
                matched = [
                    flow
                    for flow in self._flows(name, inputs=False)
                    if re.search(f"^({flow_pattern})$", flow)
                ]
                if matched:
                    flows.extend(matched)
                    components.append(name)
        return list(set(components)), list(set(flows))

    def _add_logic(self, cls, name, comp_in_specs, on_available, params):
        components, flows_in = self._inputs_from_specs(comp_in_specs)
        metadata = params.pop("metadata", {})
        for comp_name in components:
            for key, value in (getattr(self.comp[comp_name], "metadata", None) or {}).items():
                metadata.setdefault(key, value)
        self.add_component(
            cls=cls,
            name=name,
            flows_in=flows_in,
            var_in_default=on_available,
            var_available_in_default=not on_available,
            metadata=metadata,
            **params,
        )
        for pattern in comp_in_specs:
            self.auto_connect(pattern, name, available_connect=on_available)

    def add_logic_or(self, name, comp_in_specs, on_available=False, **params):
        """Add a component whose outputs are the OR of the flows it is fed."""
        self._add_logic("LogicOr", name, comp_in_specs, on_available, params)

    def add_logic_and(self, name, comp_in_specs, on_available=False, **params):
        """Add a component whose outputs are the AND of the flows it is fed."""
        self._add_logic("LogicAnd", name, comp_in_specs, on_available, params)

    # ------------------------------------------------------------------
    # Indicators
    # ------------------------------------------------------------------

    def add_indicator_var(self, **indic_specs):
        """Ask for the indicator of one variable of one component.

        Returns
        -------
        list of dict
            The one indicator declared, as the document carries it.
        """
        return [self._declare_indicator("add_indicator_var", indic_specs)]

    def add_indicator_state(self, **indic_specs):
        """Ask for the indicator of one state of one component."""
        return [self._declare_indicator("add_indicator_state", indic_specs)]

    def _declare_indicator(self, door, indic_specs):
        """One indicator, named exactly.

        The live system reads ``component`` and the variable as PATTERNS and
        creates one indicator per variable they match, among the variables the
        engine holds. A declaration holds none, so it cannot say what a
        pattern matches: it takes a request that names exactly one component
        and one variable, and refuses any other by name rather than observe
        less than the engine would.
        """
        subject_key, kind = INDICATOR_DOORS[door]
        request = copy_declaration(indic_specs)
        stats = request.pop("stats", ["mean"])
        component = _exact_name(request.pop("component", ".*"), plain=True)
        subject = _exact_name(request.pop(subject_key, ".*"), plain=False)
        if component is None or subject is None:
            raise SystemSpecError(
                f"{door}(component={indic_specs.get('component', '.*')!r}, "
                f"{subject_key}={indic_specs.get(subject_key, '.*')!r}): a "
                "declaration names each indicator exactly, the component by "
                f"its name and the {subject_key} anchored as '^name$'. A "
                "pattern is resolved by an engine, against the variables it "
                "holds: write one request per indicator, or write the model on "
                f"the live system of the engine ({LIVE_SYSTEM})."
            )
        if component not in self.comp:
            raise SystemSpecError(
                f"{door}: the system holds no component {component!r} yet. A "
                "declaration observes a component it already carries"
            )
        base_name = request.pop("name", "")
        measure = request.get("measure", "")
        name = f"{base_name or component}_{subject}"
        if measure:
            name += f"_{measure}"
        if name in self._indicators:
            raise SystemSpecError(
                f"{door}: the system already declares an indicator {name!r}"
            )
        entry = {
            "kind": kind,
            "name": name,
            "label": name,
            "description": name,
            "component": component,
            subject_key: subject,
            "stats": list(stats),
        }
        for key, value in request.items():
            if key not in _INDICATOR_COMMON_KEYS:
                raise SystemSpecError(
                    f"indicator {name!r}: {key!r} is not something a "
                    "declaration carries on an indicator (known: "
                    f"{', '.join(_INDICATOR_COMMON_KEYS)})"
                )
            if value is not None:
                entry[key] = value
        self._indicators[name] = entry
        return dict(entry)

    def _declared_indicators(self):
        return [dict(self._indicators[name]) for name in sorted(self._indicators)]

    # ------------------------------------------------------------------
    # The document, and a run
    # ------------------------------------------------------------------

    def _declared_connections(self, components):
        entries = []
        for key in sorted(self._connections):
            entry = dict(self._connections[key])
            source_box, target_box = entry["source_box"], entry["target_box"]
            if source_box.endswith(OUT_SUFFIX):
                flow = source_box[: -len(OUT_SUFFIX)]
                if (
                    target_box == f"{flow}{IN_SUFFIX}"
                    and flow in self._flows(entry["source"], inputs=False)
                    and flow in self._flows(entry["target"], inputs=True)
                ):
                    entry["flow"] = flow
            entries.append(entry)
        return entries

    def declaration(self):
        """The document of this system, checked.

        Returns
        -------
        dict
            A system declaration (:func:`muscadet.declare.check_system_spec`),
            held in data alone.
        """
        components = {
            name: _as_document(comp.declaration(), f"$.components.{name}")
            for name, comp in self.comp.items()
        }
        document = _checked_document(
            {
                "version": SYSTEM_SPEC_VERSION,
                "name": self._name,
                "components": components,
                "connections": self._declared_connections(components),
                "indicators": self._declared_indicators(),
                GENERATED_INDICATORS: self.generated_indicators,
            },
            "$",
            SystemSpecError,
        )
        check_system_spec(document)
        return document

    def simulate(self, *args, engine=None, targets=None, **kwargs):
        """Batch run of this system on ``engine``, the reference engine by default."""
        from .engine import REFERENCE_ENGINE, simulate_declaration_on

        return simulate_declaration_on(
            engine or REFERENCE_ENGINE,
            self.declaration(),
            *args,
            targets=targets,
            **kwargs,
        )

    def isimu_start(self, *args, engine=None, targets=None, **kwargs):
        """Interactive session on this system, on ``engine``."""
        from .engine import REFERENCE_ENGINE, isimu_start_declaration_on

        return isimu_start_declaration_on(
            engine or REFERENCE_ENGINE,
            self.declaration(),
            *args,
            targets=targets,
            **kwargs,
        )

