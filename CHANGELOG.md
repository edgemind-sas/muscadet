# Changelog

Releases before 5.0.0 are recorded in the git tags (`git tag`, `0.6.x` through
`4.4.0`) and in the commit history; this file starts here rather than
reconstructing them.

## 6.21.1 (2026-12-02)

Two readings of a declaration (`muscadet.System.declaration()`) on which the
RAICHU translator parted from the reference. The read-back of a live system
wrote every key and every guard as mappings, so neither showed before 6.13.0
made `muscadet.System` a declaration.

- A capacity that leaves `transmits` out has a through-path on RAICHU too.
  The reference reads the absent key as `True`; the translator read `False`,
  the default of its authoring method. Measured on a ventilated room (90 of
  air, fed at 50, extracted at 50 as a mixture): 290 of air at t = 4 where
  the reference and the closed form give 94.64. The default is supplied by
  the declaration reader (`muscadet.engines.raichu.declare`). `add_capacity`
  of the authoring layer and a plugin section keep `False`.
- `transmits` is the one capacity key the two translators defaulted apart;
  the others are held equal by a test reading the reference model.
- A rule guard written as a string is read by muscadet's guard grammar
  (`muscadet.rules.parse_guard_expression`): `NAME`, `not NAME`, `!NAME` and
  `NAME <op> NUMBER`, joined by `and`, alone or as an entry of a list. The
  translator read a bare name alone and refused `SourceContinuous(control=
  ...)`, whose idle rule is `cond="not fill"`, hence every controlled source
  of the standard continuous library declared on `muscadet.System`.
- Both declarations run on both engines in
  `tests/engines_raichu/test_declaration_route_defaults.py`.

## 6.21.0 (2026-12-01)

- A failure mode may be drawn from a normal law truncated to an interval:
  `occ_law` and `not_occ_law` of an `ObjMode2S` take
  `{"cls": "normal", "mu": m, "sigma": s, "low": a, "high": b}`, the law a
  temporised output takes since 6.20.0. The delay follows the normal
  `(mu, sigma)` conditioned on `[low, high]`, renormalised on the interval.
  `low` is 0 when absent, `high` is no bound when absent. Four parameters
  per common-cause order, `None` on `mu` and `sigma` marking an inactive
  order.
- Embeds cod3s 1.31.1, which carries the law (`ModeLawNormal`) and its four
  parameter variables per order (`occ_mu`, `occ_sigma`, `occ_low`,
  `occ_high`).
- A declaration read back from such a mode is a document: an absent upper
  bound is `None` in the law and in the parameter vector, never `Infinity`.
- The RAICHU translator reads the law, by the plugin and by the library
  route, and accepts both spellings of its parameter names (`occ_mu` ...
  as the engine names them, `ttf_mu` ... `ttr_high` after the law).
- Both engines are held to the closed form of the truncated normal and to
  each other on one declaration (`tests/test_mode_normal_law_001.py`).
- The façades `ObjFMExp`, `ObjFMDelay` and `ObjFMInst` carry their own law
  and are unchanged.

## 6.20.0 (2026-12-01)

- A temporised output may wait on a normal law truncated to an interval:
  `occ_enable_flow` (or `occ_disable_flow`) takes
  `{"cls": "normal", "mu": m, "sigma": s, "low": a, "high": b}`. The wait
  follows the normal `(mu, sigma)` conditioned on `[low, high]`: the
  truncation renormalises the density on the interval and puts no
  probability on a bound. `low` is 0 when absent, `high` is no bound when
  absent. Refused where declared: `sigma <= 0`, a negative `low`, an empty
  interval, an interval the law gives no probability to.
- On PyCATSHOO the law is cod3s 1.30.0's `NormalOccDistribution`, which this
  release embeds: the engine's own normal law type, absent from version
  1.3.8.0, is bounded by simulation dates in the distributed 1.4.1.0, so
  cod3s derives a law that draws a delay, as it does for the uniform law. On RAICHU it is the engine's own `normal`
  transition (0.143.0 and later).
- The RAICHU translator reads the law under both spellings (`normal`,
  `NormalOccDistribution`), builds it from the authoring call
  (`enable_law={"distrib": "normal", ...}`) and converts it to the native
  library.
- The native library is `1.1.0`: `bool_flow_out_tempo` takes two more laws,
  `normal` (bounded by `*_low` and `*_high`) and `normal_open` (bounded
  below only), with `enable_mu`, `enable_sigma`, `disable_mu` and
  `disable_sigma`. A document written against `1.0.0` expands unchanged.
- Both engines are held to the closed form of the truncated normal and to
  each other on one declaration (`tests/test_tempo_normal_law_001.py`).
- Failure modes do not take the law: a mode's `occ_law` keeps `exp`,
  `delay`, `inst` and `uniform`.

## 6.19.1 (2026-12-01)

- Embeds cod3s 1.29.1 and nothing else. On PyCATSHOO, an indicator that
  names its component exactly (`^name$`) finds it by name: the pattern is no
  longer tested on every component of the system. A study with one indicator
  per component of a large model builds faster (2 000 indicators on 2 000
  components: 3.8 s of build CPU before, 1.7 s after). No change of result.

## 6.19.0 (2026-11-30)

- The native RAICHU library of the flow components is muscadet's own.
  RAICHU 0.149.0 ships one library, `std`, and reserves no other name: the
  library `muscadet` (boolean and continuous flows, logic gates, volumes,
  rule sets) left the engine, and so did the 23 names `std` forwarded to it.
  A document that imports `muscadet` is expanded with the library supplied
  beside it: `muscadet.engines.raichu.native_library.native_library()`.
- `Conversion.libraries` lists the documents an expansion of a converted
  system takes (the converted types, and the native library when they import
  it). `Conversion.load()` supplies them.
- The library carries a version of its own (`1.0.0`, `library_version()`),
  which moves when `muscadet_library.json` does and not with muscadet's
  releases. `native_library()` no longer takes a version to stamp. A table of
  digests in the suite refuses a change of the file that leaves its version.
- The fragments `continuous_flow_out`, `continuous_flow_in` and `volume_flow`
  declare the magnitude they write for "unbounded" (`unbounded_rate`, 1e30),
  which the engine used to attach to their names. A system applying one
  carries it, as before.
- The translator registered under `raichu` publishes the library where an
  application asks for it (`muscadet.engine.engine_translator("raichu")`):
  `NATIVE_LIBRARY_NAME`, `native_library()`, `native_library_version()`.
- `ENGINE_RELEASE` is `0.149.0`, with the dev `pyraichu` pin.
- The tests of the library that RAICHU's suite held are here (33 tests under
  `tests/engines_raichu/test_native_library_*_001.py`: boolean flows, gates
  and tempo, continuous stores, pooled volumes, torn rings, the unbounded
  magnitude), and so is its reference: "The native library" in the manual.
## 6.18.1 (2026-11-30)

- PyCATSHOO: the inputs a component is the sink of (`sink_input_flows`) are
  computed once per component instead of twice per equation evaluation. Since
  6.1.0 both sweeps rebuilt that list on every evaluation of every component
  carrying a continuous flow, whether or not it had a pure consumer's input.
  The list reads the declared rule sets, transfer pairs and mixture groups
  only, so it is kept once the flows are frozen and dropped by each of those
  three declarations. No result changes. Measured on a 200-history
  continuous-flow study, CPU of the launcher: 16.1 s on 6.0.15, 18.1 s on
  6.18.0.

## 6.18.0 (2026-11-30)

- The RAICHU translator is muscadet's own. RAICHU 0.148.0 no longer ships a
  translator: `pyraichu.muscadet`, `pyraichu.mode_objects` and
  `pyraichu.plugins.controller` are gone from the wheel, and muscadet no
  longer reads any of them. The two modules the translator still took from
  the wheel now live beside it (`muscadet.engines.raichu.mode_objects`,
  `muscadet.engines.raichu.controller`). The translator reads the engine
  through `pyraichu`'s public surface only.
- `muscadet.engines.raichu.engine.ENGINE_RELEASE` (`0.148.0`) names the
  release of the engine the translator is written for. It replaces
  `PORTED_RELEASE`. `translator_for_the_installed_engine` is removed: there
  is one translator, and it is the one registered.
- The tests of the translator that RAICHU's suite still held are here
  (failure modes across behaviours, on-demand modes, transition kinds, the
  plugin's guardrails, the pooled, ring and mixture benches of the native
  library): 12 files under `tests/engines_raichu/`.
- The translator's documentation moved with it: "Running on RAICHU" in the
  manual (running a model, the authoring layer and its plugin, converting a
  declaration to a RAICHU library, COD3S-platform studies). Its code blocks
  are executed by the suite.
- `tools/port_raichu_translator.py` is removed: nothing is ported any more.
- Embeds cod3s 1.29.0, which drops `to_bkd_raichu`, a second build target
  that named a class of the former `pyraichu.muscadet`.

## 6.17.0 (2026-11-30)

- Embeds cod3s 1.28.0. The study a run package carries is read through a
  schema that checks its version: `apply_study` and `package_declaration`
  refuse a study of a format major the base does not read, by a message
  naming the version, before any section is read. Majors 1 and 2 are read, so
  a study written before this release is unchanged.
- Study format 2.0.0: `hooks` (lists of scripts to run around a simulation)
  left the format. Nothing ran them. A study that still carries the field is
  refused by its name.
- No behaviour of a model changes.

## 6.16.0 (2026-11-30)

- The RAICHU translator muscadet carries is the one RAICHU released in
  0.147.1 (it was 0.140.0), and the native library of the flow components is
  that release's. With `pyraichu` 0.147.1 installed, muscadet's translator is
  the one that runs; with another release that ships a translator, the
  wheel's keeps the run, as before. What the engine changed between the two
  releases comes with it: a pure consumer fed by several suppliers receives
  what it asks and returns the surplus, as muscadet does on PyCATSHOO since
  6.1.0; a timed transition can be guarded on a continuous state; a truncated
  normal law; an exponential law of rate 0 never fires; state indicators read
  by exploration. A model the translator writes spells a transition fired on
  a crossing `"distrib": "boundary"` (it was `"watched"`) and lists
  `propagations` (it was `sensitive_functions`); an interactive session
  reports the kind `"boundary"`. RAICHU still reads the former spellings.
- The translator is now the package RAICHU split it into since 0.145.2: the
  five public modules keep their names, their private modules
  (`_flow_*`, `_system_*`, `_graph`, `_records`, `_expr`, `_vocabulary`) sit
  beside them. `tools/port_raichu_translator.py` copies whatever modules the
  release holds and removes the ones it no longer has.

## 6.15.0 (2026-11-29)

- muscadet carries the RAICHU translator, under `muscadet/engines/raichu/`,
  and advertises it itself under the name `raichu`. It writes a model declared
  in muscadet as a native RAICHU model; the engine stays RAICHU's, reached
  through `pyraichu`, which muscadet does not depend on. The code is the one
  RAICHU released as `pyraichu.muscadet` in 0.140.0, with its module paths
  rewritten: `pyraichu.muscadet` becomes `muscadet.engines.raichu.model`, and
  `pyraichu.muscadet.declare`, `.engine`, `.plugin` and `.convert` keep their
  names under `muscadet.engines.raichu`. Its registration also says how the
  engine spells its variables and which module translates. A run on
  `engine="raichu"` is unchanged.
- With `pyraichu` 0.140.0 installed, muscadet's translator is the one that
  runs, although that wheel still ships its own. With another release that
  ships a translator, the wheel's keeps the run: a translator belongs to the
  release it was written for. Where `pyraichu` is not installed, asking for
  `raichu` is refused by name, and the refusal of any other unknown engine
  mentions that the discovery of `raichu` failed.
- muscadet carries the native RAICHU library of its flow components
  (`muscadet.engines.raichu.native_library.native_library`), the one RAICHU
  0.140.0 ships inside the engine under the name `muscadet`. The engine
  reserves that name and refuses a library that differs from its own, so
  this copy is kept identical to it and changes nothing to a run: it is where
  the library will be maintained once an engine stops shipping it.
- `muscadet.engine.engine_variable_names(name, component)`: the variables of
  a declared component an engine spells otherwise than muscadet does, as the
  engine declares them (`register_engine(..., variable_names=...)`). RAICHU
  declares the quantity a capacity holds, a controller's boolean output and
  the demand of a continuous flow.
- `muscadet.engine.engine_translator(name)`: the module an engine registered
  as its translator (`register_engine(..., translator=...)`), for a caller
  that drives the engine itself; `TranslatorMissingError` where the engine
  exposes none.
- `pytest --no-engine` also runs the tests of the RAICHU translator, which
  need no PyCATSHOO.

## 6.14.0 (2026-11-29)

