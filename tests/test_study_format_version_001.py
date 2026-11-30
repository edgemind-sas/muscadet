"""A study of a format major the base does not read is refused, by its version.

The study a run package carries is written in the study format of the base
(``cod3s.specs``). ``apply_study`` reads it through the base's schema, which
knows which majors it understands: a study written by a newer writer is refused
by the version it states, before any of its sections is read.
"""

import pydantic
import pytest

from muscadet.package_declaration import apply_study

SYSTEM = {"name": "sys", "components": {}, "connections": []}


@pytest.mark.parametrize("version", ["1.0.5", "2.0.0"])
def test_a_study_of_a_known_major_is_read(version):
    assert apply_study(SYSTEM, {"name": "s", "version": version})["name"] == "sys"


def test_a_study_of_an_unknown_major_is_refused_naming_the_version():
    with pytest.raises(pydantic.ValidationError, match="'3.0.0'"):
        apply_study(SYSTEM, {"name": "s", "version": "3.0.0", "sections_of_tomorrow": []})


def test_the_format_names_no_script_to_run():
    """Study format 2.0.0: ``hooks`` left it."""
    with pytest.raises(pydantic.ValidationError, match="hooks"):
        apply_study(SYSTEM, {"name": "s", "hooks": {"before_simu": ["a.py"]}})
