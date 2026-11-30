# Coding Conventions

## General conventions
### Python Style
- Use 4 spaces for indentation
- Maximum line length of 88 characters (Black formatter standard)
- Use docstrings for all classes and methods
- Include type hints for function parameters and return values
- Use pydantic >= 2.7 style everytime it is possible to design classes
- Use snake_case for variables and function names
- Use CamelCase for class names

### Import Order
- Standard library imports first
- Third-party library imports second
- Local application imports last
- Within each group, imports should be alphabetized

### Documentation
- All public methods and classes should have docstrings
- Use triple quotes for docstrings
- Include parameter descriptions in docstrings
- Use english for code documentation and git repo commit

### Error Handling
- Use specific exception types rather than generic exceptions
- Include descriptive error messages

### Testing
- Use pytest for testing
- Test files should be named test_*.py
- Run the suite through the project environment (`uv sync` once, then
  `uv run pytest` or `.venv/bin/python -m pytest`). muscadet pins Python
  `>=3.10,<3.11` because PyCATSHOO ships native libraries built for it, and the
  root `conftest.py` refuses a run under any interpreter that cannot import
  PyCATSHOO and cod3s rather than letting every test module fail on the same
  import
- PyCATSHOO comes from neither `uv sync` nor the lock file: it is found through
  `PYTHONPATH` (its `Core/lib` and `addsOn`) and loaded through
  `LD_LIBRARY_PATH` (`Core/lib` and `ThirdParty/lib`), which an interactive
  shell profile sets and nothing else does. A command that runs the suite
  outside a login shell must therefore carry that environment itself, ahead of
  the interpreter: `export PYCATSHOO_DIR=<install> && . "$PYCATSHOO_DIR/pycatshoorc" && ...`
  sources PyCATSHOO's own rc file, which prefixes both variables from that one
  path rather than retyping three. This is not hypothetical: the integration
  check runs from a systemd user service, which reads no profile, and a line
  that leaves the environment out ends in 0.3 s on the `conftest.py` refusal
  naming `Pycatshoo`, having run no test at all
- The translators live in muscadet, under `muscadet/engines/`: one package per
  engine, registered through muscadet's own `muscadet.engines` entry point.
  Nothing outside that package imports an engine, and a live class that leaves
  the body of muscadet goes there, in the same commit as the declaration that
  replaces it. A kind handed to the engine is tested through the translator
  (`tests/engines_pycatshoo/`); a test that needs a live class of that kind
  derives it from the translator's own class
- The RAICHU translator (`muscadet/engines/raichu/`) writes a model declared
  in muscadet as a native RAICHU model, and nothing more: the engine is
  RAICHU's, reached through `pyraichu`, which muscadet lists as a dev
  dependency and never as a dependency. The translator is muscadet's own:
  RAICHU ships none, so its code and its tests (`tests/engines_raichu/`) are
  edited here like any other module. It reads the engine through `pyraichu`'s
  public surface only (loading and running a model, the plugin registry, the
  library loader), and is written for one release of the engine,
  `ENGINE_RELEASE` in `muscadet/engines/raichu/engine.py`, which moves with
  the dev `pyraichu` pin. Those tests need no PyCATSHOO and run under
  `--no-engine`. The pages under `docs/manual/raichu/` document it, and their
  code blocks run (`tests/engines_raichu/test_translator_docs_001.py`). The
  native library beside the translator (`muscadet_library.json`, the
  fragments the converted types apply under the name `muscadet`) is
  muscadet's own too, and is edited here: the engine ships `std` alone, and
  whoever expands a document importing `muscadet` supplies the library
  (`native_library()`, `Conversion.libraries`). It carries a version of its
  own, which is not muscadet's: any change to `muscadet_library.json` moves
  the `version` it writes and adds a line to the digest table of
  `tests/engines_raichu/test_native_library_001.py`, which fails on a file
  that changed under an unchanged version. Its fragments are documented in
  `docs/manual/raichu/native-library.md`, edited with them
- The body of muscadet reads `cod3s.specs` and `cod3s.results`, and nothing
  else of cod3s: what runs a model is read under `muscadet/engines/`. A name
  the body needs from the engine side is asked of the registered engines
  (`muscadet.engine`), never imported
- `muscadet.System` is the declaration of a system; the live system of an
  engine is named from its translator (`muscadet.engines.pycatshoo.System`). A
  test that reads the engine state, steps a session or deletes the system is
  written on the live system. A test of what a model DECLARES is written on
  the declaration, and goes under `tests/engine_free/` when it builds nothing
