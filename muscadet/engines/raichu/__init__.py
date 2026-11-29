"""The engine muscadet reaches under the name ``raichu``.

Registered through the ``muscadet.engines`` entry point muscadet declares, so
a run that names ``"raichu"`` reaches it without anyone importing this package.
The engine itself is RAICHU, reached through its Python binding ``pyraichu``;
what lives here is the translation, and nothing else: a model written in
muscadet's formalism comes out as a native RAICHU model.

- :mod:`muscadet.engines.raichu.engine`: the two registered runners, a Monte
  Carlo campaign and an interactive session over a system declaration;
- :mod:`muscadet.engines.raichu.declare`: the reader of the declaration;
- :mod:`muscadet.engines.raichu.model`: the classes the translation is written
  on, the RAICHU counterpart of muscadet's modelling classes;
- :mod:`muscadet.engines.raichu.plugin`: the expansion of a muscadet section of
  a RAICHU model into core RAICHU material;
- :mod:`muscadet.engines.raichu.convert`: the same declaration written as a
  RAICHU library and a system applying it;
- :mod:`muscadet.engines.raichu.native_library`: the native RAICHU library of
  muscadet's flow components, whose fragments the types of that route apply.

Importing this package imports nothing: every module above but the last needs
``pyraichu``, and a machine without it must still be able to list what muscadet
translates.
The hook of the entry point fails there by name, which muscadet keeps and
reports when the engine is asked for.

The code of the first five modules is the one RAICHU released as
``pyraichu.muscadet`` (0.140.0), with its module paths rewritten and what
``tools/port_raichu_translator.py`` records beside: the registration says how
the engine spells its variables and which module translates. The library is
the one that release ships.

That code is the translator of one release. Where the installed ``pyraichu``
is another release and still ships a translator of its own, the wheel's is the
one registered (:func:`muscadet.engines.raichu.engine.translator_for_the_installed_engine`).
"""
