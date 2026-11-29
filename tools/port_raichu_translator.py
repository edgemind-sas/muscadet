"""Port RAICHU's muscadet translator into muscadet, mechanically.

Usage: port_raichu_translator.py <pyraichu/muscadet dir> <raichu python/tests/unit dir> <muscadet checkout>

The first directory is the ``pyraichu/muscadet`` package of an installed
release, the second the ``python/tests/unit`` directory of the same tag of
RAICHU's public repository.

The translator's five modules are copied under ``muscadet/engines/raichu/``
(the package body becomes ``model.py``), its tests under
``tests/engines_raichu/``. Only module paths are rewritten: the code is the
released one, so a later release ports by running this again.
"""

import pathlib
import re
import sys

src, tests, dest = map(pathlib.Path, sys.argv[1:4])
PKG = "muscadet.engines.raichu"
SUBMODULES = ("declare", "convert", "plugin", "engine")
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


def paths(text: str) -> str:
    """Rewrite every spelled module path, in code, strings and prose alike."""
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
for old, new in NAMES.items():
    text = relative((src / old).read_text(), old)
    (out / new).write_text(paths(text))

SKIP = {"test_muscadet_relays.py"}  # pyraichu's own deprecated aliases
tout = dest / "tests/engines_raichu"
tout.mkdir(parents=True, exist_ok=True)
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
    (tout / rel).write_text(paths(text))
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
            "        description=ENGINE_DESCRIPTION,\n"
            "        replace=True,\n"
            "    )\n",
            "        description=ENGINE_DESCRIPTION,\n"
            "        replace=True,\n"
            "        variable_names=variable_names,\n"
            "        translator=__name__,\n"
            "    )\n"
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
