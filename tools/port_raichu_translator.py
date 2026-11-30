"""Port RAICHU's muscadet translator into muscadet, mechanically.

Usage: port_raichu_translator.py <release> <pyraichu/muscadet dir> <raichu python/tests/unit dir> <muscadet checkout>

``release`` is the pyraichu version ported (``0.147.1``). The first directory
is the ``pyraichu/muscadet`` package of that installed release, the second the
``python/tests/unit`` directory of the same tag of RAICHU's public repository.

The translator's modules are copied under ``muscadet/engines/raichu/``
(the package body becomes ``model.py``), its tests under
``tests/engines_raichu/``. Only module paths are rewritten: the code is the
released one, so a later release ports by running this again.
"""

import pathlib
import re
import sys

release = sys.argv[1]
src, tests, dest = map(pathlib.Path, sys.argv[2:5])
PKG = "muscadet.engines.raichu"
#: Every module of the released package: the body becomes ``model.py``, the
#: others keep their names (from 0.145.2 the authoring layer is split into
#: private modules by family).
SUBMODULES = tuple(sorted(path.stem for path in src.glob("*.py") if path.stem != "__init__"))
assert {"declare", "convert", "plugin", "engine"} <= set(SUBMODULES), SUBMODULES
NAMES = {"__init__.py": "model.py", **{f"{m}.py": f"{m}.py" for m in SUBMODULES}}


def _from_package(match: re.Match) -> str:
    """``from pyraichu.muscadet import a, b``: submodules come from the package,
    anything else from the model module."""
    names = [n.strip() for n in match.group(2).split(",")]
    heads = {n.split(" as ")[0].strip() for n in names}
    if heads <= set(SUBMODULES):
        return f"{match.group(1)}from {PKG} import {match.group(2)}"
    if heads & set(SUBMODULES):
        raise SystemExit(f"mixed import: {match.group(0)!r}")
    return f"{match.group(1)}from {PKG}.model import {match.group(2)}"


#: What must be left nowhere once a file is ported: a path of the translator
#: that moved. A file that kept one would run, or test, the wheel's copy.
LEFT_BEHIND = re.compile(
    r"pyraichu\.muscadet|pyraichu\.plugins\.muscadet|from pyraichu import[^\n]*\bmuscadet"
    r"|from pyraichu\.plugins import[^\n]*\bmuscadet"
)


def checked(text: str, where: str) -> str:
    left = LEFT_BEHIND.search(text)
    assert left is None, f"{where}: {left.group(0)!r} was not ported"
    return text


def paths(text: str) -> str:
    """Rewrite every spelled module path, in code, strings and prose alike."""
    # The one-line rule below does not read a parenthesised import: refused
    # rather than rewritten wrongly.
    assert not re.search(r"from pyraichu\.muscadet import \(", text), "parenthesised import"
    text = re.sub(r"(^\s*)from pyraichu\.muscadet import ([^\n(]+)$", _from_package, text, flags=re.M)
    text = text.replace("pyraichu.muscadet_engine", f"{PKG}.engine")
    text = text.replace("pyraichu.plugins.muscadet", f"{PKG}.plugin")
    text = re.sub(r"pyraichu\.muscadet\.(%s)\b" % "|".join(SUBMODULES), rf"{PKG}.\1", text)
    text = re.sub(r"import pyraichu\.muscadet as (\w+)", rf"import {PKG}.model as \1", text)
    text = text.replace("pyraichu.muscadet", f"{PKG}.model")
    return text


def relative(text: str, name: str) -> str:
    """Rewrite the relative imports of one translator module."""
    text = re.sub(r"^(\s*)from \.\. import muscadet as (\w+)$", r"\1from . import model as \2", text, flags=re.M)
    text = re.sub(r"^(\s*)from \.\. import muscadet$", r"\1from . import model as muscadet", text, flags=re.M)
    text = re.sub(r"^(\s*)from \.\. import ", r"\1from pyraichu import ", text, flags=re.M)
    text = re.sub(r"^(\s*)from \.\.(\w)", r"\1from pyraichu.\2", text, flags=re.M)
    if name == "engine.py":
        text, n = re.subn(r"^from \. import run_explained$", "from .model import run_explained", text, flags=re.M)
        assert n == 1
    assert not re.search(r"^\s*from \.\.", text, flags=re.M), name
    return text


out = dest / "muscadet/engines/raichu"
out.mkdir(parents=True, exist_ok=True)
# A module the release dropped must not outlive the port. What muscadet wrote
# here itself stays.
OWN = {"__init__.py", "native_library.py"}
for stale in out.glob("*.py"):
    if stale.name not in OWN and stale.name not in NAMES.values():
        stale.unlink()
for old, new in NAMES.items():
    text = relative((src / old).read_text(), old)
    (out / new).write_text(checked(paths(text), old))

