"""RAICHU says at muscadet's extension point how it spells a component's variables.

Written in muscadet, unlike the tests beside it, which are the translator's
own and came with it.
"""

import muscadet.engine as seam
import muscadet.engines.raichu.declare as declare
import muscadet.engines.raichu.engine as engine
import pytest

from test_declare_capacity import a_tank


@pytest.fixture()
def raichu_registered():
    seam.reset_engines()
    engine.register()
    yield
    seam.reset_engines()


def test_the_engine_hands_over_the_names_it_changes(raichu_registered):
    names = seam.engine_variable_names("raichu", a_tank())
    assert names == engine.variable_names(a_tank())
    assert names["tank_qty_q"] == "tank_content_q"


def test_the_three_renamings_are_handed_over_together():
    component = a_tank()
    assert engine.variable_names(component) == {
        **declare.capacity_content_variables(component),
        **declare.controller_signal_variables(component),
        **declare.flow_demand_variables(component),
    }


def test_an_engine_renaming_nothing_answers_nothing():
    seam.reset_engines()
    try:
        seam.register_engine("plain", simulate=lambda spec: None)
        assert seam.engine_variable_names("plain", a_tank()) == {}
        with pytest.raises(seam.UnknownEngineError):
            seam.engine_variable_names("nobody", a_tank())
    finally:
        seam.reset_engines()


def test_the_translator_is_handed_over_by_the_name_of_the_engine(raichu_registered):
    translator = seam.engine_translator("raichu")
    assert translator is engine
    assert callable(translator.build_model)
    # What a caller driving the engine itself reads beside the model.
    assert callable(translator.event_automaton)
    assert translator.MEASURE_SERIES and translator.MEASURE_EXTREMES


def test_an_engine_exposing_no_translator_says_so():
    seam.reset_engines()
    try:
        seam.register_engine("plain", simulate=lambda spec: None)
        with pytest.raises(seam.TranslatorMissingError):
            seam.engine_translator("plain")
    finally:
        seam.reset_engines()


def test_on_another_release_the_translator_of_the_wheel_keeps_the_run(monkeypatch):
    """The ported code is one release's: it does not translate for another engine."""
    import pyraichu.muscadet.engine as of_the_wheel

    assert engine.translator_for_the_installed_engine() is engine
    monkeypatch.setattr(engine, "PORTED_RELEASE", "0.0.0")
    assert engine.translator_for_the_installed_engine() is of_the_wheel

    seam.reset_engines()
    try:
        engine.register()
        registered = seam.get_engine("raichu")
        assert registered.simulate is of_the_wheel.simulate
        assert seam.engine_translator("raichu") is of_the_wheel
        assert seam.engine_variable_names("raichu", a_tank()) == engine.variable_names(a_tank())
    finally:
        seam.reset_engines()


def test_the_ported_release_is_the_one_the_suite_runs_on():
    """A dev wheel bumped without porting its translator would test nothing of ours."""
    import pyraichu

    assert pyraichu.__version__ == engine.PORTED_RELEASE
