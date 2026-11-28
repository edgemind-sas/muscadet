"""The component classes that are declarations, found by the name a model writes.

A system adding a component looks its ``cls`` up here before any live class:
a declaration is handed to the engine translator, which builds the component.
"""

from .controller import ObjCtrl as ControllerDeclaration
from .logic_gate import ObjLogicGate as LogicGateDeclaration
from .obj import ObjFlow as FlowDeclaration

#: The component classes that are DECLARATIONS, by the ``cls`` name a model
#: writes. A system adding one of them hands its declaration to
#: :func:`muscadet.engines.pycatshoo.document.build_component`, which reaches the engine's
#: component builder, instead of searching a live class by that name.
DECLARED_COMPONENT_CLASSES = {
    "ObjLogicGate": LogicGateDeclaration,
    "ObjCtrl": ControllerDeclaration,
}

#: The declarations a model may derive a class of its own from, found by the
#: name of that class. A gate has no such use: its whole declaration is its
#: arguments.
DERIVABLE_DECLARATIONS = (ControllerDeclaration, FlowDeclaration)


def declared_component_class(name):
    """The declaration class a model writes as ``cls=name``, or ``None``.

    One of :data:`DECLARED_COMPONENT_CLASSES`, or a class a model derived from
    one of :data:`DERIVABLE_DECLARATIONS`: such a class fixes part of the
    declaration in its constructor and is found by its name, as a class of the
    model always was. It is looked up before the live classes, and a model
    keeps the names of its classes distinct: of two carrying the same name,
    which one is returned is not specified.
    """
    declared = DECLARED_COMPONENT_CLASSES.get(name)
    if declared is not None or not isinstance(name, str):
        return declared

    found = None
    pending = list(DERIVABLE_DECLARATIONS)
    while pending:
        for derived in pending.pop().__subclasses__():
            if derived.__name__ == name:
                found = derived
            pending.append(derived)
    return found