SKIP = {"test_muscadet_relays.py"}  # pyraichu's own deprecated aliases
tout = dest / "tests/engines_raichu"
tout.mkdir(parents=True, exist_ok=True)
# A test the release dropped must not outlive the port. The tests written in
# muscadet (``*_001.py``) are not the port's and stay.
for stale in tout.glob("*.py"):
    if not stale.name.endswith("_001.py"):
        stale.unlink()
ported = []
for path in sorted(tests.rglob("*")):
    if path.is_dir() or "__pycache__" in path.parts:
        continue
    rel = path.relative_to(tests)
    if path.suffix != ".py":
        # Fixtures travel with the tests that read them.
        (tout / rel).parent.mkdir(parents=True, exist_ok=True)
        (tout / rel).write_bytes(path.read_bytes())
        continue
    if path.name in SKIP:
        continue
    text = path.read_text()
    uses = re.search(r"pyraichu\.muscadet|pyraichu import .*muscadet|muscadet_engine|plugins\.muscadet|import muscadet|from muscadet", text)
    if not uses and path.name != "conftest.py":
        continue
    # The helpers module cannot be called conftest here: muscadet's root
    # conftest already owns that module name.
    text = text.replace("from conftest import", "from raichu_helpers import")
    if rel.name == "conftest.py":
        rel = rel.with_name("raichu_helpers.py")
    (tout / rel).parent.mkdir(parents=True, exist_ok=True)
    (tout / rel).write_text(checked(paths(text), str(rel)))
    ported.append(str(rel))
print(len(ported), "test files ported")

# What the move itself changes in a test: who advertises the engine, and what
# importing it costs. Exact replacements, each one asserted.
EDITS = {
    "test_muscadet_engine.py": [
        (
            '        distribution = importlib.metadata.distribution("pyraichu")\n'
            "    except importlib.metadata.PackageNotFoundError:\n"
            '        pytest.skip("pyraichu is on the path but not installed as a distribution")\n',
            '        distribution = importlib.metadata.distribution("muscadet")\n'
            "    except importlib.metadata.PackageNotFoundError:\n"
            '        pytest.skip("muscadet is on the path but not installed as a distribution")\n',
        ),
        (
            f'    assert advertised == {{engine.ENGINE_NAME: "{PKG}.engine:register"}}\n',
            f'    assert advertised[engine.ENGINE_NAME] == "{PKG}.engine:register"\n',
        ),
        (
            "def test_importing_pyraichu_does_not_import_muscadet():\n"
            '    """The mirror of muscadet\'s own guard, on the side that ships in wheels.\n'
            "\n"
            "    In a subprocess because the assertion is about a fresh interpreter: this\n"
            "    one has imported half the package already.\n"
            '    """\n'
            "    probe = (\n"
            f'        "import sys, pyraichu, {PKG}.engine, {PKG}.declare;"\n'
            "        \"assert 'muscadet' not in sys.modules, sorted(sys.modules)\"\n"
            "    )\n",
            "def test_importing_the_translator_package_does_not_import_the_engine():\n"
            '    """Listing what muscadet translates costs no engine.\n'
            "\n"
            "    In a subprocess because the assertion is about a fresh interpreter: this\n"
            "    one has imported half the package already.\n"
            '    """\n'
            "    probe = (\n"
            f'        "import sys, muscadet, {PKG};"\n'
            "        \"assert 'pyraichu' not in sys.modules\"\n"
            "    )\n",
        ),
        ("import pyraichu\n", f"import pyraichu\nimport {PKG}.model\n"),
    ],
}
# The authoring layer is the package body and its private modules: here the
# body is ``model.py``, beside them rather than above them.
EDITS["test_muscadet_review_fixes.py"] = [
    (
        '    names = sorted(path.stem for path in package.glob("_*.py"))\n'
        "    return [\n"
        '        mu if name == "__init__" else importlib.import_module(f"{mu.__name__}.{name}")\n'
        "        for name in names\n"
        "    ]\n",
        '    names = sorted(path.stem for path in package.glob("_*.py") if path.stem != "__init__")\n'
        '    return [mu] + [importlib.import_module(f"{mu.__package__}.{name}") for name in names]\n',
    ),
]
for name, edits in EDITS.items():
    path = tout / name
    text = path.read_text()
    for old, new in edits:
        assert text.count(old) == 1, (name, old[:60])
        text = text.replace(old, new)
    path.write_text(text)

