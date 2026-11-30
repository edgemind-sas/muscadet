"""The seam an engine registers at, and the one place a run picks one.

muscadet is a modelling façade, and a façade that knows its engines is not one.
So this module holds no engine: every engine a document can be run on is
REGISTERED here, PyCATSHOO included. It used to be the exception -- muscadet's
own body, reached by functions of this module written for it alone
(``reference_run`` and its two wrappers) -- and it is now reached like any
other, through the translator that registers under :data:`REFERENCE_ENGINE`
(:mod:`muscadet.engines.pycatshoo`).

**Every engine reads the document, and that is what makes it the semantics.**
The chantier was deliberately asymmetric for a while (ADR
``SIMULATION_ENGINE/ADR-2026-09-08-muscadet-facade-portable-deux-moteurs``,
decision 7): RAICHU crossed the declaration while PyCATSHOO kept a construction
path of its own, so the reference engine was never at risk while the format was
being invented. Since the switch, a run on a live system emits its declaration
like any other (:meth:`muscadet.engines.pycatshoo.live_system.System.emit_run_declaration`) and is configured
from it, so what each engine received compares on a diff, without a campaign on
either side.

**Engines register; muscadet never imports them.** The registry below is filled
one of two ways, and both mean the same thing -- a third engine is added
without a line of muscadet changing:

- an engine package calls :func:`register_engine`, typically from its own
  ``__init__``;
- an engine advertises itself under the :data:`ENGINE_ENTRY_POINT_GROUP` entry
  point group of its distribution, and muscadet discovers it on first need.

The second route is what removes the last import from the CALLER too: a study
that names ``"raichu"`` does not have to import ``pyraichu`` first, so the
choice of engine really is a setting rather than a line of code. An engine
declares itself with::

    [project.entry-points."muscadet.engines"]
    raichu = "muscadet.engines.raichu.engine:register"

The temptation to ``import`` an engine here returns with every new one, and
each time it would make muscadet uninstallable without that engine.
``tests/test_engine_registry_001.py`` parses this package and fails on any
import beyond muscadet's declared dependencies, which is what stops it.

What an engine receives is the SYSTEM DECLARATION
-------------------------------------------------
Never the live system. An engine handed the live object would read PyCATSHOO
components back out of it, and the seam would quietly become "share the
reference engine's objects" instead of "share a document". The declaration is
:func:`muscadet.engines.pycatshoo.document.system_spec`, checked on the way out so a malformed
document is muscadet's fault at muscadet's door rather than an obscure failure
inside a third-party engine.

A LIVE system is the one place where the model and the engine's system are
the same object: until muscadet's classes stop being PyCATSHOO components, a
``muscadet.System`` IS a PyCATSHOO system, and running it on
:data:`REFERENCE_ENGINE` runs that very object, PyCATSHOO allowing one system
per process. It emits the same document all the same, and what it READS off it
is the run it was asked for: :meth:`muscadet.engines.pycatshoo.live_system.System.declare_run_targets`
resolves a target against the declaration, not against the components standing
next to it.

**A model no document describes does not run.** A model holding a live Python
object -- an ``allocation_fun``, a ``Profile`` whose factor is a function, a
``Transfer`` with no mapping form, a condition built on an engine variable --
is refused by the declaration, by field and by component, and that refusal
stops the run before any engine is reached
(:meth:`muscadet.engines.pycatshoo.live_system.System.emit_run_declaration`). Such a model used to run on a
live system all the same, on a path with no document: one engine then ran
something no other engine could be handed, and nothing compared the two.

Run parameters travel BESIDE the declaration, not inside it, because they are
the configuration of a run and not the description of a system: two systems
carrying the same declaration are the same system, whatever one intends to
compute on them.

The SEQUENCE TARGETS of a run, and why they are a parameter
------------------------------------------------------------
A target is a feared event a trajectory stops at: the run ends there, the
indicators latch at the first occurrence, and the sequence of transitions that
led to it is what a minimal-sequence campaign reads. Both engines have the
notion and neither could be told about it -- the declaration leaves targets out
on purpose, and a run carried no vocabulary for them -- so the study's feared
event reached nobody, and a campaign that stopped at nothing came back with an
empty answer on a run that exited cleanly.

:data:`RUN_TARGETS` is that vocabulary, and it is a parameter of the run rather
than a section of the document. The choice is not a preference, it is what the
same model being run twice makes of it: a study runs a free-cycling campaign
for its availability figures and a first-occurrence campaign for its sequences,
on ONE system. As a section of the document those two runs would carry two
different declarations, and the sentence this module opens on -- two systems
carrying the same declaration are the same system -- would stop being true of
the two runs of a single study. The reference engine says the same thing from
the other side: PyCATSHOO declares a target on the live system, with
``addTarget``, and never in a model file.

What travels is the NAME OF THE EVENT, which is how a study names it. The
translation into an engine's own shape -- an automaton and the state that ends
the trajectory -- belongs to the engine, which already resolves an event that
way for a state indicator. muscadet reads the names against the declaration
before the engine sees them (:func:`run_targets`), so a target naming nothing
is refused here, by name, rather than silently producing the empty answer the
vocabulary exists to prevent.
"""