- The body of muscadet imports the schemas and the results of cod3s
  (`cod3s.specs`, `cod3s.results`) and no other name of it. What runs a model
  on PyCATSHOO is named by the engine translators alone
  (`muscadet/engines/`), and a guard refuses any other reader. (Importing
  any part of cod3s still loads its execution layer where PyCATSHOO is
  installed: that is cod3s's own package root.)
- `Rule`, `RuleOperand` and `RuleSet` are written on the declarative base
  cod3s serves among its schemas (`cod3s.specs.ObjCOD3S`, cod3s 1.27.0). It
  is the class they were written on: nothing changes for a rule.
- A mode class muscadet does not list (a class a modeller wrote) is resolved
  through `muscadet.engine.engine_component_classes`: the live subclass tree
  of PyCATSHOO, asked of muscadet's own translator wherever the engine is
  installed, then the classes any other registered engine declares
  (`register_engine(..., component_classes=...)`). Such a class is found as
  before where the engine is installed, and refused by name where it is not.
- `muscadet.engine.EngineNotAvailableError` and `is_missing_engine` are
  muscadet's own. An engine-bound name of muscadet reached without PyCATSHOO
  raises that error; it is an `ImportError` naming PyCATSHOO, as before, and
  no longer the class of the same name cod3s defines.
- cod3s is pinned to 1.27.0.

## 6.13.0 (2026-11-29)

- `muscadet.System` is now a declaration (`muscadet.system`), and loads
  without an engine. It records the components, the connections and the
  indicators of a model through the calls a model always made
  (`add_component`, `connect`, `connect_flow`, `connect_trigger`,
  `auto_connect`, `add_logic_or`, `add_logic_and`, `add_indicator_var`,
  `add_indicator_state`), writes the document every engine reads
  (`System.declaration()`), and runs it on the engine it names
  (`simulate`, `isimu_start`, with `engine=`). A model is written, and
  handed to RAICHU, on a machine where PyCATSHOO is absent.
- The live system of PyCATSHOO is `muscadet.engines.pycatshoo.System`
  (`muscadet.engines.pycatshoo.live_system`), unchanged. **A model that reads
  the engine state is written on it**: stepping a session by hand, reading a
  variable (`system.comp["X"].flows_out["f"].var_fed.value()`), `deleteSys`,
  `currentTime`, a component whose class derives from a live class. On
  `muscadet.System`, what belongs to the engine system (`currentTime`,
  `deleteSys`, `indicators`, a session) and a class the engine defines are
  refused by name, naming the live class; `system.comp["X"]` is the
  declaration of the component, which holds no variable.
- The same calls declare the same components and the same connections on
  both. The systems the suite writes through these calls were rebuilt from
  the document of the declaration and read back as the same document as the
  live system (the count is in the pull request). Two things differ, both on
  the side of saying so:
  - an indicator is declared by its exact name (below);
  - what the engine refuses when it BUILDS (a continuous flow wired to a
    discrete one, a measurement link reading a constituent nobody publishes,
    a cycle of rates) is refused when the declaration is run, not when the
    call is made.
- A connection a document carries is drawn without asking the two flows
  whether they authorise each other: the authorisations are read when the
  model is written, against the classes it is written with. Before, a
  document rebuilt a connection only if the plain components the engine had
  built still authorised it, so an authorisation naming a class of the model
  silently lost its connection.
- On a declaration, `add_indicator_var` and `add_indicator_state` name one
  indicator exactly: the component by its name, the variable or the state
  anchored as `"^name$"`. A pattern is refused by name. The live system reads
  both as patterns and creates one indicator per variable the engine holds
  that they match; a declaration holds no variable, and would observe fewer
  of them without a word. The two methods return the list of what they
  declared. An indicator naming a variable the engine does not hold is
  refused when the engine builds the system.
- A second mode of a name, and a second wire between the same two boxes, are
  refused as the engine refuses them. A mode whose keywords its document
  cannot carry is refused where it is added.
- `build_system(document, system=...)` fills a live system of the engine, and
  refuses a declaration by name instead of filling it.
- A mode added by its keywords (`cls="ObjMode2S"`, `"ObjEvent"`,
  `"ObjFMExp"`...) is written as its document: named as the engine names it
  (`<target>__<mode>`), its parameters one per order, the wire aliases
  `fm_name` and `failure_cond` of a two-state mode read as `mode_name` and
  `occ_cond`.
- `muscadet.ObjCtrl` takes `add_control_in` and `add_control_out` after it is
  built, as the live controller does.
- An object of muscadet handed to a declaration (a profile, a conduction
  law) is written in the document as its class and parameters.
- The importer of platform exports (`system_from_export`) and the shipped
  examples build a live system, as before, and name it from the translator.
- `muscadet.system` no longer resolves to the module of the live system: it
  is the module of the declaration.

## 6.12.0 (2026-11-28)

- The live system lives in the PyCATSHOO translator, with what reads it:
  `muscadet.engines.pycatshoo.live_system` (the class `System`), `.ordering`
  (the equation order and its cycle refusals), `.initial_state`,
  `.mode_signals`, `.rule_mode` (`RuleMode`) and `.variables`
  (`get_pyc_type`). The modules `muscadet.system`, `muscadet.ordering`,
  `muscadet.initial_state` and `muscadet.mode_signals` are gone.
- A model does not change. `muscadet.System` is the same class, and so is
  every name exported at the package root (`muscadet.ContinuousFlowCycleError`,
  `muscadet.InitialFixpointError`, `muscadet.ModelChangedAfterPrerunError`,
  ...). `muscadet.ordering`, `muscadet.system`, `muscadet.initial_state` and
  `muscadet.mode_signals` still resolve as attributes of the package.
- An import written on the path of a module that moved changes:
  `from muscadet.ordering import X` becomes
  `from muscadet.engines.pycatshoo.ordering import X`, and likewise for
  `muscadet.system` (now `live_system`), `muscadet.initial_state`,
  `muscadet.mode_signals`, `muscadet.rules.RuleMode` (now `rule_mode`) and
  `muscadet.common.get_pyc_type` (now `variables`).
- `muscadet.declare` keeps the document and every check of it. What reads a
  live component or system back into a document, and what builds one from a
  document (`system_spec`, `component_spec`, `build_system`,
  `build_component` and the per-kind readers and builders), lives in
  `muscadet.engines.pycatshoo.document`. The public names stay reachable from
  `muscadet.declare` and from the package root, resolved on demand; the
  private helpers of these functions moved with them. A function replaced on
  `muscadet.declare` (a test patching `declare.build_component`) is no longer
  the one `build_system` calls: it is replaced on the translator module.
- No module of the body of muscadet imports an engine or a translator when
  it is loaded. Where PyCATSHOO is present the package root binds its
  execution layer at import, as before; where it is absent, importing
  muscadet loads the registration of its translator and nothing else. Five
  modules still reach a translator where a name is asked for (the root,
  `declare`, `engine`, the platform importer, and the conduction law of
  `kb.continuous`), named in a guard that refuses any other.
- Where PyCATSHOO is absent, `muscadet.build_system`, `system_spec`,
  `component_spec`, `build_component` and `InitialFixpointError` resolve on
  demand and are no longer listed by `dir(muscadet)`.
- `muscadet.kb.continuous` loads where PyCATSHOO is absent, and its classes
  write their document there. The allocation keys it forwards are written in
  the library, held equal to the fields of the live continuous output by a
  test of the translator. An exchange declared by its conduction triple still
  builds a transfer object of the translator.
- `muscadet.declared_classes` holds the lookup of a declaration class by the
  name a model writes (`declared_component_class`), which the live system
  carried.
- The systems the suite declares read back as the same document as on 6.11.0.

## 6.11.0 (2026-11-28)

- `muscadet.ObjFlow` is now a declaration (`muscadet.obj`), and loads without
  an engine. A class of a model derives it and writes its flows in
  `add_flows` exactly as before: `system.add_component(cls="ItsName")` writes
  the document of the class and has the engine build a plain component. The
  shipped libraries (`muscadet.kb`, `LogicOr`, `LogicAnd`) are declarations
  too, and the discrete ones import where PyCATSHOO is absent.
- The live flow component lives in the PyCATSHOO translator, with what it is
  made of: `muscadet.engines.pycatshoo.flow_component` (the class),
  `.flow`, `.flow_continuous`, `.capacity`, `.mixture`, `.transfer`,
  `.evaluation`, `.capability` and `.derating`. The modules `muscadet.obj`
  (as a live class), `muscadet.flow`, `muscadet.flow_continuous`,
  `muscadet.capacity`, `muscadet.mixture`, `muscadet.transfer`,
  `muscadet.evaluation`, `muscadet.capability` and `muscadet.derating` are
  gone. The names exported at the package root (`muscadet.FlowIn`,
  `muscadet.Capacity`, ...) are unchanged.
- A model does not change, and neither does what it declares: the 634 systems
  the suite declares read back as the same document as on 6.10.0. A component
  built from a class of the model answers to that class: it reads back under
  its name, and a connection authorisation naming the class matches it.
- A class that changes how a component behaves (an equation method of its
  own, an override of the evaluation, a variable it creates) derives from
  `muscadet.engines.pycatshoo.flow_component.ObjFlow`. Written on
  `muscadet.ObjFlow`, it is refused where it is defined (`TypeError`, naming
  the member) when the member is one of the live class, and by name
  (`AttributeError`) when it reads the live component while declaring.
- A component a class refuses while it declares no longer leaves an empty
  component of that name in the system. A refusal the engine meets while it
  builds still leaves what it had built, as before.
- A class of a model is built as it was when it was live: a keyword door
  (`add_flow_out`, `add_flow_continuous_out`, ...) hands its arguments over
  as the class gave them, shared objects included, and what a class declares
  once its flows are set is built in the order the class wrote it.
- A class that hands the component one of its own methods (an allocation
  function, a profile built on a method) is refused, naming the argument: the
  engine builds another object. It derives from the live class.
- `system.add_component(cls="ADeclarationClass", partial_init=True)` is
  refused by name. A two-step build is written on a plain component
  (`cls="ObjFlow"`) or on a class derived from the live one.
- A document naming a class of the library under `cls`, with its `params`, is
  expanded onto `ObjFlow` before the engine sees it.
- A name muscadet translates itself is never handed to another distribution
  advertising it, not even where muscadet's own translator failed to
  register.
- The 6.10.0 entry said that importing muscadet loads no engine. It loads
  none where PyCATSHOO is absent, and its execution layer where it is
  present, as before.

## 6.10.0 (2026-11-28)

- The PyCATSHOO translator lives in muscadet, as `muscadet.engines.pycatshoo`.
  It is what the separate `cod3s-pycatshoo` distribution carried up to its
  0.3.0: the engine registered as `pycatshoo`, the run of a declaration as a
  campaign, a study or an interactive session, and the live gate and
  controller. Moved without a change of behaviour: same names, same documents,
  same results.
- muscadet advertises that translator itself, under the `muscadet.engines`
  entry point group a third-party engine uses. It registers where the
  PyCATSHOO library can be loaded and says why where it cannot. Importing
  muscadet still loads no engine.
- `cod3s-pycatshoo` is no longer needed and is no longer a development
  dependency. An environment that still holds it keeps working: of two
  distributions advertising one engine name, muscadet's own translator is
  the one loaded. Uninstall it.
- A class that changes how a controller behaves derives from
  `muscadet.engines.pycatshoo.controller.ObjCtrl` (it was
  `cod3s_pycatshoo.controller.ObjCtrl`).
- The translator's tests come with it (`tests/engines_pycatshoo/`).

## 6.9.0 (2026-11-28)

- muscadet no longer carries a class that runs a controller.
  `muscadet.obj_ctrl.ObjCtrl`, `CtrlSignalOut` and `CtrlServiceIn` are
  removed: a controller is declared by muscadet and built by the engine,
  through the builder the `pycatshoo` engine registers for the `controller`
  kind ([`cod3s-pycatshoo`](https://github.com/edgemind-sas/cod3s-pycatshoo)
  0.3.0 or later). A model does not change: `system.add_component(cls="ObjCtrl",
  ...)`, a platform export and a system declaration build the same controller,
  under the same names, and read back as the same document.
- `muscadet.ObjCtrl` is now the declaration (`muscadet.controller`), and loads
  without an engine. Constructing it describes a controller and builds
  nothing.
- A class a model derives from `muscadet.ObjCtrl` to fix its interfaces in its
  constructor keeps working unchanged: `add_component(cls="ItsName")` finds it
  by name, writes its document and has the engine build it, and it reads back
  under its own name. Such a class declares and cannot change a behaviour. A
  class that does (a method of its own, a lower `CROSSING_CAP`) derives from
  the controller class of the engine distribution,
  `cod3s_pycatshoo.controller.ObjCtrl`. Left on `muscadet.ObjCtrl`, it is
  refused where it is defined (`TypeError`, naming what it adds), rather than
  built as a plain controller that would ignore it.
- `muscadet.CtrlSignalOut` and `muscadet.CtrlServiceIn` are no longer
  exported. `muscadet.obj_ctrl` keeps the names of the controller grammar,
  re-exported from `muscadet.ctrl_grammar`, and loads without an engine.
- Without a builder, adding a controller is refused by name, with the three
  cases told apart as for a logic gate.
- A static guard (`tests/engine_free/test_live_classes_only_shrink_001.py`)
  names the modules that still derive a class from an engine base, and
  refuses any other. The list only shrinks.
- The development dependency on the engine distribution moves to 0.3.0.

## 6.8.0 (2026-11-28)

- The controller is the second kind an engine may build. `muscadet.controller`
  carries `ObjCtrl` as a declaration: it holds data, refuses a key no
  controller reads and an emission the closed grammar does not carry, and
  writes the `controller` component document. It loads without an engine.
  A system adding `cls="ObjCtrl"` now writes that document and has it built:
  by the builder the `pycatshoo` engine registered for `controller` when there
  is one ([`cod3s-pycatshoo`](https://github.com/edgemind-sas/cod3s-pycatshoo)
  0.3.0 or later), and by muscadet's own controller class otherwise.
- Nothing changes for a model, nor for an installation whose engine builds no
  controller: the same controller is built under the same variable, automaton
  and message-box names, and it reads back as the same document. A controller
  class a model derives itself from `muscadet.ObjCtrl` is still searched by
  name among the live classes.
- `muscadet.ObjCtrl` is still muscadet's own live class, and a controller the
  engine built is not an instance of it: `isinstance(comp, muscadet.ObjCtrl)`
  is false there, and a class attribute written on `muscadet.ObjCtrl` does not
  reach it. Read `comp.declared_kind == "controller"`, and tune through a
  subclass.
- What is refused when a controller is added moves earlier, before any engine
  object exists. An interface entry without a `name`, which raised a
  `TypeError` from inside the constructor, is a `ComponentSpecError`. An
  engine distribution installed whose discovery hook failed refuses the
  controller with what the hook raised, where muscadet's own class used to
  build it in silence. `add_components` no longer trips on the `logger` it
  hands every component.
- A controller is now read back on the kind it declares (`declared_kind`),
  not on its class.
- The refusal of a logic gate no engine builds gives the advice that fits:
  install the engine distribution when none is installed, upgrade it when it
  builds no gate, and repair what kept it from registering when it is
  installed and its discovery hook failed. It said "install" in all three.
  `discovery_failure(name)` tells why a discovery hook failed.

## 6.7.0 (2026-11-27)

- muscadet no longer carries a class that evaluates a logic gate.
  `muscadet.obj_logic.ObjLogicGate` is removed: a gate is declared by muscadet
  and built by the engine, through the builder the `pycatshoo` engine
  registers for the `logic_gate` kind
  ([`cod3s-pycatshoo`](https://github.com/edgemind-sas/cod3s-pycatshoo) 0.2.0
  or later). A model does not change: `system.add_component(cls="ObjLogicGate",
  ...)`, a platform export and a system declaration build the same gate, under
  the same names, and read back as the same document.
- `muscadet.ObjLogicGate` is now the declaration (`muscadet.logic_gate`), and
  loads without an engine. Constructing it describes a gate and builds
  nothing; a gate reaches a system through `add_component` or a declaration.
- Without a builder, adding a gate is refused by name, and the refusal tells
  the three cases apart: no engine registered (`UnknownEngineError`), an
  engine installed whose discovery hook failed (`UnknownEngineError`, with
  what the hook raised), an engine that builds no gate
  (`ComponentBuilderMissingError`).
- `find_component_builder` no longer answers `None` for an engine whose
  discovery failed: it raises, so that a caller keeping a class of its own
  does not hide a broken installation behind it.
- The suite needs the engine distribution installed. It is a development
  dependency, installed by `uv sync`, and the suite is refused by name without
  it. The engine-free part (`pytest --no-engine`) does not need it.

## 6.6.0 (2026-11-27)

- An engine may now build a component of a declaration kind itself. An engine
  registers `component_builders`, a table `kind -> (system, spec) ->
  component`, with `register_engine`. `component_builder(name, kind)` returns
  the builder or says by name what the engine builds, and
  `find_component_builder` returns `None` instead.
- The logic gate is the first kind handed over. `muscadet.logic_gate` carries
  `ObjLogicGate` as a declaration: it holds data, checks its aggregation, and
  writes the `logic_gate` component document. It loads without an engine.
  A system adding `cls="ObjLogicGate"` now writes that document and has it
  built: by the builder the `pycatshoo` engine registered for `logic_gate`
  when there is one, and by muscadet's own gate class otherwise.
- Nothing changes for a model, nor for an installation without such an
  engine: `muscadet.ObjLogicGate` is still the live class, the same gate is
  built, and it reads back as the same document. A gate is now read back on
  the kind it declares (`declared_kind`), not on its class.
- A gate whose aggregation is unknown is refused when it is added
  (`ValueError`), before anything is built.

## 6.5.0 (2026-11-27)

- A model no document describes no longer runs. A run on a live system
  (`simulate`, `isimu_start`, `startInteractive`) emits its system declaration
  first, and the refusal of the declaration now stops the run:
  `ComponentSpecError`, naming the field and the component, before any engine
  is reached. Until now the refusal was caught, kept on
  `System.run_declaration_refusal`, and the model ran on PyCATSHOO without a
  document, where no other engine could be handed it.
- What is refused: a Python function or a live engine object held by a model.
  An `allocation_fun`, a `Profile` built on a function, a `Transfer` built on
  a function, a condition whose `attr` or `obj` is a live variable or
  component, a `repair_cond` given as a function, a `trans_name_prefix_fun`.
  Each has a declarative spelling, except three: a transfer law that is a
  ratio of two constituents of one measurement channel, a transfer law that
  reads the component's own input deliveries, and a naming of common-cause
  combinations with padding or a special case. Models relying on those do not
  run on this release.
- Removed: `System.run_declaration_refusal` and `reference_declaration`. A run
  that happened always has a document on `System.run_declaration`.
- The suite follows: the fixtures that held a function for convenience are
  written in data, with the same expected values; `test_advection_001` and
  `test_literature_validation_001` become refusal tests of the law they
  validated.

## 6.4.0 (2026-11-27)

- PyCATSHOO is a registered engine. A system declaration is run on it through
  the engine registry, by name, like on any other engine:
  `simulate_declaration_on("pycatshoo", document, params)` and
  `isimu_start_declaration_on("pycatshoo", document)`. The engine is registered
  by the [`cod3s-pycatshoo`](https://github.com/edgemind-sas/cod3s-pycatshoo)
  adapter distribution, through the `muscadet.engines` entry point. muscadet
  imports nothing of it.
- The name `pycatshoo` is no longer reserved in the registry.
  `register_engine("pycatshoo", ...)` is accepted, and `get_engine("pycatshoo")`
  answers from the registry.
- Removed: `reference_run`, `reference_simulate` and `reference_isimu_start`,
  the document entry points written for PyCATSHOO alone. Replace
  `reference_simulate(document, params)` with
  `simulate_declaration_on("pycatshoo", document, params)`, with the adapter
  installed.
- `simulate_declaration_on`, `isimu_start_declaration_on` and
  `run_declaration_on` are exported at the top level of the package.
- Unchanged: a live `muscadet.System` still runs where it stands when a run
  names `pycatshoo` or names nothing, whether or not an adapter is registered.
  PyCATSHOO allows one system per process, and a live system is one.

## 6.3.0 (2026-11-26)

- `muscadet.package_declaration` declares a run package without an engine. A
  run package is a COD3S Platform export and the study beside it. Its system
  declaration used to be read back from a live system: the export was built on
  PyCATSHOO, the study was applied on the live objects, and
  `declare.system_spec` dumped the result. `package_declaration(export, study)`
  writes the same document from the data alone, and creates no engine object.
  `export_declaration` and `context_declaration` declare the export without a
  study, `apply_study` adds a study to a declaration.
- Two tables hold what the live objects used to supply. `DECLARATION_DEFAULTS`
  gives every declaration field the value it takes when nothing set it.
  `component_catalogue(declaration)` lists the variables, the states and the
  automata each component of a declaration exposes, which is what an indicator
  pattern of a study is expanded on.
- A study's modes are declared with their common-cause vectors,
  their conditions and their effects checked against the catalogue. A mode
  that cannot be declared refuses the whole package by name, every such mode
  listed at once (`PackageDeclarationError`). Read through a live system, the
  same study leaves a half-built mode in the declaration, which both engines
  refuse when they build from it: `muscadet.conformance` records the
  difference (`POINT_UNDECLARABLE_MODE`). The facade classes `ObjFMExp` and
  `ObjFMDelay` are declared too, in their own spelling; any other mode class
  is refused by name.
- `muscadet.engine.run_declaration_on`, `simulate_declaration_on` and
  `isimu_start_declaration_on` hand a declaration to a registered engine with
  no system anywhere. `run_on_engine` and its two shorthands still read a live
  system back first, and now go through them.
- The document is unchanged: same keys, same values, `SYSTEM_SPEC_VERSION`
  stays 1.2.0, and nothing changes for a model built on PyCATSHOO.
- The suite reads every export it materialises by both roads
  (`tests/double_reading.py`, installed around `apply_to_system` by the root
  `conftest.py`) and fails the test that built the system when the two
  documents, or the catalogue and what the engine exposes, differ.
  `tests/test_pure_declaration.py` does the same for studies, and
  `tests/test_declaration_build_scaling.py` at 100, 500, 1 000 and 10 000
  components: the pure road takes 0.6 s at 10 000 components where the live
  one takes 13.8 s.

## 6.2.0 (2026-11-26)

- muscadet imports without PyCATSHOO. `import muscadet` used to load the
  engine unconditionally, so not even a declaration could be checked on a
  machine without the binary. The declarative part now loads there:
  `muscadet.declare` (`check_system_spec`, `declared_events`,
  `component_build_order`), `muscadet.engine` (the registry),
  `muscadet.importers` (`parse_platform_export`), `muscadet.profile` and
  `muscadet.conformance`. Reaching an execution name (`muscadet.ObjFlow`,
  `muscadet.System`, a flow or capacity class) without the engine raises an
  `ImportError` naming PyCATSHOO. `muscadet.ENGINE_AVAILABLE` tells which case
  holds.
- An engine that is installed and fails to load (its native library missing
  from `LD_LIBRARY_PATH`) still fails `import muscadet`, as before: only a
  PyCATSHOO that is not installed at all selects the engine-free form.
- Nothing changes where PyCATSHOO is installed: the execution layer is loaded
  at import as before, every component class is registered and resolves by
  its `cls` name, and every public name is bound on the package. No model
  behaviour changes, and `SYSTEM_SPEC_VERSION` stays 1.2.0.
- `muscadet.declare` imports no engine-bound module at module level. What a
  declaration is CHECKED against moved to modules of its own:
  `muscadet.ctrl_grammar` (the controller grammar, `build_ctrl_node` and the
  key lists, re-exported by `muscadet.obj_ctrl`) and `muscadet.combine_policies` (the
  combination policies, re-exported by `muscadet.capacity`).
  `declare.MODE_VOCABULARIES` is keyed by the NAME of the cod3s family class
  rather than by the class.
- A mode class cod3s ships is checked off `declare.SHIPPED_MODE_CLASSES`,
  without resolving the class. A mode class defined elsewhere is still looked
  up in the live subclass tree, which needs the engine that would run it;
  without one, a declaration naming it is refused.
  `tests/test_mode_class_catalogue_001.py` pins the table against the live
  tree.
- `pytest --no-engine` runs the engine-free part of the suite,
  `tests/engine_free/`, in a process where PyCATSHOO cannot be imported. It is
  asked for, never fallen back to: an ordinary run without the engine is still
  refused by name. `tests/test_import_without_engine.py` plays the scenarios
  from the ordinary suite, in subprocesses.
- Requires cod3s 1.26.0, whose declarative part loads without PyCATSHOO.

## 6.1.0 (2026-11-24)

- A pure consumer takes its demand and hands the rest back. Every connection
  carries a consumer's WHOLE demand, so with several suppliers each answers
  within it and their sum may exceed it; a consumer carrying a rule has always
  handed that surplus back (R-12), a consumer carrying none kept it. Measured,
  sources of 9 and 3 behind a `ConsumerContinuous` asking 6 delivered 9, and
  three sources of 5 delivered 15. Such an input is now capped at the demand
  it published and releases the rest in proportion to what each supplier
  delivered, through the release a rule uses: 4 and 2, and 2, 2 and 2, the
  rates a 1:1 rule already settled on. A single supplier, a supply below the
  demand and a consumer declaring `demand=math.inf` are unchanged.
- Behaviour change: a model with several suppliers feeding one rule-less
  consumer now delivers less, and every indicator reading those rates moves.
  RAICHU 0.140.0 still delivers the uncapped rates, so the two engines differ
  on such a model until it follows.
- `evaluation.sink_input_flows` is the one definition of a pure consumer's
  input, read by the demand sweep (what it claims) and the production sweep
  (what it may take). `tests/test_sink_release_001.py` pins the five supply
  shapes, the agreement with a 1:1 rule and the unbounded sink.

## 6.0.1 (2026-11-24)

- A component holding an input capacity over several flows reads back as a
  spec again. The per-flow held/depleted automata 5.24.1 builds on such a
  volume (`constituent_automata`) were read as a declaration, so
  `component_spec`, `system_spec` and the declaration an engine is handed all
  raised `ComponentSpecError` on it, and a study holding one could no longer
  be run from its declaration on either engine. They are built objects,
  rebuilt by the capacity's own declaration, and a spec now leaves them out.
  5.24.1 and 6.0.0 are affected.
- `tests/test_capacity_constituent_depletion_001.py` pins it.

## 6.0.0 (2026-11-23)

- Breaking. `muscadet.ObjFailureMode`, `ObjFailureModeExp` and
  `ObjFailureModeDelay` are removed, with `muscadet/failure_mode.py`. They were
  deprecated façades over `cod3s.ObjFM`, `ObjFMExp` and `ObjFMDelay`, and
  neither the COD3S Platform translator nor its importer uses them: the
  platform emits the cod3s classes. A model naming one, through
  `system.add_component(cls=...)` or a stored declaration, is refused by name
  with the cod3s class to write and the exact-name spelling of its effects.
  Migration: `{"f": False}` becomes `{"f_fed_available_out": False}`,
  `{"q": 0.5}` becomes `{"q_out_rate": 0.5}`, a wildcard is written out flow by
  flow, and the condition shorthand `{"c": True}` becomes
  `[[{"attr": "c_fed_in", "value": True}]]`.
- What is lost with them: two standalone modes derating one continuous output
  no longer compose by minimum, since they now clamp one shared
  `{flow}_out_rate`. Rank them with `effects_priority`, or declare the modes on
  the component, where each keeps its own derating variable.
- Every standalone cod3s mode is now visible to the loop analysis. The
  façades were the only standalone modes publishing what they read and wrote
  on their targets (`ObjFlow.mode_signals`), so an instantaneous loop closed
  through a native `cod3s.ObjFM*` (what the platform emits) built and settled
  on whatever ran first. The pre-run step now publishes, for every
  `cod3s.ObjMode2S` and every muscadet target, the variables its structured
  conditions read and the ones its effects clamp (`muscadet.mode_signals`).
  Such a loop is refused at the first start with `RateComparisonLoopError`,
  where it used to build. A condition written as a Python callable stays
  invisible, as before.
- `tests/test_mode_signals_native_001.py` pins the publication and the
  refusals; `tests/test_rate_loop_seeds_001.py` now closes its loop through a
  `cod3s.ObjFMDelay`. The façade-only tests are removed.

## 5.24.1 (2026-11-23)

- A constituent of an input capacity no longer runs under zero. The empty/full
  automaton watches the total fill, and on the input side the rules draw each
  held flow on its own, so one reagent could run out while the volume still
  held plenty, with nothing watching that crossing. Measured on a hopper
  holding 5 of `a` and 500 of `b`, both drawn at 10: `a` settled at -0.05 for
  the rest of the run. A capacity on the input side holding several flows now
  builds one watched held/depleted automaton per flow
  (`{component}_{capacity}_stock_{flow}`), and its reset map puts the level
  back on zero.
- Behaviour change. Such a capacity fires one more transition each time a
  constituent runs out or is supplied again, which an interactive driver
  stepping a fixed number of times will see. Single-flow capacities and
  output-side ones build nothing new.
- `tests/test_capacity_constituent_depletion_001.py` pins it.

## 5.24.0 (2026-11-23)

- The default proportional split weighs each consumer by the demand it
  declares again. A supply of 12 shared by demands of 6 and 18 serves 3 and 9,
  half of each: consumers in parallel on a saturating source are all served
  the same fraction of what they need. From 5.11.0 each claim was truncated
  at the quantity available first, which served 4 and 8.
- An unbounded demand is the limit of an ever larger one. A supply of 5
  shared by a consumer asking 2 and one asking `D` serves the first 0.83, 0.01
  and 1e-5 for `D` = 10, 1000 and 1e6, and 0 for an unbounded `D`. The
  unbounded claimants share the whole quantity equally and the finite ones
  get nothing; no split divides by an infinite total.
- The demand of a rule-bearing component is no longer bounded by its own
  supplier, only by what the rule's other inputs can sustain (R-20 as it was
  up to 5.9.0). The 5.10.0 bound truncated such a claim at the supply before
  the split read it, so one need weighed differently according to how its
  consumer was modelled.
- Behaviour changes. Every shortage shared by the default policy moves
  wherever a claim exceeds the supply. A published demand may exceed what its
  supplier delivers: an electrolyser venting oxygen to a sink asking 1000
  claims 1666.67 of water from a pump delivering 5. A consumer asking without
  bound, a capacity at `fill_rate=math.inf` included, directly or through a
  rule, takes the whole of a supply it shares: declare a finite claim where a
  source is meant to be shared. An `allocation_fun` receives the claims as
  declared, an unbounded one included, and a split proposing a non-finite
  quantity raises `ValueError`. `regularize_demands` takes the claims alone.
  Fixed shares and ordered priorities do not move; a priority tie is split at
  the raw pro rata.
- The split proposed before the first sweep still weighs a demand reading
  zero as the whole quantity, not as an unbounded claim: such a consumer has
  not said what it wants yet, and must not take everything from one whose
  declared demand is final. An infinite supply serves finite claims in full,
  a null claim included.
- `tests/test_split_raw_pro_rata_001.py` pins the split and
  `tests/test_demand_shared_supplier_001.py` the claim, replacing
  `test_claim_truncated_at_supply_001.py` and
  `test_demand_own_supplier_bound_001.py`.
- A capacity stays full once it has reached a volume single precision rounds
  down. The level put back on the bound was read back just under it (0.7 comes
  back 0.699999988), so the capacity left the full state at once, claimed its
  fill again and crossed again: 2649 bound transitions per time unit on a tank
  of 0.7 fed at 10 and drawn at 4, a run about sixty times slower, and a level
  read above the volume in between. A capacity now leaves the full state only
  once its fill is more than `muscadet.capacity.BOUND_TOLERANCE` (1e-6) under
  1, and one declared at its volume starts full. Reaching the bound is still
  `fill >= 1`. Volumes stored exactly (60, 64, 100, 1000) do not move.
  `tests/test_capacity_bound_precision_001.py` pins it.

## 5.23.0 (2026-11-20)

- Two more profile shapes. `TrapezoidProfile` is a periodic square whose
  edges are linear ramps (`low`, `high`, `period`, `high_duration`,
  `ramp_duration`, `phase_shift`); a zero ramp, a jump, is refused, as is a
  wave that does not fit in its period. `PiecewiseLinearProfile` is a drawn
  curve: `[instant, factor]` points over one `period`, joined by segments,
  the last point joining the first one of the next period, evaluated by binary
  search. The clamp `value_min` / `value_max` is shared by every modulated
  shape; `SinusoidalProfile` keeps exactly the factors it gave.
- Smoothed noise on every modulated shape (`noise_amplitude`,
  `noise_time_scale`): Gaussian nodes every `noise_time_scale`, joined by a
  smoothstep, the first node at zero so the factor at instant 0 is the
  noise-free curve. The draws come from a counter-based generator keyed by a
  seed drawn once per Monte-Carlo sequence, a flow key and the node index. The
  flow key `noise_key` is the FNV-1a 64 hash of `"<component>/<flow>"`, so two
  components of one class draw independent noises. The seed draw is
  registered only when the system holds a noisy profile, so a model without
  noise draws exactly what it drew before; a noisy system stops replaying
  stored deterministic sequences, which would give every replica the first
  one's noise. Measured under MPI: two 2-rank runs at the same seed are
  identical, and equal to the single-process run, on Open MPI 5.0.8.
- A profile on a pure consumer's continuous input. It scales the declared
  demand, `var_demand_default x profile(t)`, from the first sample on, and the
  applied factor is published on `{flow}_in_profile`. An input whose demand a
  rule, a same-name output, a transfer pair or a mixture group decides
  refuses a profile at the pre-run step, naming that mechanism.
- The COD3S Platform importer reads the shapes `square` (to
  `TrapezoidProfile`) and `drawn` (to `PiecewiseLinearProfile`) and the
  modifiers `value_min`, `value_max`, `noise_amplitude`, `noise_time_scale`
  on every modulated shape; a parameter of another shape is refused by name,
  and `noise_key` is never read from the export. A modulated `demand_profile`
  is no longer refused on an input: it reaches the input flow, and the engine
  decides at pre-run.
- Per-component profiles from the COD3S Platform: an entry of a model
  component's `attributes` with role `production_profile` or `demand_profile`
  replaces the whole profile of that continuous flow on that component, the
  other components of the class keeping the class profile. The same role on
  a discrete flow, and any other per-instance override on a continuous flow,
  stay refused. The marker `_SUPPORTS_INSTANCE_FLOW_PROFILE_OVERRIDE` lets the
  platform probe the channel.
- The system declaration carries the new shapes, the noise parameters (only
  when the profile is noisy) and the `profile` of a continuous input.
  Declaration format 1.2.0. `tests/fixtures/profile_declarations_reference.json`
  is the reference declaration covering every case, shared with a second
  engine reading the format.

## 5.22.0 (2026-11-18)

- A controller reads a service. `ObjCtrl` accepts a controller input of kind
  `service`: a boolean observed on `{name}_in`, the box a discrete input flow
  imports on, so it is fed by a discrete output (a service output a mode
  activates included) or by another controller's boolean output, with no
  adapter. It keeps the variable `{name}_fed_in`, updated by a sensitive
  method and in the initial fixpoint, which a mode condition reads. Wired to
  nothing, it reads false. It is held in `ObjCtrl.controls_service_in`, apart
  from the measurement inputs: it takes no aggregation, no constituent and no
  default, adds no edge to the signal graph, and no output grammar (`compare`,
  `band`, `republish`) may read it, which is refused by name. New exports:
  `CtrlServiceIn` and `CTRL_IN_SERVICE`.
- The COD3S Platform importer reads a `controls_in` entry of kind `service`
  (`name` and `kind` only) and wires it from a discrete output flow
  (`{flow}_out`) or from a controller's boolean output (`{output}_out`). A
  boolean output wired onto a level, rate or ratio input stays refused, as
  does a value output or a continuous output wired onto a service input, and
  a second source on one service input. The marker
  `_SUPPORTS_CONTROLLER_SERVICE_INPUT` lets the platform probe the capability.
- The system declaration carries the service input (`{"name": ...,
  "kind": "service"}` in `controls_in`) and the `effects_priority` of a
  `cod3s.ObjMode2S`, written only when set. Declaration format 1.1.0.
- The cod3s pin moves to 1.25.0, which brings `ObjMode2S.effects_priority`.

## 5.21.1 (2026-11-17)

- A volume drawn as a mixture and fed by a rule is refused at `fill_rate=0`,
  as a volume fed by a connection already was. Only a connection delivering a
  constituent under its own name counted as feeding it, so a room whose
  hydrogen a rule produces from a leak was accepted and the leak never
  entered: measured, 0.0 delivered of 2.0. Such a model now raises
  `MixtureGroupError` at its first start; declare a `fill_rate` on the volume
  (`math.inf` takes whatever arrives).
- A refused mixture resolution leaves no binding behind. A `MixtureGroupError`
  raised half way left `Capacity.mixture_draws` and the group's producer
  written on a model that had been refused.
- The COD3S Platform importer reports a stale instance override (naming a flow
  the KB no longer carries) as a warning instead of a debug message, and
  leaves it out of the `instance_overrides` audit trail, which now states what
  was applied. The override is still ignored, not refused.
- The platform export fixtures and their examples carry no client, account or
  business vocabulary: the model is renamed "Detection chain V2", its
  components, classes and flows take neutral names, and descriptions are
  blanked. Files follow (`tests/fixtures/detection_chain_*.json`,
  `examples/isimu/detection_chain*.py`).
  `examples/isimu/detection_chain_attr.py` loads an export with per-instance
  overrides and prints them; the fixture factories share one loader.

- Declarations carry the uniform occurrence law of cod3s 1.24.0
  (`{"cls": "uniform", "low": ..., "high": ...}`), the first law with two
  parameters per common-cause order. `MODE_LAW_PARAMS` lists every parameter
  key of each law (`MODE_LAW_PARAM_FIELDS` keeps the first one). The read-back
  writes both bounds from the parameter vector, and the agreement check
  between the law and its vector compares them bound by bound. The cod3s pin
  moves to 1.24.0. The declaration format is unchanged.

## 5.20.0 (2026-10-25)

- The COD3S Platform importer reads mixture ventilation. A class template may
  carry a `mixtures` section, each entry a group of continuous inputs drawn
  together at one volumetric rate (`name`, `flows`, `flow_rate`) with an
  optional on/off command (`run_cond`, `run_cond_inner_mode`), and a
  `capacities` entry may name its `makeup_flow`. Both reach `add_mixture_in`
  and `add_capacity` as written, so a room imported from the platform behaves
  as the same room declared in Python. The parse layer refuses, naming the
  class, a group drawing something other than a continuous input, a negative
  or unbounded rate, a mode without a command, and a make-up the volume does
  not hold. The markers `_SUPPORTS_MIXTURES` and `_SUPPORTS_MAKEUP_FLOW` let
  the platform probe the capability before emitting either. The system
  declaration format is unchanged.

## 5.19.1 (2026-10-21)

- System declarations omit generated timer state names, which are rebuilt
  from the flow name. The 5.19.0 read-back exported these names as custom
  declarations, causing RAICHU to reject otherwise portable timed outputs.
  Explicit custom names remain in the declaration. Declaration format 1.0.5
  records the omission of these optional, derived values; its vocabulary is
  unchanged. Native timed behavior and initialization remain unchanged.

## 5.19.0 (2026-10-21)

- Several timed outputs can coexist on one component. Generated states are
  named `{flow}_enabled` and `{flow}_disabled`, because PyCATSHOO state names
  belong to the component, not to the automaton. Explicit `state_enable_name`
  and `state_disable_name` values are preserved. Consumers that refer to the
  former generated names `enabled` or `disabled` must use the flow-prefixed
  names, or explicitly declare their previous names for a single timed output.
- Platform imports initialize a timed output from its explicit `prod_init`
  instead of losing an initial true production
  until the activation delay expires. An explicit legacy `init_enable` still
  takes precedence. Python declarations retain `init_enable=False` by default.

## 5.18.0 (2026-10-19)

- A volume drawn as a mixture asks its supplies for the composed share it
  releases of each constituent, `R . m_f / sum_g m_g w_g`, plus its own
  `fill_rate`, instead of the machine's whole rate on every one (R51). A room
  claiming 1 drawn at 10 with 10 % of hydrogen now asks 10 of air and 2 of
  hydrogen; it asked 11 of each, which the second engine reading the same
  declaration did not do. A room declared with `fill_rate=inf`, which takes
  whatever its producers deliver, is unchanged.
- A FED volume drawn as a mixture at `fill_rate=0`, the default, is refused at
  the pre-run step. Asking only its composed share, it would never admit a
  constituent it does not hold (a leak into a room of air) and an empty one
  would never start. Declare what it takes: `fill_rate=math.inf` takes
  whatever the producers deliver. A volume nothing feeds keeps the default.

Behaviour change a model may notice: a fed mixture-drawn volume left at the
default `fill_rate` no longer runs; one at a finite `fill_rate` receives less
from its supplies, no longer filling by what the machine over-asked.

## 5.17.0 (2026-10-18)

A mixture machine can now be commanded, failed and shared, and a volume can be
open to the atmosphere, so a ventilated room follows a well-mixed room with no
rate tuned by hand.

- A mixture group's rate is published as `{group}_flow_rate` on the consuming
  component, at the declared value. A failure mode clamps it by name and its
  repair restores the value it declares; the volume and the machine's demand
  read it live (R52).
- `run_cond` commands a mixture group on and off, in the operand vocabulary of
  `serve_cond`, with its thresholds watched under `{group}_run_cond_*`. An
  empty command holds. `MixturePumpContinuous` accepts `control`,
  `control_logic` and `run_cond`. A command reading the rate its own group
  draws, directly or through an observation of that delivery, is refused at
  the pre-run step (R52).
- Several mixture groups may draw one volume. Each takes its own rate at the
  composition, the draws add up, and a volume that cannot serve their sum
  serves each pro rata of its composed share. `Capacity.mixture_draws` lists
  them; `Capacity.mixture` still answers for a volume drawn by one group and
  refuses to choose between several. `MixtureDraw.flow_rate` is now read-only
  and live: the group's effective rate, command and failure modes included
  (R52).
- `makeup_flow` opens a capacity to the atmosphere: it stays full, the make-up
  entering at the rate it runs short and the excess venting at the
  composition, published on `{c}_makeup` and `{c}_vent_{f}`. It has no
  empty/full automaton, never throttles an arrival for want of room, and
  completes its initial content with the make-up; what it asks upstream
  follows `fill_rate` as for any volume. `CapacityContinuous` accepts it
  (R53).
- The loop detection walks every condition through one enumeration,
  `ordering.condition_carriers`, as R50 asked before a sixth mechanism landed.
  No verdict moves.
- Declaration format 1.0.4: `makeup_flow` on a capacity, `run_cond` on a
  mixture group, both absent when unused.

Behaviour changes a model may notice:

- A second mixture group on a volume is no longer refused. Two groups over
  disjoint flows of one volume are still refused, now because each leaves out
  a constituent of the volume.
- A mixture group that leaves out a constituent of its volume is refused at
  the pre-run step. It used to compose the left-out constituent into the draw
  and send it down an output no machine was wired to.
- A volume drawn by several groups refuses a `shares` or `priority`
  allocation, or an `allocation_fun`. A volume drawn by one group keeps
  whatever it declared.

## 5.16.2 (2026-10-14)

- A continuous output given a bare name or a mapping as `var_prod_cond` is
  told that the field holds a list of groups, and that the condition is
  declared on the component (`add_flow` / `add_flow_continuous_out`). The
  check ran after Pydantic's list coercion, which refused first with its
  generic `list_type` error, so this message was never delivered. It now runs
  before coercion. What is accepted and refused is unchanged.

## 5.16.1 (2026-10-14)

- A targeted two-state mode left with a single common-cause combination (a
  pure common cause over two targets, whose order 1 is inactive) is read back
  without an `aut_name`. `system_spec` took the lone automaton's suffix
  (`<mode>__cc_1_2`) for the name of a self-hosted mode, and cod3s refuses an
  `aut_name` on a targeted mode, so the document could not be built back. The
  COD3S Platform rebuilds every PyCATSHOO run from its declaration, so a study
  holding such a mode failed at launch.

## 5.16.0 (2026-10-13)

- A standalone failure mode (`ObjFailureMode*`) over overlapping common-cause
  combinations (two kept orders, or one order strictly between 1 and the
  number of targets) gates each target's discrete outputs ONCE, over the
  combinations covering it: `failure_effects` while one of them is in `occ`,
  `repair_effects` only while all of them are at rest. Each combination used to
  clamp the shared availability gate on its own, so a combination at rest kept
  asserting `repair_effects` on a target another combination had put in
  `occ`.
- An availability held on both faces (`failure_effects={"f1": False}`,
  `repair_effects={"f1": True}`) over such combinations no longer spins
  forever at the first failure (cod3s#4). Measured on two targets with delay
  laws: the run returns and each output follows its covering combinations.
- Behaviour change: an availability held only at rest (`repair_effects`) is
  released while the target is in `occ`, as a single-target mode releases it,
  instead of staying held by the combinations at rest (cod3s#10).
  `tests/test_comp_failure_003.py` pinned the old reading: `f3`, held `False`
  at rest, now reads `True` while `cc_1_3_4` is in `occ` and its inputs are
  fed.
- The deratings of continuous outputs are unchanged: each automaton still owns
  its own derating variable, composed by minimum, which never had the fault.
- The embedded cod3s ref moves from 1.21.0 to 1.23.0, whose engine applies the
  shared clamp and lets this façade feed it (`shared_target_clamps`,
  `_shared_target_clamp_effects`).

## 5.15.0 (2026-10-13)

- The COD3S Platform importer reads an interface through an allowlist, like
  capacities, rules, controllers and profile parameters already were
  (COD3S Platform #150). Each cell, a flow family and a direction, has the set
  of keys its parser reads (`_INTERFACE_KEYS_READ`); beside it a port may carry
  its identity (`name`, `port_type`, `flow_family`), the two keys the platform
  keeps for itself (`metadata`, `component_authorized`) and the dead
  `prod_init` that released libraries still store.
- Behaviour change: a key no reader of the port's cell reads is refused, by
  name, where it used to be dropped in silence. Measured on a continuous output
  carrying `prod_conds: [["ctrl"]]`: the condition arrived empty and the valve
  stayed open for the whole run; the import now stops on
  `'prod_conds' is unknown (did you mean 'prod_cond'?)`. Three wordings, one
  per fix: a near miss of a key the cell reads names that key; a key another
  cell reads names the cell (a `production_profile` on a continuous input, a
  `prod_cond` on a discrete input, a `var_in_default` on a continuous output);
  any other key says to upgrade muscadet if the export comes from a more recent
  platform, and to correct or drop the key otherwise. A near miss carries that
  advice too, the suggestion being a hint rather than a verdict.
- A key carrying nothing (`null`, `[]`, `{}`, or the neutral value the
  platform serialises by default) still passes whatever its name, so an export
  from a newer platform that sends an unset field stays importable. The refusal
  is not softened to a warning: it would land in the log of a worker no
  modeller reads.
- The ports stored on the two local platform instances were inventoried before
  the change (2026-10-13): every key they carry is accepted.

## 5.14.2 (2026-10-12)

Maintenance over 5.14.1: one line of `pyproject.toml`, no muscadet code. The
embedded cod3s ref moves from 1.20.0 to 1.21.0.

It exists for the reason 5.14.1 existed over 5.14.0: a downstream consumer
cannot raise its own cod3s ref above the one muscadet embeds, so the two pins
move together or neither does. What the consumer gains is
edgemind-sas/cod3s#9: one-shot effects are accepted on a mode over several
targets, and on `inst` directions, where they are guarded on the destination
state (a pulse on a draw fires only when the draw succeeds).

One construction now refuses what used to run: in `internal` behaviour, when
the kept CC orders make several combination automata write the same target, a
variable held on both faces with different values (`failure_effects` and
`repair_effects`) is refused with a `ValueError`. Such a model never converged
(edgemind-sas/cod3s#4, an unbounded run with no diagnostic); the refusal names
the variables and the two ways out.

Validated by running the 5.14.1 suite unchanged against cod3s 1.21.0: 2105
passed, 2 skipped. No expectation moved, and no model of `examples/` reaches
the new refusal.

## 5.14.1 (2026-10-12)

Maintenance over 5.14.0: one line of `pyproject.toml`, no muscadet code. The
embedded cod3s ref moves from 1.19.0 to 1.20.0.

It exists for the reason 5.3.1 existed over 5.3.0: a downstream consumer cannot
raise its own cod3s ref above the one muscadet embeds, uv refusing to resolve
two URLs for the same package, so the two pins move together or neither does.
What the consumer gains is the fix of edgemind-sas/cod3s#8: a held occurrence
effect and a one-shot repair effect on one variable are accepted (the same-face
overlap is still refused), and in `external` and `external_rep_indep`
behaviour one-shot effects fire on each target's mirror automaton, when that
target actually changes state. Two modes clamping one variable also hold it
while either is occurred and hand it back when the last one is repaired.

Validated by running the 5.14.0 suite unchanged against cod3s 1.20.0: 2105
passed, 2 skipped. No expectation moved.

## 5.14.0 (2026-10-11)

- The initial state is the fixpoint of the deterministic interactions,
  whatever the declaration order (#12). The start phase now ends on a settle
  step (`muscadet.initial_state`) that replays every discrete start
  evaluation, the result of every combinational gate and the effects of the
  state each mode starts in, until nothing moves. A predicate true at that
  fixpoint is not an occurrence; a transition firing at t = 0 is.
- Behaviour change: an `nb-occurrences` indicator on a predicate true from
  t = 0 used to read 0 or 1 depending on which component was declared first.
  It now reads 0 in every order. Measured on a Source feeding a Target with no
  failure, "target fed" counted 1 with the target declared first and now
  counts 0. An initiating failure written as a delay-0 transition still counts
  one occurrence in both orders.
- Behaviour change: a mode declared in its second state (`init_st2=True`)
  applies that state's effect from t = 0. It never did: starting in a state is
  not a state change, so the scenario started healthy. Only the second state
  is replayed, the first restoring the nominal values the variables are
  created at.
- Behaviour change: a discrete output declaring a production condition takes
  the value of that condition at t = 0. It used to keep its
  `var_prod_default` until an input changed, so an input that never moved left
  it at the default whatever the condition said. An output declaring no
  condition keeps its `var_prod_default`, which is its value.
- The engine conformance registry gains `initial_state_occurrence`. RAICHU
  departs from it: it reaches the fixpoint, then counts a predicate true there
  as one occurrence (measured on the pyraichu checkout of 2026-09-21).
- Behaviour change: a discrete loop with no fixpoint (a loop through one
  negation) is refused at start with `InitialFixpointError` (a `ValueError`,
  exported from the package root), naming the variables that never settle.
  Such a model has no initial state. Up to 5.13.0 it started only because the
  loop stayed dormant until its first change; settling it woke the loop and
  the start never returned. A loop with several fixpoints (a latch) settles on
  the one the sweep order reaches.
- The settle runs components along their connections and, within one, inputs
  before effects before conditions before outputs, so a chain settles in two
  sweeps whatever its declaration order. Measured on a 400-block chain over
  100 runs: 0.42 s, against 0.51 s on 5.13.0.

## 5.13.0 (2026-10-11)

- A derating allocated from outside its component survives a declaration
  (#13). `ObjFlow.add_derating(mode, flow)`, the public door for a mode
  declared outside the component and the road the COD3S Platform importer
  takes for every `deratings` entry, now records the pair in
  `ObjFlow.declared_deratings`. `component_spec` writes the recorded pairs in
  a `deratings` section (`[{"mode", "flow"}]`, the platform export's own
  vocabulary), and `build_component` replays them after `set_flows()` and
  before the automata and failure modes. Up to 5.12.1 the declaration dropped
  them, `FlowContinuousOut.derating` sitting among the derived fields on the
  ground that the rebuild recreates it, which holds only for a mode declared
  ON the component: `build_system` rebuilt the component without
  `M_derating_q` and refused the standalone mode writing it.
- The two muscadet-side modes allocate through the new
  `ObjFlow.allocate_derating`, which records nothing: a mode declared on the
  component and a standalone `ObjFailureMode` both recreate their variables
  when rebuilt. A pair recorded by `add_derating` that a mode declared on the
  component also allocates, in either order, is left out too
  (`ObjFlow.mode_owned_deratings`): the H2 platform round trip pre-allocates
  exactly that shape. A component carrying no outside derating therefore
  writes no section, and its spec is byte-identical to what it was.
- The system declaration format moves to 1.0.3, the patch its versioning
  rule prescribes for an optional key. A reader that does not know
  `deratings` should refuse it rather than drop it: dropped, the component is
  rebuilt without the variable the outside mode clamps. muscadet before
  5.13.0 refuses it as an unknown declaration key.
- `check_spec` refuses a `deratings` entry that is not exactly a non-empty
  `mode` and `flow`, before anything is built; `build_component` refuses one
  naming no continuous output with a `ComponentSpecError` naming the
  component, the mode and the flow.

## 5.12.0 (2026-10-11)

- A rule bounded by nothing is refused at the first evaluation meeting it,
  with `UnboundedRateError` (a `ValueError`, exported from the package root)
  naming the component, the rule set, the consumed inputs and the capacities
  serving them (#8). The shape: every input the rule consumes is served
  without limit, typically a `side="in"` capacity holding a stock with no
  `serve_rate`, and what it feeds takes without limit, typically a room with
  an infinite `fill_rate`. It used to run at `UNCONSTRAINED_SCALE`, one rule
  activity per time unit: a membrane holding 5 drained at -0.99 and the room
  rose at +1 whatever the stock and the room's volume, so the same model
  written in seconds drained 3600 times slower in physical time. RAICHU
  refuses the same configuration since pyraichu 0.64.0.
- Behaviour change: such a model now raises where it ran. Declaring a finite
  `serve_rate` (the stock leaves at that rate) or a finite demand downstream
  makes it build again. A rule consuming nothing, a source rule or the
  catalyst idiom, is not concerned: its declared `prod` is its rate. A
  discrete input in `cons` is a gate and does not hide the stock: open, the
  rule is refused; closed, it draws nothing. Not refused, deliberately: a rule
  whose outputs are all unwired, which keeps its documented nominal scale. Over the
  test suite and `examples/`, no existing model met the shape.
  `tests/test_unbounded_stock_drain_001.py` pins the refusal and the near
  misses.

## 5.11.0 (2026-10-03)

- Every claim is truncated at the quantity available before a split reads it
  (`regularize_demands`). Only an unbounded claim was, so a proportional
  split was discontinuous at infinity: a supply of 5 shared by a consumer
  asking 2 and one asking `D` served the first 0.83, 0.01 and 1e-5 for
  `D` = 10, 1000 and 1e6, then 1.43 for an unbounded `D`. It now serves 1.43
  whenever `D` reaches the supply.
- Behaviour change: a proportional split moves wherever a claim exceeded the
  supply. AE16 (10 between 8 and 12) is now 4.44 / 5.56 instead of 4 / 6, the
  same split a rule consumer asking 12 through its downstream already got
  since 5.10.0. Shares and priorities do not move, except a priority tie,
  split proportionally within the tie. The published demand stays as
  declared; an `allocation_fun` receives the truncated claims.
  `tests/test_claim_truncated_at_supply_001.py` pins the rule.

## 5.10.0 (2026-10-03)

- A claim on a continuous input is now bounded by what that input's own
  supplier can deliver, as well as by what the rule's other inputs can
  sustain (R-20): `min over j` instead of `min over j != i`. An electrolyser
  venting oxygen to a sink asking 1000 used to claim 1666.67 of water from a
  pump delivering 5; it now claims 5.
- Behaviour change: a supply split in proportion to the claims no longer
  depends on how far past the supply a consumer's downstream asks. One source
  of 5 feeding a unit needing 2 and a unit asked `D` gave the first 0.83, 0.01
  and 1e-5 for `D` = 10, 1000 and 1e6, and 1.43 for an unbounded `D`; it now
  gives 1.43 throughout. Where nobody shares a supplier, deliveries are
  unchanged and only the published demand moves.
- A component that replaces `compute_production` must replace
  `compute_capability` too: a consumer now sizes its claim on what it
  publishes. `tests/test_demand_own_supplier_bound_001.py` pins the bound.

## 5.9.0 (2026-10-03)

- A continuous output's capability (`{flow}_capability_out`) now carries the
  production factor: time profile x effective rate x production gate, applied
  where production applies it, before an output capacity substitutes for the
  flow. It used to be the nominal rating: a solar field announced its peak at
  midnight, a derated source its whole rate, a closed production gate the rate
  it was not producing. A stocked volume still announces what it can serve. A
  zero factor on an unbounded capability publishes 0, not NaN. Its value
  before the first sweep is the declared rate scaled by the profile at
  instant 0, as the delivered quantity's already was.
- Behaviour change: a demand bounded by a supplier's capability no longer
  counts on a production that supplier is not making. A rule whose reagent
  comes from a source producing nothing stops claiming its other reagents;
  deliveries are unchanged where nothing was over-claimed.
  `tests/test_capability_production_factor_001.py` pins each term.

## 5.8.0 (2026-09-30)

- Combinational `ObjLogicGate` components now cross the portable declaration
  seam, including OR, AND, k-of-n, empty conditions and gate chains. Read-back
  retains source declarations before their engine resolution; rebuilding uses
  the existing component dependency order.
- Gate declarations distinguish `kind="logic_gate"` from `logic_kind`, the
  Boolean operator. Conditions use explicit source variables and equality.
- Document native RAICHU >=0.72.0 operator-control compensation for the three
  interactive deviations; the default automatic policy retains its differences.
- Pin COD3S 1.18.0 for producer-owned simulation campaign counters.

## 5.7.0 (2026-09-27)

A minor over 5.6.0: PyCATSHOO reads the system declaration like any other
engine, plus two fixes (a mixture-drawn volume reads back after a run, and
RAICHU's crossing-resolution deviation is closed in the conformance
registry). A model written for 5.6.0 builds and runs unchanged.

**A volume drawn by a mixture group reads back after a run.** The pre-run
step binds each mixture group to the volume it draws by writing a
`MixtureDraw` on that capacity's `mixture` field. The field is excluded from
a dump, and the declaration reader treats every excluded field it does not
know as a declaration, so `component_spec` refused the room of any system
that had been started once: "field 'mixture' holds MixtureDraw, which cannot
be written to a spec". The binding is derived from the CONSUMER's `mixtures`
section and rebuilt at every pre-run, so it is now listed among the derived
fields and a system reads back after a run to the spec it gave before.
`tests/test_mixture_ventilation_001.py` pins it.

**RAICHU honours the requested crossing resolution, so its deviation is
closed.** The conformance registry recorded that RAICHU accepted `pdmp_dt`
without reading it, meeting the floor of `continuous-crossing-resolution` by
accident. pyraichu 0.49.0 reads the study's `pdmp_dt` as its
`event_resolution`, the widest spacing it accepts between two points of its
crossing scan, which is the floor that point defines. The entry is removed
and RAICHU is listed among the engines honouring the point. Requires
pyraichu 0.49.0 or later on the RAICHU side.

**PyCATSHOO reads the declaration too, so the seam is verifiable from both
sides.** A reference run emits the system declaration like a run on any other
engine and reads its own configuration off it, which closes the asymmetry the
multi-engine chantier was deliberately started with (ADR
`SIMULATION_ENGINE/ADR-2026-09-08-muscadet-facade-portable-deux-moteurs`,
decision 7).

### What the asymmetry cost, and what replaces it

While one engine alone crossed the document, **the document was not the
semantics**: it was an output towards RAICHU, free to drift from what the
reference engine actually ran, and nothing anywhere could notice. A campaign
compares an engine with itself; a golden compares an engine with its own past.
Neither sees two engines part company.

What each engine received now **compares on a diff**, and that needs no replica,
no seed and no horizon: `System.run_declaration` holds the document a reference
run was read from, a registered engine is handed its own, and
`tests/test_engine_document_parity_001.py` requires the two to be the same
document for one model. The diff names the component and the field where they
parted, which a difference of results never does.

### Three doors, not two

A reference run is opened one of three ways, and the third is the one a
demonstration goes through: `cod3s.pycatshoo.isimu.engine.ISimuEngine.start` --
what `isimu_start_cli` and the COD3S TUI drive -- calls
`system.startInteractive()` directly and never touches `System.isimu_start`.
The emission is hooked onto all three.

**It was hooked onto the two wrappers first**, and that is worth recording
because it is the same trap `System.prerun` fell into and is documented under,
one layer up: a session opened by the TUI was then a reference run with **no
document at all**, so there was nothing to compare with what the other engine
received, on exactly the path a model is shown to a client. A hole on this door
does not fail, it answers. `tests/test_engine_declaration_every_entry_001.py`
is what holds the three doors to the claim, and goes red on five of its six
tests when the primitive stops emitting.

The wrapper path reaches the primitive, so it emits twice, for one extra read
of the model. The two documents are asserted equal rather than assumed to be:
the second emission happens after a target has been declared on the live
system, and their agreement is what says a sequence target leaves the model
alone.

### Where a target is resolved, and by whom

`System.declare_run_targets` resolves a run's targets against the **document**,
through `muscadet.engine.run_targets`, exactly as the seam does — and the state
each target latches on comes from the document too, through the new
`muscadet.declare.declared_occurrence_state`. The two paths used to answer one
question by looking in two places, the live components and the declaration, so
the day they disagreed nothing would have compared them.

### A document entry point for the reference engine

`muscadet.reference_simulate(spec, ...)` and `muscadet.reference_isimu_start`
build a PyCATSHOO system from a declaration and run it, which is the shape a
registered engine's runner has. A caller holding a document reached RAICHU with
one call and had to rebuild a system by hand for PyCATSHOO: the two engines were
reached by two different gestures, and only one of them was a seam.

### What is NOT refused, and why it is not a residual path

**Emitting the document cannot refuse a run.** muscadet's declaration does not
cover the whole of muscadet and is not meant to: a model holding a live Python
object — an `allocation_fun`, a `Profile` whose factor is a function, a
`Transfer` with no mapping form, a condition built on a PyCATSHOO variable — is
refused by name, loudly, and that refusal is the format's declared boundary
(ADR decision 3). Measured on this repository's own suite: **119 test modules
run a reference campaign, 102 of them get a document**, and 23 hold at least one
model that gets none — 19 for a live Python object, 4 for a logic gate.
Refusing them here would take working models away from every muscadet user to
buy a symmetry none of them asked for.

Those runs therefore keep the lookup this method did for everything before the
switch, and the refusal that explains them is kept rather than lost:
`System.run_declaration_refusal` names the field. The sentence the seam makes
true is *both engines receive the same document, or neither receives one* — a
model no document describes is one RAICHU could not run either.

**The pair carries an invariant, and it is tested on each of the three doors**:
after a reference run, exactly one of `run_declaration` and
`run_declaration_refusal` is set. That is what makes the broad refusal capture
of `reference_declaration` readable — a document, or the reason there is none,
never neither — and both at `None` says one thing only, that no reference run
has happened.

The four remaining refusals are a real gap rather than the boundary: a logic
gate (`add_logic_or` / `add_logic_and`) is a component no declaration describes
yet.

### Measured, not assumed

- the platform's reference corpus, 89 locks including the byte-for-byte results
  goldens of both launchers and their cross-launcher agreement: **green, and 13
  reference runs emitted a document, none refused**;
- the living-oracle parity demos of `cod3s-raichu`, one per component shape plus
  the run keyword: **artefacts identical before and after**, and the two that
  refuse refuse identically on both sides, on a `pyraichu` pin gap that predates
  this change;
- emission cost: **35 ms for a 300-component system**, against a campaign
  counted in seconds.

## 5.6.0 (2026-09-17)

A model declares whether it wants the **generated indicator set** -- one
indicator per observable variable, named `{component}_{variable}` -- beside the
indicators it declares itself. The key travels in the document, so it reaches
whichever engine runs the model.

### The reader came first, and it stays first for whoever pins

**Order, and it is not a precaution.** A `pyraichu` carrying the reader of
`generated_indicators` comes FIRST; a muscadet carrying this key comes after.
That order was honoured here: `pyraichu` 0.28.0, whose `pyraichu/indicators.py`
carries `GENERATED_INDICATORS` and the one reading of it, was published on
2026-09-17 at 09:35 UTC, and this tag was cut after it.

The constraint outlives the publication, because it binds whoever PINS as much
as whoever releases. The key is written on every document muscadet exports, and
the model level is an open vocabulary on both sides: measured on 2026-09-17
against a pyraichu that predates the reader, a document asking for the
generated set is accepted, the key is dropped without a word, and the study
observes what that reader would have given it anyway. An installation that
pins this muscadet beside a `pyraichu` older than 0.28.0 -- an engine pin left
behind, or rolled back alone -- therefore fails silently rather than loudly:
the engine simply ignores what the model asked for. Raise the `pyraichu` pin
before this one, and lower it after.

### A second reader is needed, and 0.28.0 does not carry it

**0.28.0 reads this key and refuses every document that carries it**, which is
every document muscadet has written since 5.4.0. muscadet writes a `mixtures`
section on each component, and the reader refuses an unknown component key by
name. Measured on 2026-09-17, on the published line and not on a tree of our
own: `mixtures` appears **zero** times in `pyraichu/declare.py` at the public
tags `v0.27.0` and `v0.28.0` and on `origin/main`, and a campaign run on the
published wheel dies on

```
pyraichu.declare.ComponentSpecError: Component SRC: unknown declaration key
'mixtures'; it accepts automata, capacities, cls, create_default_out_automata,
description, failure_modes, flows, kind, label, measurements_in,
measurements_out, metadata, name, params, rules, source_cls, transfers
```

So pinning this release beside `pyraichu` 0.28.0 does not give "the key read",
it gives **no readable document at all**. That half is loud, where the one
above is silent, and it is the obstacle of this sequence rather than a
precaution about it: the reader of `mixtures` exists on the cod3s-raichu
feature line and has never been published. Whoever raises these two pins
verifies **both** readers inside the wheel, by its content and never by its
version number.

### Added

- **`muscadet.declare.GENERATED_INDICATORS`** (`"generated_indicators"`), the
  model-level key. Spelled exactly as `pyraichu.indicators.GENERATED_INDICATORS`
  spells it, which is the point of declaring the intention rather than agreeing
  on a convention.
- **`muscadet.declare.generated_indicators(spec)`**, the one reading of that
  key, and **`checked_generated_indicators(value)`** behind it. Only a genuine
  boolean is honoured: `"false"` is true to Python and false to whoever wrote
  it, so it is refused rather than resolved.
- **`muscadet.System(name, generated_indicators=...)`** and the matching
  property. `System` now overrides `__init__` because
  `cod3s.PycSystem.__init__(self, name, **kwrds)` accepts and drops every
  keyword it does not know: without the override, the keyword would have looked
  like an API, done nothing, and said nothing.
- **`muscadet.declare.GENERATED_INDICATORS_DEFAULT`** (`True`), what a system
  wants when its author says nothing.

### What is written, and what a document without the key means

The key is written on **every** document, whatever its value, as `transmits` is
on a capacity.

What writing it only when it departs from the default would have saved was
measured rather than assumed, and it is close to nothing: **no document of this
format is versioned anywhere in the platform that consumes it.** Searched on
2026-09-17 across three platform trees, every JSON file outside the
environments, for one carrying `components` beside `connections`: none. The
reference corpus holds the translator's own `*.study_yaml.json` and the result
tables beside them, and the two locks that touch the declaration do not see a
model-level key either (one compares an export to its own re-export, the other
an artefact map indexed by component, flow and mode). What changes is one head
key in each document produced on the fly, and no file anyone has to re-bless.

What it would have cost is the silence this key exists to break: a reader in
front of a document that says nothing, and a default it cannot see.

A system says **true** when its author says nothing; a **document** without the
key means **false**. The asymmetry is the one `pyraichu.muscadet.System`
settled on for the other authoring surface of this format: a system built
object by object is the muscadet authoring surface, whose models have always
been observed variable by variable, so a false default here would have taken
those observations away from every existing model, silently. A document is read
as it is written.

`build_system` puts what the document says back onto the system it builds,
including when the document says nothing, so a 1.0.1 document rebuilt and
re-exported does not quietly gain what it never asked for.

### Measured

A continuous model -- source, buffer volume, load -- exported by muscadet and
run through `pyraichu.muscadet_engine`:

| Document | Reader | Observations |
| --- | --- | --- |
| before this key existed | before the model key | 16 |
| `generated_indicators: true` | with the model key | the same 16, same values |
| `generated_indicators: false` | with the model key | 1, the declared one |
| key absent | with the model key | 1, the declared one |

And on the platform side, where nothing was expected to move and nothing does:
a system built by `PlatformExportBuilder` from its `minimal_export.json`
fixture exports `generated_indicators: true` at version `1.0.2`, one head key
more in a document produced at run time. What reaches `indicators.csv` is built
from the study's own indicator entries and not from what the engine emits, so a
generated estimate adds no row there; an entry that used to pass with a `warn`
for want of an estimate and now finds one is a catch-up towards the golden, not
a drift.

### Changed

- **`SYSTEM_SPEC_VERSION` is 1.0.2.** An optional field carrying a default is a
  patch: a reader that ignores the key builds exactly the system it built at
  1.0.1, and a 1.0.1 document rebuilds here unchanged.

## 5.5.0 (2026-09-17)

A run declares the events it stops at, beside the document rather than inside
it. This is also the first tag to carry both published lines: the ventilated
mixture of 5.4.0 and the 5.2.0 to 5.3.1 line it had been cut away from.

### Added

- **`muscadet.engine.RUN_TARGETS`** (`"targets"`), the one run parameter the
  seam spells. `system.simulate({...}, engine=..., targets=[...])` and
  `isimu_start` take it alike, and it reaches PyCATSHOO through
  `System.declare_run_targets` and its `addTarget`.
- **`muscadet.engine.RunTargetError`**, the typed refusal. Names are checked
  against `muscadet.declare.declared_events` before any engine is reached, and
  a name that designates something else is refused for what it designates
  rather than reported missing.

### A parameter of the run, not a section of the declaration

`system_spec` is unchanged: a declaration still carries no `targets` section,
and a model that names none exports exactly what it exported before. What a run
stops at belongs to the run, because two campaigns over one model must be free
to disagree about it.

### The two lines are joined

5.4.0 was cut from the 5.1.0-era base and knew nothing of 5.2.0 through 5.3.1:
no `muscadet/engine.py`, so no interface over more than one engine and no
system declaration into JSON, and an embedded cod3s ref still at 1.16.1. A
consumer pinning muscadet 5.4.0 beside cod3s 1.17.0 got uv's `conflicting URLs
for package cod3s` and could pin neither. That is the 5.3.0 accident, one
number higher, and it left `add_mixture_in` published but unreachable.

Nothing is dropped to repair it. `add_mixture_in` arrives here whole, with its
own tests, and the embedded cod3s ref stays at 1.17.0. The merge of the two
lines touched the two release files only, `CHANGELOG.md` and
`muscadet/version.py`; every other file merged without conflict.

Validated by the full suite on the merged tree: 1934 passed, 2 skipped, against
1906 passed on the run-targets line alone and the 28 tests the mixture line
brings with it.

## 5.4.0 (2026-09-15)

A volume holding several constituents can be **ventilated**: a machine declares
one volumetric rate, and the volume composes it. Additive on every side -- a
model that declares no machine derives the same order, evaluates the same
sweeps and produces the same numbers as it did in 5.1.0.

Closes issue #4.

### Added

- **`comp.add_mixture_in(name, flows, flow_rate)`**, a set of continuous
  inputs drawn together as one mixture. What each constituent contributes is
  NOT declared and cannot be: it is `R . m_f / sum_g (m_g . w_g)`, fixed by the
  composition of the volume drawn from.

### Two things `flow_rate` does not say

The key is spelled for continuity with the vocabulary a modeller already has,
and it carries neither of the two properties that make it what it is.

It is **one rate for the whole group, not a rate per flow**: `flow_rate=50`
beside `flows=["AIR", "H2"]` moves 50 of the mixture, not 50 of each. And it is
a **volume** per unit of time, where every other rate in the module is a
quantity rate. With every `weight` at 1 the two coincide numerically, so the
difference only surfaces the day a weight differs -- which is also the day it
matters. Both are stated in the field description, in `add_mixture_in`, in
`MixturePumpContinuous` and in the README, because the name does not state them.

A port declares no rate at all: what a continuous output carries is computed by
the production sweep and published on `{f}_fed_out`, and the only declarable
figure on a port is `var_fed_default`. `flow_rate` is the first DECLARED
throughput in the module, and it belongs to a component rather than to a port.
- **`MixturePumpContinuous`**, the shipped form in `muscadet.kb.continuous`: a
  terminal extractor, the eighth continuous component.
- **`Capacity.mixture_share(flow)`**, **`Capacity.occupied_volume()`** and
  **`Capacity.serves_a_mixture`**: the split, its denominator, and the predicate
  the three sweeps branch on.
- **`muscadet.mixture`**, holding `MixtureIn`, `MixtureDraw`,
  `MixtureGroupError` and `resolve_mixture_groups`. The three classes and the
  error are exported from the package root.
- A `mixtures` section in `muscadet.declare`, last in `DECLARATION_SECTIONS`,
  so a group refuses a flow a rule set, a transfer pair or a near-side capacity
  already claims.

### Why a machine and not a field on the capacity

The two outlet rates of a ventilated volume are ONE degree of freedom, not two:
`out_AIR = R (1 - x)` and `out_H2 = R x`. Written as two independent per-flow
demands -- the only thing a consumer could declare before -- the model gets two.
Measured on a room fed 50 of air and 2 of hydrogen behind an outlet asking 25 of
each: the hydrogen share stayed at **exactly zero** for the whole run, and the
room's air content rose from 90 to 340 over ten time units.

The rate belongs to a machine rather than to the volume because a room does not
decide its own ventilation; two fans on one room are two components, where a
field on the capacity is one number for the whole volume; a pump fails, derates
and is commanded, which a component already knows how to do; and the same object
serves a pipe carrying a mixture. The composition stays in the capacity, which
is the only thing that knows it.

Measured against the closed forms, both phases, to the fifth decimal, at weights
`1/1` and `1/0.5`.

### Where the group is resolved

A PyCATSHOO message box carries a float, so the fact that several demands are
ONE demand cannot travel on `{f}_demand`. It is resolved structurally at the
**pre-run step**, which already walks the whole connection graph, and BEFORE any
equation is registered: the engine refuses to register an equation it already
holds and offers no removal, so a model refused after registration could never
be retried.

### What is refused

Five refusals at declaration and five at the pre-run step, each naming the group,
the component and the flow. The one worth reading twice: **a group flow that is
also a continuous output of the same machine**. Such a machine destroys matter
the moment its outlet asks for less than it draws, nothing here bounding the
volumetric rate by what the machine can place. Measured before the refusal
landed: a pump at rate 50 behind a load asking 5 drew 49.16 of air, delivered 5,
and 44.16 per unit of time entered no balance. `MixturePumpContinuous` therefore
carries no `ports="both"`, and says so by name rather than reporting an unknown
key.

### Not closed

A machine that carries its draw onward. Bounding the volumetric rate by what the
machine can place needs its downstream demand to reach the volume that holds the
composition, which is a mechanism of its own.

## 5.3.1 (2026-09-12)

Maintenance over 5.3.0: one line of `pyproject.toml`, no muscadet code and no
muscadet behaviour. The embedded cod3s ref moves from 1.16.1 to 1.17.0.

It exists for the reason 5.2.1 existed over 5.2.0, and it is the same line: a
downstream consumer cannot raise its own cod3s ref above the one muscadet
embeds, uv refusing to resolve two URLs for the same package, so the two pins
move together or neither does. What the consumer gains is
`SimulationConfig.pdmp_dt`, the base integration step of the continuous solver,
instead of running on PyCATSHOO's own 0.01.

5.3.0 carried 1.16.1 because it was cut from 5.2.0 and the bump lived on
`maint/5.2.x`. That left the declaration of a standalone mode and the
integration step on two branches no tag joined, so a consumer had to choose one
or the other. This release joins them, and is the first tag to carry both.

Validated by running the 5.3.0 suite unchanged against cod3s 1.17.0: 1806
passed, 2 skipped.

## 5.3.0 (2026-09-12)

A system declaration now comes out of every system muscadet can build, and
goes into JSON. Two shapes stopped it before, and both are ordinary rather
than exotic: a component that holds no flow, which is what a mode declared on
its own is, and an audit trail keyed by a pair, which is what the COD3S
Platform importer wrote on every component it built.

### It is cut from 5.2.0, not from 5.2.1

5.2.1 is a maintenance release on `maint/5.2.x`: one line of `pyproject.toml`,
moving the embedded cod3s ref from 1.16.1 to 1.17.0, no muscadet code. This
release does not carry it. It is cut from the branch the declaration was built
on, whose cod3s ref is still 1.16.1, and a consumer has to pin cod3s to the
same ref as the one embedded here -- uv refuses to resolve two URLs for the
same package. So the choice is not "which cod3s is newer" but "which cod3s the
consumer pins", and the consumer this release exists for pins 1.16.1. What
1.17.0 adds is `SimulationConfig.pdmp_dt`, the base integration step of the
continuous solver; whoever needs it moves both refs together, one commit away.

### Added

- **A two-state mode declared as a component declares itself.** `system_spec`
  iterated `flows_in` over everything `system.comp` held, and such a mode
  holds none: two of the six interactive examples died on `AttributeError:
  'ObjFMDelay' object has no attribute 'flows_in'`, from inside a dict
  comprehension, before any engine saw anything. `component_spec` now
  dispatches on what the object IS -- `muscadet.ObjFlow`, `cod3s.ObjMode2S`
  and its subclasses, `cod3s.ObjEvent` -- and refuses anything else by a
  message naming the class. A standalone mode gets its OWN entry rather than
  being skipped: a mode declared ON a component is already written into that
  component's `failure_modes`, but a standalone one is recorded nowhere else,
  so skipping it would lose the model and not the decoration (`cyber_3comp`
  would declare three components and none of the compromise cascade that IS
  the example).
- **`cod3s.ObjEvent` declares itself too, comparison included.** The platform
  translator synthesises one per study event and one per indicator whose
  formula has more than one clause, so it is not a corner of the corpus. The
  six comparisons it compiles to are `operator` module singletons, so identity
  gives the spelling back exactly. `cod3s.ObjDegMode` stays refused by name:
  it holds a list of states rather than two, and no vocabulary fits it.
- **`kind` says which shape an entry is**, and its value for a mode is
  `two_state_mode` (`COMPONENT_KIND_TWO_STATE_MODE`). It covers three families
  -- `cod3s.ObjEvent`, the `cod3s.ObjFM` family and `cod3s.ObjMode2S` -- and
  only the middle one is a failure, so the value names the two states the
  three share rather than the nature of the most common one. Not `mode` nor
  `standalone_mode`: both would collide with `ObjDegMode`, whose constructor
  is not this one. No release ever published another spelling.
- **`component_build_order` and `component_references`** on the package
  surface, so a caller validating a batch reads the function the build reads.

### Changed

- **The COD3S Platform importer writes its three override audit trails as
  documents.** `instance_overrides`, `capacity_overrides` and
  `controller_threshold_overrides` were keyed by the `(name, role)` pair the
  apply layer looks a flow, a capacity or a threshold up by. No JSON object is
  keyed by a pair, so the declaration of ANY imported model stopped at
  `json.dumps`. Each bag is now a sorted LIST of `{"name", "role", "value"}`
  entries. The INTERNAL index is untouched and stays keyed by the pair, which
  is what makes the change small: not one model built changes. **BREAKING for
  a reader of those three metadata keys**, a mapping becomes a list; there is
  no such reader inside muscadet.

### Fixed

- **What muscadet reads back is a document, and it is checked as one.** A
  mapping keyed by a tuple walked through every per-field gate, because every
  VALUE under such a key serialises perfectly well, and died at the moment the
  declaration was written, on a `TypeError` naming a type and neither the
  component nor the field. `_checked_document` states the guarantee once, on
  the two read-back entry points, and names the path
  (`$.components.Rail_1.metadata.instance_overrides`). An integer key is
  refused too, though `json` accepts it: it comes back a string, so what is
  read is not what was written.
- **A declaration rebuilds in any key order.** The key order of a JSON object
  carries no meaning, and a Rust reader over a `BTreeMap` sorts -- which is
  exactly the path this declaration exists for. A mode whose `occ_cond` names
  another mode's state needs that mode to exist at construction, so sorted
  order put the six referencing modes ahead of the six referenced ones and the
  rebuild died on a `KeyError` naming nothing. `build_system` now DERIVES the
  order from what each declaration names, keeping the document's own order
  wherever the references leave it free. A cycle is refused by the names that
  form it, from `check_system_spec`, before the first component is created.

## 5.2.0 (2026-09-09)

muscadet becomes a modelling interface over more than one engine, and says
where an engine does what it defines but does it OTHERWISE. Additive on every
side: a run that names no engine takes the reference path it has always taken,
and nothing inside the package reads the new registry.

This release is also the first tag carrying the system declaration merged on
`master` after 5.1.0 was cut from a side branch.

### Added

- **An engine seam**, `muscadet.engine`. An engine registers itself by calling
  `register_engine`, or by advertising a `muscadet.engines` entry point its
  distribution carries, and a run selects one by name:
  `system.simulate(params, engine="raichu")`. The entry-point route is what
  removes the last import from the CALLER too, so the choice of engine is a
  setting rather than a line of code. What crosses the seam is the SYSTEM
  DECLARATION and never the live system, with run parameters travelling beside
  that document rather than inside it. The reference engine is not a plugin:
  naming `pycatshoo`, or naming nothing, takes the direct path `System` has
  always taken, and registering under that name is refused.
- **A conformance registry**, `muscadet.conformance`. Four semantic points,
  each with the rule muscadet settles on, why, and where it was settled; and
  one entry per engine that departs from it, with what the engine does
  instead, what it costs, and what -- if anything -- restores muscadet's
  meaning before a result is read. Both engines appear on both sides of the
  line: PyCATSHOO fails the first point (it observes an instant BEFORE the
  transitions due at it are resolved), RAICHU honours that one and fails the
  three interactive ones. Consultable with no platform, no model and no run:
  `python -m muscadet.conformance raichu`.
- **A system declares itself**, `muscadet.declare`: `system_spec`,
  `check_system_spec` and `build_system`. `component_spec` already read a
  component back; what no component knows is how it is wired and what is
  observed, which are exactly what stops a declaration from being a system.
  The document carries a semver version, refused by major rather than
  half-read.

### The two registries answer two questions

The conformance registry is NOT the capability matrix. The matrix says what an
engine knows how to do and guards a launch; this registry says where it does
it otherwise and guards nothing. They answer an unknown engine in opposite
directions, which is the shortest proof they are different objects: the matrix
answers "covers nothing", this one answers "nothing to report", and says so
through `is_assessed` rather than letting an empty tuple pass for a clean bill
of health.

That it cannot refuse a launch is structural rather than promised. Nothing
inside muscadet imports the module: the package `__getattr__` binds it on
first ACCESS (PEP 562), so importing muscadet does not even load it. Two tests
assert it, one by source walk and one by `sys.modules` in a subprocess.

### muscadet still imports no engine

The seam knows no engine name, and a test keeps it that way: the package is
parsed and any import beyond its declared dependencies fails it, including one
reached through `importlib.import_module`. It is written as an ALLOWLIST
rather than as a denylist of engine names, so it also refuses the third engine
nobody has written yet. A third engine adds its own conformance record through
`register_deviation` / `assess_engine`; what it cannot do is author the points
it is judged on, or the registry becomes self-certification.

## 5.1.0 (2026-09-07)

The COD3S Platform bridge carries the two fields 5.0.0 added to a capacity.
Additive on every side: no model, no knowledge base and no spec written against
5.0.0 changes behaviour.

### Added

- **`serve_rate` and `serve_cond` on a `capacities` entry** of a COD3S Platform
  class template, and `serve_cond_inner_mode` beside them. The importer keeps a
  closed key allowlist, so a knowledge base carrying a commanded battery was
  REFUSED by name rather than imported with its command dropped -- the loud
  failure, but a failure all the same: the platform surface could not be built
  at all.
- **`_SUPPORTS_CAPACITY_SERVE_COMMAND`**, the capability marker the platform
  probes before exposing the two fields, the eleventh of the family.
- `CapacitySpec` carries `serve_rate`, `serve_cond` and `serve_cond_inner_mode`.
  An undeclared field stays `None` (`()` for the condition) and reaches
  `add_capacity` as an ABSENCE: the two rate defaults are opposite -- a
  `fill_rate` of 0 claims nothing, a `serve_rate` of `inf` caps nothing -- so a
  default invented here would be a declaration nobody wrote.

### One grammar, not two

`serve_cond` is written in the nested operand form `prod_cond` already uses on
a port, down to the shapes muscadet normalises: a bare operand becomes one
group of one, and an operand found where a group was expected becomes a group
of its own. A parse layer accepting only the strictest form would teach a
second grammar by refusing what the engine accepts.

**`serve_cond_inner_mode` defaults to `"and"` here and not to muscadet's own
`"or"`**, and that is the point rather than an oversight. The importer has read
`logic_inner_mode` as `"and"` since the platform's 3.0.0 schema, outer-OR /
inner-AND, which is what the knowledge-base editor displays. Left to the engine
default, one nested list would mean a disjunction of conjunctions on a port and
the converse on a volume. Declared explicitly, `"or"` still selects the other
reading; declared without a `serve_cond` to qualify, it is refused, exactly as
`logic_inner_mode` without a `prod_cond` is.

### Refused at the parse layer, naming the class

Refused here rather than left to muscadet, whose `ValueError` names a muscadet
field on a muscadet class and tells a knowledge-base author nothing about the
class they wrote:

- a `serve_rate` that is negative or NaN, read by the same predicate as
  `fill_rate` because the engine validates the two with one predicate;
- a `serve_cond` operand naming no interface of the class, or naming one of the
  class's own capacities -- refused as a capacity, since a condition names the
  FLOW a volume holds and never the volume. Refused whichever order the two
  capacities are declared in;
- an operand carrying an unsupported comparison operator, a comparison with no
  value, a value with no operator, or a `negate` beside a comparison -- the
  three shape rules `muscadet.rules.validate_operand_shape` enforces. The third
  was previously left to the engine, which reports it as a *production
  condition* operand for something the author declared as a discharge command;
- `serve_cond_inner_mode` outside `and` / `or`, the empty string included. An
  unset select serialised as `""` reads as *declared* to the "no `serve_cond`
  to qualify" guard and would have read as *absent* to the default, taking
  outer-OR / inner-AND without ever meeting the closed set;
- **a `serve_rate` or a `serve_cond` on a volume nothing draws from**: no held
  flow is a continuous output of the class, and no rule set consumes one, so
  neither field would ever be read. `CapacityContinuous` refuses the same shape
  by name on `ports="in"`; this bridge builds plain `ObjFlow` components, so
  without the check the model imported clean, wired its command port, and the
  declaration changed nothing at any point of the run. The two routes out are
  those `muscadet.ordering.commanded_discharge_outputs` enumerates -- the
  identity transfer of a same-named output, and a rule set consuming the held
  flow -- so a pass-through and a hopper releasing into its rules both keep
  building.

### Accepted, where a rule guard refuses

**A command operand may name a flow a capacity shares its name with.** The two
vocabularies are one, but the engine resolves them through two functions that
disagree on this single point: `_resolve_rule_flow` tests the capacities first
and refuses outright (R29), while `apply_prod_cond` resolves `flows_in` then
`flows_out` and never looks at a capacity. `add_capacity(name=X, flow=X)` is
the spelling R49 calls the most natural there is, so mirroring the guard's
refusal onto a command would refuse a model the engine builds. `_OperandSite`
records both halves in one place rather than leaving the sites to look
interchangeable.

### Unchanged, and worth knowing

- **A per-instance override of the two fields does not exist.** As with
  `fill_rate`, they are declared on the class template. An attribute carrying an
  unregistered role is logged and dropped by `_build_overrides_index`, so such
  an override is visible in the log rather than silent, but it does not apply.

## 5.0.0 (2026-09-07)

The batch of three defects living in the discrete/continuous interoperation:
a boolean operand that did not say what it meant, an instantaneous loop nothing
refused, and a capacity that could be neither rated nor commanded.

**A major release because two shapes that build in 4.4.0 are refused at
startup.** They are listed first and on their own, because they are the whole
of the migration: every other refusal below needs one of the two new fields and
therefore cannot touch a model written against 4.4.0. The refusal is the
intended behaviour in both cases, the algebraic dependency having always been
there with only the diagnostic missing, but a model that ran and no longer
starts is breaking from the caller's point of view however good the reason.

### Breaking: what can refuse a 4.4.0 model

- **A rate commanded by a threshold on its own observed value.** A continuous
  output gated by a production condition on an observed quantity (R44, 4.3.0),
  whose verdict leaves as that same rate and is observed back onto itself.
  Refused with `muscadet.CommandedRateLoopError`.
  *Rewrite*: observe a **capacity level** rather than a rate. A level is
  integrated and carried between instants, so it breaks the loop; put a volume
  between the producer and the reading and threshold its level.

- **A boolean operand naming a continuous flow now compares.** Written
  `{"name": "q"}` on a rate, an operand meant "differs from zero" and behaved
  that way; it is now normalised to `q != 0` at resolution, with a negated one
  becoming `q == 0`. The verdict is unchanged on every float, and four things
  around it are not:

  - the operand becomes **visible to the loop detectors**, so a model gating a
    producer on a boolean read of a rate arriving from it is refused where it
    built. *Rewrite*: as above, threshold a level;
  - it is read **live** instead of from a mirror refreshed between integration
    steps;
  - its crossing gains a **watched automaton**, so it fires at the crossing
    rather than at the following step. An interactive session spends its first
    `isimu_step_forward` settling that automaton at t = 0 and reaches the first
    dated transition on the second: a driver stepping a fixed number of times,
    or asserting which transition fires first, sees a change with no change of
    its own;
  - the **stored form changes**, so `muscadet.component_spec` writes
    `{"name": "q", "op": "!=", "value": 0.0}` where 4.4.0 wrote `{"name": "q"}`.
    A golden-file comparison of an exported spec, or a byte-for-byte platform
    round trip, sees it.

  Measured before the change over 80 condition sites across this repository,
  its knowledge bases, its tests and examples, and the platform backend: **zero**
  boolean operands on continuous flows. The migration is expected to be empty
  in practice; it is listed because it cannot be guaranteed empty elsewhere.

### Added

- **`serve_rate` on a capacity**: a ceiling on the rate a volume releases, per
  held flow, `math.inf` by default. It is a *ceiling*, not the twin of
  `fill_rate`, which is a *claim*: one caps what leaves, the other asks for
  what enters. `{capacity}_serve_rate_{flow}` is a public variable created at
  the declared value that a failure mode clamps by name to throttle a
  discharge, exactly as `{flow}_out_rate` does for a continuous output.
  MUSCADET never writes it. The ceiling bounds the delivery *and* the
  capability, and holds on both sides of a capacity.
- **`serve_cond` on a capacity**: a condition commanding what a volume
  releases, in the operand vocabulary a production condition already uses. This
  is the half a production condition cannot reach: that one gates what a
  component *produces*, and what leaves a volume is *stock*, so a control
  signal wired to a battery gated its charge and never its discharge. Composes
  with `serve_rate` by **branching**, never by product (`inf * 0` is NaN, which
  would poison every level downstream instead of stopping it).

  A commanded halt stops the **discharge**, and whether the charge survives it
  is a matter of declaration: a volume carries upstream what it may release
  plus what its `fill_rate` claims for itself, so at the documented default
  `fill_rate=0` the halt stops the way in as well. Declare the `fill_rate` a
  battery meant to charge while shed really has. The capability announces zero
  either way, so nothing downstream sizes itself as though the volume were
  pouring.
- **`control` and `control_logic` on `CapacityContinuous`**: `control` declares
  a discrete input the `serve_cond` then names, and gates nothing by itself,
  which keeps what the port does visible in the condition rather than implied
  by the key. `control_logic` is that port's input logic, as `add_flow_in`
  takes it, defaulting to `"and"`: two redundant command lines wired to one
  capacity therefore both have to hold unless an `"or"` is declared.
- **`muscadet.CommandedRateLoopError`**, a subclass of
  `RateObservationLoopError` and therefore of `ContinuousFlowCycleError`. A
  caller narrowing on `RateObservationLoopError` to report "a threshold on an
  observed rate drives a discrete signal" now also catches this shape, where no
  discrete signal exists: narrow on `CommandedRateLoopError` first if the two
  need telling apart.
- **`muscadet.CommandedRateSelfLoopError`**, a direct subclass of
  `ContinuousFlowCycleError`. One `except muscadet.ContinuousFlowCycleError`
  still catches every first-run refusal.
- `isort` is declared among the development dependencies. It was configured in
  `pyproject.toml` and documented as a command, and was not installed.

### Refused on the new fields

None of these can touch a 4.4.0 model: each needs `serve_rate` or `serve_cond`.

- **A discharge commanded by a reading of the rate it itself serves.** A
  `serve_cond` naming the continuous output that discharge feeds. It crosses no
  connection at all, which is why no walk reports it. Refused with
  `CommandedRateSelfLoopError`.
  *Rewrite*: command the discharge on something the volume does not itself
  produce, a boolean signal or a capacity level read over a measurement link.
- **A discharge commanded by a signal derived from the rate that volume
  delivers.** The same physics, with the verdict travelling as a discrete
  signal. Refused with `RateComparisonLoopError` or `RateObservationLoopError`
  depending on how the threshold reaches the rate. All three refusals now name
  the **capacity** the command is declared on, not only the component.
  *Rewrite*: derive the command from a **capacity level** instead of a rate,
  or command a volume that produces no part of what the threshold reads, which
  is what a battery backing a plant on one bus does.
- **A `serve_rate` or a `serve_cond` on `CapacityContinuous(ports="in")`**, an
  accumulator: it declares no output and no rule, so nothing would ever read
  them. The refusal is on that knowledge-base class; a hand-written component
  declaring an equally inert volume through `add_capacity` is not yet refused.
  *Rewrite*: declare `ports="both"` to give the volume a way out, or drop the
  field.
- **A capacity carries upstream only what it may release.** The demand a volume
  publishes to its producer is capped by its `serve_rate` and its `serve_cond`,
  on top of the `fill_rate` it claims for itself. Without the cap a buffer at
  `fill_rate=0` became an accumulator the moment a ceiling was declared:
  measured, a volume at `serve_rate=40` between a source of 100 and a load of
  100 rose by 60 per unit of time.
  *Rewrite*: declare the `fill_rate` the buffer really has. A volume that is
  meant to accumulate says so, rather than accumulating out of a demand it
  cannot honour.
- `capacity_breaks_inbound` no longer tears an edge when the volume's discharge
  condition reads the arriving flow: what leaves then depends algebraically on
  what arrives, so the level no longer stands between the two, and the loop is
  refused rather than given an evaluation order.
  *Rewrite*: command the discharge on a **level** rather than on the flow the
  volume buffers, which is what puts an integrated state back between the two
  ends.

### Still accepted, and worth knowing

- **A discharge thresholded on a rate arriving at its own component.** The
  comparison and the command then sit on one component, so no edge of the graph
  runs between them and no signal leaves; what closes is the demand the volume
  publishes upstream, capped by what it may release. Such a montage admits two
  fixpoints when the threshold sits between the two regimes, and the solver
  keeps whichever the first evaluation reached. Threshold a **level** and the
  question does not arise.
- **Two sibling producers on one bus**, with a controller observing one and
  commanding the other, which is the shape a battery backing a plant takes.
  Sibling coupling runs sideways through a shared demand and traverses no edge,
  so neither detector sees it; widening the criterion would refuse the ordinary
  main-plus-backup shape.

### Fixed

Repairs to behaviour **released in 4.4.0 or earlier**:

- `SignalConnection` carries the name a signal **arrives** under, so a loop
  closed through a cross-named connection is rendered with the box that exists
  rather than one that does not.

Repairs to code introduced **within this release**, listed for the record
rather than for migration, no released version having carried the defect:

- a capacity's discharge condition is read by the **five** places the operand
  vocabulary is walked, not four: seeding, gating, and the taint fixpoint where
  a capacity is a *hop* rather than a seed or a gate;
- an infinite `serve_rate` is omitted from a component spec. `json` writes a
  non-finite float as the non-standard literal `Infinity`, which would have
  made every capacity spec fail a strict reader, including those of models
  declared before the field existed.
