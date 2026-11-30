# Converting a muscadet declaration to a RAICHU library

A model built with muscadet, or exported by the COD3S platform, reaches
RAICHU as a muscadet system declaration: every component written out one
by one. `muscadet.engines.raichu.convert.convert` rewrites such a declaration as
the three documents of a library:

- one type per knowledge-base class: the platform's `metadata.class_name`,
  else the Python class the component was read from, else a type of its
  own named after the instance when the class is the bare `ObjFlow`;
- values that differ between the instances of a class become type
  parameters, and a class whose instances differ in structure (another
  set of flows, a mode with other effects, a time profile of another
  shape, with or without noise, or through other points) splits into
  variant types, which the conversion's `notes` report. A profile's
  scalars, its noise key among them, are values: two instances carrying
  the same noisy profile share a type and keep independent noises;
- each two-state mode becomes a mode of its target's type, its laws and
  condition an activation in the study; each event becomes a feared event.

```python
from muscadet.engines.raichu.convert import compare_routes, convert

def flow_out(name, cond=None, produced=False):
    spec = {"cls": "FlowOut", "name": name, "var_prod_default": produced}
    if cond is not None:
        spec["var_prod_cond"] = cond
    return spec

declaration = {
    "version": "1.0.0",
    "name": "feeder",
    "components": {
        "grid": {"name": "grid", "cls": "ObjFlow", "flows": [flow_out("power", produced=True)]},
        "load": {"name": "load", "cls": "ObjFlow", "flows": [{"cls": "FlowIn", "name": "power"}]},
        "grid__outage": {
            "name": "grid__outage", "kind": "two_state_mode", "cls": "ObjFMExp",
            "fm_name": "outage", "targets": ["grid"], "target_name": "grid",
            "failure_effects": {"power_fed_available_out": False},
            "failure_param_name": ["lambda"], "failure_param": [0.01],
            "repair_param_name": ["mu"], "repair_param": [0.5],
        },
    },
    "connections": [
        {"source": "grid", "source_box": "power_out", "target": "load", "target_box": "power_in"}
    ],
}

conversion = convert(declaration)
assert conversion.converted
assert conversion.study["study"]["modes"][0]["occurrence"] == {"distrib": "exp", "rate": 0.01}

comparison = compare_routes(declaration, conversion, t_max=1000.0, seeds=range(5))
assert comparison.identical and comparison.level == "replay"
```

The converted types apply the fragments of muscadet's
[native library](native-library.md), which the engine does not ship: the
converted library imports `muscadet`, and an expansion takes that document
beside it. `conversion.libraries` lists the documents to hand to the
engine, and `conversion.load()` expands and loads the system with them.

```python
assert conversion.library["library"]["imports"] == ["muscadet"]
assert [document["library"]["name"] for document in conversion.libraries] == [
    "feeder_types",
    "muscadet",
]
model = conversion.load()
```

What the format cannot express is refused per component, naming every
blocking construct of a component and of a mode, and never dropped: a
conversion with one refusal yields no documents. In this version the
converter carries discrete flows, negated outputs (the `negate` parameter
of `muscadet.bool_flow_out` and `muscadet.bool_source_out`), temporised outputs
(`muscadet.bool_flow_out_tempo`), triggered outputs (`muscadet.bool_flow_out_trigger`,
armed when nothing feeds the trigger port and `time_up` is zero), gates fed
by outputs, single-target timed and on-demand modes with their occurrence
and repair conditions, common-cause modes as study groups
(`common_cause_groups`, an external mode with its effect step) and events.
A repair effect holding an attribute's initial value is the rest the library
already has; a mode effect holding the initial value is a no-op and is
dropped, unless another mode writes that attribute.