import importlib.metadata
from typing import Any, Callable, Dict, Optional, Tuple

import pydantic

from .declare import check_system_spec, declared_events

#: The name PyCATSHOO is registered under, and the engine a LIVE system already
#: is: selecting it on a live ``muscadet.System``, or selecting nothing, runs
#: that system where it stands (:func:`is_reference_engine`). A DOCUMENT is run
#: on it like on any other engine, through the registry, which muscadet's own
#: translator fills (:mod:`muscadet.engines.pycatshoo`), through the same entry
#: point group a third-party engine uses.
REFERENCE_ENGINE = "pycatshoo"

#: Entry point group an engine distribution advertises itself under.
ENGINE_ENTRY_POINT_GROUP = "muscadet.engines"

#: Where muscadet's own translators live. An entry point resolving there is
#: loaded before any other advertised under the same name.
OWN_TRANSLATORS_PREFIX = "muscadet.engines."

#: The two run entry points of :class:`muscadet.System`, and the two attributes
#: an :class:`Engine` may carry. Named once so the dispatch below cannot invent
#: a third by typo.
RUN_BATCH = "simulate"
RUN_INTERACTIVE = "isimu_start"
RUN_KINDS = (RUN_BATCH, RUN_INTERACTIVE)

#: The one run parameter muscadet spells itself: the sequence targets of a run,
#: named by the name of the event each one is reached at. Everything else a run
#: carries is the engine's own vocabulary, travelling untouched; this one is
#: muscadet's, because the name it carries is a name of the DECLARATION and
#: muscadet is the only layer that can say whether the declaration holds it.
#:
#: **It is not what a mode's ``targets`` are, and the collision is worth
#: knowing**: in a component declaration, ``targets`` names the components a
#: failure mode acts upon (:data:`muscadet.declare.COMPONENT_REFERENCE_KEYS`).
#: Here it names the feared events a RUN stops at. The two never meet -- one is
#: a key of a component, the other a keyword of a run -- and the name is kept
#: because it is the one the study, ``cod3s.PycSystem.add_targets`` and the
#: engines all use. Renaming it here would leave muscadet the only layer
#: spelling it differently.
RUN_TARGETS = "targets"


class EngineError(ValueError):
    """Base for everything that can go wrong selecting or registering an engine."""


class UnknownEngineError(EngineError):
    """A run named an engine no one registered."""


class EngineAlreadyRegisteredError(EngineError):
    """The name is taken by another registration."""


class RunTargetError(EngineError):
    """A run declared a sequence target its system cannot offer.

    Raised before any engine is reached, and raised the same way on both run
    paths, because the failure it replaces is the expensive kind: a target
    naming nothing does not fail, it produces a campaign that stops at nothing,
    indicators that never latch and an empty list of sequences, on a run that
    ends cleanly. Wrong numbers that look right.
    """


