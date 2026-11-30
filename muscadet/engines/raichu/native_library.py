"""The native RAICHU library of muscadet's flow components.

A RAICHU library is a document of fragments a component type applies. This one
describes muscadet's flow components in RAICHU's own terms: boolean and
continuous flows, logic gates, volumes, rule sets. The types the translator's
library route (:mod:`muscadet.engines.raichu.convert`) writes apply its
fragments, under the name ``muscadet``.

The library is muscadet's own. RAICHU ships none and reserves no name for it:
whoever expands a document that imports ``muscadet`` hands this one to the
engine beside it (:func:`native_library`), as the translator does.

It carries a version of its own, written in the file, which moves when the
file does and not with muscadet's releases: a store that froze the library a
model was written against names it by that version.

This module reads a file and imports no engine.
"""

import json
from importlib import resources
from typing import Any

#: The name the library carries, and the one a type imports it under.
LIBRARY_NAME = "muscadet"

_FILE = "muscadet_library.json"


def native_library() -> dict[str, Any]:
    """The library document, read afresh: the caller may alter its copy."""
    text = resources.files(__package__).joinpath(_FILE).read_text(encoding="utf-8")
    return json.loads(text)


def library_version() -> str:
    """The version the library document carries."""
    return str(native_library()["library"]["version"])