An availability that is never reset (`var_fed_available_out_reset: false`)
memorises what is written to it. One-shot writes on it
(`failure_effects_trans`, `repair_effects_trans`) become the catalogue's
`edge_effects`. A held effect on it with no rest value latches on the
declaration route, which is an occurrence edge effect here. With a rest
value equal to the initial value, it alternates with the mode, which is the
held effect itself. Two shapes the declaration route folds into a held
effect are held effects here: held while failed and handed back once at
the repair, and held at rest and written once entering the failure.

Continuous flows convert where a plugin-versus-library bench proves the
fragment: sources and sinks with their time profiles (sinusoids, square
waves and drawn curves, the last two as the `piecewise_linear` shape of
`std.time_profile`, with their upper clamp and their noise) and published
rates, proportional and share splits, pass-throughs (`muscadet.pass_through`),
single-flow volumes on the output side with a finite or unbounded fill
(`muscadet.volume_flow`, `muscadet.volume_outlet`, `muscadet.volume_total`), volumes
upstream of rules that draw from them (`muscadet.volume_flow` with side `in`,
one or several flows, `muscadet.volume_stock` judging each flow's emptiness),
rule sets with one guarded rule and one idle rule (boolean conditions and
at most one band), and rule sets of one rule declared without a condition,
which always applies (`always_on`), handing back a surplus where two suppliers or more
feed a consumed input. An output two rule sets of one component produce is
served in declaration order, as the declaration route serves it: the first
set is asked the whole demand, each next one what those before it leave
(`muscadet.shared_output`, `muscadet.rule_cascade`). A controller converts when its outputs
are bands, comparisons or republished readings and its inputs read a level, a
constituent's share or a rate, summed, averaged or taken at their median
(`std.aggregate_measure`, `std.threshold_band`, `std.threshold_compare`,
`std.republish`); an output may publish what it delivers (`muscadet.rate_publisher`
with side `out`). A volume holding several flows on the output side
converts to pooled serving (`muscadet.volume_pooled`,
`muscadet.volume_pooled_flow`), drawn by mixture groups
(`muscadet.mixture_in`) when the declaration declares them, and a volume
with a through-path takes `transmits`. A recirculation ring through a
volume is torn where the declaration route tears it: the output is listed
in the `torn` parameter of the rule set making it, and a rule set ahead in a
cascade that a mixed volume feeds is subtracted at the scale it can be
expected to run at (`muscadet.rule_expected`). The converter reads each
component with the declaration route's own reader and asks it what each
flow is, so a flow is a pass-through, a volume's or a rule set's on both
routes alike; the rings and the mixture groups, which only the whole flow
graph decides, are read off the declaration route's own system, and a
mixture group that route refuses is refused with its reason.

A volume holding inputs only, which no rule draws, converts to an
accumulator (`muscadet.volume_flow` with no outlet).

It refuses by name the continuous constructs no bench proves yet: a mixed
volume whose flows lack an inlet or an outlet, a mixture group with a run
command, a ring torn at an output two rule sets produce, a rule set ahead
in a cascade whose mixed-volume input has another supplier, a volume
starting full, with a finite serve rate, a discharge command, a make-up
flow, a hysteresis or a flow weight, a volume on the input side fed by two suppliers
or more, or holding a flow no rule draws beside one a rule draws, a conditioned rule set
drawing from a volume, a maximum rate on an always-on rule's output,
output-side volumes beside rule sets, multi-rule
rule sets, an output two rule sets produce when a producer apportions it,
caps it with a maximum rate or draws from a volume, an input two rule sets
consume, demand and capability
equations, conduits and transfers, and measurements. It also refuses
production operands that compare a quantity (a negated operand converts
through `std.bool_not`), conditions on a common-cause group, on-demand
repair laws, a rest value other than the initial one, and, on a controller, the
other operators of its grammar (`combine`, `ternary`), a boolean output whose
default is true, a failure mode, and a flow component measuring it. On
persistent availabilities it refuses what the declaration route refuses:

- a one-shot write on an availability reset every step;
- a held and a one-shot write on one face;
- a held write beside another mode's one-shot write;
- a gate held by several modes;
- one-shot writes on both faces, or a held write, over overlapping
  combinations of an internal common cause;
- a latch on an on-demand draw that may park.

`compare_routes` runs the declaration through both routes, the
declaration reader and the converted library, and says whether they agree.
Every transition that fires on a route must be renamed onto the other
(`conversion.rename`); one that is not fails the comparison, naming it.
An external mode's effects ride, on the declaration route, on a mirror
automaton one zero-delay step behind the mode: the converted activation
asks for the same step (`effect_step: "zero_delay"`), and the mirror's
transitions map onto the step's, which carries the sequence events as the
mirror does.
Before any trajectory, both routes must record the same sequence events:
every monitored transition of the declaration, renamed, is a monitored
transition of the library with the same kind, and the cycle groups split
them alike. The library may also record a transition the declaration
route carries unmonitored (a mode of a component's own section), since
PyCATSHOO records what a study's `monitorTransition` patterns select. A
transition that cannot fire (a constant false guard, a zero rate) is left
out. A difference stops the comparison at the level `structure`.
A study with no random date compares one trajectory exactly. A stochastic
study cannot share a seed between the routes, since they draw in a
different order, so one trajectory is drawn on the declaration route and
replayed on both in deferred mode (see
[interactive simulation](https://github.com/edgemind-sas/cod3s-raichu/blob/main/docs/guides/interactive-simulation.md)): each recorded draw
is fired at its date on both routes and, after every firing, the observed
attributes and every armed transition's law and age must agree. Checking
the law is what catches a wrongly converted rate, which a forced date
would fire anyway; the branch of an on-demand draw is the one the drawn
trajectory took, and its law is compared at the draw itself. Within an
instant, the declaration route replays the order its drawn trajectory
recorded, while the library route resolves the instant as a free run
does (a held branch choice keeps its place among the instant's events), so
a difference of order between the routes shows at the draw rather than
being imposed away. Event histories are compared as the net change of
each automaton at each date. A random transition the drawn trajectories
never fire is then forced once, and the draws that need others first are
reached by firing armed draws at evenly spaced dates, so every mode's
effects are observed; one that is never armed leaves the comparison at
`level="replay-partial"`, not identical, and names it in `unexercised`. So
does a draw whose mean delay is below the clock's resolution at its date
(an exponential law at rate `1e100`): its place among the same-date
events is not replayable. Both routes run the same engine, so values and
event dates must agree exactly; a difference within `1e-12` (relative, or
absolute near zero), which only float arithmetic done in another order
produces, is accepted and reported as `level="tolerance"`, naming what
needed it, never as `exact`.

A model with an ODE may differ by more, and only by what the integrator
leaves open. Once a volume leaves a bound, the two routes date that
departure a few ulps apart, the loop through the volume's demand being
solved in a different order on each; from there the integrator steps
differently on each route, and the trajectories agree to its accuracy, not
to the last bit. On such a model, `compare_routes` first measures that
accuracy: it runs the declaration route twice, with nothing changed but
where the run stops, and records the largest gap of each float attribute
and of each transition's firing dates. A difference within that spread is
accepted and reported as `level="integrator"`, naming the values and dates
that needed it and the spread they rest on. The spread is also what the
comparison cannot see on those values: on the volume of the test suite, a
capacity one millionth off is reported divergent, one ten-millionth off
can pass. A value or a date the integrator does not move gets no spread and
stays compared within `1e-12`. The spread is measured on the trajectory
no draw fires, so a replay reaching another regime is judged against it
too, and a larger gap there is reported as a divergence. Discrete states,
event order and hazards stay compared as before. `method="statistical"` compares
means over at least 30 independent runs per route instead and says so in
`level`: it only shows that no difference was detected at that sample
size.

Both routes read the same declaration, so they cannot see behaviour a
Python class holds outside it. `conversion.unverified` names the
components whose class is not in `AUDITED_CLASSES`, the classes of models
proved against the reference engine.
