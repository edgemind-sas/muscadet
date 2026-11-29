"""The PyCATSHOO translator of muscadet system declarations.

It registers under the name ``pycatshoo`` at muscadet's extension point and
builds and runs a PyCATSHOO system from the document it is handed. It also
builds the components muscadet declares and carries no live class of
(:mod:`muscadet.engines.pycatshoo.components`).

Importing this package loads nothing native. The PyCATSHOO library is loaded
when the engine is registered or run, and its absence is reported by name
(:class:`muscadet.engines.pycatshoo.engine.NativeEngineMissingError`).
"""

from .engine import ENGINE_NAME, NativeEngineMissingError, register

__all__ = ["ENGINE_NAME", "NativeEngineMissingError", "System", "register"]


def __getattr__(name):
    """``System``, the live system of this engine, loaded where it is asked for.

    The class drives PyCATSHOO, and this package has to import where the
    engine is absent: it is resolved on demand, and its absence is reported
    by the import of the native library.
    """
    if name == "System":
        from .engine import native_engine

        native_engine()
        from .live_system import System

        return System
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