class EngineRunnerMissingError(EngineError):
    """The engine is registered but carries no runner for this kind of run.

    A distinct error from :class:`UnknownEngineError` on purpose: an engine that
    runs batches but has no interactive session is a normal, declarable state,
    and reporting it as "unknown engine" would send the caller looking for an
    installation problem that does not exist.
    """


class Engine(pydantic.BaseModel):
    """What muscadet holds about one engine: a name, and how to run on it.

    Frozen, because a registry entry that could be mutated in place would let a
    caller repoint an engine under everyone else's feet, with no registration
    to point at afterwards.

    ``isimu_start`` is optional and ``simulate`` is not: an engine that cannot
    run a batch has nothing to offer a reliability study, while an engine
    without an interactive session is merely one a demonstration cannot use.
    """

    model_config = pydantic.ConfigDict(frozen=True)

    #: How the engine is named at a run. Free-form: muscadet does not keep a
    #: list of the engines that may exist, which is the whole point.
    name: str = pydantic.Field(..., min_length=1)

    #: ``(spec: dict, *args, **kwargs) -> Any`` -- run a batch from a system
    #: declaration. The return value is the engine's, handed back untouched.
    simulate: Callable[..., Any]

    #: ``(spec: dict, *args, **kwargs) -> Any`` -- open an interactive session
    #: from the same declaration, or ``None`` when the engine has none.
    isimu_start: Optional[Callable[..., Any]] = None

    #: Free text for a human reading :func:`registered_engines`.
    description: str = ""

    #: ``kind -> (system, spec) -> component`` -- how this engine builds, on
    #: one of its live systems, a component whose behaviour it owns. Keyed by
    #: the declaration kind (:data:`muscadet.declare.COMPONENT_KINDS`), an
    #: explicit table: a kind is never resolved by searching live classes.
    component_builders: Dict[str, Callable[..., Any]] = pydantic.Field(
        default_factory=dict
    )

    #: The component classes this engine defines beyond the ones muscadet
    #: lists, by name: what resolves the ``cls`` of a mode a modeller wrote a
    #: class for. None when the engine resolves none.
    component_classes: Optional[Callable[[], Dict[str, Any]]] = None

    #: ``(component spec) -> {muscadet's name: this engine's name}`` -- the
    #: variables of one declared component this engine spells otherwise than
    #: muscadet does. A variable absent from the answer carries muscadet's
    #: name. None when the engine renames nothing.
    variable_names: Optional[Callable[[dict], Dict[str, str]]] = None

    #: The name of the module this engine's translation is read from: what
    #: writes a declaration as the engine's own model, and the tables that
    #: name what the engine publishes. None when the engine exposes none.
    translator: Optional[str] = None

    def run(self, kind: str, spec: dict, *args, **kwargs) -> Any:
        """Hand ``spec`` to the runner for ``kind``, or say why there is none."""
        if kind not in RUN_KINDS:
            raise EngineError(f"unknown kind of run {kind!r}, known: {list(RUN_KINDS)}")
        runner = getattr(self, kind)
        if runner is None:
            raise EngineRunnerMissingError(
                f"engine {self.name!r} declares no {kind!r} runner; it was "
                f"registered with {sorted(k for k in RUN_KINDS if getattr(self, k))}"
            )
        return runner(spec, *args, **kwargs)


# ---------------------------------------------------------------------------
# The registry. Engines register into it; muscadet never imports one.
# ---------------------------------------------------------------------------

_ENGINES: Dict[str, Engine] = {}

#: Discovery is done once and remembered, because reading the installed
#: distributions on every ``simulate`` would pay a filesystem walk per run.
_DISCOVERED = False

