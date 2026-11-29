"""The body of muscadet reads the schemas and the results of cod3s, and nothing else.

cod3s carries two things: schemas shared by every modelling library (studies,
modes, laws, conditions, naming, the declarative base class) and results
(sequences), and the code that runs a model on PyCATSHOO. muscadet describes
a model on the first; only its engine translators (``muscadet/engines/``)
read the second.

Read statically. A name reached through an alias of the cod3s package
(``import cod3s as c``) escapes it, which muscadet does nowhere.
"""

import ast
import pathlib

PACKAGE = pathlib.Path(__file__).resolve().parents[2] / "muscadet"

#: The translators: where the part of cod3s that runs a model is read.
TRANSLATORS = "engines/"

#: The parts of cod3s the body of muscadet may read.
ALLOWED = ("cod3s.specs", "cod3s.results")


def _allowed(name):
    return any(name == root or name.startswith(root + ".") for root in ALLOWED)


def _cod3s_reads(tree):
    """Every dotted cod3s name a module imports or reads, in full."""
    inner = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            inner.add(id(node.value))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names if a.name.split(".")[0] == "cod3s"}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            if (node.module or "").split(".")[0] == "cod3s":
                found |= {f"{node.module}.{alias.name}" for alias in node.names}
        elif isinstance(node, ast.Attribute) and id(node) not in inner:
            dotted = ast.unparse(node)
            if dotted.split(".")[0] == "cod3s":
                found.add(dotted)
        elif isinstance(node, ast.Name) and node.id == "cod3s" and id(node) not in inner:
            # The package itself, handed around: ``getattr(cod3s, ...)``.
            found.add("cod3s")
        elif isinstance(node, ast.Call):
            called = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if called in ("import_module", "__import__") and node.args:
                target = node.args[0]
                if isinstance(target, ast.Constant) and str(target.value).split(".")[0] == "cod3s":
                    found.add(str(target.value))
            if called == "get_subclasses":
                # The declarative base reaches the whole live tree.
                found.add("cod3s.<live subclass tree>")
    return found


def _offences():
    found = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        module = str(path.relative_to(PACKAGE))
        if module.startswith(TRANSLATORS):
            continue
        bad = sorted(
            name
            for name in _cod3s_reads(ast.parse(path.read_text()))
            if not _allowed(name)
        )
        if bad:
            found[module] = bad
    return found


def test_the_reader_sees_each_way_of_reaching_cod3s():
    def reads(source):
        return _cod3s_reads(ast.parse(source))

    assert reads("import cod3s") == {"cod3s"}
    assert reads("import cod3s.pycatshoo.system") == {"cod3s.pycatshoo.system"}
    assert reads("from cod3s import ObjCOD3S") == {"cod3s.ObjCOD3S"}
    assert reads("from cod3s.core import ObjCOD3S") == {"cod3s.core.ObjCOD3S"}
    assert reads("import cod3s.specs.mode_law\ncod3s.PycComponent.get_subclasses()") == {
        "cod3s.specs.mode_law",
        "cod3s.PycComponent.get_subclasses",
        "cod3s.<live subclass tree>",
    }
    assert reads("def f():\n    from cod3s.scripts.study_runner import run_study") == {
        "cod3s.scripts.study_runner.run_study"
    }
    assert reads("import cod3s.specs.mode_law\nx = getattr(cod3s, 'PycSystem')") == {
        "cod3s.specs.mode_law",
        "cod3s",
    }
    assert reads("import importlib\nimportlib.import_module('cod3s.pycatshoo')") == {
        "cod3s.pycatshoo"
    }
    assert reads("ObjCOD3S.get_subclasses()") == {"cod3s.<live subclass tree>"}
    assert not _allowed("cod3s") and not _allowed("cod3s.specsx.y")
    assert _allowed("cod3s.specs.base.ObjCOD3S") and _allowed("cod3s.results.sequence")


def test_the_body_of_muscadet_does_read_cod3s():
    """Never satisfied for want of anything to read."""
    read = {
        name
        for path in PACKAGE.rglob("*.py")
        if not str(path.relative_to(PACKAGE)).startswith(TRANSLATORS)
        for name in _cod3s_reads(ast.parse(path.read_text()))
    }
    assert "cod3s.specs.base.ObjCOD3S" in read
    assert any(name.startswith("cod3s.specs.mode_law") for name in read)


def test_the_body_of_muscadet_reads_only_the_schemas_and_the_results_of_cod3s():
    offences = _offences()
    assert not offences, (
        f"these modules read cod3s outside {' and '.join(ALLOWED)}: {offences}. "
        "What runs a model is read by an engine translator (muscadet/engines/)"
    )


def test_a_mode_class_muscadet_does_not_list_is_asked_of_the_engines(monkeypatch):
    """The live subclass tree is an engine's, and muscadet asks for it."""
    import muscadet.engine as engine
    from muscadet.declare import ComponentSpecError, ModeClassUnresolvedError, _mode_class

    class ModellerOwnMode:
        pass

    # No reference engine, and nothing discovered: the registry alone speaks.
    monkeypatch.setattr(engine, "_ENGINES", {})
    monkeypatch.setattr(engine, "_DISCOVERED", True)
    monkeypatch.setattr(engine, "_reference_component_classes", lambda: None)

    engine.register_engine("no-classes", simulate=lambda spec: None)
    assert engine.engine_component_classes() is None
    try:
        _mode_class("ModellerOwnMode", "Failure mode X")
    except ModeClassUnresolvedError as error:
        assert "not installed here" in str(error)
    else:
        raise AssertionError("a class was resolved where no engine declares any")

    engine.register_engine(
        "with-classes",
        simulate=lambda spec: None,
        component_classes=lambda: {"ModellerOwnMode": ModellerOwnMode, "Shared": 1},
    )
    assert engine.engine_component_classes()["ModellerOwnMode"] is ModellerOwnMode
    try:
        _mode_class("NoSuchClass", "Failure mode X")
    except ComponentSpecError as error:
        assert "names no component class" in str(error)
    else:
        raise AssertionError("a class no engine defines was resolved")

    # The reference engine's own tree is asked whatever the registry holds,
    # and no other engine takes one of its names over.
    monkeypatch.setattr(engine, "_reference_component_classes", lambda: {"Shared": 2})
    engine._ENGINES.clear()
    assert engine.engine_component_classes() == {"Shared": 2}
    engine.register_engine(
        "late", simulate=lambda spec: None, component_classes=lambda: {"Shared": 3}
    )
    assert engine.engine_component_classes()["Shared"] == 2


def test_an_absent_engine_is_told_from_a_broken_one():
    from muscadet.engine import EngineNotAvailableError, is_missing_engine

    absent = ModuleNotFoundError("No module named 'Pycatshoo'", name="Pycatshoo")
    wrapped = ImportError("an engine-bound name was reached")
    wrapped.__cause__ = absent

    assert is_missing_engine(absent)
    assert is_missing_engine(wrapped)
    assert is_missing_engine(EngineNotAvailableError("x"))
    # The error cod3s raises in the place of the missing module, chained to it.
    import cod3s._engine

    theirs = cod3s._engine.EngineNotAvailableError("cod3s.PycSystem needs PyCATSHOO")
    theirs.__cause__ = absent
    assert is_missing_engine(theirs)
    assert not is_missing_engine(ModuleNotFoundError("no numpy", name="numpy"))
    assert not is_missing_engine(ImportError("libPycatshoo.so: cannot open shared object file"))
