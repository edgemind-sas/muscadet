"""The modules of muscadet that still carry a live class, and no other.

muscadet hands its live classes to its engine translators kind by kind: the
logic gate, the controller, then the flow component and what it is made of.
This guard names the modules outside ``muscadet/engines/`` where a class
still descends from a cod3s base, and refuses any other. The list only
shrinks: a module that no longer carries one makes the guard fail until its
line is removed.

A second list names the modules outside the translators that still import an
engine or a translator, on the same rule.

Read statically, and through the package: a class is live when one of its
bases is written ``cod3s.X``, or carries the name of a class already found
live anywhere in muscadet. A base imported under another name escapes it,
and so does an import function called under another name, which muscadet
does nowhere.
"""

import ast
import pathlib

PACKAGE = pathlib.Path(__file__).resolve().parents[2] / "muscadet"

#: Where a class descends from a cod3s or PyCATSHOO base, and the family it
#: leaves with.
STILL_LIVE = {}

#: The translators: where a live class belongs.
TRANSLATORS = "engines/"

ENGINE_ROOTS = {"cod3s", "Pyc", "pyc", "Pycatshoo"}


def _from_a_translator(tree):
    """The names a module binds to something a translator defines."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and "engines" in (node.module or "").split(
            "."
        ):
            names |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module is None:
            names |= {a.asname or a.name for a in node.names if a.name == "engines"}
        elif isinstance(node, ast.Import):
            names |= {
                alias.asname or alias.name.split(".")[0]
                for alias in node.names
                if "engines" in alias.name.split(".") and alias.asname
            }
    return names


def _classes():
    """Every class outside the translators: module, name, bases, live bases."""
    exports = _engine_exports()
    for path in sorted(PACKAGE.rglob("*.py")):
        module = str(path.relative_to(PACKAGE))
        if module.startswith(TRANSLATORS):
            continue
        tree = ast.parse(path.read_text())
        translated = _from_a_translator(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = [ast.unparse(base) for base in node.bases]
                engine_bound = any(
                    base.split(".")[0] in ENGINE_ROOTS
                    or base.split(".")[0] in translated
                    or "engines" in base.split(".")
                    or (base.startswith("muscadet.") and base.split(".")[-1] in exports)
                    for base in bases
                )
                yield module, node.name, bases, engine_bound


def _engine_exports():
    """The names the package root resolves to an engine-bound class."""
    tree = ast.parse((PACKAGE / "__init__.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == "_ENGINE_EXPORTS" for target in node.targets
        ):
            return {key.value for key in node.value.keys}
    raise AssertionError("muscadet/__init__.py no longer carries _ENGINE_EXPORTS")


def _modules_with_a_live_class():
    classes = list(_classes())
    live = {name for _, name, _, engine_bound in classes if engine_bound}
    grown = True
    while grown:
        grown = False
        for _, name, bases, _ in classes:
            if name not in live and any(base.split(".")[-1] in live for base in bases):
                live.add(name)
                grown = True
    found = {}
    for module, name, _, _ in classes:
        if name in live:
            found.setdefault(module, []).append(name)
    return found


def test_the_guard_sees_the_live_classes_it_is_about():
    """Never satisfied for want of anything to read."""
    assert {"FlowIn", "Capacity", "build_system"} <= _engine_exports()
    assert "System" not in _engine_exports()
    # The rule declarations are written on the declarative base cod3s serves
    # among its schemas, which is no engine base.
    assert "rules.py" not in _modules_with_a_live_class()
    assert "System" not in _modules_with_a_live_class().get("system.py", [])
    assert (PACKAGE / TRANSLATORS / "pycatshoo" / "live_system.py").exists()

    def is_live(source):
        tree = ast.parse(source)
        translated = _from_a_translator(tree)
        base = ast.unparse(tree.body[-1].bases[0])
        return (
            base.split(".")[0] in ENGINE_ROOTS
            or base.split(".")[0] in translated
            or "engines" in base.split(".")
            or (
                base.startswith("muscadet.")
                and base.split(".")[-1] in _engine_exports()
            )
        )

    assert is_live("class X(muscadet.FlowContinuousOut): pass")
    assert is_live(
        "from .engines.pycatshoo import flow_component\nclass X(flow_component.ObjFlow): pass"
    )
    assert is_live(
        "from muscadet.engines.pycatshoo.flow_component import ObjFlow as L\nclass X(L): pass"
    )
    assert not is_live("import muscadet\nclass X(muscadet.ObjFlow): pass")


def test_no_module_outside_the_list_carries_a_live_class():
    unexpected = {
        module: classes
        for module, classes in _modules_with_a_live_class().items()
        if module not in STILL_LIVE
    }
    assert not unexpected, (
        f"these modules carry a class that descends from an engine base: "
        f"{unexpected}. muscadet declares a component and the engine "
        "distribution builds it"
    )


def test_a_module_that_carries_none_left_the_list():
    gone = sorted(set(STILL_LIVE) - set(_modules_with_a_live_class()))
    assert not gone, f"remove these lines from STILL_LIVE: {gone}"


def test_the_gate_and_the_controller_are_declarations():
    live = _modules_with_a_live_class()
    for module in ("logic_gate.py", "controller.py", "obj_ctrl.py", "ctrl_grammar.py"):
        assert module not in live
    assert "ObjLogicGate" not in live.get("obj_logic.py", [])


#: The modules outside the translators that still reach one. None imports a
#: translator at the top of the module: each resolves a name where it is asked
#: for. The list only shrinks.
STILL_IMPORTING_AN_ENGINE = {
    "__init__.py": "the engine-bound names of the package root, bound by name",
    "declare.py": "what reads or builds a live system, resolved on demand",
    "engine.py": "the declaration of a live system handed to an engine",
    "importers/cod3s_platform.py": "a live system built from an export",
    "kb/continuous.py": "the conduction law of an exchange, a translator object",
}


def _is_an_engine(name):
    bare = name.lstrip(".")
    return (
        bare.split(".")[0] == "Pycatshoo"
        or bare.startswith(("cod3s.pycatshoo", "cod3s.scripts"))
        or bare == "engines"
        or bare.startswith(("engines.", "muscadet.engines"))
    )


def _assigned_keys(module, name):
    """The string keys or elements of the literal ``name`` is assigned in ``module``."""
    for node in ast.walk(ast.parse((PACKAGE / module).read_text())):
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == name for target in node.targets
        ):
            items = getattr(node.value, "keys", None) or node.value.elts
            return {item.value for item in items}
    raise AssertionError(f"muscadet/{module} no longer carries {name}")


def _names_resolved_in_a_translator():
    """The names of the root, and of ``declare``, a translator defines."""
    submodules = {
        key
        for key, where in _submodule_paths().items()
        if where.startswith(TRANSLATORS.rstrip("/") + ".")
    }
    return (
        _engine_exports() | submodules,
        _assigned_keys("declare.py", "_LIVE_NAMES"),
    )


def _submodule_paths():
    tree = ast.parse((PACKAGE / "__init__.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == "_ENGINE_SUBMODULES"
            for target in node.targets
        ):
            return {
                key.value: value.value
                for key, value in zip(node.value.keys, node.value.values)
            }
    raise AssertionError("muscadet/__init__.py no longer carries _ENGINE_SUBMODULES")


def _reaches_a_translator(tree, root_names, declare_names):
    """Whether a module imports an engine, or reads a name a translator defines.

    A name is read through the package root (``muscadet.FlowIn``, ``from
    muscadet import FlowIn``, ``from . import ordering``) or through
    ``muscadet.declare`` (``declare.system_spec``, ``from .declare import
    build_system``): both resolve it in a translator.
    """
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = ("." * node.level) + (node.module or "")
            names = [base] + [
                f"{base}.{alias.name}".replace("..", ".") for alias in node.names
            ]
            imported = {alias.name for alias in node.names}
            if base in ("muscadet", ".", "..") and imported & root_names:
                return True
            if base.lstrip(".").split(".")[-1] == "declare" and imported & declare_names:
                return True
        elif isinstance(node, ast.Call) and getattr(
            node.func, "attr", getattr(node.func, "id", "")
        ) in ("import_module", "__import__"):
            return True  # an import by name is read as one
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "muscadet" and node.attr in root_names:
                return True
            if node.value.id == "declare" and node.attr in declare_names:
                return True
        if any(_is_an_engine(name) for name in names):
            return True
    return False


def _modules_importing_an_engine():
    root_names, declare_names = _names_resolved_in_a_translator()
    found = set()
    for path in sorted(PACKAGE.rglob("*.py")):
        module = str(path.relative_to(PACKAGE))
        if module.startswith(TRANSLATORS):
            continue
        if _reaches_a_translator(
            ast.parse(path.read_text()), root_names, declare_names
        ):
            found.add(module)
    return found


def test_the_guard_reads_a_name_resolved_in_a_translator():
    root_names, declare_names = _names_resolved_in_a_translator()
    assert {"FlowIn", "ordering", "build_system"} <= root_names
    assert "System" not in root_names
    assert "obj_ctrl" not in root_names
    assert {"system_spec", "build_component"} <= declare_names

    def reaches(source):
        return _reaches_a_translator(ast.parse(source), root_names, declare_names)

    assert reaches("from . import ordering")
    assert reaches("from muscadet import FlowIn")
    assert not reaches("from muscadet import System")
    assert reaches("import muscadet\nmuscadet.FlowContinuousOut")
    assert reaches("from .declare import build_system")
    assert reaches("from . import declare\ndeclare.system_spec")
    assert reaches("import importlib\nimportlib.import_module('Pycatshoo')")
    assert reaches("def f():\n    import Pycatshoo")
    assert not reaches("from .declare import check_system_spec")
    assert not reaches("import muscadet\nmuscadet.ObjFlow")


def test_no_module_of_the_body_imports_a_translator_at_its_top():
    """Reached where a name is asked for, never when the module is loaded."""
    for path in sorted(PACKAGE.rglob("*.py")):
        module = str(path.relative_to(PACKAGE))
        if module.startswith(TRANSLATORS):
            continue
        for node in ast.parse(path.read_text()).body:
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = ("." * node.level) + (node.module or "")
                names = [base] + [f"{base}.{alias.name}" for alias in node.names]
            assert not any(_is_an_engine(name) for name in names), (
                f"muscadet/{module} imports {names} when it is loaded"
            )


def test_no_module_outside_the_translators_imports_an_engine():
    unexpected = sorted(_modules_importing_an_engine() - set(STILL_IMPORTING_AN_ENGINE))
    assert not unexpected, (
        f"these modules reach an engine or a translator: {unexpected}. An "
        "engine is driven under muscadet/engines/ and nowhere else"
    )


def test_a_module_that_imports_none_left_that_list():
    gone = sorted(set(STILL_IMPORTING_AN_ENGINE) - _modules_importing_an_engine())
    assert not gone, f"remove these lines from STILL_IMPORTING_AN_ENGINE: {gone}"