#: What went wrong loading an advertised engine, kept rather than raised. One
#: broken third-party plugin is not allowed to make an unrelated engine
#: unusable -- but it is not swallowed either: the failure is reported in the
#: message of the next :class:`UnknownEngineError`, which is when it starts to
#: explain something.
_DISCOVERY_FAILURES: Dict[str, str] = {}


def register_engine(
    name: str,
    simulate: Callable[..., Any],
    isimu_start: Optional[Callable[..., Any]] = None,
    description: str = "",
    replace: bool = False,
    component_builders: Optional[Dict[str, Callable[..., Any]]] = None,
    component_classes: Optional[Callable[[], Dict[str, Any]]] = None,
    variable_names: Optional[Callable[[dict], Dict[str, str]]] = None,
    translator: Optional[str] = None,
) -> Engine:
    """Register an engine under ``name``, and return what was registered.

    Parameters
    ----------
    name : str
        How a run selects this engine.
    simulate : callable
        ``(spec, *args, **kwargs)`` -- runs a batch from a system declaration.
    isimu_start : callable, optional
        Same shape, for an interactive session.
    description : str, optional
        Free text, for a human listing what is installed.
    replace : bool, optional
        Registering twice under the same name is refused by default. Two
        packages claiming one name is a broken installation, and letting the
        last import win would make which engine ran depend on import order.
        Tests, and an engine deliberately re-registering itself, pass True.
    variable_names : callable, optional
        ``(component spec) -> {muscadet's name: the engine's name}``, for an
        engine that spells some variables of a component otherwise than
        muscadet does (:func:`engine_variable_names`).
    translator : str, optional
        The name of the module the engine's translation is read from
        (:func:`engine_translator`).

    Raises
    ------
    EngineAlreadyRegisteredError
        The name is taken by another registration.
    """
    name = str(name)
    if name in _ENGINES and not replace:
        raise EngineAlreadyRegisteredError(
            f"an engine is already registered as {name!r}; pass replace=True to "
            "take the name over deliberately"
        )
    engine = Engine(
        name=name,
        simulate=simulate,
        isimu_start=isimu_start,
        description=description,
        component_builders=dict(component_builders or {}),
        component_classes=component_classes,
        variable_names=variable_names,
        translator=translator,
    )
    _ENGINES[name] = engine
    return engine


def unregister_engine(name: str) -> None:
    """Drop a registration. Unknown names are ignored, so cleanup is idempotent."""
    _ENGINES.pop(str(name), None)


def reset_engines() -> None:
    """Empty the registry and forget discovery. For tests, and for tests only."""
    global _DISCOVERED
    _ENGINES.clear()
    _DISCOVERY_FAILURES.clear()
    _DISCOVERED = False


def is_reference_engine(name: Optional[str]) -> bool:
    """True when ``name`` selects the engine a live system already is.

    Naming :data:`REFERENCE_ENGINE`, or saying nothing. On a live
    ``muscadet.System`` that run happens on the system itself, without a
    registration; on a document it goes through the registry like any other.
    """
    return name is None or str(name) == REFERENCE_ENGINE


def registered_engines() -> Tuple[str, ...]:
    """Every engine a document can be run on, by name.

    Empty on a plain muscadet install, which is the intended state: muscadet
    describes systems, and an engine is a distribution installed beside it.
    """
    discover_engines()
    return tuple(sorted(_ENGINES))


def get_engine(name: str) -> Engine:
    """The engine registered as ``name``.

    Raises
    ------
    UnknownEngineError
        Nothing is registered under that name. The message lists what IS
        registered, and names any engine whose discovery hook failed, because
        "raichu is not registered" and "raichu is installed but broken" send a
        reader to two very different places.
    """
    name = str(name)
    discover_engines()
    engine = _ENGINES.get(name)
    if engine is None:
        known = sorted(_ENGINES) or ["<none>"]
        message = f"no engine registered as {name!r} (registered: {known})"
        if name in _DISCOVERY_FAILURES:
            message += f"; its discovery hook failed with {_DISCOVERY_FAILURES[name]}"
        elif _DISCOVERY_FAILURES:
            message += f"; discovery also failed for {sorted(_DISCOVERY_FAILURES)}"
        raise UnknownEngineError(message)
    return engine


