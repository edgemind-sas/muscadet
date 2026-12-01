# The native library of the flow components

A RAICHU
[component type library](https://github.com/edgemind-sas/cod3s-raichu/blob/main/docs/reference/library-format.md)
is a document of parameterised types and of **fragments**, the pieces a
type applies. muscadet carries one such library, named `muscadet`: its
fragments describe muscadet's flow components in RAICHU's own terms
(boolean and continuous flows, logic gates, volumes, rule sets). The types
[`convert`](converting.md) writes apply them, and a library written by hand
may apply them too.

The library is muscadet's own. RAICHU ships one library, `std`, which
holds the generic fragments (`state_out`, `bool_not`, `time_profile`,
`aggregate_measure`, `threshold_compare`, `threshold_band`, `republish`),
and reserves no other name. A library imports `muscadet` like any other
library (`"imports": ["muscadet"]`, or `["std", "muscadet"]`), and whoever
expands it hands muscadet's document to the engine beside it. Without the
document, the expansion is refused by name: "library `<name>` imports
`muscadet`, which is not available".

## Supplying the library

`muscadet.engines.raichu.native_library.native_library()` reads the
document, a fresh copy at each call. It goes among the libraries of
`pyraichu.expand_documents`, `pyraichu.load_system` and
`pyraichu.check_library`:

```python
import pyraichu

from muscadet.engines.raichu.native_library import (
    LIBRARY_NAME,
    library_version,
    native_library,
)

library = {
    "raichu_library": {"format": 1},
    "library": {
        "name": "plant",
        "version": "1.0.0",
        "imports": [LIBRARY_NAME],
        "types": [
            {"name": "Source", "uses": [
                {"fragment": "muscadet.continuous_flow_out", "with": {"name": "Q"}},
                {"fragment": "muscadet.continuous_source", "with": {"name": "Q", "rate": 2.0}},
            ]},
            {"name": "Store", "uses": [
                {"fragment": "muscadet.continuous_flow_in", "with": {"name": "Q", "demand": 2.0}},
                {"fragment": "muscadet.volume_flow", "with": {
                    "volume": "tank", "flow": "Q", "capacity": 10.0, "demand": 2.0}},
                {"fragment": "muscadet.volume_outlet", "with": {
                    "volume": "tank", "flow": "Q", "rate": 2.0,
                    "empty_automaton": "tank_bounds"}},
                {"fragment": "muscadet.continuous_flow_out", "with": {
                    "name": "Q", "held": True, "empty_automaton": "tank_bounds"}},
                {"fragment": "muscadet.volume_total", "with": {
                    "volume": "tank", "flows": ["Q"], "capacity": 10.0}},
            ]},
        ],
    },
}
system = {
    "raichu_system": {"format": 1},
    "system": {
        "name": "fill",
        "library": {"name": "plant", "version": "1.0.0"},
        "instances": [{"name": "S", "type": "Source"}, {"name": "T", "type": "Store"}],
        "connections": [{"from": "S.Q_out", "to": "T.Q_in"}],
    },
}

model = pyraichu.load_system(system, [library, native_library()])
result = pyraichu.simulate(model, t_max=8.0)
# A source of 2 fills a store of 10 that nobody draws from: full at t = 5.
(full,) = [e.time for e in result.events if e.transition.endswith("tank_reach_full")]
assert abs(full - 5.0) < 1e-9

try:
    pyraichu.load_system(system, [library])
except pyraichu.ModelError as refused:
    assert "imports `muscadet`, which is not available" in str(refused)
```

A conversion supplies it by itself. `Conversion.libraries` lists the
documents an expansion of its system takes, the converted types and the
native library when they import it, and `Conversion.load()` hands them to
the engine:

<!-- skip -->
```python
conversion = convert(declaration)
model = conversion.load()
# The same, by hand:
model = pyraichu.load_system(conversion.system, conversion.libraries, conversion.study)
```

An application that reaches the translator through muscadet's seam, and
imports no module of it, finds the library there:

```python
import muscadet.engine

translator = muscadet.engine.engine_translator("raichu")
assert translator.NATIVE_LIBRARY_NAME == "muscadet"
assert translator.native_library() == native_library()
assert translator.native_library_version() == library_version()
```

## Version

The document carries a semantic version of its own, in its `version`
field, which `library_version()` returns. It moves when the file does and
not with muscadet's releases: a store that froze the library a model was
written against names it by that version. The suite refuses a file that
changed under an unchanged version
(`tests/engines_raichu/test_native_library_001.py`).

An expanded model records the version of the library its system binds
(`source.library_version`). A library reached through an import, as
`muscadet` is, leaves no version in the model: whoever needs to know which
native library a model was expanded with records `library_version()`
beside it.

## Unbounded magnitude

Three fragments declare `"unbounded_rate": 1e30`: `continuous_flow_out`,
`continuous_flow_in` and `volume_flow`. It is the magnitude the library
writes for a ceiling nobody set (an unbounded fill, a rule set no output
bounds). A model expanded from a system applying one of them carries
`unbounded_rate` 1e30, so the engine refuses by name any integrated rate
that reaches it, as it does on the plugin route. A system may state the
same magnitude. One stating another is refused, naming the fragment that
declares 1e30. A system applying boolean fragments only carries none.

## Boolean fragments

| Fragment | Parameters | Builds |
|---|---|---|
| `bool_flow_in` | `name`, `logic` (`and`, `or`, `k`), `k`, `default` | in port `<name>_in`, attribute `<name>_fed_in` true while the connected sources feed it under `logic`; an input nothing feeds reads `default` |
| `bool_flow_out` | `name`, `prod_cond`, `fed_available_init`, `negate` | out port `<name>_out` exporting `<name>_fed_out`, true while the production condition holds and `<name>_fed_available_out` is true; with `negate`, the negation of that delivery |
| `bool_source_out` | `name`, `prod_init`, `fed_available_init`, `negate` | the same output with no production condition: a constant source, or a dormant function when `prod_init` is false |
| `bool_flow_out_tempo` | `name`, `prod_cond`, `conditioned`, `prod_init`, `fed_available_init`, `init_enable`, `enable_law` (`delay`, `exp`, `uniform`, `normal`, `normal_open`, `never`), `enable_value`, `enable_low`, `enable_high`, `enable_mu`, `enable_sigma`, `disable_law`, `disable_value`, `disable_low`, `disable_high`, `disable_mu`, `disable_sigma` | a temporised output (muscadet `FlowOutTempo`): `<name>_fed_out` is true while the automaton `<name>_tempo` is `enabled` and `<name>_fed_available_out` holds; the transitions `<name>_enable` and `<name>_disable` wait on their law once the production condition holds or fails, and restart when it changes again first. `*_value` is the delay (`delay`) or the rate (`exp`); a `uniform` wait is drawn in [`*_low`, `*_high`]; a `normal` wait follows the normal law (`*_mu`, `*_sigma`) truncated by renormalisation to [`*_low`, `*_high`], and a `normal_open` one to [`*_low`, +inf). `conditioned: false` leaves `<name>_prod_available` at `prod_init` |
| `bool_flow_out_trigger` | `name`, `prod_cond`, `conditioned`, `prod_init`, `fed_available_init`, `logic` (`and`, `or`, `k`), `k`, `time_up`, `time_down`, `armed` | a triggered output (muscadet `FlowOutOnTrigger`): `<name>_fed_out` is true while the automaton `<name>_trigger` is `up`, the production holds and `<name>_fed_available_out` holds. The trigger inhibits: `<name>_trigger_up` waits `time_up` once the aggregate over the in port `<name>_trigger_in` is false, `<name>_trigger_down` waits `time_down` once it is true (`and` over an unconnected port is false). `armed: true` starts the automaton `up`, which the declaration route does when nothing feeds the trigger and `time_up` is zero |
| `logic_gate` | `name`, `logic`, `k`, `default` | a boolean input re-exported on the out port `<name>_out` |

The production condition `prod_cond` is a disjunction of conjunctions,
stated explicitly: a list of groups, each a list of attribute names of the
instance. The output is produced while every attribute of at least one
group is true (`[["a_fed_in", "b_fed_in"], ["c_fed_in"]]` reads
`(a and b) or c`). A condition reads attributes only: to read a flow being
absent, the type applies the engine's `std.bool_not` on the input and
names the attribute it publishes (`[["ctrl_fed_in_not"]]`).

`<name>_fed_available_out` is targetable by a mode with the combination
rule `any_cuts` when it starts true and `any_activates` when it starts
false. The production of a `bool_source_out` is targetable the same way,
which is how a compromise mode starts a dormant service function.

## Continuous fragments

The continuous fragments build a conservative flow network out of
component-local declarations. Each output publishes, on every connection,
what it can deliver and what it hands over. Each input publishes what it
asks and the share it accepts. A distribution operator splits the output
over the claims
([port equations](https://github.com/edgemind-sas/cod3s-raichu/blob/main/docs/reference/model-schema.md#port-equation)
write the per-connection quantities). They are the shapes of the plugin
route's continuous objects, and each is characterised against it
(`tests/engines_raichu/test_library_std_continuous.py`).

| Fragment | Parameters | Builds |
|---|---|---|
| `continuous_flow_out` | `name`, `available` (`capability`, `produced`, `pooled`, `mixture`), `allocation` (`proportional`, `shares`), `shares`, `held`, `empty_automaton` | out port `<name>_out` with its channels, the totals `<name>_demand_out` and `<name>_fed_out`, the claims (each consumer's demand as declared) and the distribution operator `<name>_alloc`; `held` makes a volume that has run out pass on what arrives; `pooled` serves the pooled draw of a mixed volume (`volume_pooled_flow`) and sets the channel `pooled` to 1 on every connection; `mixture` serves that draw to mixture groups and scales each claim to what the volume delivers; both publish `<name>_composition_out` on the channel `composition` and `<name>_capability_in` on the channel `transit` |
| `continuous_flow_in` | `name`, `demand` | in port `<name>_in`, `<name>_capability_in`, `<name>_fed_in`, `<name>_consumed_in` (0 unless a rule consuming the input writes it), and the demand and shares it publishes |
| `surplus_release` | `name`, `consumed` | the input hands back, pro rata of offers, what two suppliers or more offer beyond its demand, a supplier that has run out being accepted first; fed by a pooled draw (channel `pooled`), it releases with a single supplier too, against what the rule consumes at its draw (`<name>_consumed_in`). With `consumed`, it always releases against `<name>_consumed_in`, whatever the number of its suppliers: a recipe limited by another input consumes less of this one than it asked for, and the rest goes back. The conversion sets it on every wired rule input no volume holds |
| `continuous_source` | `name`, `rate`, `profiled` | the capability of a source output, times `<name>_out_profile` when profiled |
| `continuous_sink` | `name`, `demand`, `profiled` | the demand of a consumer input, times `<name>_in_profile` when profiled |
| `rate_publisher` | `name`, `of` (`capability`, `delivered`), `side` (`in`, `out`) | out port `<name>_rate_out` exporting `<name>_rate`: the capability of an output, or what a flow delivers, an input (`side: in`) or an output (`side: out`) |
| `pass_through` | `name` | the flow crosses the component unchanged: the input asks what the output is asked, the output can deliver what could arrive and hands on what did arrive (`<name>_produced_out`, so the output is `available: produced`) |
| `volume_flow` | `volume`, `flow`, `capacity`, `content_init`, `demand`, `fill_rate`, `fill_unbounded`, `outlet`, `side` (`out`, `in`), `empty_automaton`, `transmits` | one flow held in a volume: its content (an ODE), its fill fraction, and the demand of the input; with `fill_unbounded` the volume claims without bound while it is not full (JSON has no infinity, so a flag rather than a rate); with side `in` the volume sits upstream of a rule that draws from it (`rule_consumes` with `from_volume`), serving what the rule needs while the flow is stocked and what arrives once `empty_automaton` is `empty`; with `transmits` (side `out`) the volume has a through-path, and the input also asks what the volume's consumers ask |
| `volume_outlet` | `volume`, `flow`, `rate`, `empty_automaton`, `transmits` | the capability of an output leaving a volume, bounded by what arrives while it is empty; with `transmits` and a `rate` of 0 the volume replaces the output's rate instead of being capped by it; a declared rate still caps it |
| `volume_stock` | `volume`, `flow`, `capacity`, `initial` | automaton `<volume>_stock_<flow>` (`empty`, `stocked`) for one flow of a multi-flow volume |
| `volume_total` | `volume`, `flows`, `capacity`, `initial`, `ratio_flows` | total content and fill, the bounds automaton `<volume>_bounds` (`empty`, `partial`, `full`), and each listed flow's share |
| `volume_pooled` | `volume`, `flows` | `<volume>_beyond`, what the consumers of a volume holding several flows downstream of the transfer ask of it beyond what transits it, summed over the held flows |
| `volume_pooled_flow` | `volume`, `flow`, `drawn` | `<flow>_pooled_out`: while the flow is stocked, what transits it plus its share of the excess in proportion to its raw content (`ratio_flows`), never more than the output's capability; once it has run out, the capability; with `drawn`, what the mixture groups ask of the output, never more than its capability. It also writes `<flow>_composition_out`, the flow's share of the raw content |
| `mixture_in` | `name`, `flows`, `flow_rate`, `run` | `<name>_flow_rate` (a failure mode clamps it by name) and, for each input of `flows`, its demand: the rate, 0 when negative, times the composition its supplier publishes; with `run`, only while the automaton `<name>_run`, written in the type body, is in `running` |
| `rule_set` | `name`, `active`, `idle`, `consumes`, `produces`, `torn`, `cascaded`, `from_volume`, `capped`, `conditions`, `threshold` (`none`, `band`), `threshold_flow`, `activate`, `release`, `always_on` | automaton `<name>_mode` running the producing rule while its boolean inputs are fed (and its band holds), the three scales `<name>_capability_scale`, `<name>_scale`, `<name>_draw_scale`, and one `<name>_claim_scale_<flow>` per consumed input: what the outputs are asked, bounded by what the other inputs could sustain and not by the input's own supplier (the nominal scale of 1 for both when the set names no output, nothing reading what it produces; the capability scale when its every named output is torn); `from_volume` lists the flows drawn from a volume upstream; `cascaded` lists the shared outputs bounded by what the sets declared before it leave; `torn` lists produced outputs whose demand does not bound the scale; with `always_on`, one rule and no automaton |
| `rule_consumes` | `rule_set`, `active`, `flow`, `rate`, `always_on`, `from_volume` | the demand of a consumed input, at `<rule_set>_claim_scale_<flow>`, and `<flow>_consumed_in`, what the rule consumes at its draw; with `from_volume`, the need and draw a volume upstream serves |
| `rule_produces` | `rule_set`, `active`, `flow`, `rate`, `capped`, `max_rate`, `tapped`, `always_on`, `shared`, `expected` | the capability and production of an output; with `shared`, the set's contributions `<rule_set>_<flow>_capability`, `_production` and `_served` instead, `_served` taken at the expected scale with `expected` |
| `rule_expected` | `rule_set`, `active`, `flows`, `always_on` | `<rule_set>_expected_scale`: the scale, bounded on each input of `flows` (fed by one pooled output) by what the mixed volume will hand it, what transits the volume plus the excess of the need over that transit in proportion to the flow's share of the content |
| `shared_output` | `flow`, `producers` | the capability and production of an output two rule sets or more produce, the sums of their contributions |
| `rule_cascade` | `rule_set`, `flow`, `before` | `<rule_set>_<flow>_left`, the output's demand less what the sets declared before it are expected to make, never below zero |
| `tap` | `flow`, `outlets` | leaks taken from an output into the outlets, each the fraction `<outlet>_pct`, targetable with `max` |

Time profiles, measures, thresholds and republished readings are the
engine's generic fragments (`std.time_profile`, `std.aggregate_measure`,
`std.threshold_compare`, `std.threshold_band`, `std.republish`), documented
with the
[library format](https://github.com/edgemind-sas/cod3s-raichu/blob/main/docs/reference/library-format.md).

## Pooled volumes

A volume holding several flows downstream of the transfer serves them as a
mixture, as the plugin route does. It pools what its consumers ask beyond
what transits it and hands each held flow a share of that excess in
proportion to its raw content. A type writes it with `volume_total`
(listing every held flow in `ratio_flows`), one `volume_stock`, one
`volume_outlet` and one `volume_pooled_flow` per held flow,
`volume_pooled`, and each output `available: pooled`.

A rule fed by such a volume runs at the draw its scarcest arrival allows.
`surplus_release` on its input hands the rest back to the volume. That
release is required on every rule input a pooled output feeds: without it
the input keeps the whole offer and the volume drains for nothing. When
such a rule set produces an output another rule set produces after it, the
later one is asked what the earlier one will make: `rule_expected` on the
earlier set and `expected` on its shared `rule_produces`.

## Mixture groups

A machine drawing a mixture (a ventilation extractor, a pump on a line
carrying a mixture) moves one volume per unit of time of whatever the
volume it draws holds. A type writes the machine with one
`continuous_flow_in` per drawn flow and `mixture_in`. The volume it draws
writes each held flow as a pooled volume does, with `drawn` on
`volume_pooled_flow` and each output `available: mixture`. Several groups
on one volume are served pro rata of their composed requests. Volume
weights have no fragment: the composition is the raw share of the content.

The plugin route refuses arrangements the expansion does not check, so a
library keeps clear of them:

- a group input fed by anything but one connection from an output
  `available: mixture` (such an input asks nothing, or twice its share);
- a group leaving out a constituent of the volume it draws;
- a volume drawn by groups that also serves another consumer;
- a volume drawn by several groups whose outputs allocate other than
  proportionally;
- a fed volume drawn at a zero fill rate;
- `surplus_release` on a group input;
- a rule consuming a flow its group draws (refused by the expansion
  anyway, as two equations writing the input's demand).

A volume written `drawn` serves its outputs as groups ask, so it is drawn
by groups only.

## Torn rings and transmitting volumes

A fan drawing air out of a room and blowing it back closes a ring of
instantaneous values through the room: the fan's rule is bounded by the
demand on its return output, which carries the fan's own demand for room
air through the room's transit. The ring is torn at the return output:
list it in the `torn` parameter of the rule set making it. The rule is
then no longer bounded there, and the room absorbs what the two ends
momentarily disagree on. The plugin route tears the same edge on its own.
A library tears it by hand, and the expansion searches no ring. Left
untorn, the model is refused: the refusal names the instances and the rule
sets the cycle runs through, and the `torn` parameter of the rule set. A
tear is the author's statement: an output torn off any ring is accepted,
and only that output stops bounding its rule.

The tear conserves matter when the volume absorbs the disagreement: the
torn output feeds the volume and nothing else, the volume hands the same
flow straight back, every rule making the torn output draws at least as
much of it as it makes, and makes something else a consumer reads. The
plugin route tears a ring only then, and a library keeps to the same shape.

A volume with a through-path (`transmits` on `volume_flow` and
`volume_outlet`) passes on what crosses it and carries its consumers'
demand upstream. The two routes order the cycle that demand closes
differently, so they agree to the integrator's accuracy and not to the
last bit.
