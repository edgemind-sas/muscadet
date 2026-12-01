"""The native library of the flow components is muscadet's own.

Written in muscadet. The engine ships ``std`` alone and reserves no other
name: a document importing ``muscadet`` expands when the library is supplied
beside it, and is refused by name when it is not. The library names itself,
imports nothing, and carries a version of its own, which moves whenever the
file does.
"""

import hashlib
from importlib import resources

import pyraichu
import pytest
from raichu_helpers import with_muscadet

import muscadet.engine as seam
from muscadet.engines.raichu import native_library as module
from muscadet.engines.raichu.native_library import (
    LIBRARY_NAME,
    library_version,
    native_library,
)

FORMAT = {"format": 1}

#: The magnitude muscadet's continuous fragments write for "unbounded".
UNBOUNDED_RATE = 1e30

#: The fragments that declare it: the engine guards a model applying one.
DECLARING = ["continuous_flow_out", "continuous_flow_in", "volume_flow"]

#: Every published state of the library file: the version it carried, and the
#: SHA-256 of its bytes. A version names one document and no other, so an
#: entry is added and never rewritten.
PUBLISHED = {
    "1.0.0": "9959c459f5b0cc3b85237a49cf1c3152476e3fce0954d41bd578a3c788c6e4eb",
    "1.1.0": "e61a02524a5746745a289126cdc7c88832c3b6e949dc1cc17af3126178f33f9e",
}


def mu(fragment: str, **with_) -> dict:
    return {"fragment": f"{LIBRARY_NAME}.{fragment}", "with": with_}


def library(*types: dict) -> dict:
    return {
        "raichu_library": FORMAT,
        "library": {
            "name": "probe_types",
            "version": "1.0.0",
            "imports": [LIBRARY_NAME],
            "types": list(types),
        },
    }


def system(*instances: dict, **extra) -> dict:
    return {
        "raichu_system": FORMAT,
        "system": {
            "name": "probe",
            "library": {"name": "probe_types", "version": "1.0.0"},
            "instances": list(instances),
            "connections": [],
            **extra,
        },
    }


SWITCH = {"name": "Switch", "uses": [mu("bool_source_out", name="power")]}
SINK = {
    "name": "Sink",
    "uses": [
        mu("continuous_flow_in", name="Q", demand=2.0),
        mu("continuous_sink", name="Q", demand=2.0),
    ],
}


def expanded(types: list, instances: list, **extra) -> dict:
    documents = with_muscadet([library(*types)])
    expansion = pyraichu.expand_documents(system(*instances, **extra), documents)
    return pyraichu.model_body(expansion["model"])


# --- supplied to the engine ----------------------------------------------


def test_the_engine_ships_no_library_of_that_name():
    with pytest.raises(pyraichu.ModelError, match="no embedded library `muscadet`"):
        pyraichu.embedded_library(LIBRARY_NAME)


def test_a_type_applying_a_fragment_expands_once_the_library_is_supplied():
    model = expanded([SWITCH], [{"name": "P", "type": "Switch"}])
    (component,) = model["components"]
    attributes = {attribute["name"] for attribute in component["attributes"]}
    assert {"power_fed_out", "power_fed_available_out"} <= attributes


def test_a_library_importing_it_without_the_document_is_refused_by_name():
    with pytest.raises(pyraichu.ModelError) as refused:
        pyraichu.expand_documents(
            system({"name": "P", "type": "Switch"}), [library(SWITCH)]
        )
    message = str(refused.value)
    assert "library `probe_types` imports `muscadet`" in message
    assert "not available" in message


def test_the_library_checks_as_any_supplied_library():
    report = pyraichu.check_library(library(SWITCH, SINK), [native_library()])
    assert [(entry["type"], entry["status"]) for entry in report] == [
        ("Switch", "valid"),
        ("Sink", "valid"),
    ]


# --- the document ----------------------------------------------------------


def test_the_document_names_itself_and_imports_nothing():
    document = native_library()["library"]
    assert document["name"] == LIBRARY_NAME == "muscadet"
    assert not document.get("imports")
    # Nor does a fragment apply one of another library: only its own.
    applied = {
        use["fragment"].split(".", 1)[0]
        for fragment in document["fragments"]
        for use in fragment.get("uses", [])
        if "." in use["fragment"]
    }
    assert applied <= {LIBRARY_NAME}, applied


def test_the_document_carries_a_semantic_version_of_its_own():
    version = library_version()
    assert version == native_library()["library"]["version"]
    numbers = version.split(".")
    assert len(numbers) == 3 and all(number.isdigit() for number in numbers), version


def test_each_reading_hands_a_fresh_copy():
    first = native_library()
    first["library"]["fragments"].clear()
    assert native_library()["library"]["fragments"]


def test_the_file_does_not_change_without_its_version():
    """A store freezes the library a model was written against under its
    version: two different files under one version would be one name for two
    libraries."""
    version = library_version()
    content = resources.files(module.__package__).joinpath(module._FILE).read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    assert PUBLISHED.get(version) == digest, (
        "muscadet_library.json and the table `PUBLISHED` of this file disagree: "
        f"the file states version {version!r} and its SHA-256 is {digest}. "
        "A change to the file moves the `version` it writes under `library` "
        "(a version already listed is never reused, and its digest never "
        "rewritten); then add the new version and the digest of the bumped "
        "file to `PUBLISHED`."
    )


# --- the unbounded magnitude -------------------------------------------------


def test_the_three_continuous_fragments_declare_the_unbounded_rate():
    declared = {
        fragment["name"]: fragment["unbounded_rate"]
        for fragment in native_library()["library"]["fragments"]
        if "unbounded_rate" in fragment
    }
    assert declared == dict.fromkeys(DECLARING, UNBOUNDED_RATE)


def test_a_system_applying_one_carries_the_unbounded_rate():
    model = expanded([SINK], [{"name": "C", "type": "Sink"}])
    assert model["unbounded_rate"] == UNBOUNDED_RATE


def test_a_boolean_system_carries_none():
    """Negative control: the guard comes with the continuous fragments, not
    with the library."""
    model = expanded([SWITCH], [{"name": "P", "type": "Switch"}])
    assert "unbounded_rate" not in model


# --- published at the seam ---------------------------------------------------


def test_the_translator_publishes_the_library_at_the_seam():
    translator = seam.engine_translator("raichu")
    assert translator.NATIVE_LIBRARY_NAME == LIBRARY_NAME
    assert translator.native_library() == native_library()
    assert translator.native_library_version() == library_version()