class ComponentBuilderMissingError(EngineError):
    """The engine is registered, and builds no component of that kind."""


def component_builder(name: str, kind: str) -> Callable[..., Any]:
    """How engine ``name`` builds a component of declaration kind ``kind``.

    Raises
    ------
    UnknownEngineError
        No engine is registered under that name.
    ComponentBuilderMissingError
        The engine is registered and declares no builder for that kind.
    """
    engine = get_engine(name)
    builder = engine.component_builders.get(kind)
    if builder is None:
        raise ComponentBuilderMissingError(
            f"engine {engine.name!r} builds no component of kind {kind!r} "
            f"(it builds: {sorted(engine.component_builders) or ['<none>']})"
        )
    return builder


def discovery_failure(name: str) -> Optional[str]:
    """Why the discovery hook of engine ``name`` failed, or ``None``.

    ``None`` both for an engine that registered and for one no installed
    distribution advertises.
    """
    discover_engines()
    return _DISCOVERY_FAILURES.get(str(name))


def find_component_builder(name: str, kind: str) -> Optional[Callable[..., Any]]:
    """The builder of :func:`component_builder`, or ``None`` when there is none.

    For a caller that has something else to do when no engine is advertised
    under ``name``, or when that engine builds no component of that kind.

    Raises
    ------
    UnknownEngineError
        The engine is installed and its discovery hook failed. That is not
        "no engine": falling back to another class would hide the failure, so
        it is raised with its reason.
    """
    try:
        return component_builder(name, kind)
    except ComponentBuilderMissingError:
        return None
    except UnknownEngineError:
        if str(name) in _DISCOVERY_FAILURES:
            raise
        return None


def engine_component_classes() -> Optional[Dict[str, Any]]:
    """The component classes the registered engines define, by name.

    The live subclass tree of the reference engine, where it is installed,
    and the classes any other registered engine declares. ``None`` when
    there is neither: there is then nowhere to look a class up that muscadet
    does not list itself, which is the case on a machine where no engine is
    installed.
    """
    discover_engines()
    found: Optional[Dict[str, Any]] = None
    for engine in _ENGINES.values():
        if engine.component_classes is not None and engine.name != REFERENCE_ENGINE:
            found = {**(found or {}), **engine.component_classes()}
    own = _reference_component_classes()
    if own is not None:
        # Last, so that no other engine takes over a name of the reference
        # engine's tree.
        found = {**(found or {}), **own}
    return found


def engine_variable_names(name: str, component: dict) -> Dict[str, str]:
    """How engine ``name`` spells the variables of one declared component.

    A session is read in muscadet's vocabulary: a diagram, a table of
    variables and a suffix grammar name what muscadet names. An engine that
    creates a variable under another name says so here, so that whoever reads
    a session of that engine restates no naming rule of it.

    Parameters
    ----------
    name : str
        The engine, as a run selects it.
    component : dict
        One entry of the ``components`` of a system declaration.

    Returns
    -------
    dict
        ``{muscadet's name: the engine's name}`` for the variables the engine
        renames, empty when it renames none.

    Raises
    ------
    UnknownEngineError
        No engine is registered under that name.
    """
    engine = get_engine(name)
    if engine.variable_names is None:
        return {}
    return dict(engine.variable_names(component))


class TranslatorMissingError(EngineError):
    """The engine is registered, and exposes no translator."""


