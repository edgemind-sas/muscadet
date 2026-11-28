"""The mode automaton a rule set compiles to, built on PyCATSHOO."""

import typing

import cod3s

from muscadet.common import fresh_instant_occ_law
from muscadet.rules import NO_RULE, Rule, RuleSet, guard_holds


class RuleMode:
    """The mode automaton a rule set's guards compile to (KD7, R12).

    One state per rule, plus a :data:`NO_RULE` state when the set declares no
    default, and a transition between every pair of states. Each transition
    carries an instantaneous law and a condition that holds exactly when the
    guards select its target, and every one of them is registered as a WATCHED
    transition of the PDMP manager.

    Why an automaton and not an ``if`` inside the production equation
    ----------------------------------------------------------------
    Two things fall out of it, and neither is available to a guard evaluated
    inline:

    - the active state **freezes** the coefficient maps within a mode, which
      breaks the algebraic coupling between demand and production the two
      topological sweeps depend on;
    - a watched transition makes the solver stop the integration **at** the
      crossing. Inline, a guard like ``F1 >= 10`` fires at the following step,
      late by an amount that depends on the step size -- unacceptable in a
      reliability library.

    Deliberately NOT a pydantic model: it holds nothing but backend handles and
    a back-reference to the rule set that owns it, and that set already carries
    everything needed to compile it again (which is why ``RuleSet.mode``
    excludes it from serialisation).
    """

    def __init__(self, rule_set: RuleSet, comp):
        self.rule_set = rule_set
        self.comp = comp

        #: State keys, in state order: a rule index per rule, then NO_RULE when
        #: the set declares no default rule.
        self.keys: typing.List[typing.Any] = []

        #: The compiled ``cod3s.PycAutomaton``, None until :meth:`build` runs.
        self.automaton = None

        #: Backend state per key, read back by :meth:`active_key`.
        self.state_bkd: typing.Dict[typing.Any, typing.Any] = {}

    # ------------------------------------------------------------------
    # Naming
    # ------------------------------------------------------------------

    @property
    def default_key(self) -> typing.Optional[int]:
        """Index of the set's default rule, or None when it declares none."""
        for index, rule in enumerate(self.rule_set.rules):
            if rule.is_default:
                return index
        return None

    @property
    def init_key(self):
        """The state the automaton starts in.

        The default rule when the set declares one, :data:`NO_RULE` otherwise.
        It cannot be derived from the guards: a mode is compiled at DECLARATION
        time, before the flows carry any variable at all. The instantaneous
        transitions settle the automaton on the state the guards select at
        ``t = 0``, which is why they must be watched rather than merely
        conditioned.
        """
        default = self.default_key
        return NO_RULE if default is None else default

    def state_name(self, key) -> str:
        """Name of the automaton state designated by ``key``."""
        suffix = NO_RULE if key == NO_RULE else f"rule_{key}"
        return f"{self.rule_set.name}_{suffix}"

    def transition_name(self, source, target) -> str:
        """Name of the transition from state ``source`` to state ``target``."""
        return f"{self.rule_set.name}_{source}_to_{target}"

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def selected_key(self):
        """The state the guards designate right now, checking R13 on the way.

        Evaluated live -- this is NOT what the production equation reads, it is
        what drives the transitions towards the state it does read.

        Raises
        ------
        ValueError
            When two guards hold at once. A model in which two production
            regimes hold together is wrong, and naming both rules beats
            electing one silently (KD8).
        """
        matches = [
            index
            for index, rule in enumerate(self.rule_set.rules)
            if not rule.is_default and guard_holds(rule)
        ]

        if len(matches) > 1:
            labels = ", ".join(self.rule_set.rule_label(index) for index in matches)
            guards = " / ".join(
                self.rule_set.rules[index].guard_expression() for index in matches
            )
            raise ValueError(
                f"Object {self.comp.name()}: rule set {self.rule_set.name}: "
                f"{len(matches)} guards hold at once -- {labels} ({guards}): at "
                "most one rule may be active at a time, so make the guards "
                "mutually exclusive"
            )

        if matches:
            return matches[0]

        # No guard holds: the default rule applies, and a set declaring none
        # selects nothing and produces zero (R14).
        return self.init_key

    def active_key(self):
        """The key of the automaton's currently active state."""
        for key, state in self.state_bkd.items():
            if state.isActive():
                return key

        # Before the automaton is built there is no state to read back.
        return self.init_key

    def active_rule(self) -> typing.Optional[Rule]:
        """The rule the automaton's active state designates, or None.

        The exclusivity of the guards (R13) is re-checked here, at EVERY
        evaluation: it is a property of the current variable values, so nothing
        about the declaration can rule it out. The transition conditions check
        it too -- this second check is what makes the error surface from the
        production equation, whichever runs first.
        """
        self.selected_key()

        key = self.active_key()
        if key == NO_RULE:
            return None

        return self.rule_set.rules[key]

    # ------------------------------------------------------------------
    # Backend construction
    # ------------------------------------------------------------------

    def _condition(self, target):
        """The condition of every transition landing on state ``target``."""

        def condition():
            return self.selected_key() == target

        return condition

    def build(self):
        """Build the automaton on the owning component."""
        rule_set = self.rule_set
        comp = self.comp

        self.keys = list(range(len(rule_set.rules)))
        if self.default_key is None:
            self.keys.append(NO_RULE)

        transitions = []
        conditions = {}
        for source in self.keys:
            for target in self.keys:
                if source == target:
                    continue
                name = self.transition_name(source, target)
                transitions.append(
                    {
                        "name": name,
                        "source": self.state_name(source),
                        "target": self.state_name(target),
                        "is_interruptible": True,
                        "occ_law": fresh_instant_occ_law(),
                    }
                )
                conditions[name] = self._condition(target)

        aut = cod3s.PycAutomaton(
            name=f"{comp.name()}_{rule_set.name}_mode",
            states=[self.state_name(key) for key in self.keys],
            init_state=self.state_name(self.init_key),
            transitions=transitions,
        )
        aut.update_bkd(comp)

        for name, condition in conditions.items():
            aut.get_transition_by_name(name)._bkd.setCondition(condition)

        self.automaton = aut
        self.state_bkd = {
            key: aut.get_state_by_name(self.state_name(key))._bkd for key in self.keys
        }

        comp.automata_d[aut.name] = aut

        return aut

    def register(self, system):
        """Register every mode transition as a watched transition (R12)."""
        system.pdmp_add_watched_automaton(self.automaton)

    # ------------------------------------------------------------------
    # Representation
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        key = self.active_key()
        state = NO_RULE if key == NO_RULE else self.rule_set.rule_label(key)
        return f"{self.__class__.__name__}({self.rule_set.name} -> {state})"

    def __str__(self) -> str:
        return self.__repr__()