# What muscadet adds to the translator it received: the engine says at the
# extension point how it spells the variables muscadet names, and which module
# its translation is read from.
SOURCE_EDITS = {
    "engine.py": [
        (
            "**The modeller never names pyraichu.** This module is advertised under the\n"
            "``muscadet.engines`` entry point group of the ``pyraichu`` distribution, so an\n"
            "installed pyraichu is a registered engine and nothing has to be imported to\n"
            "select it. Installing the package IS the registration; :func:`register` is the\n"
            "hook muscadet calls, and is also there for a caller who would rather register\n"
            "explicitly.\n",
            "**The modeller never names pyraichu.** This module is advertised under the\n"
            "``muscadet.engines`` entry point group by muscadet itself, so an installed\n"
            "pyraichu is a registered engine and nothing has to be imported to select it.\n"
            ":func:`register` is the hook muscadet calls, and is also there for a caller\n"
            "who would rather register explicitly.\n",
        ),
        (
            f"`{PKG}.model` is where the declaration lands\n"
            "--------------------------------------------------\n",
            f"`{PKG}.model` is where the declaration lands\n"
            + "-" * len(f"`{PKG}.model` is where the declaration lands")
            + "\n",
        ),
        (
            "Kept import-light: importing pyraichu must not import muscadet, and does not.\n"
            "`muscadet` is reached inside :func:`register` alone, which nobody calls before\n"
            "muscadet is the thing doing the calling.\n",
            "muscadet's extension point is reached inside :func:`register` alone.\n",
        ),
        (
            "#: Written out rather than imported from muscadet, which importing pyraichu\n"
            "#: must not do. The two spellings cannot drift in silence:",
            "#: Written out, as the release this translator comes from wrote it. The two\n"
            "#: spellings cannot drift in silence:",
        ),
        (
            "    import muscadet\n"
            "\n"
            "    muscadet.register_engine(\n"
            "        name=ENGINE_NAME,\n"
            "        simulate=simulate,\n"
            "        isimu_start=isimu_start,\n"
            "        description=ENGINE_DESCRIPTION,\n"
            "        replace=True,\n"
            "    )\n",
            "    import muscadet\n"
            "\n"
            "    translator = translator_for_the_installed_engine()\n"
            "    muscadet.register_engine(\n"
            "        name=ENGINE_NAME,\n"
            "        simulate=translator.simulate,\n"
            "        isimu_start=translator.isimu_start,\n"
            "        description=ENGINE_DESCRIPTION,\n"
            "        replace=True,\n"
            "        variable_names=_variable_names_of(translator),\n"
            "        translator=translator.__name__,\n"
            "    )\n"
            "\n"
            "\n"
            "#: The pyraichu release this translator was taken from.\n"
            f"PORTED_RELEASE = {release!r}\n"
            "\n"
            "\n"
            "def translator_for_the_installed_engine() -> Any:\n"
            '    """This module, or the wheel\'s own translator where the wheel is another release.\n'
            "\n"
            "    The code here is the translator of ONE release of RAICHU, and it runs on\n"
            "    whatever pyraichu is installed. On another release it would translate for\n"
            "    an engine it was not written for, and nothing would say so. A wheel of\n"
            "    another release that still ships a translator of its own ships the one\n"
            "    that matches its engine: it keeps the run. A wheel that ships none leaves\n"
            "    this one.\n"
            '    """\n'
            "    import sys\n"
            "\n"
            "    import pyraichu\n"
            "\n"
            "    if getattr(pyraichu, \"__version__\", None) == PORTED_RELEASE:\n"
            "        return sys.modules[__name__]\n"
            "    try:\n"
            "        from pyraichu.muscadet import engine as of_the_wheel\n"
            "    except ImportError:\n"
            "        return sys.modules[__name__]\n"
            "    return of_the_wheel\n"
            "\n"
            "\n"
            "def _variable_names_of(translator: Any) -> Any:\n"
            '    """How ``translator`` spells the variables of one declared component."""\n'
            "\n"
            "    def names(component: Mapping[str, Any]) -> dict[str, str]:\n"
            "        return {\n"
            "            **translator.capacity_content_variables(component),\n"
            "            **translator.controller_signal_variables(component),\n"
            "            **translator.flow_demand_variables(component),\n"
            "        }\n"
            "\n"
            "    return names\n"
            "\n"
            "\n"
            "def variable_names(component: Mapping[str, Any]) -> dict[str, str]:\n"
            '    """The variables of one declared component RAICHU spells otherwise.\n'
            "\n"
            "    ``{muscadet's name: RAICHU's name}``: the quantity a capacity holds, a\n"
            "    controller's boolean output and the demand of a continuous flow. What\n"
            "    muscadet's extension point hands whoever reads a session of this engine\n"
            "    (:func:`muscadet.engine.engine_variable_names`).\n"
            '    """\n'
            "    return {\n"
            "        **capacity_content_variables(component),\n"
            "        **controller_signal_variables(component),\n"
            "        **flow_demand_variables(component),\n"
            "    }\n",
        ),
    ],
}
for name, edits in SOURCE_EDITS.items():
    path = out / name
    text = path.read_text()
    for old, new in edits:
        assert text.count(old) == 1, (name, old[:60])
        text = text.replace(old, new)
    path.write_text(text)