def engine_translator(name: str) -> Any:
    """The translator of engine ``name``, as the module it registered.

    For a caller that drives an engine itself and needs the engine's own
    model of a declaration, or the names the engine publishes its results
    under: it asks muscadet for the translator registered under the engine's
    name, and names no module. What the module publishes is the engine's own
    business, and differs from one engine to the next: muscadet hands it over
    and promises nothing of its contents.

    Raises
    ------
    UnknownEngineError
        No engine is registered under that name.
    TranslatorMissingError
        The engine is registered and exposes no translator.
    """
    engine = get_engine(name)
    if engine.translator is None:
        raise TranslatorMissingError(
            f"engine {engine.name!r} exposes no translator"
        )
    return importlib.import_module(engine.translator)


def _reference_component_classes() -> Optional[Dict[str, Any]]:
    """The live classes of the reference engine, or ``None`` where it is absent.

    Asked of muscadet's own translator, whatever the registry holds: a class
    a modeller wrote exists as soon as the engine is installed, whether or not
    its translator is registered at that moment (a caller unregistered it, a
    copy of muscadet carries no entry-point metadata).
    """
    try:
        translator = importlib.import_module("muscadet.engines.pycatshoo.engine")
        return translator.live_component_classes()
    except ImportError as error:
        if is_missing_engine(error):
            return None
        raise


class EngineNotAvailableError(ImportError):
    """A name that drives an engine was reached where the engine is not installed."""


#: The Python module whose absence means "PyCATSHOO is not installed".
_NATIVE_MODULE = "Pycatshoo"


def is_missing_engine(error: BaseException) -> bool:
    """Whether ``error`` reports that PyCATSHOO is NOT INSTALLED.

    Only the absence counts: a ``ModuleNotFoundError`` for the native module,
    reached directly or as the cause of the error a library raised in its
    place. An engine that is installed and fails to load is a broken install,
    and that error propagates.
    """
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, EngineNotAvailableError):
            return True
        if isinstance(error, ModuleNotFoundError) and error.name == _NATIVE_MODULE:
            return True
        error = error.__cause__
    return False


def discover_engines(force: bool = False) -> Tuple[str, ...]:
    """Load every engine advertised under :data:`ENGINE_ENTRY_POINT_GROUP`.

    The contract of one entry point: its NAME is the engine's name, and its
    value resolves to a zero-argument hook that registers it. muscadet then
    checks the name actually appeared rather than trusting the hook, because a
    hook that registers nothing else leaves a plugin silently absent -- the
    caller sees "no engine registered as raichu" on a machine where raichu is
    plainly installed.

    Called on first need by :func:`get_engine` and :func:`registered_engines`,
    and remembered. ``force`` re-runs it, which is what a test that installs a
    fake distribution needs.
    """
    global _DISCOVERED
    if _DISCOVERED and not force:
        return tuple(sorted(_ENGINES))
    _DISCOVERED = True
    _DISCOVERY_FAILURES.clear()
    # muscadet's own translators first: of two distributions advertising one
    # name, the one that ships with the formalism it translates is the one
    # that runs, whatever order the installed metadata is read in.
    advertised = sorted(
        _advertised_engines(),
        key=lambda entry: not str(entry.value).startswith(OWN_TRANSLATORS_PREFIX),
    )
    own_names = {
        entry.name
        for entry in advertised
        if str(entry.value).startswith(OWN_TRANSLATORS_PREFIX)
    }
    for entry in advertised:
        if entry.name in own_names and not str(entry.value).startswith(
            OWN_TRANSLATORS_PREFIX
        ):
            # A name muscadet translates itself is never handed to another
            # distribution, not even where its own translator failed to
            # register: the failure kept is the one that explains the absence.
            continue
        if entry.name in _ENGINES:
            # An engine that already registered itself, by import or by an
            # earlier pass. Its own registration wins over re-running a hook.
            continue
        try:
            hook = entry.load()
            hook()
            if entry.name not in _ENGINES:
                raise EngineError(
                    f"{entry.value!r} registered nothing under {entry.name!r}"
                )
        except Exception as err:  # noqa: BLE001 -- one plugin never hides another
            _DISCOVERY_FAILURES[entry.name] = f"{type(err).__name__}: {err}"
    return tuple(sorted(_ENGINES))


