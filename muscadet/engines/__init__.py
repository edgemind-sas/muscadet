"""The translators of muscadet's formalism to the engines that run it.

muscadet describes a system as a document, the system declaration. Each
package here reads that document for one engine and builds and runs what it
describes. A translator registers itself at the extension point
(``muscadet.engines`` entry point group), like an engine a third party ships.

Nothing outside this package imports an engine. Importing muscadet loads none
of it: a translator is loaded when its engine is asked for, and one whose
engine cannot be loaded does not register and says why.
"""
