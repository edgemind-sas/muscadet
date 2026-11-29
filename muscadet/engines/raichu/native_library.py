"""The native RAICHU library of muscadet's flow components.

A RAICHU library is a document of fragments a component type applies. This one
describes muscadet's flow components in RAICHU's own terms: the types the
translator's library route (:mod:`muscadet.engines.raichu.convert`) writes
apply its fragments, under the name ``muscadet``.

RAICHU ships the same library inside the engine, and reserves its name: a
library called ``muscadet`` handed to an engine that ships one is accepted when
it is that very library, at the engine's version, and refused when it differs.
Until an engine stops shipping it, this copy is therefore the one the engine
already holds, and the tests keep it so. Nothing reads it at a run yet: the
engine resolves the name to its own.

This module reads a file and imports no engine.
"""

import json
from importlib import resources
from typing import Any, Optional

#: The name the library carries, and the one a type imports it under.
LIBRARY_NAME = "muscadet"

#: What the file writes for its version: the engine stamps its own.
ENGINE_VERSION_PLACEHOLDER = "engine"

_FILE = "muscadet_library.json"


def native_library(version: Optional[str] = None) -> dict[str, Any]:
    """The library document, read afresh.

    Parameters
    ----------
    version : str, optional
        The version to stamp it with. An engine that ships this library takes
        it from outside at its own version only (``pyraichu.__version__``).
        Left out, the document keeps the placeholder the file carries.
    """
    text = resources.files(__package__).joinpath(_FILE).read_text(encoding="utf-8")
    document = json.loads(text)
    if version is not None:
        document["library"]["version"] = str(version)
    return document