def _advertised_engines():
    """The entry points of the group, or nothing at all.

    Reading installed distributions is not something a modelling run should be
    able to die of: a broken metadata directory somewhere on the path would
    otherwise take down a muscadet that needs no engine to begin with.
    """
    try:
        return tuple(importlib.metadata.entry_points(group=ENGINE_ENTRY_POINT_GROUP))
    except Exception:  # noqa: BLE001 -- see docstring
        return ()


# ---------------------------------------------------------------------------
# Dispatch: what :class:`muscadet.System` calls once a run named an engine
# ---------------------------------------------------------------------------


def system_declaration(system) -> dict:
    """The document handed to an engine, checked before it leaves muscadet.

    The check costs nothing next to a simulation and moves a whole class of
    failure back to its cause: a declaration muscadet cannot read is refused
    here, by muscadet, rather than half-consumed by a third-party engine that
    then reports something about its own internals.
    """
    # Reading a live system is its engine translator's: resolved here, where
    # one is handed over, so that this module loads without any.
    from .declare import system_spec

    spec = system_spec(system)
    check_system_spec(spec)
    return spec


def run_target_names(targets) -> Tuple[str, ...]:
    """The names a run declares as its sequence targets, read on their own.

    The vocabulary and nothing else: what a target IS here is the name of an
    event, so this says only that a list of names was given and returns it
    without repetitions, in the order it was written. Confronting those names
    with a system is :func:`run_targets` on the seam, and the reference path's
    own business on the direct path -- the two resolve against different
    things, a document and a live system, and this is what they share.

    ``None`` is "this run declares no target", and so is an empty list: a run
    with no target is a free-cycling one, which is the ordinary case and not
    something to refuse.

    A single string is refused rather than accepted as one name. It is
    iterable, so taking it would read one target per letter: the study whose
    single feared event is ``PANNE_OND`` would run against targets named
    ``P``, ``A``, ``N``..., none of which exists, and be refused for a list of
    reasons that never mentions the one mistake made.

    Parameters
    ----------
    targets : sequence of str, or None
        The event names this run stops at.

    Returns
    -------
    tuple of str

    Raises
    ------
    RunTargetError
        When what was given is not a list of names.
    """
    if targets is None:
        return ()

    if isinstance(targets, str):
        raise RunTargetError(
            f"{RUN_TARGETS}={targets!r} is one string where a run declares a "
            f"LIST of event names: pass [{targets!r}], a bare name being read "
            f"one target per letter"
        )

    if not isinstance(targets, (list, tuple)):
        raise RunTargetError(
            f"{RUN_TARGETS} is the list of events a run stops at, got "
            f"{type(targets).__name__}"
        )

    names: list = []

    for entry in targets:
        if not isinstance(entry, str) or not entry:
            raise RunTargetError(
                f"{RUN_TARGETS} names each target by the name of its event, "
                f"got {entry!r}"
            )
        if entry not in names:
            names.append(entry)

    return tuple(names)


def check_run_targets(names, events, components) -> Tuple[str, ...]:
    """Every name designates an event, or the first one that does not is refused.

    The half of :data:`RUN_TARGETS` that both run paths share, and the reason
    it takes the events rather than going to look for them: the two paths look
    them up in two different places -- the declaration on the seam, the live
    system on the direct PyCATSHOO path -- and a modeller moving a study from
    one engine to the other must not be told two different stories about the
    same typo.

    A name that is a component of something else gets a different sentence from
    a name nobody declared. The two mistakes are one keystroke apart and a
    world apart to repair: one is a misspelling, the other is a target set on a
    block rather than on the event that observes it.

    Parameters
    ----------
    names : sequence of str
        Already read as a vocabulary by :func:`run_target_names`.
    events : sequence of str
        Every event this system offers, in the order worth showing.
    components : container of str
        Every component of the system, events included. Only membership is
        read, so a mapping, a set or a list all serve.

    Returns
    -------
    tuple of str

    Raises
    ------
    RunTargetError
        On the first name that designates no event.
    """
    events = tuple(events)
    known = list(events) or ["<none>"]

    for name in names:
        if name in events:
            continue
        if name in components:
            raise RunTargetError(
                f"{name!r} is a component of this system but not an event, and "
                f"a sequence target is reached at an event's occurrence. The "
                f"events this system declares are {known}"
            )
        raise RunTargetError(
            f"{name!r} is not a component of this system, so a run stopping at "
            f"it would stop at nothing. The events this system declares are "
            f"{known}"
        )

    return tuple(names)


