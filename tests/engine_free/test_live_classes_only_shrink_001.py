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
which muscadet does nowhere.
"""

import ast
import pathlib

PACKAGE = pathlib.Path(__file__).resolve().parents[2] / "muscadet"

#: Where a class descends from a cod3s or PyCATSHOO base, and the family it
#: leaves with.
STILL_LIVE = {
    "rules.py": "rule declarations, on the declarative base cod3s still carries",
    "system.py": "the system",
}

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
    assert {"FlowIn", "Capacity", "System"} <= _engine_exports()
    assert "System" in _modules_with_a_live_class()["system.py"]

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


#: The modules outside the translators that still import an engine, or a
#: translator. The system is live until it is declared in turn, and what
#: reads it with it. The list only shrinks.
STILL_IMPORTING_AN_ENGINE = {
    "__init__.py": "the engine-bound names of the package root, bound by name",
    "common.py": "the type of a PyCATSHOO variable, read where one is created",
    "declare.py": "reading a live component back into a declaration",
    "ordering.py": "the equation order, read on the live system",
    "system.py": "the system",
}


def _is_an_engine(name):
    bare = name.lstrip(".")
    return (
        bare.split(".")[0] == "Pycatshoo"
        or bare.startswith(("cod3s.pycatshoo", "cod3s.scripts"))
        or bare == "engines"
        or bare.startswith(("engines.", "muscadet.engines"))
    )


def _modules_importing_an_engine():
    found = set()
    for path in sorted(PACKAGE.rglob("*.py")):
        module = str(path.relative_to(PACKAGE))
        if module.startswith(TRANSLATORS):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = ("." * node.level) + (node.module or "")
                names = [base] + [
                    f"{base}.{alias.name}".replace("..", ".") for alias in node.names
                ]
            elif isinstance(node, ast.Call) and getattr(
                node.func, "attr", getattr(node.func, "id", "")
            ) in ("import_module", "__import__"):
                names = ["Pycatshoo"]  # an import by name is read as one
            if any(_is_an_engine(name) for name in names):
                found.add(module)
    return found


def test_no_module_outside_the_translators_imports_an_engine():
    unexpected = sorted(_modules_importing_an_engine() - set(STILL_IMPORTING_AN_ENGINE))
    assert not unexpected, (
        f"these modules import an engine or a translator: {unexpected}. An "
        "engine is imported under muscadet/engines/ and nowhere else"
    )


def test_a_module_that_imports_none_left_that_list():
    gone = sorted(set(STILL_IMPORTING_AN_ENGINE) - _modules_importing_an_engine())
    assert not gone, f"remove these lines from STILL_IMPORTING_AN_ENGINE: {gone}"
