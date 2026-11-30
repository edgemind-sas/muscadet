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
- :mod:`muscadet.engines.raichu.mode_objects`: the plugin object a mode or an
  event declaration means;
- :mod:`muscadet.engines.raichu.controller`: the expansion of a controller;
- :mod:`muscadet.engines.raichu.native_library`: the native RAICHU library of
  muscadet's flow components, whose fragments the types of that route apply.

Importing this package imports nothing: every module above that reaches the engine needs
``pyraichu``, and a machine without it must still be able to list what muscadet
translates.
The hook of the entry point fails there by name, which muscadet keeps and
reports when the engine is asked for.

The translator is muscadet's own: RAICHU ships none, and what it needs of the
engine it asks of ``pyraichu``'s public surface (loading a model, running it,
the plugin registry, the library loader). It is written for one release of
the engine (:data:`muscadet.engines.raichu.engine.ENGINE_RELEASE`), the one
muscadet's suite runs on.
"""