def run_targets(spec, targets) -> Tuple[str, ...]:
    """The sequence targets of a run, read against the declaration they name.

    The seam's half of :data:`RUN_TARGETS`: the names are checked to designate
    events of the very document about to be handed over, so an engine receives
    targets it can resolve or the run does not start. What the engine is then
    left to do is the translation into its own shape -- the automaton and the
    state that ends a trajectory -- which is a thing only it can spell.

    Parameters
    ----------
    spec : dict
        The system declaration the run is about to be given.
    targets : sequence of str, or None
        The event names this run stops at.

    Returns
    -------
    tuple of str

    Raises
    ------
    RunTargetError
        When a name is not a list entry, or designates no event of ``spec``.
    """
    names = run_target_names(targets)

    if not names:
        return ()

    return check_run_targets(
        names,
        declared_events(spec),
        spec.get("components") or {} if isinstance(spec, dict) else {},
    )


def run_declaration_on(
    kind: str, name: str, declaration: dict, *args, targets=None, **kwargs
) -> Any:
    """Run a system DECLARATION on the engine ``name``, with no system anywhere.

    The seam itself, for a caller that already holds the document -- a run
    package declared from data (:mod:`muscadet.package_declaration`), a
    document read from a file. No system is read back, so no engine is needed
    to reach another one.

    ``targets`` is :data:`RUN_TARGETS`, the one run parameter muscadet spells
    itself: the events this run stops at, checked against the declaration and
    handed to the engine as a keyword of the run, beside the document.

    A run declaring none is given none -- the keyword is not passed at all
    rather than passed empty -- so an engine that knows nothing of targets
    keeps running every campaign that does not ask for one, and only a caller
    who really asks for a target meets an engine that cannot serve it.
    """
    engine = get_engine(name)
    declared = run_targets(declaration, targets)
    if declared:
        kwargs[RUN_TARGETS] = declared
    return engine.run(kind, declaration, *args, **kwargs)


def simulate_declaration_on(name: str, declaration: dict, *args, **kwargs) -> Any:
    """Batch run of a declaration on the registered engine ``name``."""
    return run_declaration_on(RUN_BATCH, name, declaration, *args, **kwargs)


def isimu_start_declaration_on(name: str, declaration: dict, *args, **kwargs) -> Any:
    """Interactive session for a declaration on the registered engine ``name``."""
    return run_declaration_on(RUN_INTERACTIVE, name, declaration, *args, **kwargs)


def run_on_engine(kind: str, name: str, system, *args, targets=None, **kwargs) -> Any:
    """Read ``system`` back as a declaration and run it on the engine ``name``.

    :func:`run_declaration_on` with the document read off a live system. The
    engine is resolved first, so an unknown name is refused before the system
    is read.
    """
    get_engine(name)
    return run_declaration_on(
        kind, name, system_declaration(system), *args, targets=targets, **kwargs
    )


def simulate_on(name: str, system, *args, **kwargs) -> Any:
    """Batch run of ``system`` on the registered engine ``name``."""
    return run_on_engine(RUN_BATCH, name, system, *args, **kwargs)


def isimu_start_on(name: str, system, *args, **kwargs) -> Any:
    """Interactive session for ``system`` on the registered engine ``name``."""
    return run_on_engine(RUN_INTERACTIVE, name, system, *args, **kwargs)