- The translator has two halves. What registers it and reads a document
  (`engine.py`, `study.py`, `session.py`, `system.py`, `components.py`,
  `document.py`) loads where the engine is absent, so that listing the
  installed engines needs none: these modules import a live module inside the
  function that uses it. What drives the engine (`live_system.py`,
  `ordering.py`, the flow, capacity and controller classes) imports it at the
  top. The small modules both halves read (`initial_state.py`,
  `mode_signals.py`, `rule_mode.py`, `variables.py`) follow the first rule
- The engine-free part of the suite is `tests/engine_free/`, and it runs on
  request with `uv run pytest --no-engine`, in a process where PyCATSHOO is
  made unimportable. A test goes there when it reads documents and builds
  nothing: checking a declaration, parsing an export, reading the registry.
  It must hold with the engine present too, since the ordinary suite collects
  the directory as well. A missing engine never selects this subset by itself:
  the ordinary run stays refused by name, so that an environment that lost
  PyCATSHOO cannot shrink the suite to a dozen tests and report green
- muscadet's declarative modules import no engine-bound module at module
  level: `declare`, `package_declaration`, `engine`, `importers`, `profile`,
  `conformance`, `ctrl_grammar`, `combine_policies`, `common`, `rules`,
  `initial_state`, `logic_gate`. A function of `declare` that READS a live system or BUILDS
  one imports the class it needs where it uses it.
  `tests/test_import_without_engine.py` is the guard
- A platform export reaches a system declaration by two roads, and the suite
  reads every export it materialises by both. The live road builds the system
  on the engine and reads it back; the pure road,
  `muscadet.package_declaration`, writes the document from the parse context
  and creates no engine object. `tests/double_reading.py`, installed by the
  root `conftest.py`, compares the two documents and the catalogue of exposed
  names after every `apply_to_system`, and fails the test that built the
  system on any difference. So a change to what a flow, a capacity, a rule
  set or a controller declares or exposes is made on both roads in the same
  commit: the engine-side class, and the two tables of
  `muscadet.package_declaration` (`DECLARATION_DEFAULTS`, and the catalogue
  behind `component_catalogue`). A difference that is meant to stay is
  recorded in `muscadet.conformance`, with its cause
- Test configuration lives in `pyproject.toml` alone. pytest reads the first
  inifile it finds and never merges two, so adding a `pytest.ini`,
  `tox.ini` or `setup.cfg` section beside it silently disables `testpaths`,
  the registered markers and `addopts`
- Keep the collection patterns at pytest's defaults (`python_functions` is
  `test*`, not `test_*`: the sibling tests of `examples/rbd_0*` name their
  function `def test()`). A narrowed pattern does not fail, it collects fewer
  tests and says nothing; `tests/test_suite_configuration_001.py` asserts that
  every test file of the repository, under either of pytest's default names,
  still yields at least one test
- `pytest` with no argument is scoped to `tests/` by `testpaths`. The sibling
  tests under `examples/` are run on demand (`pytest examples/<name>`), in a
  process of their own: PyCATSHOO state is process-global, and an example
  collected alongside the suite changes the outcome of tests that pass without
  it

### Delivery
- muscadet has a single maintainer, so a pull request is opened AND merged by
  its author as soon as the checks below pass; no reviewer approval is
  awaited. The checks are the full suite green under the project environment,
  and `examples/` showing no failure that `master` does not already show
- Work happens on a feature branch (`fix/<topic>`, `feat/<topic>`), in a
  dedicated git worktree when several pieces of work run in parallel; the main
  checkout stays on `master`
- A pull request is merged with a merge commit, not squashed or rebased, so
  each step of the branch stays readable in the history
- A change that ships bumps `muscadet/version.py` (patch for a fix that
  changes no behaviour a model relies on, minor otherwise) and adds its entry
  at the top of `CHANGELOG.md` in the same pull request
- A change to the system declaration format also bumps
  `declare.SYSTEM_SPEC_VERSION` by the rule written beside it
- After the merge: an annotated tag `X.Y.Z` with the message
  `muscadet X.Y.Z` on the merge commit, pushed to `origin`; the feature
  branch deleted locally and on the remote, and its worktree removed

## Project specific coventions
### Flow Classes
- Flow classes should inherit from appropriate base classes
- Flow classes should implement all required methods
- Use consistent naming for flow variables (var_fed, var_prod, etc.)
- Discrete flow classes are canonically named `FlowDiscrete*`; the former
  `FlowIn` / `FlowOut` / `FlowOutTempo` / `FlowOutOnTrigger` names remain as
  permanent aliases inside the canonical inheritance chain. Never rewrite
  existing code from a legacy name to its canonical one.
- Continuous flow classes are named `FlowContinuous*` and reuse the same
  `var_fed` naming, plus `var_demand` for the upstream demand channel
