"""The unbounded-rate guard of a model applying muscadet's continuous fragments.

Written in muscadet. The plugin route declares ``unbounded_rate`` on every
model whose system declares a continuous flow, so the engine refuses by name
any integrated rate reaching the magnitude the layer writes for "unbounded".
A model expanded from documents applying the continuous fragments of the
native library is the same network and must carry the same guard: the
fragments declare the magnitude, and the engine makes it the model's.

These tests lived in RAICHU's own suite while the engine shipped the library
and named its continuous fragments itself (``unbounded_rate.rs``, RAICHU
0.148.0); the rule (a fragment may declare a magnitude) stays tested there.
That a boolean system carries no guard is in ``test_native_library_001.py``.
"""

from __future__ import annotations

import json
import re

import pyraichu
import pytest
from raichu_helpers import with_muscadet

from muscadet.engines.raichu.native_library import native_library

#: The magnitude muscadet's continuous fragments declare.
UNBOUNDED_RATE = 1e30


def mu(fragment: str, **with_) -> dict:
    return {"fragment": f"muscadet.{fragment}", "with": with_}


LIBRARY = {
    "raichu_library": {"format": 1},
    "library": {
        "name": "plant",
        "version": "1.0.0",
        "imports": ["muscadet"],
        "types": [
            {
                "name": "Source",
                "uses": [
                    mu("continuous_flow_out", name="Q"),
                    mu("continuous_source", name="Q", rate=2.0),
                ],
            },
            {
                "name": "Sink",
                "uses": [
                    mu("continuous_flow_in", name="Q", demand=2.0),
                    mu("continuous_sink", name="Q", demand=2.0),
                ],
            },
        ],
    },
}


def expanded(instances: list, connections: list, **extra) -> dict:
    system = {
        "raichu_system": {"format": 1},
        "system": {
            "name": "net",
            "library": {"name": "plant", "version": "1.0.0"},
            "instances": instances,
            "connections": connections,
            **extra,
        },
    }
    expansion = pyraichu.expand_documents(system, with_muscadet([LIBRARY]))
    return pyraichu.model_body(expansion["model"])


def test_a_continuous_network_declares_the_magnitude_of_the_library():
    model = expanded(
        [{"name": "S", "type": "Source"}, {"name": "C", "type": "Sink"}],
        [{"from": "S.Q_out", "to": "C.Q_in"}],
    )
    assert model["unbounded_rate"] == UNBOUNDED_RATE


def test_a_lone_continuous_input_declares_it_too():
    """A consumer alone is a continuous network for the plugin too: its
    system declares a continuous flow, supplier or not."""
    model = expanded([{"name": "C", "type": "Sink"}], [])
    assert model["unbounded_rate"] == UNBOUNDED_RATE


def test_a_lone_continuous_output_declares_it_too():
    model = expanded([{"name": "S", "type": "Source"}], [])
    assert model["unbounded_rate"] == UNBOUNDED_RATE


def test_a_continuous_network_keeps_the_magnitude_it_states_when_it_is_that_one():
    model = expanded([{"name": "C", "type": "Sink"}], [], unbounded_rate=UNBOUNDED_RATE)
    assert model["unbounded_rate"] == UNBOUNDED_RATE


def test_a_magnitude_contradicting_the_fragments_is_refused():
    with pytest.raises(pyraichu.ModelError) as refused:
        expanded([{"name": "C", "type": "Sink"}], [], unbounded_rate=1.0e20)
    message = str(refused.value)
    assert "unbounded_rate" in message
    assert "1e20" in message and "1e30" in message
    # The engine names the fragment that declares the other magnitude.
    assert "it applies fragment `muscadet.continuous_flow_in`" in message


def test_the_declared_magnitude_is_the_one_the_library_writes():
    """The magnitude the fragments declare is the one the volume and the
    rule set write for a ceiling nobody set: two spellings of one number
    would let the guard pass a rate the library reports as unbounded."""
    library = native_library()["library"]
    declared = {
        f["unbounded_rate"] for f in library["fragments"] if "unbounded_rate" in f
    }
    assert declared == {UNBOUNDED_RATE}
    text = json.dumps(library)
    written = []
    for token in re.split(r"[^0-9.e+\-]", text):
        try:
            value = float(token)
        except ValueError:
            continue
        if value >= 1.0e15:
            written.append(value)
    assert written, "the library writes no unbounded magnitude"
    assert all(value == UNBOUNDED_RATE for value in written), written
