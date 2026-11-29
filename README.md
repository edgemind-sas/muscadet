# muscadet

## Introduction

MUSCADET is an open-source knowledge base (KB) framework under the MIT license, written for the PyCATSHOO framework. It aims to facilitate the creation of modeling tools for performing risk and performance assessments of physical systems, particularly those that involve flow propagation (electricity, water, signals, information, etc.). MUSCADET is a French acronym for "Modélisation de flUx StoChAstiques DiscrETs," which translates to "discrete stochastic flow modeling."

This KB relies on the smart component approach, meaning the ultimate goal is to build system models that resemble the real physical architecture of the underlying target system. More concretely, MUSCADET consists of a set of basic PyCATSHOO objects that can be used to efficiently build PyCATSHOO modeling tools on top of it for representing specific classes of systems. For instance, MUSCADET can be used to create a modeling formalism dedicated to electrical system models where the analyst can directly manipulate busbars, breakers, transformers, etc.

## Prerequisite

- Install the PyCATSHOO library by following the instructions on the official website: [http://www.pycatshoo.org/](http://www.pycatshoo.org/).

  To verify the successful installation of PyCATSHOO, open a Python terminal and execute the following command:

  ```python
  import pycatshoo
  ```

  If no errors are raised, the installation is successful.

- Next, install the MUSCADET library in your environment from GitHub:

  ```sh
  pip install git+https://github.com/edgemind-sas/muscadet.git
  ```
  
## Getting started

We propose creating a basic Reliability Block Diagram (RBD) toolkit using the MUSCADET framework. An RBD consists of three types of components:

- **Sources:** Components capable of producing a functional flow
- **Blocks:** Components that can receive and propagate flows
- **Targets:** Components that receive the flows

Each component can have random failures and repair events governed by an exponential distribution, parameterized by failure and repair rates.

First, import the `muscadet` library:

```python
import muscadet
```

### Creating the components

Now, create the `Source` component like this:

```python
class Source(muscadet.ObjFlow):

    def add_flows(self, **kwargs):

        super().add_flows(**kwargs)

        self.add_flow_out(
            name="is_ok",
			var_prod_default=True,
        )
```

Key points to note are:

- When using the MUSCADET framework, you need to make all components inherit from `muscadet.ObjFlow`.
- You need to override the `add_flows` method (hence the `super().add_flows(**kwargs)` call) to declare all inputs and outputs.
- In this case, the source has only one output, producing a flow named `"is_ok"`. The idea is to make the source produce the `"is_ok"` flow while no failure occurs in the source. To model this, we use the `add_flow_out` method with the parameter `name` set to `"is_ok"` and `var_prod_default` set to `True`, indicating a source is producing flow by default.
- Currently, no failure information is provided, meaning the source is perfect and never fails.

To go a bit deeper into the MUSCADET framework, please note that in the background, the `add_flow_out` method adds the following elements to the components (as shown in the figure below):
- A connection output port named `is_ok_out` to allow the source to be connected to other components.
- A boolean attribute `is_ok_prod` indicating if the component is producing the `is_ok` flow.
- A boolean attribute `is_ok_prod_available` indicating if the component can produce the `is_ok` flow.
- A boolean attribute `is_ok_fed_out` indicating if the component is fed with the `is_ok` flow.
- A boolean attribute `is_ok_fed_available_out` indicating if the component can propagate the `is_ok` flow out.

```mermaid
graph TD;
    subgraph Source
        direction LR;

        subgraph Variables
        direction TB;
            A[is_ok_prod]
            B[is_ok_prod_available]
            C[is_ok_fed_out]
            D[is_ok_fed_available_out]
        end

    end

    C ---> Export[is_ok_out]
```

At this point, it is worth providing an initial explanation of the flow propagation logic for an output flow named `f`:

- If the component is available to produce flow `f` (i.e., `f_prod_available` is `True`), then the production may be enabled depending on whether `f_prod` is `True` or `False`. If `f_prod_available` is `False` (for instance, because a failure event occurred), then `f_prod` is forced to `False`.
- If the component produces the flow `f`, then it can be propagated to output if the output function is available, controlled by the boolean attribute `is_ok_fed_available_out`. Note that we can distinguish two levels of availability: one for production and one for propagation to output.
- If the flow is available to be propagated, the value of `f_fed_out` is propagated to connected components.

The previous process is illustrated in the following diagram:
```mermaid
graph TB;
    A[f_prod_available?]
    B[f_prod?]
    C[f_prod=False]
    D[f_fed_available_out?]
    E[f_fed_out=True]
    F[f_fed_out=False]
	G[or]
	H[and]

    A -- Yes --> B
	A -- No --> C
	C ---> G
	G ---> F
	B -- No --> G
    B -- Yes --> H
	D -- Yes --> H
	D -- No --> G
	H ---> E
```

Now, let's create the `Block` component:

```python
class Block(muscadet.ObjFlow):

    def add_flows(self, **kwargs):

        super().add_flows(**kwargs)

        self.add_flow_in(
            name="is_ok",
			logic="and",
        )

        self.add_flow_out(
            name="is_ok",
            var_prod_cond=[
                "is_ok",
            ]
        )
```

Key points to note are:

- We use the `add_flow_in` method to add an input flow named `"is_ok"` to be consistent with the `Source` component's output flow.
- The parameter `logic="and"` means we want all connected components to a block to produce the `"is_ok"` flow to consider the block verified for the flow `"is_ok"`.
- As for the output version, the `add_flow_in` method creates additional attributes like `is_ok_in` and `is_ok_available_in` to control the component's ability to let the flow `is_ok` in.
- We also add an output flow named `"is_ok"` using `add_flow_out` to propagate flows named `"is_ok"`.
- The `var_prod_cond` parameter is used to specify a list of input flows that must be verified by the component (here `"is_ok"`) to propagate the flow `"is_ok"` to output.

Finally, let's create the `Target` component :
```python
class Target(muscadet.ObjFlow):

    def add_flows(self, **kwargs):

        super().add_flows(**kwargs)

        self.add_flow_in(
            name="is_ok",
			logic="and",
        )
```
The `Target` component is just like a `Block` component without output.

### A class of a model declares, the engine builds

`muscadet.ObjFlow` is a declaration. A class derived from it writes what a component carries in `add_flows`, and what is declared once the flows are set (an automaton, a failure mode, a derating) in `set_flows`, after `super().set_flows(**kwargs)`. Nothing is built there and no engine is loaded: the discrete libraries (`muscadet.kb.rbd`, `electric`, `hydraulic`, `datacenter`) import on a machine without PyCATSHOO.

`system.add_component(cls="ItsName", ...)` writes the document of the class and hands it to the engine, which builds a plain component. That component answers to the class the model wrote: it reads back under its name (`source_cls`), and a connection authorisation naming that class matches it. The object `add_component` returns is the live one, with the variables, the automata and the methods it always had.

A class that changes how a component behaves is not a declaration: an equation method of its own, an override of the evaluation, a variable it creates. It derives from the live class of the PyCATSHOO translator, and is found by its name as before:

```python
from muscadet.engines.pycatshoo.flow_component import ObjFlow as LiveObjFlow

class Ramp(LiveObjFlow):
    def compute_production(self): ...
```

Written on `muscadet.ObjFlow`, such a class is refused where it is defined, naming the member, instead of being built as a plain component that would ignore it. A component a class refuses to declare leaves nothing in the system.

### First RBD

Now our generic components ready, we are going to model the following RBD :

```mermaid
%%{
  init: {
    'securityLevel': 'loose',
    'theme': 'default',
    'htmlLabels': false
  }
}%%
graph LR;
    S[Source S] -->|is_ok| B1[Block B1];
	S[Source S] -->|is_ok| B2[Block B2];
    B1 -->|is_ok| T[Target T];
	B2 -->|is_ok| T[Target T];
```

It represents a source `S` providing flows to both parallel blocks `B1` and `B2` that finally propagate flows to target `T`.

Here is the code to create this RBD with MUSCADET:
> **Two classes carry the name "system".** `muscadet.System` is a
> *declaration*: it records the components, the connections and the indicators
> of a model, loads where no engine is installed, writes the document every
> engine reads (`system.declaration()`) and runs it on the engine it names
> (`system.simulate(params, engine="raichu")`). `muscadet.engines.pycatshoo.System`
> is the *live* system of PyCATSHOO: the one to write a model on when it is
> stepped by hand, read variable by variable, or holds a component whose class
> changes how the engine behaves. The examples of this guide read the engine
> state, so they are written on the live system. The same calls
> (`add_component`, `connect_flow`, `auto_connect`...) declare the same
> components and connections on both. On a declaration an indicator is named
> exactly (`add_indicator_var(component="Tank", var="^level$")`), where the
> live system also takes patterns.

```python
# Step 1: System Initialization
# Initialize a new system named "My first RBD"
my_rbd = muscadet.engines.pycatshoo.System(name="My first RBD")

# Step 2: Adding Components
# Add a source component named "S"
my_rbd.add_component(cls="Source", name="S")

# Add a block component named "B1"
my_rbd.add_component(cls="Block", name="B1")

# Add another block component named "B2"
my_rbd.add_component(cls="Block", name="B2")

# Add a target component named "T"
my_rbd.add_component(cls="Target", name="T")

# Step 3: Connecting Components
# Connect the source "S" to block "B1" using the "is_ok" flow
my_rbd.connect("S", "is_ok_out", "B1", "is_ok_in")

# Connect the source "S" to block "B2" using the "is_ok" flow
my_rbd.connect("S", "is_ok_out", "B2", "is_ok_in")

# Connect block "B1" to the target "T" using the "is_ok" flow
my_rbd.connect("B1", "is_ok_out", "T", "is_ok_in")

# Connect block "B2" to the target "T" using the "is_ok" flow
my_rbd.connect("B2", "is_ok_out", "T", "is_ok_in")
```
Detailed explanation:

1. **System Initialization:**
   - We initialize a new system using `muscadet.engines.pycatshoo.System`, the live system of PyCATSHOO, and give it the name "My first RBD".

   ```python
   my_rbd = muscadet.engines.pycatshoo.System(name="My first RBD")
   ```

2. **Adding Components:**
   - We add a source component named "S" to the system.
   - We add two block components named "B1" and "B2".
   - We also add a target component named "T".

   ```python
   my_rbd.add_component(cls="Source", name="S")
   my_rbd.add_component(cls="Block", name="B1")
   my_rbd.add_component(cls="Block", name="B2")
   my_rbd.add_component(cls="Target", name="T")
   ```

3. **Connecting Components:**
   - We connect the source "S" to the block "B1" with the flow named "is_ok".
   - We also connect the source "S" to the block "B2" with the same flow "is_ok".
   - Next, we connect the block "B1" to the target "T" to propagate the "is_ok" flow.
   - Similarly, we connect the block "B2" to the target "T" to propagate the "is_ok" flow.

   ```python
   my_rbd.connect("S", "is_ok_out", "B1", "is_ok_in")
   my_rbd.connect("S", "is_ok_out", "B2", "is_ok_in")
   my_rbd.connect("B1", "is_ok_out", "T", "is_ok_in")
   my_rbd.connect("B2", "is_ok_out", "T", "is_ok_in")
   ```

We can now add an indicator on the target component to monitor if it is correctly fed by the `is_ok` flows. Remember that theoretically, this should be the case since no failures are considered for now. To achieve this, we use the `add_indicator_var` method as follows:

```python
my_rbd.add_indicator_var(
    component="T",
    var="is_ok_in",
    stats=["mean"],
)
```

- The `component` argument specifies the component on which we want to create an indicator.
- The `var` argument sets which component variable to monitor.
- The `stats` argument allows us to provide a list of statistics to be measured on the monitored variable.

In this case, we want to monitor `is_ok_fed_in`, which is a boolean indicating if the `is_ok` flow correctly fed the input of target component `T`.

### Simulation

Once our system is built, we can run a simulation to observe flow propagation in the system. Since no random event is considered for now, the system is entirely deterministic. Consequently, running the simulation should always give the same results, that is, flows `is_ok` propagate without trouble from source `S` through both blocks `B1` and `B2` to finally reach target `T`.

The following code run a simulation of the system :
```python
my_rbd.simulate(
    {
        "nb_runs": 1,
        "schedule": [{"start": 0, "end": 24, "nvalues": 23}],
    }
)
```

We can graphically observe the values taken by the variable `is_ok_fed_in` during the simulation with:
```python
fig_indics = my_rbd.indic_px_line()
fig_indics.show()
```
Note that the method `indic_px_line` produces a Plotly graphic that can be displayed with the `show` method.

The code for this example is available [here](examples/rbd_01/rbd_01.py).

### Deterministic Failures

Let's now add deterministic failures for both components `B1` and `B2`. A failure can be considered an event that changes the state of a component. In our case, we suppose that a failure can happen if the component is fed by the flow `is_ok`. When a failure occurs, the component becomes unable to propagate the flow `is_ok` downstream, meaning `is_ok_fed_available_out` becomes `False`, and consequently, `is_ok_fed_out` also becomes `False`. In this first example, we consider deterministic failures that trigger after fixed delays (4 time units for `B1` and 8 time units for `B2`). Once the failure is present, a repair event occurs deterministically after 2 time units for `B1` and 3 time units for `B2`.

The classic way to represent this kind of behavior is to use a 2-state automaton to transition from the absence of failure to the presence of failure. To do that in MUSCADET, we can use the `add_atm2states` method like this:
```python
my_rbd.comp["B1"].add_atm2states(
    name="failure_deterministic",
    occ_law_12={"cls": "delay", "time": 4},
    cond_occ_12="is_ok_fed_out",
    effects_12=[("is_ok_fed_available_out", False)],
    occ_law_21={"cls": "delay", "time": 2},
)
```
The parameters of this method are:
- `name`: The name of the automaton.
- `cond_occ_12`: The condition to enable a transition from the first state to the second state.
- `occ_law_12`: The occurrence law for the transition from the first state to the second state. Here, we have a deterministic delay of 4 time units.
- `effects_12`: The effects of the transition from the first state to the second state.
- `occ_law_21`: The occurrence law for the transition from the second state to the first state. Here, we have a deterministic delay of 2 time units.

For `B2`, we use an equivalent approach that utilizes the high-level method `add_delay_failure_mode` to simplify the automaton creation:
```python
my_rbd.comp["B2"].add_delay_failure_mode(
    name="failure_deterministic",
	failure_cond="is_ok_fed_out",
	failure_time=8,
	failure_effects=[("is_ok_fed_available_out", False)],
	repair_time=3,
)
```
As we see here, failure/repair behavior is specified more directly.

It is now time to evaluate the RBD by launching a simulation. But before that, let's first add indicators to monitor the `is_ok` flow output status for components `S`, `B1`, and `B2`:
```python
my_rbd.add_indicator_var(
    component=".",
    var="is_ok_fed_out",
    stats=["mean"],
)
```
Note that the `component="."` parameter means that we want to create an indicator to monitor the `is_ok_fed_out` variable of each component. If a component has no `is_ok_fed_out` variable, no indicator is created.

We can launch a simulation and show results as previously:
```python
my_rbd.simulate(
    {
        "nb_runs": 1,
        "schedule": [{"start": 0, "end": 24, "nvalues": 1000}],
    }
)

fig_indics = my_rbd.indic_px_line(
    markers=False, title="Flow monitoring in the RBD", facet_row="name"
).show()
```

![Results](./examples/rbd_02/indics.png)


We observe that target `T` is correctly fed if we have flow propagation from both `B1` and `B2` simultaneously.

The code for this example is available [here](examples/rbd_02/rbd_02.py).

### Stochastic Failures

Stochastic failures and their associated variables are similar to deterministic failures, with the key difference being that stochastic failures occur randomly based on failure and repair rates. In this example, we consider stochastic failures for component B3, which can be triggered approximately every 8 time units. Once a failure occurs, a repair event can occur approximately every 4 time units for B3.

A classic way to represent this behavior is to use a 2-state automaton to transition between the absence and presence of a failure. In MUSCADET, this can be achieved using the `add_exp_failure_mode` method as shown below:
```python
my_rbd.comp["B3"].add_exp_failure_mode(
    name="failure_stochastic",
    failure_cond="is_ok_fed_out",
    failure_rate=1/8,
    failure_effects=[("is_ok_fed_available_out", False)],
    repair_rate=1/4,
)
```

The parameters of this method are:
- `name`: The name of the automaton.
- `failure_cond`: The condition to enable a transition from the current state to the sefailure state.
- `failure_rate`: The transition rate from the available state to the failure state. In this case, the transition occurs approximately every 8 time units.
- `failure_effects`: The effects that occur during the transition from the available state to the failure state.
- `repair_rate`: The transition rate from the failure state back to the available state. Here, the repair occurs approximately every 4 time units.

Before lauching a simulation, we add indicators to monitor the `is_ok` flow output status for components `B3`:
```python
my_rbd.add_indicator_var(
    component="B3",
    var="is_ok_fed_out",
    stats=["mean"],
)
```
Note that the `component="."` parameter means that we want to create an indicator to monitor
the `is_ok_fed_out` variable of each component. If a component has no `is_ok_fed_out` variable,
no indicator is created. You can replace "B3" by "." to create the indication for each block.

We can launch a simulation and display the results. For stochastic simulations, it is advisable to use a high number of runs to average out the randomness (e.g., nb_runs = 10 000):
```python
my_rbd.simulate(
    {
        "nb_runs": 10000,
        "schedule": [{"start": 0, "end": 24, "nvalues": 1000}],
    }
)

fig_indics = my_rbd.indic_px_line(
    markers=False, title="Flow monitoring in the RBD", facet_row="name"
).show()
```

![Results](./examples/rbd_03/indics.png)


We observe that target `T` is correctly fed if we have flow propagation from both `B1`, `B2` and `B3` simultaneously.

The code for this example is available [here](examples/rbd_03/rbd_03.py).

### Source Triggered on condition

A source can produce and propagate a flow to the connected target as long
as it is not in failure state. However, a source with an "out_on_trigger" flow will only propagate
its flow if a triggering condition is true.

In this example, there are two sources: the first will propagate its flow by default, while the second source
will only propagate its flow if the main source cannot propagate its flow because of a failure.

```python
# Components classes
# ==================
class Source(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_out(
            name=flow1,
            var_prod_default=True,
        )
		
class SourceTrigger(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_out_on_trigger(
            name=flow1,
            trigger_time_up=1,
            trigger_time_down=0,
            trigger_logic="and",
            var_prod_default=True,
        )
		
class Target(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_in(
            name=flow1,
            logic="or",
        )
```

The specific parameters of the method `add_flow_out_on_trigger` are:
- `trigger_logic`: The logic applied on the condition to trigger the flow. Can be `and` or `or`.
- `trigger_time_up`: The transition time from the waiting state to the run state. In this
  case, the transition occurs after 1 time units.
- `trigger_time_down`: The transition time from the run state to the waiting state. In this case, the transition occurs after 0 time units. 

To activate the second source when the main source is unavailable, they must be connected as below.

```python
my_rbd.add_component(cls="Source", name="S1")
my_rbd.add_component(cls="SourceTrigger", name="S2")

my_rbd.connect_trigger("S1", "S2", flow1)
```

Here the flow to connect is `flow1` with `S1` as the main source and `S2` as the triggered source.

A classic way to represent this behavior is to use a 2-state automaton to transition between the absence and presence of a failure. In MUSCADET, this can be achieved using the `add_delay_failure_mode` method as shown below:
```python
my_rbd.comp["S1"].add_delay_failure_mode(
    name="failure_deterministic",
    failure_cond="is_ok_fed_out",
    failure_time=6,
    failure_effects=[("is_ok_fed_available_out", False)],
    repair_time=6,
)
```

The parameters of this method are:
- `name`: The name of the automaton.
- `flow_name`: The flow to stop if the component is not available.
- `failure_cond`: The condition to enable a transition from the current state to the sefailure state.
- `failure_time`: The transition time from the available state to the failure state. In this
  case, the transition occurs after 6 time units.
- `failure_effects`: The effects that occur during the transition from the available state to the failure state.
- `repair_time`: The transition time from the failure state to the repair state. In this case, the transition occurs after 6 time units.

Now we can launch a simulation and display the results for all the `fed_out` flow. 


![Results](./examples/rbd_04/indics.png)


We observe that target `T` is correctly fed if we have flow propagation from `S1` or `S2`.

The code for this example is available [here](examples/rbd_04/rbd_04.py).


### Knowledge base classes

Some generic classes can be import from the knowledge base `kb`.
These classes are:
- Source
- SourceTrigger
- Block
- Target

**Sources** are components capable of producing a functional flow
**SourceTrigger** are components capable of producing a functional flow depending on a triggering condition
**Blocks** components can receive and propagate flows
**Targets** are components that receive the flows

There are 2 methods to create a component of a class from the knowledge base.

```python
import muscadet.kb.rbd as rbd

# Components classes
# ==================
# Add components
my_rbd.add_component(cls="Source", name="S1")
s1 = rbd.Source("S1")
```

The method `add_component(cls=className, name=componentName)` can find the `className` in the imported file. (Source is available in muscadet.kb.rbd)
The second method is `rbd.Source(name)`, where `Source` is accessible from the `rbd`.

```python
import muscadet.kb.rbd as rbd

# Components classes
# ==================
# Add components
my_rbd.add_component(cls="Source", name="S1")
my_rbd.add_component(cls="SourceTrigger", name="S2")
my_rbd.add_component(cls="Block", name="B1")
my_rbd.add_component(cls="Block", name="B2")
my_rbd.add_component(cls="Target", name="T")
```
The code for this example is available [here](examples/rbd_05/rbd_05.py).

### Sequences analysis

Pycatshoo can analyze for each simulation the list of transitions that have been triggered and
obtain the sequences of all transitions obtained after all simulations.
To do this, the list of transitions to observe msut be monitored. The transitions to monitor
can be filtered to display only specific component transitions.
Here, using the pattern `#.*` allows monitoring all transitions exhaustively.

To analyze all sequences leading to a particular state of an element, use the
`addTarget` method. Thus, each simulation will stop as soon as the target is reached.

```python
# Configure sequences
# -------------------
my_rbd.addTarget("top_event", "T.is_ok_fed_in", "VAR", "!=", 1)
my_rbd.monitorTransition("#.*")
```

The parameters of the `addTarget` method are:
- `name`: The name of the target (e.g., `top_event`).
- `elementName`: the name of the target event (e.g., `T.is_ok_fed_in`).
- `elementType`: The type of the target event. Should be a variable `VAR`, `ST`, `AUT`,or `NULL`
- `op`: The operation of the condition (e.g., can be != or ==).
- `value`: The condition value to stop (e.g., a state or a value of a variable).

```python
# System simulation
# =================
my_rbd.simulate(
    {
        "nb_runs": 10,
        "schedule": [{"start": 0, "end": 24, "nvalues": 1000}],
    }
)
```

To use the Analyser and export the sequences in HTML and XML result files, some methods from
the Pycatshoo library must be imported.
The method `printFilteredSeq` will create an XML file with all the explored sequences, followed
by an HTML file if the Java application is installed. 

```python
import Pycatshoo as pyc

analyser = pyc.CAnalyser(my_rbd)
analyser.keepFilteredSeq(True)

analyser.printFilteredSeq(100, "sequences.xml", "PySeq.xsl")
```

The code for this example is available [here](examples/rbd_06/rbd_06.py).

#### Declaring the targets of a run, on any engine

`addTarget` above is PyCATSHOO's own, and a model that calls it runs on PyCATSHOO and nowhere else. A run declares its targets to **muscadet** instead with the `targets` keyword, which names each one by **the name of its event**:

```python
my_rbd.add_component(
    cls="ObjEvent",
    name="TOP_EVENT",
    cond=[[{"attr": "is_ok_fed_in", "obj": "T", "value": False}]],
)

my_rbd.simulate(
    {"nb_runs": 10, "schedule": [{"start": 0, "end": 24, "nvalues": 1000}]},
    targets=["TOP_EVENT"],          # the campaign stops at the first occurrence
)
my_rbd.simulate(..., engine="raichu", targets=["TOP_EVENT"])   # same words, other engine
```

Three things follow from where it travels, which is **beside** the declaration and never inside it:

- **the same system runs both campaigns.** A study reads its availability figures off a free-cycling run and its sequences off a first-occurrence run, and those are one model with two run configurations — so a target is a run parameter, exactly as `nb_runs` is, and an exported document (`system_spec`) carries no `targets` section for either run;
- **the name is all that travels.** Turning `TOP_EVENT` into an automaton and the state that ends a trajectory is each engine's own business, and the two engines spell it differently;
- **a target naming no event is refused before the run starts**, with `RunTargetError`, and told whether the name is unknown or is a component of another kind. That refusal is the point of the keyword: a target that reaches nobody does not fail, it produces a campaign that stops at nothing, indicators that never latch and an empty list of sequences, on a run that ends cleanly.

`addTarget` stays available and stays PyCATSHOO's: a target on a **variable** with a comparison, like the `"VAR", "!=", 1` above, has no counterpart in this vocabulary — declare the equivalent `ObjEvent` and name it.

#### What each engine received, and why that is the thing to compare

**Both engines read the declaration.** A run on a registered engine hands the document over; a run on PyCATSHOO — muscadet's own system — emits the same document and reads its own configuration off it. So one model handed to two engines yields two documents, and a divergence between them shows on a **diff**, before a single replica is drawn:

```python
system.simulate(params, engine="raichu", targets=["TOP_EVENT"])  # what the seam handed over
system.simulate(params, targets=["TOP_EVENT"])                   # PyCATSHOO

system.run_declaration          # the document this run was read from
```

That was not true while PyCATSHOO kept a construction path of its own: the document was then an *output towards the other engine*, free to drift from what the reference engine actually ran, and nothing could notice — a campaign measures one engine against itself, and a golden measures one engine against its own past.

- **Every door into a run emits it, the batch one and both interactive ones.** `simulate()`, `isimu_start()` and the engine primitive `startInteractive()` — the one `isimu_start_cli` and the COD3S TUI drive, which goes through neither wrapper. A session opened for a demonstration is a reference run like any other and carries its document.
- **The document is the model, not the run.** The same system run free-cycling and run stopping at feared events exports the same declaration, so the diff is about the model and never about how it was launched.
- **A model no document describes does not run.** An `allocation_fun`, a `Profile` whose factor is a function, a `Transfer` with no mapping form, a condition built on a PyCATSHOO variable, a `trans_name_prefix_fun`: the declaration refuses each of them by field and by component, and that refusal stops the run before any engine is reached, on a live system as on the seam. Such a model used to run on PyCATSHOO all the same, on a path with no document, so one engine ran something no other engine could be handed. Emitting the document costs 35 ms for a 300-component system, against a campaign counted in seconds.

A caller that holds a document rather than a system runs it on PyCATSHOO the way it runs it on any engine, by name. PyCATSHOO is a registered engine: muscadet's own translator (`muscadet.engines.pycatshoo`) registers it where the PyCATSHOO library can be loaded, and nothing else in muscadet imports an engine.

```python
muscadet.simulate_declaration_on("pycatshoo", document, params, targets=["TOP_EVENT"])
muscadet.isimu_start_declaration_on("pycatshoo", document, targets=["TOP_EVENT"])
```

PyCATSHOO forbids more than one live system per process, so a caller comparing a system with its own reconstruction does it in a process of its own — or compares the two documents, which needs no system at all.

#### Declaring what a model observes, beyond what it names

An engine reading a muscadet declaration can emit two kinds of indicator: the ones the document **declares**, and a set it **generates**, one per observable variable and named `{component}_{variable}`. Which of the two a model received used to depend on the route that assembled it, so a model said nothing about it and observed whatever that route happened to emit. A system declares it instead:

```python
system = muscadet.System(name="feed")                              # asks for the generated set
system = muscadet.System(name="feed", generated_indicators=False)  # observes what it declares, and that alone
system.generated_indicators = False                                # or said later, before the export
```

- **A system that says nothing asks for the generated set**, which is what every muscadet model has always been observed by. A **document** that says nothing means the opposite, the declared indicators and nothing else. The two are not in conflict: `system_spec` writes the key on **every** document it exports, so what a model wants is read off the document rather than off a default nobody can see.
- **The key is `generated_indicators`, spelled as the reading engine spells it.** The model level of the format is an open vocabulary on both sides: a key spelled otherwise is accepted, dropped, and reported by nobody, so the model would simply observe less than it asked for.
- **Only `True` or `False`.** `"false"` is a string Python reads as true, and it is refused where it is written.

```python
system.generated_indicators = True
muscadet.system_spec(system)["generated_indicators"]   # True, in the exported document
```

### The initial state, and what counts as an occurrence

At t = 0 the deterministic interactions are first stabilised to their fixpoint: every discrete flow, every effect of the state a mode starts in, every combinational gate. That fixpoint **is** the initial state, and it does not depend on the order the components were declared in. Only then does whatever can fire at t = 0 fire, and only that is an event an `nb-occurrences` indicator counts.

| Model, Source feeding a Target | `nb-occurrences` of |  |
|---|---|---|
| nothing fails | "target fed" | 0 |
| initiating failure, `occ_law_12={"cls": "delay", "time": 0}` | "target not fed" | 1 |
| mode declared in its failed state, `init_st2=True` | "target not fed" | 0, the system starts failed |

An initiating event the analyst wants counted is therefore written as a delay-0 transition, which fires after the fixpoint. A mode declared directly in its second state is a starting condition: its effect is applied from t = 0 and its repair, if any, is the first event.

A discrete loop through one negation has no fixpoint, so no initial state: the start is refused with `InitialFixpointError`, naming the variables that never settle. Break such a loop with a delay (a tempo output or a mode). A loop with several fixpoints, a latch, settles on the one the evaluation order reaches, deterministically.

Up to 5.13.0 the fixpoint was not closed inside the start phase. A component started before its supplier read the supplier's default, the truth arrived afterwards and was counted as a change, so the first row read 0 or 1 depending on which component was declared first. A mode declared in its failed state never applied its effect, and the scenario started healthy. The engine conformance registry records the point as `initial_state_occurrence`.

## Timed output initialization and state names

Each timed output owns independent activation and deactivation delays. Its
generated states are `{flow}_enabled` and `{flow}_disabled`, unique within the
component's native state namespace. Explicit `state_enable_name` and
`state_disable_name` remain available when custom names are needed; callers
must ensure those names are distinct from other states on the component.
Before 5.19.0 the generated names were `enabled` and `disabled`, so declaring
two timed outputs on one component failed during construction. References to
these generated names must migrate to the flow-prefixed names.
Portable system declarations omit these generated names since 5.19.1 and
reconstruct them on rebuild; explicit custom names remain in the declaration.

Python declarations start disabled unless `init_enable=True` is specified.
Platform imports use an explicit initial production (`prod_init`) as the initial timed state, unless the legacy interface explicitly
sets `init_enable`. An output initially true therefore starts true, without
waiting for its activation delay. Later changes use the configured delays;
an interrupted activation is cancelled and a new request starts a fresh delay.

## Flow class names: canonical and legacy

Everything above declares *discrete* flows — boolean signals that are either fed or not. Since MUSCADET 2.0 the discrete flow classes carry an explicit `Discrete` in their name, so that they read as one family beside the continuous one introduced in the next chapter.

| Canonical name             | Legacy name          |
|----------------------------|----------------------|
| `FlowDiscreteIn`           | `FlowIn`             |
| `FlowDiscreteOut`          | `FlowOut`            |
| `FlowDiscreteOutTempo`     | `FlowOutTempo`       |
| `FlowDiscreteOutOnTrigger` | `FlowOutOnTrigger`   |

The canonical names on the left are the ones to use in new models. The legacy names on the right are **supported indefinitely**: they carry no removal date, they emit no deprecation warning, and there is no plan to withdraw them. They are real classes placed inside the canonical inheritance chain — not assignment aliases — so a flow declared through a legacy name still reports that name as its runtime class, and every `isinstance` relation that held before the rename still holds.

Concretely:

- **Every example above stays valid and needs no rewriting.** `add_flow_in()`, `add_flow_out()`, `add_flow_out_tempo()` and `add_flow_out_on_trigger()` are unchanged and keep building the legacy-named classes.
- **Both spellings work in the `cls=` string form** of `add_flow`. These two declare the same output; write one or the other:

  ```python
  self.add_flow(dict(cls="FlowOut", name="is_ok", var_prod_default=True))          # legacy
  self.add_flow(dict(cls="FlowDiscreteOut", name="is_ok", var_prod_default=True))  # canonical
  ```

- Both name sets are importable from the package root, and live in the PyCATSHOO translator (`muscadet.engines.pycatshoo.flow`):

  ```python
  import muscadet

  muscadet.FlowDiscreteIn, muscadet.FlowDiscreteOut
  muscadet.FlowIn, muscadet.FlowOut
  ```

One consequence is worth knowing when mixing the two: because the legacy names sit *below* the canonical ones, a flow declared canonically is **not** an instance of the legacy class. `isinstance(flow, muscadet.FlowOut)` is `True` for a flow declared with `add_flow_out()` or with `cls="FlowOut"`, and `False` for one declared with `cls="FlowDiscreteOut"`. Test against the canonical name — `isinstance(flow, muscadet.FlowDiscreteOut)` — and it holds for both.

To enumerate a whole family rather than one class, test against its **marker base**. `muscadet.FlowDiscrete` and `muscadet.FlowContinuous` sit directly under `FlowModel`, one per family, and every class of a family descends from its own:

```python
discrete = [f for f in comp.flows_out.values() if isinstance(f, muscadet.FlowDiscrete)]
rates    = [f for f in comp.flows_out.values() if isinstance(f, muscadet.FlowContinuous)]
```

Prefer this to `not isinstance(f, muscadet.FlowContinuous)`: a negation labels *everything that is not continuous* as discrete, which stops being true the day a third family exists.

## Continuous flows

A discrete flow answers *is this component fed?*. A **continuous flow** carries a real-valued rate instead — litres per hour, kilowatts, kilograms per second — and MUSCADET integrates it over time. The two families sit side by side: a component may declare both, a rule may read a boolean flow, and a boolean output may be driven by a continuous quantity. What a continuous flow may **not** do is be connected to a discrete one; that is refused with an error naming both flows and both components.

The refusal holds on **every** connection route — `connect_flow`, `auto_connect`, `connect_trigger` and the raw `System.connect(source, "x_out", target, "x_in")` used throughout this README. Left through, a boolean signal reads as a mass flow of one unit per unit time and feeds every downstream balance, capacity level and indicator with a quantity nothing produced. Connections that are *not* flow-to-flow are untouched: a measurement link (`{c}_level_out` → `{c}_level_in`), a logic gate's export, and a trigger all resolve to no mismatch and wire exactly as before.

### Declaring continuous flows

The declaration methods mirror the discrete ones:

```python
import muscadet


class Pump(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_continuous_out(
            name="water",
            var_fed_default=10.0,  # the rate it can produce
        )


class Boiler(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_continuous_in(
            name="water",
            var_demand_default=3.0,  # what it asks for
        )
```

A continuous flow **refuses a declaration key it does not read**, by name and at declaration time:

```python
muscadet.FlowContinuousOut(name="q", var_prod_cond=["ctrl"])   # ValueError
muscadet.FlowContinuousIn(name="q", demand=5.0)                # ValueError
```

Pydantic ignores unknown keys, so both used to construct and drop the parameter: the first is the *discrete* production gate written on a continuous output — the source the modeller believes is gated produces unconditionally for the whole run — and the second is the KB's own spelling (`ConsumerContinuous(demand=...)`) against a flow-level field named `var_demand_default`, so the consumer published a demand of zero and its whole chain reported zero. The refusal names the flow, its class, the offending keys and the accepted set; it generalises what `combine` / `combine_fun` were declared-and-refused to close for one key, and those two keep their own message. The discrete family is 1.x surface and is left as it was.

Connections are declared exactly as for a discrete flow:

```python
my_plant = muscadet.engines.pycatshoo.System(name="Plant")
my_plant.add_component(cls="Pump", name="P")
my_plant.add_component(cls="Boiler", name="B")

my_plant.connect_flow(source="P", target="B", flow_name="water")
```

One connection wires **both directions**: the quantity travels downstream, and the demand travels back upstream. What is actually delivered on a connection is the lesser of what the producer can produce and what the consumer asks for — so the pump above delivers 3, not 10.

Per continuous flow named `f`, MUSCADET creates:

- `f_fed_out` — on an output flow, the total value delivered downstream. Always equal to the sum of the shares its consumers receive
- `f_demand_in` — on an output flow, the demands published by its consumers
- `f_capability_out` — on an output flow, what it could deliver if asked without bound. Written by the capability sweep; see [capability, demand, delivery and consumption](#capability-demand-delivery-and-consumption-what-agrees)
- `f_capability_in` — on an input flow, the capabilities published by its producers
- `f_out_rate` — on an output flow, the rate its production is multiplied by, holding `1.0`. The one endpoint a failure mode clamps; see [deratings](#failure-modes-on-a-continuous-output-deratings)
- `f_out_profile` — on an output flow **that declares a time profile**, the factor currently applied. A read-only publication, rewritten at every step; see [time profiles](#time-profiles-production-as-a-function-of-the-clock)
- `f_rate_out`: on an output flow, the rate it currently **delivers**, exported read-only so a third party may watch it without consuming it. Not to be confused with `f_out_rate` above, which is the multiplier: this one is the result. An observer imports it on `f_rate_in`; see [controllers](#controllers-reading-a-quantity-publishing-a-signal)
- `f_fed_in` — on an input flow, the value received: the **sum**, over every incoming connection, of the share that producer allocated to this consumer
- `f_demand_out` — on an input flow, the demand this consumer publishes upstream

and the values are read back through the flow objects:

```python
my_plant.comp["P"].flows_out["water"].var_fed.value()          # total delivered
my_plant.comp["B"].flows_in["water"].get_delivered()           # this consumer's share
my_plant.comp["B"].flows_in["water"].var_demand.value()        # published upstream
my_plant.comp["P"].flows_out["water"].get_var_demand_value()   # demand read back
```

A component transfers onto the output of the same name every continuous input **no transformation rule names** — which is the whole of them when it declares no rule at all. A transfer carries the downstream demand across unchanged — including an unbounded one a real consumer published. An output **nothing is connected to** asks for nothing, so a pass-through whose far end is unwired transfers nothing and claims nothing upstream: the same rule that governs a rule's outputs, below, so the two paths agree. A pipe standing for a discharge to atmosphere is modelled by declaring the discharge as a consumer with its own demand, which states the intent instead of resting it on an absent connection. A **capacity** behind that output is the exception both paths make: the volume claims its `fill_rate` for itself, so a two-sided tank at the end of a chain fills instead of asking for nothing.

### Transformation rules

A component that turns inputs into outputs declares an ordered set of **rules** with `add_rules`. Each rule carries a guard (`cond`), a `cons` map of consumed input coefficients and a `prod` map of produced output coefficients:

```python
class Mixer(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_in(name="run", logic="and")
        self.add_flow_continuous_in(name="water")
        self.add_flow_continuous_in(name="sugar")
        self.add_flow_continuous_out(name="syrup")

        self.add_rules(
            name="recipe",
            rules=[
                # 2 of water + 1 of sugar make 1 of syrup, while "run" holds
                dict(
                    name="mixing",
                    cond="run",
                    cons={"water": 2, "sugar": 1},
                    prod={"syrup": 1},
                ),
                # ... and nothing at all once it drops
                dict(name="idle", cond="not run", prod={"syrup": 0}),
            ],
        )
```

Key points:

- A rule set is declared **on the component**, not on an output flow. A reaction with correlated outputs cannot be stated one output at a time: declaring `prod={"x": 5, "y": 2}` keeps `x` and `y` in that proportion whatever the scale.
- `cons` names resolve against the component's **input** flows, `prod` names against its **output** flows. A coefficient left out of a map defaults to `1`.
- The **scarcest input sets the scale**. With the recipe above, water delivered at 10 and sugar at 2 produce 2 of syrup, not 5: sugar is the limiting reagent.
- **The least demanded output sets the scale.** A rule runs at the scale its **most constrained** output allows, never at the one its most demanding output would need: the outputs of a rule are correlated by construction, so running above what any one of them can take produces a surplus of the others that has nowhere to go, and nothing in the model records where it went. Two consumers asking 10 and 2 of a rule producing both in equal parts get 2 each, and the bigger one goes short: serving it would take making 8 units of the other product for a consumer that cannot take them. This was a **maximum** until 3.0.0; see the migration note below.
- **What the outputs are asked for sets how much is claimed upstream.** A component claims from its inputs only what its outputs are actually asked for, mapped back through the rule's declared coefficients. An output **nothing is connected to** asks for nothing, so it constrains nothing: a deliberately unwired output — a vent, a discharge, a branch not built yet — is a legitimate model and neither raises nor makes the component draw more. Two exceptions worth knowing: an unwired output with a **capacity** behind it does constrain, at the fill rate the volume claims for itself, which is 0 by default; and a branch that ends in an unwired **pipe** rather than an unwired output is a dead end, not a vent, and stops the rule upstream. A consumer connected and asking for **zero** is a different statement and does constrain, at scale zero. When *no* output of a rule constrains it — every one of them unwired — the rule runs at its **nominal** scale, claiming exactly its declared `cons` coefficients. Wire a consumer, and declare what it wants, whenever a scenario depends on a rule running above nominal. The one thing that still asks with nobody connected is a **capacity** sitting behind the output: its `fill_rate` is a claim the volume makes for itself, so a buffered output carries it whether or not anything is wired to it — and what is produced into that volume stays there instead of leaving through a connection that does not exist. A **full** buffer claims nothing, which under the rule above is what stops the rule filling it: an electrolyser whose hydrogen outlet is blocked runs until its pressure buffer is full, then stops, and stops making oxygen too.
- **A rule set says what its component transforms, not what its component carries.** A continuous flow present on both sides and named by no rule set is still a pass-through, exactly as it is on a component that declares no rule at all — so adding a rule to an existing splitter, buffer or manifold does not stop the flows beside it. The R31 mismatch check applies to that same residue: a *wired* flow no rule names and with no counterpart of the same name on the other side is a hole in the model and raises. A residue that lies on **one side only** transfers nothing and raises nothing — such an input is a sink and such an output a source, as they always were.
- **Two rule sets on one input share it.** Each is sized against what the previous ones left, in **declaration order**: the first set declared is the first served. Without that they were each told the whole of the input and produced twice what the component received. Each is *also* capped by what its own outputs are asked for, so a set nothing is asking anything of takes none of the shared budget rather than taking it and dropping what it makes.
- **A loss is not an absent outlet**, and the two must not be harmonised. A **derating** that cuts an output to zero does *not* cut the reagent draw: the product is made and the fault destroys it on the way out, so sparing the reagents would let the surviving outputs be made out of nothing. That is why the derating factor is composed by *maximum* over a rule's outputs while the scale above is a *minimum*. A demand of zero is the opposite statement: no fault, no outlet, and nothing may be created that has nowhere to go.
- A rule declared **without a guard** is the *default rule* of its set and applies when no other rule matches. A set may declare at most one; declaring two is refused at declaration time.
- A set with no default rule and no guard holding produces **zero** — it does not fall back on whichever rule it happens to carry.
- **At most one guard may hold at a time.** Two holding together is a model error, raised at evaluation and naming both rules.
- The flows a rule names must already be declared, so call `add_rules` *after* the `add_flow_*` calls.

#### Upgrading from 2.x: a rule runs at its least demanded output

Until 3.0.0 the scale was a **maximum** over what the rule's outputs were asked for. A **single-output** rule is byte-identical. Everything else deserves a look, and the criterion is narrower than it sounds: what is compared is `demand / coefficient`, not the demand, so two outlets asked for the same quantity still weigh differently as soon as their coefficients differ. `1 feed -> 2 a + 1 b` with both consumers asking 4 ran at 4 and now runs at 2.

Three shapes change, all toward conservation:

- a multi-output rule whose **connected** outlets are asked unequally, the ratio above included;
- an outlet whose downstream saturates while a sibling outlet keeps asking, which is the same thing arriving later: a by-product buffered on its way to a slow consumer now throttles the main product when its buffer fills;
- an **unwired** outlet with a **capacity** behind it. A capacity's `fill_rate` defaults to 0, a pure buffer that claims nothing, so such an outlet publishes a hard zero and its rule stands still from t=0 where it used to run and drop everything it made. The only shape in which an unwired outlet constrains at all.

Neither the muscadet suite nor the COD3S Platform backend suite (7316 tests) nor the H2 parity bench had any of the three, so nothing in either repository moved: the semantics only ever bit where nobody had looked. Note what that says about the parity bench in particular, whose rule *is* multi-output: it is unaffected because its oxygen outlet is wired to nothing, and an unwired outlet without a capacity is dropped from the scale entirely.

What it was doing, measured. An electrolyser making 2 hydrogen and 1 oxygen per unit of power, its hydrogen outlet wired to a tank asking for nothing and its oxygen outlet to a discharge:

| | Before (maximum) | After (minimum) |
|---|---|---|
| Power drawn | 1.0, indefinitely | 0.0 |
| Oxygen vented | 1.0/h, indefinitely | 0.0 |
| Hydrogen delivered | 0.0 | 0.0 |
| Hydrogen unaccounted for | **2.0/h** | none |

Put a 10-unit pressure buffer behind that blocked outlet and the loss stops being an accounting matter: the buffer reached **39.999 units in twenty hours** and went on climbing, past the volume it was declared with. Block the oxygen outlet too and everything was already exact, buffer resting on 10.000 and draw at 0.000. One outlet still asking was the whole of the defect.

**If a model relied on the old behaviour**, it was relying on an outlet discharging freely, and that is now said rather than inferred: leave the outlet unconnected, or wire it to a consumer asking for more than the rule can make. Both were already the recommended way to declare a vent, and the second only started working properly in 3.0.0.

**One shape cannot say it, and it is worth knowing before you meet it.** A rule-less pass-through carries the demand of whatever is beyond it and has no demand default of its own, so a branch that ends in a **pipe** wired to nothing publishes zero and stops the rule upstream, main product included: a reactor delivering 10 of its useful product drops to 0, silently. An unwired *output* is a modelled vent; an unwired *pipe* is a dead end. Wire a discharge at the end of that pipe, or remove the pipe.

**The production sweep obeys that scale too, since 3.1.0.** It used to size each rule set from the shared input budget alone, without reading the scale back, and that is equivalent only when the demand sweep has already narrowed the input to what the outputs want. Two shapes escaped it:

- **Two rule sets on one input.** The budget is then the aggregate, so a set the demand sweep had stopped ran anyway, ate the budget its sibling needed, and dropped what it made. Measured on a supply of 5: the first-declared set ran at 4 and dropped 4 an hour while the second, the only one with a real consumer, produced nothing, and swapping the declaration order swapped which consumer was served. Declaration order stays the priority order over a contested budget; it no longer decides whether anything is dropped.
- **A rule that consumes nothing**, which is a *single*-set change and the one to check your models for: a source rule with no `cons` map, or the catalyst idiom whose only coefficient is 0. There is no reagent to size against, so the demand never reached the production. Such a rule now delivers what its outputs ask for instead of its nominal rate. A 2 kW generator feeding a 0.5 kW load produces **0.5**, where it used to produce 2.0 and push 1.5 into a buffer that claims nothing: `fill_rate` defaults to 0. Declare the fill rate the buffer really has and the charging comes back, stated rather than inferred.

**What this does not close: two rule sets producing into ONE output.** Each set is handed the whole of that output's demand and nothing apportions it, so the mirror image of the shared input budget is still open on the output side. Measured, two sets each making `x` for a consumer asking 3: production 6.0, delivery 3.0, three an hour drawn from the suppliers and dropped. Closing it takes an apportionment policy over a contested output, which the input side has and the output side does not.

#### Guards

A guard is a **conjunction** of operands. It may be written as a string, which is normalised into structured operands at declaration time, or given structurally in the first place. These two rules are identical:

```python
dict(cond="run and level >= 10", cons={"water": 3}, prod={"syrup": 1})

dict(
    cond=[
        {"name": "run"},
        {"name": "level", "op": ">=", "value": 10},
    ],
    cons={"water": 3},
    prod={"syrup": 1},
)
```

An operand mapping carries:

- `name` — a flow of this component (a discrete flow, or a continuous one)
- `negate` — `True` reads the boolean operand inverted; the string form spells it `not name` or `!name`
- `op` and `value` — given together, they make the operand a **comparison** of the quantity that name carries against a threshold. The six operators are `<`, `<=`, `>`, `>=`, `==`, `!=`. A comparison cannot also be negated: use the opposite operator.
- `port` — `"in"` or `"out"`, to disambiguate a name carried by both an input and an output flow of the component. Left out, the input is resolved first.

An operand carrying no `op` reads a boolean state, which is what a **discrete** flow holds. On a **continuous** flow there is no state to read, only a rate, so such an operand is normalised at declaration into the comparison it always meant: `{"name": "q"}` becomes `q != 0` and `{"name": "q", "negate": True}` becomes `q == 0`. The stored form, what `component_spec` reads back and the error messages all show the comparison. The same normalisation applies to a discrete output's `var_prod_cond`, which shares this vocabulary.

The test is unchanged, since `bool(x)` and `x != 0` agree on every float, but three things around it are not:

- the quantity is now read **live** from the connections instead of from the `var_fed` mirror a sensitive method refreshes between integration steps, so the condition no longer lags one step behind the value it watches;
- the crossing becomes **watched**, so the condition fires at zero rather than at the next integration step. The automaton settles at `t = 0`, which costs an **interactive** session one extra `isimu_step_forward` before it reaches the first dated transition. A driver stepping a fixed number of times, or asserting which transition fires first, sees that change;
- the operand becomes visible to the instantaneous-loop detection, which collects comparisons only. **A model that gates a producer on a boolean read of a rate arriving from it is therefore now refused** at its first `isimu_start()` or `simulate()`, with `RateComparisonLoopError`, where it used to build and run. The loop was always there; only the diagnostic is new. Break it with an integrated state, typically by reading a capacity level over a measurement link rather than the rate itself.

The string grammar is deliberately minimal: a flat conjunction joined by `and`, with `not` / `!` and the six comparison operators. There is no disjunction, no parenthesis and no arithmetic — express a disjunction as several rules.

Guards compile into a **watched mode automaton**, one state per rule. Two consequences matter to a modeller: a threshold such as `level >= 10` fires *at* the crossing rather than at the next integration step, and the coefficients are frozen while the mode holds. The active rule is readable back:

```python
my_plant.comp["MIXER"].rule_sets["recipe"].active_rule().name  # -> "mixing"
```

`active_rule()` returns `None` when the set declares no default and no guard holds.

### Capacities

A **capacity** is a volume a component holds over one or more of its continuous flows. It is declared independently of the transformation rules, so a buffer can be added to an existing model without touching its logic:

```python
import math


class Tank(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_continuous_in(name="water")
        self.add_flow_continuous_out(name="water")

        self.add_capacity(
            name="tank",
            flow="water",
            capacity=1000.0,
            side="in",
            fill_rate=math.inf,
            content_init={"water": 200.0},
        )
```

The parameters are:

- `name` — the capacity name, unique on the component. It is also the name of the **measurement channel** a sensor observes it through.
- `flow` / `flows` — the held flows. `flow` is the single-flow short form; `flows` takes a list of names, or of mappings carrying `name` and `weight`.
- `capacity` — the volume the held flows **share**, a single strictly positive scalar.
- `side` — `"in"` places the whole capacity upstream of the component's rules, `"out"` downstream. Left out, it is resolved from the held flows and defaults to `"in"` for a flow carried by both sides. Every held flow must resolve to the same side.
- `transmits` — whether the volume passes on what it does **not** hold back: the existence of the branch an empty capacity serves on, where what currently crosses it goes through. The default `True` is what every capacity did before the field existed, and MUSCADET's own solver takes that branch from the wiring rather than from the key — the field is declared so that an **exported document** says it, `side` being unable to: `CapacityContinuous(ports="both")` and `ports="out"` are both `side="out"`, so a buffer and a reservoir came out of the document alike, and an engine reading it back had nothing but the presence of an input flow of the same name to tell them apart. It is *not* a third rate beside `fill_rate` and `serve_rate`: those two say how much, claimed and capped; this one says only whether the branch is there. Declared on `add_capacity`, where a component's rules are a route through the volume that its ports do not show. **`CapacityContinuous` derives it from `ports` and does not accept it** — that class declares no rule, so the ports settle the question, and since the solver transits whatever the key says, an explicit value could only restate the derivation or make the document contradict the engine that wrote it. The COD3S Platform importer derives it too, from the interfaces and the rules of the class.
- `fill_rate` — what the volume claims **for itself** while it has room, on top of the demand crossing it. The default `0` is a pure pass-through buffer: it asks for exactly what passes through it, and therefore never stocks up. `math.inf` means "whatever the producer can deliver" — a tank connected to a pump fills at the pump's rate. The claim is the volume's own, so it does **not** depend on anything being connected downstream: a tank at the end of a chain, its own output wired to nothing, fills at its producer's rate exactly as one in the middle of it does.
- `serve_rate`: a **ceiling** on what the volume releases, per held flow. The default `math.inf` is no ceiling at all, which is what every model had before the field existed. It is *not* the twin of `fill_rate`, and reading the two as a pair is the mistake to avoid: `fill_rate` is a **claim**, what the volume asks for itself over and above the demand crossing it, so it makes a tank fill; `serve_rate` asks for nothing and only caps what leaves. The name is taken from the quantity it bounds rather than made symmetric, for that reason. A battery rated at 40 kW is `serve_rate=40`, whatever its stock and whatever it is asked for. The ceiling bounds the delivery **and** the capability the volume publishes, so a consumer downstream sizes itself against what it will actually get.
- `serve_cond`: a **command** on the discharge, written in the operand vocabulary a production condition uses: the same shapes, the same conjunctive-normal form, the same comparison grammar. An empty condition holds, so a capacity declaring none is uncommanded. This is the half a production condition cannot reach: that one gates what a component *produces*, and what leaves a volume is *stock*, so a control signal wired to a battery gated its charge and never its discharge.
- `content_init` — the initial raw quantity per held flow; an omitted flow starts empty. Validated at declaration: each quantity must be positive or zero, and the **weighted** total must fit in the volume. A tank declared at five times its own capacity used to build, start `full`, throttle its producer from t=0, and report a bound violation its own empty/full automaton could not raise — being already past it. The bound is on the weighted sum because several constituents share one volume: `{"a": 40, "b": 40}` at weights 1 and 2 occupies 120 of a volume of 100, though neither exceeds it alone.

The bounds are what a capacity is for, and they are watched by the solver so they are reached exactly:

- a **full** capacity accepts only what leaves it, so the demand it publishes upstream collapses and its producer delivers less;
- an **empty** one serves only what currently transits through it;
- a **stocked** one answers a consumer asking without bound out of its stock — "deliver whatever you can" is what it holds, not what it produces — and never serves more than what it holds plus what transits it, nor more than its `serve_rate`.

`{capacity}_serve_rate_{flow}` is a public variable created at the declared ceiling, the endpoint a failure mode clamps by name to throttle a discharge, exactly as `{flow}_out_rate` is for a continuous output. MUSCADET never writes it:

```python
battery.add_atm2states(
    name="derate",
    occ_law_12={"cls": "exp", "rate": 1e-4},
    effects_12=[("store_serve_rate_elec", 10.0)],   # 40 kW rated, 10 kW left
)
```

A command composes with the ceiling by **branching**, never by product: `serve_rate` defaults to `math.inf`, and `inf * 0` is NaN, which would poison every level downstream of the volume rather than stopping it. False gives zero, true gives the ceiling. The capability announces zero over the same span, which is what keeps a consumer downstream from sizing itself as though the battery were pouring. Charging through a commanded halt is available and it is **declared**: a volume carries upstream what it may release plus what its `fill_rate` claims for itself, so at the default `fill_rate=0` a halt stops the way in as well, and a battery meant to charge while shed says so:

```python
class Battery(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_in(name="supply", logic="and")     # the command port
        self.add_flow_continuous_in(name="elec", var_demand_default=100.0)
        self.add_flow_continuous_out(name="elec")
        self.add_capacity(
            name="store",
            flow="elec",
            side="out",
            capacity=1000.0,
            content_init={"elec": 500.0},
            serve_rate=40.0,          # 40 kW rated
            serve_cond=["supply"],    # and only when told to
            fill_rate=12.0,           # charges at 12 kW whatever it is told
        )
```

The operands name what the component already carries, so a boolean command port has to be declared. A subclass does it as above; on `CapacityContinuous` the `control` key declares one, and it gates nothing by itself: it is the port a `serve_cond` operand then names, which keeps what the port does visible in the condition rather than implied by the key.

```python
plant.add_component(
    name="BAT", cls="CapacityContinuous", flow="elec", capacity=1000.0,
    content_init={"elec": 500.0}, serve_rate=40.0,
    control="supply", serve_cond=["supply"],
)
```

A comparison reads a **capacity level over a measurement link**, which is the sanctioned shape: `serve_cond=[{"name": "reserve", "op": ">=", "value": 100.0}]` gives a volume a reserve floor. The crossing is watched, so the floor is settled on rather than noticed at the following step: measured on one montage, the level stops 0.043 below the floor against 0.5 with the automaton removed.

**A discharge command is watched by the loop detectors, like any other.** The seeds read a capacity's condition alongside the production conditions of the output flows, and a discharge is a fourth way a component's production can depend on a discrete input. So the same physics written on a capacity and on an output gets the same verdict: a signal thresholded on a rate and wired back to command the volume delivering it is refused at the first run, and so is a discharge commanded by a threshold on its own observed rate. Moving a gate from an output to a capacity no longer loses the diagnostic.

What stays open is narrower and worth naming: a discharge thresholded on a rate **arriving at its own component**. The comparison and the command then sit on one component, so no edge of the graph runs between them and no signal leaves; what closes is the demand a volume publishes upstream, which is capped by what it may release. Such a montage admits two fixpoints when the threshold sits between the regimes, and the solver keeps whichever the first evaluation reached. Threshold a **level** and the question does not arise: a level is integrated, and integrated state is what breaks a loop.

Commanding a discharge from a measure of **production** stays legitimate, and that is why the shape is not forbidden outright: a battery helping a plant on one bus, ordered by a threshold on what the plant delivers, builds. The two producers are siblings, so the order never reaches what the threshold reads.

The ceiling caps what **leaves**, whatever the state of the volume and whichever side it sits on. An empty capacity is a pass-through and still passes on at most its rating; a capacity declared `side="in"` releases into its component's rules under the same ceiling, so a hopper at `serve_rate=40` feeds a mill 40 whatever the mill would otherwise draw.

Three things it is **not**, each of which a first cut got wrong and each now pinned by a test:

- **not a floor.** An empty tank at `serve_rate=40` fed at 20 passes 20 on, and a consumer asking without bound still gets only what arrives. Declaring a maximum never raises a rate.
- **not a cap on what arrives.** The volume asks its producer for what it can actually pass on, so a `fill_rate=0` buffer stays the pure pass-through it is documented to be instead of piling up the difference. A battery that should charge says so with a `fill_rate`; the ceiling alone does not make it charge.
- **not readable by a volume with no way out.** `CapacityContinuous(ports="in")` is an accumulator: it declares no output and no rule, so nothing would ever consult the ceiling. Declaring one there is refused by name rather than silently ignored.

**A stock beside the rules needs a ceiling when what it feeds takes without bound.** A `side="in"` capacity holding a stock and declaring no `serve_rate` serves its rules without limit; if what the rules feed takes without limit too (a room with `fill_rate=math.inf`), nothing bounds the rule at all. The physics is an instantaneous transfer, which a rate cannot express, so the run is refused at the first evaluation meeting it with `muscadet.UnboundedRateError`, naming the component, the rule set and the capacity. Up to 5.11.0 it ran at one rule activity per time unit, a rate the model never stated: the same model written in seconds drained 3600 times slower in physical time. Declare the `serve_rate` the stock may leave at, or bound the demand downstream. A rule consuming nothing is not concerned, its declared `prod` being its rate.

**Weights and composition.** Several constituents may share one volume. Each carries a `weight`, the volume one unit of it occupies:

```python
self.add_capacity(
    name="vessel",
    flows=[
        {"name": "m1", "weight": 1},
        {"name": "m2", "weight": 3},
        {"name": "m3", "weight": 5},
    ],
    capacity=1000.0,
    side="out",
    content_init={"m1": 30.0, "m2": 10.0, "m3": 10.0},
)
```

A draw on such a volume is composed at the constituents' **raw quantity** share — not at the share of the volume they occupy. A mixture therefore cannot serve a pure constituent: asking for more of one than its share of the draw allows serves only that share.

What a capacity reports:

```python
tank = my_plant.comp["TANK"].capacities["tank"]

tank.get_quantity("water")   # raw quantity held, of one flow
tank.get_quantity()          # ... or of the capacity as a whole
tank.get_fill("water")       # weighted fill
tank.total_fill()            # total weighted fill, in [0, 1]
tank.is_empty, tank.is_full
tank.get_inflow("water"), tank.get_outflow("water")
tank.weight_of("water")
```

#### Crossing a bound

A tank drained faster than it is filled empties at a definite instant, and from
that instant its consumer gets exactly what transits the volume. The empty and
full bounds are **watched**: the solver root-finds the crossing rather than
noticing it at the next integration step.

```
  t=  9.75   level= 0.500000   served= 6.000
  t= 10.00   level= 0.003333   served= 6.000     <- 20 units at -2 per unit
  t= 10.25   level= 0.000000   served= 4.000     <- what the source delivers
```

The search resolves to `dtCond`, so the solver stops just past the bound. What
it leaves there is taken back: the state is put **exactly on** the bound, once,
when the automaton fires. A level therefore never reads outside the volume its
model declares.

That costs a conservation error of the size of the overshoot, `dtCond` times
the crossing rate, paid once per crossing. Tighten `dtCond` to shrink it, at
the usual cost in integration time.

**On a volume holding several constituents, the excess is charged to the ones
that were flowing in**, at their weighted share of that inflow. A constituent
at rest pays nothing: scaling every constituent back would take matter from one
that never moved, which no balance records and which accumulates over every
crossing.

### Allocation policies

When the demands of several consumers exceed what a producer can supply, the output flow decides how to split what there is. The policy is declared on the continuous output:

```python
# Proportional to the demands -- the default, and the only policy that stays
# meaningful when consumers come and go.
self.add_flow_continuous_out(name="q", var_fed_default=10.0)

# Fixed shares, keyed by CONSUMER COMPONENT NAME. They must sum to 1.
self.add_flow_continuous_out(
    name="q",
    var_fed_default=10.0,
    allocation="shares",
    allocation_shares={"C1": 0.7, "C2": 0.3},
)

# Ordered priorities: the lowest number is served first, and a consumer no
# priority is declared for is served last.
self.add_flow_continuous_out(
    name="q",
    var_fed_default=10.0,
    allocation="priority",
    allocation_priorities={"C1": 1, "C2": 2, "C3": 3},
)
```

Whatever the policy, a consumer proposed more than it demanded is capped at its demand and the policy is applied again to what is left, until no consumer exceeds its demand.

**The proportional policy weighs each consumer by the demand it declares**: a supply of 12 shared by demands of 6 and 18 serves 3 and 9, half of each. Consumers in parallel on a saturating source are all served the same fraction of what they need, the shortage reaching them through a common quantity (a sagging voltage, a falling pressure). The split is continuous up to an unbounded demand: a supply of 5 shared by a consumer asking 2 and one asking `D` serves the first 0.83, 0.01 and 1e-5 for `D` = 10, 1000 and 1e6, and nothing for an unbounded `D`. An open outlet takes everything; several of them share it equally. One need gets one share however it is modelled: a pure consumer declaring 18 and a rule whose downstream asks 18 weigh the same. A volume meant to share its source with others therefore declares a finite `fill_rate`, not `math.inf`. Shares and priorities never read a claim as a weight. An `allocation_fun` receives the claims as declared, an unbounded one included, and a split proposing a non-finite quantity is refused. From 5.11.0 to 5.23.0 each claim was truncated at the quantity available before the split read it, which served 4 and 8 in the first example.

A declaration that cannot be applied — an unknown policy name, shares that do not sum to 1, `"shares"` without an `allocation_shares` map — is refused at declaration time rather than showing up as a slightly wrong split inside a run.

When none of the three policies expresses what a component needs, `allocation_fun` takes a Python callable `split(available, demands) -> {consumer: quantity}` and is used **in preference** to the declared policy. It only proposes a split; the surplus redistribution above still applies to it:

```python
def split_evenly(available, demands):
    """One each, whatever is asked for."""
    if not demands:
        return {}
    return {key: available / len(demands) for key in demands}


self.add_flow_continuous_out(name="q", var_fed_default=10.0, allocation_fun=split_evenly)
```

### Capability, demand, delivery and consumption: what agrees

Three quantities travel through a continuous component:

| | |
|---|---|
| **capability** | what each of its outputs could deliver if asked without bound — published downstream so its consumers can size a claim they can honour |
| **demand** | what it publishes upstream — the downstream demand mapped back through the rule's declared coefficients, bounded by the scale the rule's other inputs can sustain |
| **delivery** | what its suppliers actually give it — the lesser of production, demand and its allocated share |
| **consumption** | what its rule actually uses — `scale × uptake × coefficient`: the scale set by the scarcest input, and the `uptake` its outputs were actually produced at |

**Delivery equals consumption.** A rule limited by one reagent is fetched more of the others than it can use, because the demand was sized before the scale was known. What it does not use is **released back to the supplier** at the end of the production sweep, so nothing is destroyed:

```python
electro = plant.comp["Electro"]          # 4 H2O + 1 Elec -> 1 H2 + 1 O2

electro.flows_in["H2O"].get_delivered()  # 2.0  -- the source is the bottleneck
electro.flows_out["H2"].var_fed.value()  # 0.5  -- so the rule runs at 0.5
electro.flows_in["Elec"].get_delivered() # 0.5  -- and it draws 0.5, not 1.0
```

Behind a stock, this is the difference between a battery falling from 100 to 97.5 over five time units and one falling to 0.67. What a component draws equals what it consumes plus what it stores, for every component and at every stop.

**A derated or profiled output draws less too.** `rule_scale` computes what the *inputs* allow, and the derating rate and the time profile scale what the outputs *deliver* — so the draw has to follow the second, not the first. An electrolyser whose `H2` output a failure mode cuts to zero produces nothing and therefore consumes nothing; it does not go on emptying its battery and its water tank at the nominal rate for the rest of the mission, nor starve a rival sharing them as if it were still running:

```python
electro.flows_out["H2"].get_effective_rate()  # 0.0  -- the mode cut it
electro.flows_out["H2"].var_fed.value()       # 0.0  -- so it produces nothing
electro.flows_in["Elec"].get_delivered()      # 0.0  -- and it draws nothing
battery.capacities["battery"].get_outflow("Elec")   # 0.0 -- the stock is frozen
```

A rule producing **several** outputs is scaled by the **largest** of their factors, not the smallest. A derating is a loss on the leg it bears on, never a saving on the reagents the other legs still consume: cutting one output of a two-output reaction to zero while the other still delivers in full must not cut the draw to zero, or the surviving output would be making matter out of nothing. On a single-output rule — where a derating is almost always declared — the two coincide. A factor above 1 (an amplifying profile) leaves the draw at the scale the supply allowed: there is nothing more to draw.

The demand is deliberately **not** scaled, exactly like the derating and the profile themselves: the demand sweep maps demand back through the rule's *declared* coefficients. A derated component therefore still asks for its nominal share and hands the surplus straight back.

A **pure consumer** — an input no rule, transfer or mixture group accounts for — is capped at the demand it declares. Every connection carries that whole demand, so with several suppliers each answers within it and their sum does not: sources of 9 and 3 behind a consumer asking 6 would otherwise deliver 9. Capped, they deliver 4 and 2, exactly as they do behind a 1:1 rule. A consumer declaring `demand=math.inf` caps nothing and still takes whatever arrives.

Two draws are deliberately **not** capped, and neither destroys anything:

- an input a **capacity** buffers — the surplus enters the volume, which is what a buffer is for, and `draw = consumption + storage` still holds;
- a connection whose producer never allocated a split, which has nothing to correct.

**Demand equals consumption too** on every input but the limiting one, and the capability channel is what makes it so.

The demand is mapped back through the *declared* coefficients — production has not run, so there is no scale to size it on — and left at that, a component limited by a scarce reagent asked for its nominal share of the abundant ones. It no longer took it, but it still competed for it, and two consumers of one supply were split in proportion to a demand one of them could not honour: `0.999` against `0.001` under an unbounded downstream demand, where `0.0909` and `0.909` are the shares each can actually use.

No lagged scheme closes that. A delivery is `min(capability, demand)`, so a demand recomputed from what *arrived* is self-referential — the quantity being looked for has already been destroyed. Measured: bounding by the previous production scale converges on a wrong fixed point; bounding by the previous deliveries decays to **zero** (0.1 down to 5e-4 over 4000 evaluations); adding a saturation test **oscillates with period 2**. The solver also evaluates the equation set once per integration step at an advancing time, so there is no inner fixpoint to lean on.

What was missing is the suppliers' **capability** — what each could deliver if asked without bound — so MUSCADET publishes it, on a channel of its own and a sweep of its own:

```python
# SE supplies 1.0.  U1 is limited to 0.1 by another input; U2 can use 1.0.
se.flows_out["E"].get_capability()    # 1.0    -- published downstream
u1.flows_in["E"].var_demand.value()   # 0.1    -- what U1 can honour, not 1.0
u1.flows_in["E"].get_delivered()      # 0.0909 -- the fair share
u2.flows_in["E"].get_delivered()      # 0.909  -- its due, at last
```

A demand is bounded by

```
demand_i = coefficient_i × min( downstream scale ,
                                min over j ≠ i of ( capability_j / coefficient_j ) )
```

The minimum runs over the **other** inputs: a reaction short of one reagent does not claim the others it could not use. The input being sized is not bounded by its own supplier. Its claim is the need behind it, which may exceed the supply: an electrolyser venting oxygen to a sink asking 1000 claims 1666.67 of water from a pump delivering 5, and is delivered 5. On a shared supply that figure is the weight of the need. One source of 12 feeding a unit that needs 6 and a unit whose downstream asks 18 serves them 3 and 9, as it serves two plain consumers declaring 6 and 18. From 5.10.0 to 5.23.0 the minimum ran over every input, which truncated the second claim at 12 and served 4 and 8.

The bound is only as good as the capabilities it reads. A component that replaces `compute_production` with an equation of its own must replace `compute_capability` too, or its outputs publish what the generic sweep computes (`var_fed_default`, 0 by default) and its consumers ask it for nothing.

It settles on the **first** evaluation, under a modest downstream demand and an unbounded one alike — a capability is published, never inferred, so there is nothing to converge towards.

Per continuous flow `f`, the channel adds `f_capability_out` on an output (what it could deliver if asked freely) and `f_capability_in` on an input (a reference collecting what its producers publish). Both are written by the sweeps at every step, so a failure mode may not usefully clamp either; the endpoint a mode wants is `f_out_rate`. The sweep runs **downstream, ahead of the demand sweep**: capability, then demand, then production, then the capacity levels.

**A capability is what is available now, not the rating.** It carries the factor production carries: time profile × effective rate × production gate, applied where production applies it, before an output capacity substitutes for the flow. A solar field rated 35 announces 0 at midnight and 10 when its curve is at 0.29; a source derated to half announces half; an output whose production condition is false announces 0. A stocked volume still announces what it can serve, since what leaves a stock is not production. Up to 5.8.0 the capability was the nominal rating, so a rule whose first reagent came from a source producing nothing still claimed the others as if it were running.

**What this does not close: a capability two rivals read at once.** An input sums what its producers publish and apportions nothing, because the question is asked before any demand exists to apportion against. So two consumers of one source each size their claim as if the other were absent, and their claims still sum above what exists. That is why `release_unused_supply` stays exactly where it is — it is a no-op on the common path now, and still fires in three places:

- two rivals over-counting one supplier's capability, as above;
- a **derating or a time profile on the consumer's own output**: the demand sweep sizes a claim on the rule's declared coefficients, so a component whose output is cut still asks for its nominal share and hands the surplus back. A *supplier's* profile, derating or production gate is not one of these places: since 5.9.0 its capability carries them (see below);
- a capacity whose level moves between the sweeps.

**One consequence worth stating plainly.** A capacity on the **input** side no longer fills out of an over-demand it never used to be entitled to. A volume accumulates what its declared `fill_rate` claims for itself, and nothing else — which is exactly what `fill_rate=0` ("pure pass-through buffer") always said. A model that relied on a buffered input filling from the surplus of a claim its rule could not honour must now declare the claim:

```python
self.add_capacity(name="cuve", flow="w", capacity=10.0, side="in",
                  fill_rate=3.0)      # what the volume claims for ITSELF
```

### Failure modes on a continuous output: deratings

A continuous output carries an **effective rate**, defaulting to 1, by which whatever it produces is multiplied. A failure mode declares its effect against the output flow, giving the rate it leaves:

```python
my_plant.comp["P"].add_delay_failure_mode(
    name="wear",
    failure_time=13.0,
    failure_effects=[("water", 0.4)],  # 40 % of nominal while the mode holds
    repair_time=1e6,
)

my_plant.comp["P"].add_exp_failure_mode(
    name="cavitation",
    failure_rate=1e-3,
    failure_effects=[("water", 0.0)],  # a total loss of production
    repair_rate=1e-2,
)
```

- The effect pattern is matched on the flow name **and** on the name of the variable it exports, so `"water"` and `"water_fed_out"` designate the same output.
- The flow-name match is **anchored** (`^...$`): `("H2", 0.5)` names `H2` and never `H2O`. An unanchored match let a declaration meant for one output silently halve its neighbour.
- One pattern reaches **every output it names, in both families**. `failure_effects=[(".*", False)]` on a plant declaring an `H2` rate beside an `H2_status` signal derates the rate *and* clears the signal's availability; a continuous match no longer diverts the pattern away from the discrete outputs it also names.
- A pattern naming no output flow at all keeps the 1.x resolution: an unanchored regex over the component's variable basenames, which is what `("is_ok_fed_available_out", False)` relies on.
- A rate of `0` expresses a **total loss of production**. Continuous flows carry no separate boolean availability gate: the one number expresses both the cut and the degradation.
- A mode that derates on one state returns the output to its nominal rate on the other, unless it declares a value there itself (a mode repairing to a degraded rather than an as-new state is a legitimate model).
- The same declaration works with `add_atm2states`, and the effect-string form carries numeric values: `comp.compute_effects_tuples("water=0.25")` yields `[("water", 0.25)]`.

#### Concurrent deratings compose by minimum

**When several failure modes derate the same continuous output at once, the effective rate is the minimum of the active deratings.** Two modes leaving 0.5 and 0.8 of an output give an effective rate of 0.5 — not 0.4, their product, and not whichever value the mode that fired last happened to write.

MUSCADET computes that minimum itself, and allocates **one derating variable per (mode, output flow) pair**, named `{mode}_derating_{flow}`. A mode therefore clamps the variable *it* owns and never a shared one, which is what makes the rule order-independent and, more importantly, safe on repair: when the mode leaving 0.5 repairs while the mode leaving 0.8 still holds, the effective rate becomes 0.8. On a single shared variable the repair would have written 1 back and hidden a degradation that never went away.

The rate and the per-mode variables are readable back:

```python
flow = my_plant.comp["P"].flows_out["water"]

flow.get_effective_rate()                  # the minimum over everything derating it
flow.var_out_rate                          # the shared rate variable, water_out_rate
flow.derating                              # {mode name: variable}
my_plant.comp["P"].derating_vars_of("wear")  # {variable basename: variable}
```

A mode declared **outside** the component, a native `cod3s.ObjMode2S` naming variables by their exact basename, cannot allocate its own: `my_plant.comp["P"].add_derating("leak", "water")` creates `leak_derating_water` for it to clamp. That allocation is part of the component's declaration. `component_spec` writes it in a `deratings` section (`[{"mode": "leak", "flow": "water"}]`) and `build_component` replays it after `set_flows()`, before the modes, so a system read back into a declaration rebuilds with the variable the outside mode targets. A pair that a mode declared on the component also allocates is left out, since that mode recreates it.

#### The shared rate variable: `{flow}_out_rate`

Every continuous output also carries **one shared rate variable**, named `{flow}_out_rate` — `water` gives `water_out_rate` — created with the flow itself and holding `1.0`. It is public, writable, and in existence from the moment the flow is declared. Setting it to `0` is a total loss of production, exactly like a derating of `0`.

It exists so that **anything targeting a component variable by name can derate a continuous output**, with no MUSCADET-specific call anywhere in the declaration. A native `cod3s.ObjMode2S` / `cod3s.ObjFM*` resolves its effects against the target component's declared variables by name, and this is the one a continuous output offers it:

```python
my_plant.add_component(
    cls="ObjMode2S",
    mode_name="leak",
    targets=["P"],
    occ_law={"cls": "delay", "time": 13.0},
    not_occ_law={"cls": "delay", "time": 2.0},
    occ_effects={"water_out_rate": 0.5},      # 50 % of nominal while the mode holds
    not_occ_effects={"water_out_rate": 1.0},  # back to nominal on repair
)
```

The output's two other variables, `water_fed_out` and `water_demand_in`, belong to the PDMP solver and are rewritten at every integration step: a clamp on either is erased inside the step. `water_out_rate` is the endpoint to clamp.

#### Effects the solver would overwrite are refused, not ignored

The same is true of every other variable the sweeps write, and naming one is now a **refused declaration** rather than a mode that builds, runs and does nothing:

| Named in an effect | Why it cannot work | What to write instead |
| --- | --- | --- |
| `{flow}_fed_{in,out}`, `{flow}_demand_{in,out}`, `{flow}_capability_{in,out}` | rewritten by the three sweeps | `("{flow}", rate)` on an output; on an input, derate the producer |
| `{flow}_out_profile` | a read-only publication of the applied factor | declare a different `profile`, or derate the output |
| `{c}_qty*`, `{c}_fill*`, `{c}_inflow_{f}`, `{c}_outflow_{f}` | integrated by the solver, or written at every hop | derate the output the capacity buffers, or gate it with a rule guard |
| `{m}_level`, `{m}_fill` of a **sourced** publication | republished at every integration step | clamp `{m}_level_gain` |

The refusal names the variables the pattern reached and the endpoint that works. It fires only when a pattern matches **nothing else**: a wildcard that also names something clampable keeps sweeping the component as before, and a publication declaring no `source` stays a plain writable variable a model may drive.

**The two mechanisms compose, they do not compete.** `get_effective_rate()` is the minimum over the shared variable *and* every per-mode derating, so a mode declared outside MUSCADET and a mode declared on the component can degrade one output at once and neither hides the other. MUSCADET itself never writes `{flow}_out_rate`: it keeps the per-mode variables for the modes whose identity it knows, precisely so that two of them stay independent on repair.

For a caller holding a pattern rather than an exact name, `comp.pat_to_var_value_list(("water", 0.5))` resolves onto `water_out_rate` and drops the solver-owned endpoints.

#### Standalone failure modes

A failure mode declared as a **component of its own** (several targets, a common cause) is a `cod3s.ObjFM*`: `ObjFMExp`, `ObjFMDelay`, `ObjFMInst`, or the generic `cod3s.ObjMode2S`. It names its targets' variables by their **exact basename**, so a discrete output is reached through its availability gate and a continuous one through its public rate:

```python
my_plant.add_component(
    cls="ObjFMDelay",
    fm_name="shared_supply",
    targets=["P", "Q"],
    failure_effects={"water_out_rate": 0.4, "status_fed_available_out": False},
    failure_cond=[[{"attr": "power_fed_in", "value": True}]],
    failure_param=[(13.0,), (13.0,)],
    repair_cond=False,
    repair_param=[(1.0,), (1.0,)],
)
```

A condition is a cod3s structured tree: a list of alternatives, each a list of `{"attr", "ope", "value"}` leaves that must all hold, read on every target of the combination (or on `"obj"` when a leaf names one).

**What such a mode reads and writes is published for the loop analysis.** At the pre-run step MUSCADET records, on each target, the variables the mode's conditions read and the ones its effects clamp (`ObjFlow.mode_signals`, one entry per mode and target). An instantaneous loop closed through a standalone mode, a mode gated on a signal derived from the very rate it cuts, is therefore refused at the first start like any other. A condition written as a Python callable reads what nothing can derive from a function body and stays invisible to that check.

**Two standalone modes clamping one `{flow}_out_rate` contest one variable.** They do not compose by minimum the way modes declared on the component do, since that composition needs a variable per mode. Declare `effects_priority` on the modes to rank them, or declare the modes on the component (`add_exp_failure_mode`, `add_delay_failure_mode`) when each needs its own derating.

`muscadet.ObjFailureMode`, `ObjFailureModeExp` and `ObjFailureModeDelay`, the regex-on-flows façades of 2.x to 5.x, were **removed in 6.0.0**. A model or a stored declaration naming one is refused with the cod3s class to write instead. The migration is mechanical: `{"f": False}` becomes `{"f_fed_available_out": False}`, `{"q": 0.5}` becomes `{"q_out_rate": 0.5}`, a wildcard is written out flow by flow, and the condition shorthand `{"c": True}` becomes `[[{"attr": "c_fed_in", "value": True}]]`.

### Time profiles: production as a function of the clock

A continuous output's production is otherwise either a constant — the rate it was declared with — or whatever its transformation rule computes from what its inputs deliver. A **profile** is the third term: a declared function of simulation time scaling what the output produces, so a solar curve or a daily demand cycle is stated on the flow rather than wired as a component recomputing an equation of its own.

```python
import math
import muscadet


class Panel(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_continuous_out(
            name="power",
            var_fed_default=100.0,  # the nominal the curve scales
            profile=muscadet.SinusoidalProfile(
                amplitude=0.5,
                offset=0.5,
                period=24.0,
                phase_shift=6.0,
            ),
        )
```

A profile **multiplies a declared nominal**; it never sets the produced value outright. That is what lets it compose with the rules — a profiled output of a transformer scales what the rule produced — and what makes a negative quantity unreachable.

#### The composition rule

```
production = what the rule (or the declared rate) produces
             × profile(t)
             × min(out_rate, per-mode deratings)
```

**A profile and a derating compose by product; deratings compose by minimum among themselves.** The two rules are different on purpose and neither can be expressed through the other:

- a derating says how much of the output a failure mode *left*. Several of them fold by **minimum**, which is what makes them order-independent and safe on repair;
- a profile says how *large* the output is at this instant. It is the size of the thing being degraded, not a competing degradation, so it **multiplies** whatever the deratings left.

A panel at 30 % of its curve that is also 50 % derated produces **15 %**, not 30 %. That is why a profile is a channel of its own and is never folded into `{flow}_out_rate`: written there, the three numbers would fold by minimum, production would read 50 % of nominal, and nothing would signal the error.

```python
flow = my_plant.comp["PV"].flows_out["power"]

flow.profile                    # the declared Profile
flow.get_profile_factor(6.0)    # the factor at t = 6
flow.var_profile                # power_out_profile, the published factor
flow.get_effective_rate()       # unchanged: the minimum over the deratings
```

#### Only continuous profiles, and continuity is declared

A profile is read inside the production equation, at the integration points the solver chooses, so a **smooth** curve is integrated to the solver's own accuracy. A **discontinuous** one is not: nothing makes the solver place a step boundary at the jump, so it crosses the breakpoint inside a step and overshoots by up to that step, undetectably. Getting that right needs a watched transition at every breakpoint — the mechanism a rule guard's threshold compiles into — and MUSCADET does not derive those from a Python callable.

Continuity cannot be inspected, so it is **declared**. `muscadet.Profile` takes a `continuous` flag with **no default**, and a bare callable is refused:

```python
# refused: no attestation
comp.add_flow_continuous_out(name="q", profile=lambda t: 0.5 + 0.5 * math.sin(t))

# accepted: the modeller states what MUSCADET cannot check
comp.add_flow_continuous_out(
    name="q",
    var_fed_default=10.0,
    profile=muscadet.Profile(lambda t: 0.5 + 0.5 * math.sin(t), continuous=True),
)
```

`continuous=False` is refused too, with an error naming what would be needed. A step, a schedule or a lookup table is therefore modelled the way every other discontinuity in MUSCADET is: as a mode with a watched transition — a rule guard, or a `control` port driven by a sensor.

A profile factor may not be **negative**, at declaration for the shipped shapes and at evaluation for a callable. A negative production in a conserved-quantity flow model means either nothing or a reverse flow, and MUSCADET models neither: a negative quantity is clamped away on a plain output and would *drain* a buffered one.

#### The shipped shapes

`muscadet.SinusoidalProfile` covers `amplitude`, `period`, `phase_shift`, `offset` and the clamps `value_min` / `value_max`:

```
amplitude × sin(2π (t − phase_shift) / period) + offset,  clamped into [value_min, value_max]
```

`value_min` defaults to **0** and may not be negative, so a curve dipping below zero is cut rather than admitted. `period` must be strictly positive. The `{"cls": ...}` mapping form the rest of the declaration API uses works too:

```python
profile={"cls": "SinusoidalProfile", "amplitude": 25.0, "offset": 30.0, "period": 24.0}
```

And `SourceSinusoidalContinuous` in `muscadet.kb.continuous` declares the whole thing by parameters:

```python
my_plant.add_component(
    name="PV",
    cls="SourceSinusoidalContinuous",
    flow="power",
    amplitude=25.0,
    offset=30.0,
    period=24.0,
    phase_shift=6.0,
)
```

Its `amplitude` and `offset` are in **flow units**, so `rate` defaults to `1` there and the curve *is* the production. Everything a `SourceContinuous` does applies unchanged: a `control` port, an allocation policy, a failure mode derating it.

`muscadet.TrapezoidProfile` is a periodic square whose edges are linear ramps: `low` and `high` are the two factors, `high_duration` the plateau, `ramp_duration` each ramp, `period` the cycle and `phase_shift` the instant the rising ramp starts. A zero ramp would be a jump and is refused, as is a wave whose two ramps and plateau do not fit in the period.

```python
profile=muscadet.TrapezoidProfile(
    low=0.2, high=1.5, period=24.0, high_duration=11.0, ramp_duration=0.5,
    phase_shift=6.0,
)
```

`muscadet.PiecewiseLinearProfile` is a drawn curve: `points` lists `[instant, factor]` pairs over one `period`, the first at instant 0, instants strictly increasing and below the period. The factor is interpolated between neighbouring points, and the last point joins the first one of the next period, so the curve repeats without a jump.

```python
profile=muscadet.PiecewiseLinearProfile(
    points=[[0.0, 0.5], [8.0, 1.2], [16.0, 0.8]], period=24.0
)
```

All three take the clamps `value_min` (default 0, never negative) and `value_max` (default infinity).

#### Noise drawn per sequence

Every shipped shape takes a **smoothed noise** added to the curve before the clamp: `noise_amplitude` is its standard deviation and `noise_time_scale` the spacing of its nodes. Each node is a Gaussian draw, and the curve between two nodes is a smoothstep, so the noise is continuous and derivable. The first node is zero, so the factor at instant 0 is the noise-free curve on every sequence.

```python
profile=muscadet.SinusoidalProfile(
    amplitude=0.3, period=12.0, offset=1.0,
    noise_amplitude=0.1, noise_time_scale=2.0,
)
```

The draws come from a counter-based generator keyed by a seed drawn once per Monte-Carlo sequence, a flow key and the node index: within a sequence the noise is a pure function of time, two sequences draw different noises, and two runs at one seed draw the same ones. The flow key (`noise_key`) is computed from `"<component>/<flow>"` when the profile is attached to a flow, so two components of one class get independent noises; the declaration carries it, and another engine receives the same key. A model carrying no noise draws exactly what it drew before, and its declaration carries no noise parameter.

#### A profile on a pure consumer's demand

A continuous **input** takes a profile too, when it belongs to a pure consumer: an input whose demand is the one it was declared with. The profile then scales that declared demand, `var_demand_default × profile(t)`, and the factor applied is published on `{flow}_in_profile` (an output publishes `{flow}_out_profile`, so an input and an output of one name keep apart).

```python
self.add_flow_continuous_in(
    name="heat",
    var_demand_default=2.0,
    profile=muscadet.SinusoidalProfile(amplitude=0.4, period=24.0, offset=1.0),
)
```

An input whose demand something else decides (a rule consuming it, an output of the same name relaying it, a transfer pair or a mixture group) refuses a profile at the pre-run step, with a message naming that mechanism.

### Driving a discrete output from a continuous value

A boolean output may be conditioned on a continuous quantity: `var_prod_cond` accepts the very same `{name, op, value}` comparison operand a rule guard uses, and normalises a boolean operand naming a continuous flow the same way (see the guard operand section above for what that changes). That is the whole declaration of a threshold alarm — no component code reads the level, and no equation is written by hand:

```python
class Alarm(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_flow_continuous_in(name="level", var_demand_default=100.0)
        self.add_flow(
            dict(
                cls="FlowDiscreteOut",
                name="high",
                var_prod_cond=[{"name": "level", "op": ">=", "value": 80.0}],
            )
        )
```

A comparison operand over a continuous input reads **what this component is allocated**, which is the same quantity its rules would consume — never the total its producer publishes to all of its consumers. An input therefore has to ask for what it means to watch: an input left at the default demand of 0 is allocated 0, and a threshold over it never fires. To observe a quantity *without* asking for any of it, use the measurement link below, which is the channel for reading a value one does not consume.

Such an alarm may be read anywhere **except back upstream of the flow it watches**. A comparison against a continuous *rate* is algebraic — the rate a producer exports this instant is a function of the guard it reads this instant, with nothing in between — so wiring the alarm's signal to a component producing that very rate closes a loop within one instant, and the two regimes select each other for ever. That is refused at the first run, like any other continuous-flow cycle, with a `muscadet.RateComparisonLoopError` — a subclass of `muscadet.ContinuousFlowCycleError`, so one `except muscadet.ContinuousFlowCycleError` catches both shapes of refusal and reads the offending `cycle` and `connections` off it. A deadband does not make it safe: a deadband damps a value that moves *through* the band, and a rate jumps across it, crossing both edges at once. To gate production on a quantity, threshold a **capacity level** instead — see the sensor pattern below. A level is integrated, and integrated state is what breaks the loop.

The refusal does not depend on *how* either end of the loop is written. The comparison may sit in a discrete production condition as above **or in a rule guard** (`cond="q >= 5"`), and what the returning signal gates may be a rule guard **or a mode** — one declared on the component with `add_atm2states` / `add_exp_failure_mode`, or a standalone `cod3s.ObjFM*` declared outside it and clamping the rate of the very output it is gated by. All four combinations close the same instantaneous loop and all four are refused. The residual is a mode whose condition is a Python **callable**: nothing can be derived from a function body, so such a mode stays invisible to the analysis.

**Nor does it depend on the verdict leaving as a signal.** A *continuous* output carries a production condition too, so a threshold may command a rate outright, and a mode derating that output does the same thing by another route. Wire that rate back into the producer of the quantity the threshold reads and the same instantaneous loop closes with nothing discrete anywhere on it, which is why neither the flow graph (an observation link is never an edge of it) nor the walk over discrete channels used to see any part of it:

```python
class Throttle(muscadet.ObjFlow):
    """Its own delivered rate, observed back, decides whether it produces."""

    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_measurement_in(name="echo")
        self.add_flow_continuous_out(
            name="q",
            var_fed_default=10.0,
            var_prod_cond=[{"name": "echo", "op": "<", "value": 5.0}],
        )


plant.add_component(name="SRC", cls="Throttle")
plant.add_component(name="SINK", cls="ConsumerContinuous", flow="q", demand=1e6)
plant.add_component(
    name="PROBE",
    cls="ObjCtrl",
    controls_in=[{"name": "q", "kind": "rate"}],
    controls_out=[
        {"name": "echo", "kind": "value",
         "emit": {"op": "republish", "input": "q", "gain": 1.0}},
    ],
)

plant.connect_flow(source="SRC", target="SINK", flow_name="q")
plant.connect("SRC", "q_rate_out", "PROBE", "q_rate_in")
plant.connect("PROBE", "echo_level_out", "SRC", "echo_level_in")

plant.isimu_start()
# muscadet.CommandedRateLoopError: Continuous flow graph must be acyclic
# (R30, R47): SRC -> PROBE -> SRC closes a loop through a commanded rate.
# Connections closing the loop: SRC.q_rate_out -> PROBE.q_rate_in,
# PROBE.echo_level_out -> SRC.echo_level_in. SRC thresholds the reading echo
# (echo < 5) and commands its continuous output q from it; that reading is the
# rate q delivered by SRC, and q reaches SRC. [...]
```

`CommandedRateLoopError` is a `muscadet.ContinuousFlowCycleError` like every other first-run refusal, so one `except muscadet.ContinuousFlowCycleError` still covers it, and it carries the commanded output on `.commanded` beside the `.cycle` and `.connections` of its siblings.

The criterion is tight at **both ends**, because a wrongful refusal costs more here than a missed loop. At the leaving end, the commanded output must reach the producer of the observed rate: an output delivered somewhere else keeps building, and so does a **sibling** output of the same rule set, a rule's outputs not throttling one another (the uptake factor is the maximum over them). At the arriving end, the producer's own declaration must turn what arrives into the observed output: an input no rule consumes, an input feeding a different rule set, and an input a **capacity** integrates all keep building, the last because a volume is exactly what breaks the loop. Reaching therefore covers zero hops, where the commanded output *is* the observed one, and one hop into the producer itself; a longer chain is a deliberate miss, since asserting it would need a walk that re-tests every intermediate component. Observing a **capacity level** rather than a rate stays the way out, here as for the two refusals above.

The same operand thresholds a level read over a **measurement link** — a read-only channel through which a component observes another component's capacity. It carries no quantity and enters no allocation:

```python
class LevelAlarm(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)

        self.add_measurement_in(name="tank")
        self.add_flow(
            dict(
                cls="FlowDiscreteOut",
                name="high",
                var_prod_cond=[{"name": "tank", "op": ">=", "value": 80.0}],
            )
        )
```

and it is wired with an ordinary `connect`, from the capacity holder's exported level to the observer's imported one:

```python
my_plant.connect("TANK", "tank_level_out", "ALARM", "tank_level_in")
```

Such a channel observes **exactly one** publisher — a second `connect` onto it is refused by the engine. To read several publishers and vote on them, declare how they combine: see [redundant instruments](#redundant-instruments-combining-several-readings-on-one-channel) below.

### The sensor pattern: gating production on a level

A rule guard may read a flow, but **not** a capacity level. To make production depend on a level — a pump that refills a tank, a battery that stops charging when full — read the level over a measurement link and drive a discrete control output, which a producing component's rule guard then reads. That is the sensor pattern, and the shipped `SensorContinuous` is its ready-made form.

Because a control loop closed through a single threshold oscillates around it, a sensor carries a **deadband**: `activate` is the level at which the control output comes on, `release` the level at which it goes off, and between them the output holds whatever it already was. Declaring no `release` makes the two coincide — the degenerate single-threshold case.

```python
import muscadet
from muscadet.kb.continuous import (
    CapacityContinuous,
    ConsumerContinuous,
    SensorContinuous,
    SourceContinuous,
)

my_loop = muscadet.engines.pycatshoo.System(name="Sensor pattern")

# A source whose rate is gated by a discrete control port
my_loop.add_component(name="SRC", cls="SourceContinuous", flow="q", rate=2.0, control="fill")
# The tank it fills, holding 10 to start with
my_loop.add_component(
    name="CAP",
    cls="CapacityContinuous",
    flow="q",
    capacity=100.0,
    capacity_name="tank",
    content_init={"q": 10.0},
)
# What drains it
my_loop.add_component(name="SINK", cls="ConsumerContinuous", flow="q", demand=1.0)
# ... and the sensor closing the loop: call for water below 4, release above 8
my_loop.add_component(
    name="SENS",
    cls="SensorContinuous",
    measurement="tank",
    control="fill",
    direction="below",
    activate=4.0,
    release=8.0,
)

my_loop.connect_flow(source="SRC", target="CAP", flow_name="q")
my_loop.connect_flow(source="CAP", target="SINK", flow_name="q")
my_loop.connect("CAP", "tank_level_out", "SENS", "tank_level_in")
my_loop.connect_flow(source="SENS", target="SRC", flow_name="fill")
```

`direction` says which way the level activates the sensor: `"above"` for a high-level detector, in which case `release` must not exceed `activate`, and `"below"` for a low-level one, in which case it must not fall below it. A band declared the wrong way round is refused at declaration time.

The connection graph above carries a loop — source to capacity, capacity to sensor, sensor back to source — and the system starts all the same: neither a measurement link nor a discrete control port is a continuous flow, so neither takes part in the acyclicity check that continuous flows are subject to.

### Recirculation: which continuous loops build, and which are refused

A loop in the **continuous** flow graph is refused only when nothing on it is integrated. A tank wired to a recirculation pump and back builds and runs, because its own volume breaks the loop:

```python
loop = muscadet.engines.pycatshoo.System(name="Recirculation")

loop.add_component(
    name="TANK", cls="CapacityContinuous", ports="both", flow="q",
    capacity=100.0, capacity_name="tank", content_init={"q": 50.0},
)
loop.add_component(
    name="PUMP", cls="TransformerContinuous",
    flows_in=["q"], flows_out=["q"],
    rules=[dict(name="recirculate", cons={"q": 1.0}, prod={"q": 1.0})],
)

loop.connect_flow(source="TANK", target="PUMP", flow_name="q")
loop.connect_flow(source="PUMP", target="TANK", flow_name="q")

loop.simulate(...)          # builds: TANK then PUMP
```

The edge `A --q--> B` exists because B reads what A exports, so dropping it lets B run first — which is sound exactly when **B's own exports do not algebraically depend on what arrived**. A capacity of B's is what makes that true, since the volume is then the counterparty of the rules:

- a capacity of B holding `q` on its **input** side: what arrives is integrated before any rule reads it;
- a capacity of B holding **every** continuous output of B on the **output** side: what leaves is served from the volume, not from what arrived. That is `CapacityContinuous(ports="both")`, whose capacity `side` is `"out"`, and it is what the loop above rests on.

The break belongs to the **receiving** component: a capacity behind a *producer's* output does not license its consumer to run first, since the consumer would still use the stale value algebraically. And one buffered output is not enough — a transformer buffering `p` while exporting `r` straight through still passes its input on, so a loop closing through `r` is refused.

**A genuinely algebraic loop is still refused**, with the same `muscadet.ContinuousFlowCycleError`:

```python
# Two transformers whose rates depend on each other, nothing integrated between
# ContinuousFlowCycleError: Continuous flow graph must be acyclic (R30):
# ALG_A -> ALG_B -> ALG_A closes a loop. Connections closing the loop:
# ALG_A.q_out -> ALG_B.q_in, ALG_B.q_out -> ALG_A.q_in
```

**Nothing acyclic changes.** The whole edge set is sorted first, and the state-broken edges are dropped only when that sort finds a cycle — so a model that builds today derives exactly the order it derived before. `compute_equation_order(system).torn` reports what was dropped, and is empty for every acyclic model.

Two limits are worth knowing before leaning on this:

- the break is **structural** — declared, not conditioned on the level. A volume standing at zero degrades to a pass-through, so the torn dependency is then read one evaluation late rather than not at all. The solver evaluates the equation set several times per integration step, so that is a within-step lag absorbed by the level;
- a capacity does **not** break the *demand* sweep: `Capacity.demand_claim` passes a demand straight through a volume by design. The demand of a mass-conserving loop is therefore a unit-gain fixpoint read one evaluation late — it holds whatever it is seeded with (the tank's declared input `demand`), which is what sets the circulating rate, but a claim injected **inside** the loop (a `fill_rate`, or a consumer hanging off the tank) makes it drift by that claim per evaluation. Declare the claim outside the loop.

### Redundant instruments: combining several readings on one channel

A measurement channel observes **one** publisher by default. Declaring a `combine` policy lifts that cap and says how the several readings arriving on the channel reduce to a single number:

| `combine`  | The reading is                                     |
|------------|----------------------------------------------------|
| `"sum"`    | their sum — what a single-source channel has always done, generalised |
| `"mean"`   | their arithmetic mean                              |
| `"median"` | their median — the estimator redundancy exists for |
| `"min"`    | the smallest                                       |
| `"max"`    | the largest                                        |

`combine_fun=f(values) -> float` is the Python extension point, used in **preference** to the named policy — the exact mirror of `allocation_fun` beside `allocation`. An output declares how it *splits* one quantity among its consumers; a measurement input declares how it *combines* its publishers.

There is no way to reach many-to-one without stating the policy. That is deliberate: a silent sum over three redundant sensors is a wrong model, not a sensible default.

#### Why the median, and why it needs its own channel

A **mean** rejects nothing: one wild reading drags the estimate by its full deviation divided by the count, which is exactly the failure redundant sensors are installed to survive. A **median** over an odd number of readings cannot be moved at all by a single stuck or wild one. And a median cannot be recovered from a sum — it needs the individual values — which is why this is a property of the channel and not something a component can compute after the fact.

Redundancy is not several *observations* of one tank: those are identical and reject nothing. It is several **instruments** between the tank and whoever votes, each able to fail on its own. So a component must be able to publish a reading, which is what `add_measurement_out` is for:

```python
class Instrument(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_measurement_in(name="tank")                     # reads the level
        self.add_measurement_out(name="reading", source="tank")  # republishes it


class Voter(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        # Several instruments, one reading: the majority's.
        self.add_measurement_in(name="reading", combine="median")
        self.add_flow(
            dict(
                cls="FlowDiscreteOut",
                name="alarm",
                var_prod_cond=[{"name": "reading", "op": ">=", "value": 30.0}],
            )
        )
```

wired with the same plain `connect` a single-source measurement uses, once per instrument:

```python
for name in ("I1", "I2", "I3"):
    my_loop.connect("CAP", "tank_level_out", name, "tank_level_in")
    my_loop.connect(name, "reading_level_out", "VOTE", "reading_level_in")
```

A published channel exports the same two aliases as a capacity's, so an observer cannot tell a republisher from a capacity and needs no second kind of import. It also carries `{name}_level_gain`, a public variable created at 1 that multiplies everything published — the endpoint a failure mode clamps to make one instrument lie, exactly as `{flow}_out_rate` is for a continuous output:

```python
my_loop.comp["I3"].add_delay_failure_mode(
    name="wild",
    failure_time=2.0,
    failure_effects=[("^reading_level_gain$", 5.0)],   # reports five times the level
    repair_cond=False,
)
```

**A sourced publication reports its reading at instant 0**, and at the start of every Monte Carlo sequence, exactly like a capacity's own level. The equation that keeps it current does not run at that instant: the engine samples it first and evaluates afterwards, so until 4.3.0 an instrument standing in front of a full tank announced its declared default there. The same holds for the `publish` channel of the shipped `SensorContinuous`, which compiles to one of these.

**And it is ordered by the wiring, not by the order it was written in.** A sourced publication takes its equation from the same band, and the same topological sort, as a controller's `"value"` output: instruments and controllers are one population here, because the question the sort answers is whether a reading has settled, and that does not depend on the class publishing it. So a chain of instruments, or a chain that alternates the two, settles in one evaluation however it was declared. Until 4.4.0 an instrument took its integer from a band of its own below the controllers, allocated in declaration order, so an instrument reading a controller was refreshed before it and a relay declared before the instrument it reads was permanently one evaluation behind. See [what an output carries at instant 0](#what-an-output-carries-at-instant-0).

With that fault standing and the tank at 26, the three readings are 26, 26 and 130. The median voter reads 26 and stays quiet; a mean voter reads 60.7 and raises an alarm for a level that never happened.

`SensorContinuous` carries all of it as declaration keys — `combine`, `combine_fun`, `publish` (republish the reading under this channel name; `True` reuses `measurement`) and `gain`. A sensor that declares `publish` and no `activate` is a pure instrument, with no control port and no deadband.

#### Combination is a measurement policy, never a flow policy — this is the part to get right

**A continuous flow carries a conserved quantity and is the sum of its connections, permanently.** Taking the median of three pipes delivering water would create or destroy matter. So a combination policy cannot be declared on a flow at all:

```python
muscadet.FlowContinuousIn(name="water", combine="median")
# ValueError: Flow water: a combination policy cannot be declared on a flow (R37).
# A continuous flow carries a CONSERVED quantity and is the sum of its
# connections; taking a mean or a median of it would create or destroy matter.
# Combine readings on a MEASUREMENT channel instead ...
```

The key is *refused by name* rather than left to a docstring, because pydantic ignores unknown keys: without the refusal a `combine="median"` written on a pipe would be accepted, dropped, and the flow would go on summing — a model that reads as a vote and behaves as a sum.

The restriction holds from the other side too. A measurement channel is not a flow, so its name can appear in **no** rule:

```python
comp.add_rules(name="r", rules=[dict(prod={"reading": 1.0})])
# ValueError: ... rule 'prod' map references measurement channel reading, which
# is not a flow: a measurement carries a READING and no quantity -- its channel
# may combine several publishers by mean or median, which conserves nothing --
# so it can neither be consumed nor produced
```

and a rule *guard* may not read one either, for the same reason it may not read a capacity level: gate production on a reading through a sensor driving a control port, and guard on that port.

To **vote on booleans** rather than on numbers, nothing new is needed: a discrete input already accepts an integer `logic`, so `add_flow_in(name="ok", logic=2)` over three connected sources is a 2-out-of-3 majority.

#### Reading one constituent of a volume

A capacity publishes its **total** level, and that is the one reading an *intensive* property cannot be recovered from. A tank holding water and heat is at a temperature of `heat / water`; the total is their weighted sum, which is neither term, and is not a quantity of anything when the constituents differ in nature: 100 kg of water beside 8000 J of heat reports 8100 of nothing.

So a capacity publishes one alias **triple** per held flow beside the totals — its level, its fill and its share, `{c}_level_{f}` / `{c}_fill_{f}` / `{c}_ratio_{f}` — and an observer names the constituents it wants:

```python
class Probe(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_measurement_in(name="tank", flows=["water", "heat"])

    def temperature(self):
        channel = self.measurements_in["tank"]
        return channel.get_level("heat") / channel.get_level("water")
```

`get_level(flow)`, `get_fill(flow)` and `get_ratio(flow)` take a constituent; `get_level()` with no argument is the total, unchanged. A constituent the channel did not declare is **refused by name**, never read as zero, because a zero there reads as a real measurement of an empty volume.

Declaring nothing keeps the total-only channel of 1.x, byte-identically. The extra aliases cost an existing model nothing, and that was measured on the engine rather than assumed: PyCATSHOO matches an import to an export by alias and ignores an export nobody imports, so an observer importing only the total still connects to the wider box. The reverse fails, and fails *atomically*, taking the total down with the constituent, which is why MUSCADET intercepts it ahead of the engine:

```python
system.connect("TANK", "tank_level_out", "PROBE", "tank_level_in")
# ValueError: Measurement link TANK.tank_level_out -> PROBE.tank_level_in: the
# observer reads constituent 'plutonium', which TANK does not publish; it
# publishes water, heat ...
```

A **republisher** carries them too (`add_measurement_out(name=..., source=..., flows=[...])`), because an observer is not supposed to be able to tell a capacity from an instrument. One gain covers every reading it publishes: a mode that kills the instrument kills all of them, and a probe lying about the heat while honest about the water is two instruments, hence two components.

This is what makes a **converting instrument** an ordinary component. A probe reading joules and kilograms and publishing kelvin needs no new mechanism: it reads two constituents, divides, and republishes the ratio on a channel of its own, which a rule guard can then threshold through a sensor like any other reading.

#### The share one constituent is of a volume

A component can divide. A **controller** cannot: its output grammar is closed at four operators and none of them is arithmetic, because a form it cannot read a threshold out of is a form the solver cannot date (see [What is refused, and why the solver decides it](#what-is-refused-and-why-the-solver-decides-it)). So a montage that acts on a **composition** — ventilate a room when the fraction of hydrogen in it passes 2 %, shed the electrolyser at 3 % — is written by having the volume publish the quotient, not by teaching the controller to compute one.

That is `{c}_ratio_{f}`, the third alias family, and it is `qty_f / total raw quantity`:

```python
capacity = holder.capacities["room"]
capacity.get_ratio("h2")            # the share, as published
capacity.current_ratio("h2")        # ... recomputed from the levels, for a republisher
```

**It is not the fill.** The declared volume never enters it — that volume bounds the content, it does not scale it — so air holding the whole of a room's content while occupying a fifth of its volume reads `ratio = 1` and `fill = 0.2`. It is exactly the share `split_draw` composes a withdrawal at, so a mixture drawn on at the composition it holds keeps that composition, and its shares are constant while its levels fall.

**A null total reads zero**, by convention rather than by defence: a volume that holds nothing holds no fraction of anything either. The alternatives are worse where it matters, at a threshold — a `NaN` compares false to everything and would release every band watching the composition without a trace.

An observer reads it on an ordinary level channel, and a **controller** reads it on an input that declares `kind="ratio"` and names the one constituent:

```python
system.add_component(
    name="VENT",
    cls="ObjCtrl",
    controls_in=[{"name": "room", "kind": "ratio", "flows": ["h2"]}],
    controls_out=[{
        "name": "vent",
        "kind": "bool",
        "emit": {"op": "band", "input": "room", "direction": "above",
                 "activate": 0.02, "release": 0.01},
    }],
)
system.connect("ROOM", "room_level_out", "VENT", "room_level_in")
```

The share comes on the **level box**, since it is published by whoever publishes the level it is derived from, so the wiring is the wiring of any observation. A ratio channel names exactly one constituent — a whole has no fraction of itself, and there is no `{c}_ratio` alias — and a constituent the volume does not hold is refused at `connect` with the list of what it does hold, exactly as a level constituent is.

**The crossing of a threshold on a share is dated, not noticed at the next step.** That was worth measuring rather than assuming: every threshold MUSCADET dated before this one read an ODE variable or a boolean, and a share is algebraic, derived, and here non-linear in the state. On the room above, filling at one unit per unit of time into 100 of air, the band switches at `t = 2.0412675` against an analytic `2.0408163`, and the error falls to `1.0e-7` when `dtCond` is taken from `1e-3` to `1e-7`. The solver is bracketing the root; a crossing merely noticed at the following step would not move.

An instrument republishes the shares under its gain, like everything else it publishes: a probe reading half its levels reports half the share, so a band behind it carries gain-adjusted edges. Leaving the shares honest would be worse than inconvenient — a failure mode clamping the instrument's gain to zero would leave the montage behind it acting on the true composition, which is the failure that endpoint exists to express.

### Transfer pairs: a quantity moved by a gradient

Everything above moves a quantity because somebody **asked** for it: a consumer publishes a demand, a producer delivers the lesser of what it can make and what was asked. That is right for matter a component decides to take. It is the wrong vehicle for a quantity that moves because a **gradient** makes it move: heat across a wall, hydrogen through a membrane, charge through a resistance.

A **transfer pair** is that second vehicle. A component names two of its continuous flows and an equation returning a signed quantity, and MUSCADET moves it from one balance to the other:

```python
class Wall(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        self.add_flow_continuous_in(name="heat")
        self.add_flow_continuous_out(name="heat")
        self.add_measurement_in(name="tank")

        self.add_transfer(
            name="conduction",
            flows=("heat", "heat"),
            equation=muscadet.ConductiveTransfer(
                conductance=0.05,
                potential_a={"const": 15.0},
                potential_b={"measurement": "tank"},
            ),
        )
```

Nothing else in the library can say *move exactly this much, which I computed*. Production is always `declared x factor`, so a component could express a proportion of what arrived or a proportion of a constant, never an absolute computed quantity drawn from a named supplier.

#### Two shapes, and they do not share a path

This is the part a reader is most likely to get wrong:

![The two shapes of a transfer pair](docs/images/transfer-pair-shapes.svg)

| Declaration | Meaning | Identity transfer |
|---|---|---|
| `flows=("heat_water", "heat_air")` | moves a quantity **between** two streams that keep transiting, as a signed delta on top | both flows **stay** |
| `flows=("heat", "heat")` | **meters** that flow's transit: what crosses IS the computed quantity | the flow **leaves** |

Conflating them breaks whichever shape loses. Subtract a two-flow pair's streams from the identity transfer and the exchanger stops carrying anything, leaving the pair to supply a whole balance; leave a conduit's flow in and the stream crosses twice, once by transfer and once by the pair.

Demand follows the same split. A conduit publishes upstream what it is about to move, and without that a three-component conduit returns zero. A two-flow pair publishes **nothing of its own**: both its streams keep their identity transfer and already carry their consumer's demand, so adding the moved quantity on top would ask for a quantity no balance needs.

#### The sign is the direction, and a conduit cannot reverse

The equation returns a **signed** quantity and the library routes the sign, so no model writes a direction clamp. This is where a transfer parts company with a profile, whose pattern it otherwise follows exactly: a profile *scales* production, so a negative factor is refused; a negative transfer means the other direction.

A **conduit** is the exception, and deliberately. Its direction is its connection's, and a connection whose direction reverses mid-run is out of scope: ordering, acyclicity and allocation all assume it fixed. A conduit computing a negative quantity therefore crosses **nothing**, and the raw signed request stays readable, so a reversal shows up as a negative ask against a zero crossing rather than as a plausible number. Losing heat is a second exchange component pointing the other way.

#### Continuity is declared here too

The equation is read from inside the sweeps, at the integration points the solver chooses, exactly like a profile. A law with a jump, a thermostat switching at a threshold, is crossed inside a step and overshoots by that step undetectably. So a bare callable is refused and the attestation is explicit:

```python
# refused: no attestation
comp.add_transfer("q", flows=("a", "b"), equation=lambda comp: 1.0)

# accepted: the modeller states what MUSCADET cannot check
comp.add_transfer(
    "q", flows=("a", "b"),
    equation=muscadet.Transfer(fun=lambda comp: 1.0, continuous=True),
)
```

`ConductiveTransfer` is the shipped shape, `Q = G (X_a - X_b)`, continuous by construction, so it attests nothing of its own. Its operands are a number, `{"const": x}` or `{"measurement": name}` optionally narrowed with `"flow"`. Declaring both `const` and `measurement` on one operand is refused rather than resolved by precedence: switching a fixed potential to a measured one and forgetting to remove the old key would otherwise leave the law running against a frozen potential for the whole mission.

Forming a ratio from a volume's own contents is deliberately **not** an operand form. A measurement channel publishes each constituent, so a component dividing two of them publishes the intensive property already: the shipped shapes read a potential, they do not compute one.

#### Saturation, composition, and what a pair guarantees

A transfer that cannot be supplied is **capped, not refused**, and the shortfall is readable. Saturation is a legitimate physical state; an invisible one is not:

```python
pair = comp.transfers["conduction"]
pair.last_requested   # the signed quantity the equation asked for
pair.last_moved       # the signed quantity actually moved
pair.shortfall        # the gap, compared on magnitudes
```

Both are public variables on the model (`{pair}_requested`, `{pair}_moved`), written each evaluation rather than accumulated, so a transient saturation stops reading as a permanent one.

**Several pairs over one flow sum.** Two gradients across one balance add. Deratings fold by *minimum* because they are competing losses on one production; that rule does not carry over and must not be applied by analogy.

**A pair balances the raw productions, not the delivered ones.** It subtracts `Q` from one and adds `Q` to the other, leaving the component's raw total untouched; each leg is then scaled by its **own** derating and profile like any output. With different factors on the two legs, what arrives is not what left, and that is not a leak: a derating destroys quantity by design, and forcing the legs to agree would either invent a loss on the healthy leg or defeat the derating on the damaged one.

A pair adds **no edge to the connection graph**: its two flows belong to one component, so the dependency is inside a node and the evaluation order is unchanged. That is what lets a pair ride the three existing sweeps instead of needing a band of its own.

What a pair may not name: a measurement channel (it carries a reading and no quantity, and may combine publishers by median, which conserves nothing), a capacity, or a discrete flow. Every named flow needs a continuous **output**, since a balance is written on the output side; a conduit additionally needs the input side, because it meters a transit it would otherwise not have.

### Ventilating a mixture: one volumetric rate, composed at the volume

A capacity holding several constituents has a **composition**, and `split_draw` already
composes a stock draw at it. What had no expression until 5.4.0 is the other half: a
machine that moves a *volume* of that mixture, whatever it is made of. A ventilation
extractor, a pump on a line carrying several species, a compressor.

The difficulty is that the two outlet rates are **not** two declarations. For a room
receiving air at `Q` and hydrogen at `q`, drained by an extractor moving `R`:

```
out_AIR = R (1 - x)        out_H2 = R x        x = m_H2 / (m_AIR + m_H2)
```

One degree of freedom, not two. Written as two independent per-flow demands — the only
thing a consumer could declare before — the model gets two, and the result is not a
rounding: measured on a room fed 50 of air and 2 of hydrogen behind an outlet asking 25
of each, the hydrogen share stayed at **exactly zero** for the whole run while the room's
air content rose from 90 to 340 over ten time units.

So the rate is declared on the **machine** and the composition stays in the **volume**:

```python
class Room(muscadet.ObjFlow):
    def add_flows(self, **kwargs):
        super().add_flows(**kwargs)
        for flow in ("AIR", "H2"):
            self.add_flow_continuous_in(name=flow)
            self.add_flow_continuous_out(name=flow)
        self.add_capacity(
            name="room",
            flows=["AIR", "H2"],          # one volume, therefore one composition
            side="out",
            capacity=1e5,
            content_init={"AIR": 90.0, "H2": 0.0},
            fill_rate=math.inf,           # the supply is pushed in, not pulled out
        )


system.add_component(
    name="FAN",
    cls="MixturePumpContinuous",
    flows=["AIR", "H2"],
    flow_rate=50.0,                 # a VOLUME per unit of time
)
```

`MixturePumpContinuous` is the shipped form of `comp.add_mixture_in(name, flows,
flow_rate)`, which any component may declare.

**Two things `flow_rate` does not say, and both change what a model means.**

It is **one rate for the whole group, not a rate per flow**. `flow_rate=50` beside
`flows=["AIR", "H2"]` does not mean 50 of each: it means 50 of the mixture, split at
the composition. That single degree of freedom is the whole notion.

And it is a **volume** per unit of time, where every other rate in MUSCADET is a
quantity per unit of time — `rate` on a source, `fill_rate` and `serve_rate` on a
capacity, what `{f}_fed_out` publishes. With every `weight` at 1 the two coincide
numerically, so a model can be written, run and believed for a long time before the
difference surfaces: it surfaces the day a weight differs, which is also the day it
matters.

A port, incidentally, declares no rate at all. What a continuous output carries is
computed by the production sweep and published on `{f}_fed_out`; the only declarable
figure on a port is `var_fed_default`, the fallback of an output no rule and no
capacity governs. `flow_rate` is the first **declared** throughput in MUSCADET, and it
belongs to a component rather than to a port.

What leaves the volume per constituent is

```
out_f  =  R . m_f / sum_g ( m_g . w_g )
```

with `w_f` the `weight` of the capacity's flow entry — the volume one unit occupies — so
`sum_f out_f . w_f` is exactly `R`. With every weight at 1 this is `R` times the raw
share, which is what `split_draw` already composes with, so **no existing model moves**.

Measured against the closed forms, both phases, to the fifth decimal:

| phase | what it does |
|---|---|
| supply open | `x(t) = q/(Q+q) . [1 - (V/(V+qt))^((Q+q)/q)]`, plateau `q/(Q+q) = 0.03846` |
| supply cut | `x(t) = x0 . exp(-R t / M0)`, time constant `M0/R` |

Two things a reader gets wrong. The **share plateau does not depend on `R`**: it is the
ratio of the inlet rates. And the **total is not conserved** when `R = Q`: the room grows
by `q`, since `dM/dt = Q + q - R`.

**`fill_rate` matters here.** A room takes what is blown into it, so its capacity is
declared with `fill_rate=math.inf`, which R36 spells "whatever the producer delivers".
A room asks each supply for what it releases of that constituent, its composed share,
plus its own claim: drawn at 10 with 10 % of hydrogen and `fill_rate=1`, it asks 10 of
air and 2 of hydrogen (since 5.18.0; earlier versions asked the machine's whole rate of
every constituent on top of the claim). A **fed** room at the default `fill_rate=0` is
refused since 5.18.0: asking only what it releases at its own composition, it would
never admit a constituent it does not hold, a leak into a room of air, and an empty room
would never start. The composition would decide what is allowed to arrive, when it is
what arrives that decides the composition. A room nothing feeds keeps the default and
simply empties.

What is refused, and why:

| Declaration | Refused because |
|---|---|
| a group flow that is not a continuous **input** | a discrete flow carries no quantity, a measurement channel no matter |
| a group flow a rule set consumes, a transfer names, or a near-side capacity buffers | a group claims the whole of its input; a second claim is served out of a budget nothing arbitrates |
| a group flow that is also a continuous **output** of the machine | it would destroy matter as soon as the outlet asked for less than the machine draws — measured, a pump at rate 50 behind a load asking 5 drew 49.16 of air, delivered 5, and 44.16 per unit of time entered no balance |
| flows arriving from **several producers** | a mixture is composed inside one volume |
| a producer with **no capacity** behind that output, or **several volumes** | there is no composition to split at |
| a volume serving the group **and a per-flow consumer** | arbitrating a composed share against a per-flow request is not defined |
| a group leaving out a **constituent of its volume** | what it left out would leave the volume towards nobody |
| a volume drawn by **several groups** allocating other than proportionally | the machines are served pro rata of their composed shares, which is the proportional allocation |
| a **fed** volume drawn as a mixture at `fill_rate=0` | it would ask only its composed share, so a constituent it does not hold would never enter and an empty volume would never fill |
| `flow_rate` negative or infinite | a direction is the connection's; `inf . share` is `NaN` on a constituent standing at zero |

The connection-dependent refusals are settled at the pre-run step and reported there,
naming the group, the component and the flows.

An **empty** volume serves nothing and fills first: with no composition there is nothing
to compose, and passing the inflow straight through is the short-circuit this whole
notion removes. A discharge ceiling (`serve_rate`) still caps what leaves, per flow, and
a discharge command (`serve_cond`) still gates it.

### Commanding, failing and sharing a mixture machine

Since 5.17.0 a mixture machine behaves like the other actuators of MUSCADET (R52).

**Its rate is a published variable.** `add_mixture_in` creates `{group}_flow_rate` on
the consuming component, at the declared `flow_rate`. MUSCADET never writes it: a failure
mode clamps it by name, exactly as it clamps `{capacity}_serve_rate_{flow}`, and the
repair restores the value the mode declares on its way back. The volume reads it live, so
a fan that breaks down stops drawing within the instant.

```python
fan.add_atm2states(
    name="breakdown",
    occ_law_12={"cls": "delay", "time": 20.0},
    effects_12=[("extraction_flow_rate", 0.0)],
    occ_law_21={"cls": "delay", "time": 60.0},
    effects_21=[("extraction_flow_rate", 100.0)],
)
```

**It runs on an order.** `run_cond` takes the operand vocabulary of a discharge command
(`serve_cond`): boolean operands, negations, comparisons, the same conjunctive-normal
shape, resolved by the same code and watched by the same threshold automata. An empty
command holds. On `MixturePumpContinuous`, `control` declares the port and `run_cond`
names it, the split `CapacityContinuous` makes between `control` and `serve_cond`:

```python
system.add_component(
    name="FAN",
    cls="MixturePumpContinuous",
    flows=["AIR", "H2"],
    flow_rate=100.0,
    name_group="extraction",
    control="vent",
    run_cond=["vent"],
)
```

Command it on a boolean signal or on a LEVEL. A command reading the rate its own group
draws, directly or through an observation of that delivery, closes a loop the solver
cannot settle and is refused at the pre-run step, naming the group.

**Several machines may draw one volume.** A fan and a natural draft on one room are two
groups: each takes its own rate at the composition and the draws add up. When the volume
cannot serve their sum, each is served pro rata of its composed share, so machines of 100
and 1 behind a ceiling of 50.5 get 50 and 0.5. A group still names every constituent of
its volume, and two groups of one component cannot draw the same volume, since they would
share flows.

### A volume open to the atmosphere

A real room is open to the outside through its grilles (R53). `makeup_flow` declares a
capacity open and names the held constituent the outside supplies:

```python
self.add_capacity(
    name="room",
    flows=["AIR", "H2"],
    side="out",
    capacity=100.0,
    content_init={"H2": 0.0},     # the rest of the volume is air
    makeup_flow="AIR",
    fill_rate=math.inf,           # take whatever the leaks deliver
)
```

The volume stays full by construction. With `D = sum_f w_f (in_f - out_f)` the volume the
transit adds per unit of time, the make-up enters at `max(-D, 0) / w` and every
constituent vents at `max(D, 0) . m_f / sum_g (m_g . w_g)`, so the occupied volume never
moves. Both are published, on `{c}_makeup` and `{c}_vent_{f}`, for an indicator to count
the outside air a room needed or what it released.

What follows from it, each point a consequence rather than an option:

- no arrival is refused for want of room: an open volume is never full, so it does not
  throttle what it accepts, and the excess vents at the composition;
- what it asks upstream follows `fill_rate` as for any volume. A room fed by leaks
  declares `math.inf`, as a closed room pushed into does. Forcing an unbounded claim was
  tried and measured wrong: a stocked tank feeding the room was drained at its whole
  content per unit of time;
- it has no empty/full automaton, since it sits on its own bound at every step;
- what the declared content leaves of the volume at t=0 is the make-up constituent,
  written into `content_init`;
- a make-up the volume does not hold is refused.

Measured on a room of 100 m^3 with a fan of 100 m^3/h and a draft of 1 m^3/h, the share
settles at what arrives over what leaves: a seep of 0.05 m^3/h at 0.05 %, a breach of
2 m^3/h at 2 %. With the fan lost the seep drives the share toward 5 % with a time
constant of 100 h, crossing 2 % about 50 h after the failure. A breach beyond the
extraction vents and is never refused.

### Assemble the whole system before the first run

A system carrying continuous flows must be **complete** — every component and every connection — before `simulate()` or `isimu_start()` is called the first time.

That first call runs a *pre-run step*: it reads the connection graph back from the engine, checks it for loops nothing integrates, derives the evaluation order of the three sweeps from it, and registers each sweep equation on the PDMP solver with its order. The bands reproduce one integration step: **capability** (topological), then **demand** (reverse-topological), then **production** (topological), then the capacity levels. The step cannot run a second time. PyCATSHOO refuses to register an equation its solver already holds and offers no way to remove one, while the order is derived from the *whole* graph — so a component arriving late does not merely add equations, it renumbers ones that can no longer be renumbered.

A continuous component or connection added after that first call is therefore refused at the next entry point:

```python
my_plant.simulate(...)                     # the pre-run step runs here
my_plant.add_component(cls="Boiler", name="B2")
my_plant.connect_flow(source="P", target="B2", flow_name="water")

my_plant.simulate(...)
# muscadet.ModelChangedAfterPrerunError: System Plant: the continuous-flow
# model changed after the pre-run step (components added since: B2) ...
```

Without the refusal the late component would run **inert** — no rule evaluated, no demand published upstream, its outputs frozen at their declared defaults — and the components feeding it would silently produce less too, with no diagnostic and a run that completes normally. To extend a model, build a fresh `System`.

Restarting an *unchanged* system is unaffected: `isimu_stop()` followed by `isimu_start()` is the no-op it always was. Purely discrete systems are unaffected too — they register no sweep equation, so they keep growing between runs exactly as they did in 1.x.

The step is hooked onto the engine primitive `startInteractive()` as well as onto `simulate()`, so it runs whichever way a session is opened — `isimu_start()`, `isimu_start_cli()`, the COD3S TUI, or a driver calling `system.startInteractive()` by hand. It used to hang off the two wrappers alone, and a session opened through the primitive registered no equation at all: every sweep was inert and a Src → Tank chain reported a level of 0 while its source advertised its full rate.

A pre-run that **raised did not run**. A model refused on its first entry point — a loop nothing integrates, a rate comparison closing one — is refused again, with the same diagnostic, at the next one. Catching the error and re-running does not get you a run; it gets you the error again, which is the point.

### The shipped continuous components

MUSCADET ships eight domain-neutral continuous components in `muscadet.kb.continuous`. Import them, and they resolve by name in `add_component(cls=...)`:

| Class                    | What it is                                                                    |
|--------------------------|-------------------------------------------------------------------------------|
| `SourceContinuous`       | a continuous output delivering a declared `rate`, optionally gated by a `control` port or scaled by a `profile` |
| `SourceSinusoidalContinuous` | the same source, its rate following a sinusoid of simulation time             |
| `TransformerContinuous`  | continuous inputs turned into continuous outputs by rules given as a **parameter** |
| `CapacityContinuous`     | a volume held over one or more flows: buffer (`ports="both"`), accumulator (`"in"`) or reservoir (`"out"`) |
| `ConsumerContinuous`     | a continuous input publishing a declared `demand`                             |
| `ExchangeContinuous`     | one flow in and out, metered by a transfer pair: what crosses is what the declared law computed, given whole (`transfer=`) or inline (`conductance`, `potential_a`, `potential_b`) |
| `MixturePumpContinuous`  | a terminal machine drawing several constituents together at one `flow_rate`: the extractor of a ventilated volume |
| `SensorContinuous`       | a level read over a measurement link — one publisher, or several combined by `combine="median"` — driving a discrete control output, and optionally republishing what it read (`publish`) so another sensor can vote on it |

A transformer takes its rules as a parameter, so a two-in two-out reaction needs no subclass at all:

```python
my_plant.add_component(
    name="T",
    cls="TransformerContinuous",
    flows_in=["a", "b"],
    flows_out=["x", "y"],
    rules=[dict(cons={"a": 10, "b": 50}, prod={"x": 5, "y": 2})],
)
```

Anything carrying domain knowledge — an electrolyser with a membrane leak percentage, a battery with a start-up policy — stays with the project that needs it.

### A worked example

[`examples/continuous_01`](examples/continuous_01/continuous_01.py) puts rules, a capacity, a sensor and a derating failure mode into one model: a bottling line whose pump is gated by a level sensor, degraded mid-run by a derating mode until the tank empties and the line is short-served, then idled by a discrete command. Run it with:

```sh
python examples/continuous_01/continuous_01.py
```

It prints one row per event the solver stopped at, and a summary of what the trace shows.

The same model opens in the interactive simulator, where playback runs it
rather than printing it:

```sh
cod3s-isimu --factory examples.continuous_01.continuous_01:build_system
```

## Controllers: reading a quantity, publishing a signal

A model carries two natures of thing. An `ObjFlow` transports a **conserved quantity**: what leaves one component arrives at another, the sum over a connection is permanent, and that is why a flow takes part in allocation, in the acyclicity check and in the balance sweeps. A **controller** transports a reading, or an order. Nothing is conserved there, and republishing a value creates no matter.

Until 4.0.0 the library had a word for the first nature only, so an instrument had to be written as an `ObjFlow` that transports nothing: discrete flows pressed into carrying a signal, a production condition standing in for a threshold, and a hidden two-state automaton standing in for the memory of a band. `muscadet.ObjCtrl` is the second word. It is a **peer** of `ObjFlow` and not a subclass: the controller the engine builds mounts its variables and message boxes by hand as a logic gate does, and holds no flow collection at all. A controller is therefore not a node of the continuous flow graph, and none of its links is ever an edge of it.

A controller is declared by muscadet and built by the engine. `muscadet.ObjCtrl` is the declaration and loads without an engine. `system.add_component(cls="ObjCtrl", ...)` writes the `controller` component document, and muscadet's PyCATSHOO translator builds it (`muscadet.engines.pycatshoo`). Without it, adding a controller is refused by name. A class a model derives from `muscadet.ObjCtrl` to fix its interfaces is a declaration too, found by its name. A class that changes how a controller behaves derives from the engine's controller class instead.

`SensorContinuous` is unchanged on its surface and now says what it means in this vocabulary: its band and its republication are the same grammar nodes a controller compiles. A model using one has nothing to change.

### A controlled tank, in full

Three instruments watch one tank and publish what they read. A controller votes on the three by median, holds a hysteresis band between 3 and 7, and drives the source that refills the tank. The third instrument drifts: it reports half as much again as the other two.

```python
import muscadet
from muscadet.kb.continuous import (
    CapacityContinuous,
    ConsumerContinuous,
    SourceContinuous,
)

TANK_INIT = 10.0
HORIZON = 16.0


class Instrument(muscadet.ObjFlow):
    """Reads the tank level and republishes it on a channel of its own."""

    def add_flows(self, gain=1.0, **kwargs):
        super().add_flows(**kwargs)
        self.add_measurement_in(name="tank")
        self.add_measurement_out(
            name="reading",
            source="tank",
            gain_default=gain,  # 1 is an honest instrument
            level_default=TANK_INIT,  # what it reports before the first step
        )


plant = muscadet.engines.pycatshoo.System(name="Controlled tank")

# The tank starts at 10, is drained at 1, and refilled at 2 while it is told to.
plant.add_component(
    name="SRC", cls="SourceContinuous", flow="q", rate=2.0, control="fill"
)
plant.add_component(
    name="TANK",
    cls="CapacityContinuous",
    flow="q",
    capacity=100.0,
    capacity_name="tank",
    content_init={"q": TANK_INIT},
    fill_rate=float("inf"),
)
plant.add_component(name="SINK", cls="ConsumerContinuous", flow="q", demand=1.0)

plant.connect_flow(source="SRC", target="TANK", flow_name="q")
plant.connect_flow(source="TANK", target="SINK", flow_name="q")

# Three instruments on one tank. The third one drifts: it reports half as much
# again as the other two.
for name, gain in (("I1", 1.0), ("I2", 1.0), ("I3", 1.5)):
    plant.add_component(name=name, cls="Instrument", gain=gain)
    plant.connect("TANK", "tank_level_out", name, "tank_level_in")

# The controller: one observation input voting on the three readings, one
# boolean output holding a band between 3 and 7.
plant.add_component(
    name="CTRL",
    cls="ObjCtrl",
    controls_in=[{"name": "reading", "aggregate": "median"}],
    controls_out=[
        {
            "name": "fill",
            "kind": "bool",
            "emit": {
                "op": "band",
                "input": "reading",
                "direction": "below",
                "activate": 3.0,
                "release": 7.0,
            },
        }
    ],
)

for name in ("I1", "I2", "I3"):
    plant.connect(name, "reading_level_out", "CTRL", "reading_level_in")

plant.connect("CTRL", "fill_out", "SRC", "fill_in")

# A stop at the horizon, so the session always has somewhere to step to.
plant.comp["SINK"].add_atm2states(
    name="horizon",
    st1="before",
    st2="after",
    occ_law_12={"cls": "delay", "time": HORIZON},
    cond_occ_21=False,
)


def row():
    """One line of trace: the tank, what each instrument says, what was voted."""
    ctrl = plant.comp["CTRL"]
    readings = " ".join(
        f"{plant.comp[name].measurements_out['reading'].get_level():6.2f}"
        for name in ("I1", "I2", "I3")
    )

    return (
        f"{plant.currentTime():8.4f}"
        f" {plant.comp['TANK'].capacities['tank'].get_quantity('q'):6.2f}"
        f" {readings}"
        f" {ctrl.controls_in['reading'].get_reading():6.2f}"
        f"  {ctrl.controls_out['fill'].get_signal()}"
    )


plant.isimu_start()

trace = [row()]

while plant.currentTime() < HORIZON:
    plant.isimu_step_forward()
    if row() != trace[-1]:
        trace.append(row())

print(f"{'time':>8} {'level':>6} {'I1':>6} {'I2':>6} {'I3':>6} {'vote':>6}  fill")
print("\n".join(trace))
```

which prints:

```
    time  level     I1     I2     I3   vote  fill
  0.0000  10.00  10.00  10.00  10.00  10.00  False
  7.0000   3.00   3.00   3.00   4.50   3.00  False
  7.0000   3.00   3.00   3.00   4.50   3.00  True
 11.0006   7.00   7.00   7.00  10.50   7.00  True
 11.0006   7.00   7.00   7.00  10.50   7.00  False
 15.0014   3.00   3.00   3.00   4.50   3.00  False
 15.0014   3.00   3.00   3.00   4.50   3.00  True
 16.0000   4.00   4.00   4.00   6.00   4.00  True
```

Three things to read off that trace:

- the vote follows the two honest instruments. At t = 7 the drifting one reports 4.50 and the controller acts on 3.00, which is what a median is installed for;
- the run **stops at the crossing** rather than discovering it at the next integration point. That is why each crossing shows two rows, one before the signal turns and one after;
- the release lands at 11.0006 and not at 11. A band's release edge is a strict comparison, so that the two edges stay mutually exclusive, and a strict crossing is dated one solver minimum step past the exact value. The activation edge is not strict and lands exact.

### What a controller declares

Two sections, `controls_in` and `controls_out`, and nothing else.

An **observation input** is a measurement channel, the very one the sensor pattern already used. `kind="level"`, the default, reads a capacity level or an instrument's republication, on `{name}_level_in`; `kind="rate"` reads what a continuous output delivers, on `{name}_rate_in`; `kind="ratio"` reads [the share one constituent is of a volume](#the-share-one-constituent-is-of-a-volume), on the level box, and names that constituent in `flows`. Whichever it is, the channel reads through a PyCATSHOO reference, which carries no setter: an observation cannot be written, takes no share of what it watches, and adds no edge to the graph the acyclicity check walks.

An input observes **one** publisher unless it declares an `aggregate`, which is what lifts the cap and what says how the readings reduce: `"sum"`, `"mean"`, `"median"`, `"min"` or `"max"`, with the meaning [measurement channels](#redundant-instruments-combining-several-readings-on-one-channel) already give them, the even-count median included. There is no way to reach many-to-one without stating the policy.

An **output** carries one of two natures:

| `kind`    | published on                                              | read by                                          |
|-----------|-----------------------------------------------------------|--------------------------------------------------|
| `"bool"`  | `{name}_out`, exporting under the alias `{name}`           | a discrete control port, with no adapter on either side |
| `"value"` | `{name}_level_out`, an ordinary measurement publication    | any observer, a second controller included       |

Both are wired with the plain `connect`, never with `connect_flow`: an information edge is not a flow edge, and it may cross the discrete / continuous boundary a flow edge may not.

```python
plant.connect("TANK", "tank_level_out", "CTRL", "reading_level_in")   # an observation
plant.connect("CTRL", "fill_out", "SRC", "fill_in")                   # an order
plant.connect("CTRL", "gauge_level_out", "CTRL2", "gauge_level_in")   # a controller into a controller
```

### The four operators

An output says what it carries under `emit`. What may be written there is a composition of exactly four operators:

| `op`        | answers   | what it is                                                            |
|-------------|-----------|-----------------------------------------------------------------------|
| `compare`   | a boolean | one reading against one threshold                                     |
| `band`      | a boolean | two thresholds and the direction they are read in: a hysteresis band   |
| `combine`   | a boolean | booleans reduced by `and`, `or`, `not` or k-of-n                      |
| `republish` | a number  | one reading, times a gain                                             |

A minimal declaration of each:

```python
{"op": "compare", "input": "tank", "operator": ">=", "threshold": 80.0}

{"op": "band", "input": "tank", "direction": "below", "activate": 3.0, "release": 7.0}

{"op": "combine", "logic": "k", "k": 2, "operands": [
    {"op": "compare", "input": "a", "operator": ">=", "threshold": 1.0},
    {"op": "compare", "input": "b", "operator": ">=", "threshold": 1.0},
    {"op": "compare", "input": "c", "operator": ">=", "threshold": 1.0},
]}

{"op": "republish", "input": "reading", "gain": 2.0}
```

`compare` takes its `operator` from the vocabulary a rule guard and a discrete production condition already use: `<`, `<=`, `>`, `>=`, `==`, `!=`. `band` declares which side of the activation level its release edge sits on: `"above"` for a high-level detector, whose release must not exceed its activation, `"below"` for a low-level one, whose release must not fall below it. Declaring no `release` makes the two coincide, which is the degenerate band, and a band declared the wrong way round is refused at declaration. `combine` is the only operator whose operands are themselves nodes, so a vote on conditions is written there. `republish` is the only one that answers a number, so it is the only one a `"value"` output may emit, and the three others are the only ones a `"bool"` output may.

An output declaring no `emit` keeps a value written by hand, which is what a test drives.

### What an output carries at instant 0

**An output carrying an `emit` publishes what it observes before the run starts**, and it does so at the start of every Monte Carlo sequence. A regulation whose quantity already stands past its threshold therefore fires at t = 0, instead of waiting for a crossing that has already happened.

That needs saying because the two natures of output reach the question from opposite directions, and neither answers it on its own. A `"bool"` output is a signal variable, which is not reinitialised between steps: nothing but a start method would give it the value its condition already holds. A `"value"` output is a publication refreshed by a PDMP equation, and the engine samples instant 0 before it evaluates any equation: the first thing an observer would read is the declared default. Both are silent, and the value branch carried its default until 4.3.0.

```python
plant.add_component(
    name="TANK", cls="CapacityContinuous", flow="q",
    capacity=100.0, capacity_name="tank",
    content_init={"q": 8.0},          # already above the threshold below
    fill_rate=float("inf"),
)
plant.add_component(
    name="GAUGE", cls="ObjCtrl",
    controls_in=[{"name": "tank"}],
    controls_out=[{"name": "reading", "kind": "value",
                   "emit": {"op": "republish", "input": "tank", "gain": 1.0}}],
)
plant.add_component(
    name="ALARM", cls="ObjCtrl",
    controls_in=[{"name": "reading"}],
    controls_out=[{"name": "high", "kind": "bool",
                   "emit": {"op": "compare", "input": "reading",
                            "operator": ">=", "threshold": 5.0}}],
)
plant.connect("TANK", "tank_level_out", "GAUGE", "tank_level_in")
plant.connect("GAUGE", "reading_level_out", "ALARM", "reading_level_in")

plant.isimu_start()
plant.comp["GAUGE"].controls_out["reading"].get_level()   # 8.0, not 0.0
plant.comp["ALARM"].controls_out["high"].get_signal()     # True, before any step
```

Three things follow, and each is worth knowing:

- the value goes through `{name}_level_gain` like any other publication, so an instrument a failure mode has killed reports a dead reading at instant 0 too, and a forced output publishes its forced number;
- **a chain of controllers is written in the order of the signal graph**, the same order their equations take, so it settles whole however it was declared. That matters because PyCATSHOO calls start methods in registration order and a chain is often written downstream first;
- what is published is the value *observed* at instant 0, not a value captured at declaration. A montage whose initial state differs between Monte Carlo sequences is seeded from each sequence's own state.

**A seed takes the order its own equation takes**, and since 4.4.0 that is one order for the two natures of republication: a controller's `"value"` output and an `ObjFlow`'s sourced `MeasurementOut` are sorted together, so a chain that alternates them settles whole at instant 0 and in one evaluation afterwards. What a montage cannot do is close on itself, which is refused at build.

### What is refused, and why the solver decides it

**No function supplied by the modeller**, whatever it attests:

```python
controls_out=[{"name": "fill", "kind": "bool", "emit": lambda reading: reading > 3}]
# ValueError: Object CTRL: controller output 'fill' emit: an output value is a
# COMPOSITION of the closed operators compare, band, combine, republish, written
# as a mapping carrying an 'op' key, and <function ...> is not one. A Python
# callable is refused here whatever it attests ...
```

The reason is the solver, and it is the one the library already gave on production profiles. A crossing can be dated exactly only on a form the solver **recognises**: a threshold it can root-find, an edge it can watch. Nothing can read a threshold out of arbitrary Python, so nothing could compile one into a watched transition. The fallback would be a sensitive method, and that is worse than slow: a sensitive method fires when a variable announces a change, a quantity moving inside an integration step announces nothing, so such a reading would never re-evaluate at all. A closed grammar is what makes every form compilable. A comparison and each edge of a band become a watched two-state automaton, and the output is re-evaluated on the notification of those automata, which are discrete objects and do announce their state.

The same closure holds on an input's **aggregation**: five names, and a Python callable refused among the rest. An output grammar reasons about what its inputs compute, and it can do that over five names and not over arbitrary Python. `SensorContinuous` accepts a `combine_fun` on its own surface and keeps it, as an exception of that surface and not as a door onto this one.

A **rank-sensitive aggregation declares its kinks.** `min`, `max` and `median` are continuous in their readings but change argument, or representative, when two of those readings cross, and nothing announces that: measured before the fix, a crossing at t = 5 was picked up three time units late and nothing was raised. Such an input therefore registers one watched two-state automaton per **pair** of sources, which is what makes the run stop at the crossing. `sum` and `mean` are linear and register none. The pair count grows as `N (N - 1) / 2` and is capped at 120 crossings, which is 16 sources: the cost of a crossing is superlinear in the count, and 120 is the last measured point where the crossings stay under a quarter of the run time. Seven redundant instruments, the industrial reference case, is 21 crossings and under 1 %.

A **cycle between republishers is refused**, with a `muscadet.ControllerSignalCycleError`, at the first run and before a single equation is registered. One controller's value output is another's observation input, so a chain of them has exactly one evaluation order, upstream first, and a chain closing on itself has none. Republishers take their integers from a band of their own above the capacities, and within that band from a topological sort of the signal graph, so a chain of three settles in one evaluation whatever order the components were declared in. Ties break on declaration order. The graph holds `ObjFlow` instruments as well as controllers since 4.4.0, so a loop closing through an instrument is refused too, where it used to build.

**The refusal is per COMPONENT, not per channel**, and widening the graph widened what that costs. Two nodes that read each other on channels forming no loop are refused all the same: a controller publishing a reading, an instrument relaying it, and the same controller alarming on the relayed value is an ordinary self-monitoring montage whose channels are acyclic, and it no longer builds. Split the controller in two, or read the instrument from a third one. The granularity is the one controllers have always been refused at; what changed is the population it applies to.

Everything above is refused **at declaration**, except what needs the whole wiring to be known: a signal cycle, and a source count past the crossing cap. Those two are refused at the pre-run step, and a declaration refused leaves no variable and no message box behind. The same step refuses a **value output declared after the first run**, because the equation refreshing it is registered there and the step is one-shot: such an output would otherwise publish its declared default for the whole run, with nothing raised to say so.

### Tuning an instance, and what a failure mode reaches

Every number the grammar carries is a **variable of the model**, not a constant captured in a closure: `{output}{path}_threshold`, `{output}{path}_activate` and `{output}{path}_release`, where `path` is the node's position in the output's tree, empty at the root and `_operand_0`, `_operand_1` below a `combine`. Three consequences, and not one of them was reachable before: two instances of one class can be tuned apart, an indicator can name a threshold as its target, and a failure mode can move one.

```python
# written BEFORE the run: PyCATSHOO takes such a write as the initial value,
# so the tuning survives every Monte Carlo sequence
plant.comp["SENSOR_LOW"].variable("alarm_threshold").setValue(2.0)
plant.comp["SENSOR_HIGH"].variable("alarm_threshold").setValue(8.0)
```

A model **imported** from a COD3S Platform export tunes its instances through a channel of its own, which folds the level into the instance's declaration instead of writing the variable afterwards: see *Per-instance thresholds* below.

A controller declares no flow, so the muscadet regex-on-flows spelling of a failure mode has nothing to match on it. The spelling is the engine's own, an exact variable basename on a `cod3s.ObjFM*`, and three effects reach an output:

| variable                                    | effect                                                                       |
|---------------------------------------------|------------------------------------------------------------------------------|
| `{output}_level_gain`                       | a value output's publication, scaled: 0 is a dead instrument, 5 a wild one    |
| `{output}_forced`, `{output}_forced_value`  | that publication, replaced by a number of its own                             |
| `{output}_signal_available`                 | a boolean output blinded: it publishes its declared default, and the equipment it drives stops being told |

```python
plant.add_component(
    cls="ObjFMDelay",
    fm_name="blind",
    targets=["CTRL"],
    failure_param=9.0,
    failure_effects={"fill_signal_available": False},
    repair_param=3.0,
    repair_effects={"fill_signal_available": True},
)
```

Blinding is the scenario worth knowing: the reading is still right, the band is still activated, the montage still believes it is filling its tank, and the pump never receives the order. Nothing raises, and the only observable is a trajectory that diverges from the healthy one.

**A mode owes both polarities.** None of these endpoints is reinitialised, so releasing a clamp puts nothing back: a mode that moves one hands it back itself, exactly as a mode derating a continuous output does. A mode that never repairs needs no return effect, and models an instrument nobody comes to fix. The engine still restores every declared init between Monte Carlo sequences, so nothing leaks from one run to the next. A misspelt endpoint is refused by `cod3s.ObjFM` at construction, naming the variable and the target.

### Known limits

Four, named rather than smoothed over.

- **Two sibling sources coupled by a shared demand escape both loop detectors.** Two sources feeding one consumer, with a controller observing one and driving the other, is accepted. The coupling runs sideways through the shared demand and traverses no edge, and the two detectors share one upstream-by-transport criterion. Widening it would newly refuse the ordinary main-plus-backup shape, which is why it is left alone in a module where refusing wrongly is worse than missing.
- **A numeric effect is readable from its occurrence date, not at it.** What a mode clamps on a value output is read back by the equation at every integration step, so it stands from its own event onward and is read at the first integration point past it. That is the behaviour `{name}_level_gain` has always had. What a mode clamps on a boolean output is read at the single write seam, and the output is re-evaluated at the instant the availability turns, in either direction.
- **A signal cycle is refused per component, so an acyclic set of channels can be refused with it.** The sort is over components, and two nodes republishing into each other are a loop of two whatever channels carry the two publications. Since 4.4.0 the population includes the `ObjFlow` instruments, so the shape this newly costs is real: a controller watching, through an instrument, a reading it publishes itself. Refusing wrongly is worse than missing, and this is the one place the module does it; a per-channel graph is what would close it.
- **Two modes clamping one endpoint are last-writer-wins.** There is no composition by minimum here like the one concurrent deratings get on a continuous output. In the same family: a mode may move a band's edges into the inverted configuration the declaration validator refuses, and such a band latches on its first activation and never releases. Documented, and unguarded at run time.

### Breaking change in 4.0.0: `{f}_rate` is no longer an available output flow name

A continuous output now publishes the rate it delivers on `{flow}_rate_out`, export only, paired with `{flow}_rate_in` on the observing side. Reading a rate no longer means becoming a consumer: that box carries no demand alias, so an observer publishes no demand, enters no allocation and takes no share of what it watches.

The box name is derived from the flow name, so a component carrying both `q` and `q_rate` on its **output** side would have two declarations claiming `q_rate_out`. That is refused, and the refusal names both:

```python
# ValueError: Output flow q: the rate observation box 'q_rate_out' is derived
# from this flow's name, and output flow 'q_rate' claims the very same box as
# its own data channel. Rename one of the two: a continuous output always
# publishes its rate for observation (R38), so the two names cannot coexist on
# one component
```

Rename one of the two, and nothing else in the model changes. The refusal bears on the **pair** of names, not on either name alone, so a component carrying `q_rate` and no `q` is untouched, and so is every discrete flow.

What the refusal buys is the separation the whole design rests on. Left through, `q_rate_out` would resolve as the data channel of a flow named `q_rate`: an observation link would enter the continuous flow graph as a transport edge, and the acyclicity check would refuse a loop the model does not close.

### Reading a controller out of a COD3S Platform export

The platform importer builds one. A KB class template carrying `metadata.controller: true` declares a controller: it holds no `interfaces` at all, and states `controls_in` and `controls_out` beside them instead, the placement `capacities` and `rule_sets` already established. Its `emit` tree travels verbatim and is validated by this library's own node builder, so there is one grammar and not two free to drift apart at the first operator added on either side.

`_SUPPORTS_CONTROLLERS` is the marker the platform probes before translating one, and it matters more than most markers of its family: the template carries no interfaces, so an older muscadet would build a component with no port, drop its edges, and run the study to completion on a plant whose regulation is simply absent. A false reliability figure, not an error.

One constraint follows from PyCATSHOO's aliasing rather than from a choice: both ends of an information edge carry the same name. A controller class therefore names its input after the capacity it will observe, and is not reusable across components whose capacities are named differently. That is refused with an explicit message rather than papered over by a hidden rename.

#### Per-instance thresholds

The levels a controller's outputs switch at are declared on the **class** and tuned on the **instance**: three pumps of one model, three starting levels. The tuning rides on the model component's `attributes` list, the channel the capacity numbers already use, under the single role `controller_threshold`. A `value` of `null` means "take the class's", exactly as it does for a capacity volume.

One role for every threshold, so the identity of the number travels in the attribute **name**: the output, then the chain of operand indices from the output's root node down to the node carrying the number, then the edge.

| attribute name              | what it tunes                                                        |
|-----------------------------|----------------------------------------------------------------------|
| `run__threshold`            | the `threshold` of a `compare` sitting at the root of output `run`    |
| `alarm__op1__activate`      | the activation edge of a `band`, second operand of a root `combine`   |
| `alarm__op1__op0__release`  | the release edge of a band one level deeper still                     |

The value is folded into a **per-instance copy of the emission grammar**, before a single engine object exists, rather than written onto the variable afterwards. Three things follow, and none of them would from the other route: `ObjCtrl` creates `{output}{path}_{edge}` already holding the instance's level, so PyCATSHOO takes it as the initial value and restores it between Monte Carlo sequences; every semantic refusal of the grammar applies to the **tuned** pair, so a band an override would leave unable to release is refused by name instead of latching on its first activation; and nothing depends on a write landing before the run starts.

An override naming a threshold the class does not declare is **refused**, naming what was asked and listing what exists. The three ways a name can name nothing are one lookup: an unknown output, an operand chain that leads nowhere, an edge the operator does not carry. A stale entry is not dropped, for the reason a stale capacity volume is not: a controller silently reverting to its class level trips at the wrong moment and the study still runs to completion, reporting a figure that is wrong and looks right.

The projection is **not injective** and cannot be made so, the separator being an ordinary character run: an output literally named `x__op0` produces the name `x`'s first operand produces. Injectivity is therefore verified over the set that exists, on a component someone tuned, and the refusal names both colliding thresholds rather than the name they landed on.

`_SUPPORTS_CONTROLLER_THRESHOLD_OVERRIDE` is the marker the platform probes before translating a tuned model. **Measured on the montage of `tests/test_ctrl_threshold_override.py`**, one tank filling at 1 per unit time and three pumps of one class declared at 5 and tuned to 2, 5 and 8: with the channel they switch at 2, 5 and 8, and a band nested inside a combination fires at 3 on the one instance that tuned it. With the channel neutralised, all three switch together at 5 and the nested band never fires at all -- and the session runs to completion either way, which is what makes this the worst degradation of the family rather than a bug someone would notice.

## Interactive simulation

`simulate()` runs a mission and gives back indicators. An interactive session
walks one trajectory instead, stopping so the state can be read and the next
event chosen. Two things move the clock there, and a continuous model needs
the second one.

### Two ways to advance the clock

| Call | Advances to | Use it to |
|---|---|---|
| `isimu_step_forward()` | the next **dated** transition | answer "what happens next, and when?" |
| `isimu_step_to(date)` | the date you name, stopping on every event due before it | answer "what do the continuous variables do in between?" |

`isimu_step_forward` integrates the PDMP on the way to the next dated
transition, and interrupts early on a watched threshold. It follows that a
model with **no** dated transition never moves: a source feeding a tank, with
no failure mode and no automaton, sits at t=0 reporting its declared initial
values. Nothing is wrong with the model; there is simply no event to advance
towards.

`isimu_step_to` supplies that date itself. A source of 10 filling a tank of
capacity 200 from 20, drawn at 4, with not a single transition in the model:

```python
system.isimu_start()

t = 0.0
for _ in range(64):
    t += 0.5
    system.isimu_step_to(t)
    print(t, system.comp["TANK"].capacities["tank"].get_quantity("w"))
```

The level rises by 6 per unit and saturates at 200 at t = 30.

### Events keep their own dates

Naming a date does not flatten the events onto that grid. `isimu_step_to`
lands on each one first, then covers the rest of the stretch in one go. With a
failure mode planned at 5.25 and an observation step of 0.5:

```
[grid ] t=5.0000  level=50.0000  rate=1.00
[event] t=5.2500  level=51.5000  rate=0.10   <- wear
[grid ] t=5.5000  level=50.7500  rate=0.10
```

The stop at 5.25 is exact, and it is recorded in `isimu_sequence` like any
fired transition. Each stop is a `(kind, time, transitions)` tuple, `kind`
being `"event"` or `"grid"`.

**Read the state through `on_stop`, not from the returned list.** The list is
complete when the call returns, so a level read while looping over it is the
level at `date` for every row, including the rows that name an earlier date:

```python
def report(kind, at, transitions):
    print(kind, at, tank.get_quantity("w"))   # the state AT this stop

system.isimu_step_to(t, on_stop=report)
```

### A step that would run the clock to infinity is refused

Interactive sessions do not sample non-deterministic laws: an exponential
transition carries an end-time of `inf` until the operator plans one. When
that is the only thing active, `isimu_step_forward` refuses with a warning
rather than carrying the clock — and every integrated level with it — to
infinity, which no later call can undo.

Give the transition a date, and it fires there:

```python
system.isimu_set_transition(trans_id="SRC.wear_rep_occ", date=5.25)
```

`isimu_next_due()` returns the earliest finite end-time, or `None` when
nothing is scheduled. `isimu_step_to` is unaffected either way: its date comes
from the caller.

### Watching it run: `cod3s-isimu`

```sh
cod3s-isimu --factory mymodule:build_system
```

Beyond firing a transition with Enter, the session plays:

| Key | |
|---|---|
| `space` | play / pause |
| `+` `-` | wall-clock cadence between ticks |
| `d` | observation step, the simulated time one tick advances |
| `i` | integration knobs, `dtMax` and `dtCond` |

The three settings are independent and all three are read together in the
header. The observation step is how often the model is **looked at**; the
cadence is how fast those looks are replayed; the integration knobs are how
finely the ODEs are **computed** between them. A fine observation of a
coarsely integrated run is sampled often and wrong.

`dtCond` is the one worth knowing: it is the precision of the crossing search,
and it decides how far past a bound the solver stops. A tank of capacity 60
stops at 60.001378 with the default of 0.001, and at 60.000000 with 1e-7.

### Two things it does not do

A **watched threshold** has no date until its condition turns true, so
`isimu_step_to` cannot land on it: the crossing happens inside a span and is
only locatable between two observations. A tank filling to its bound at
t = 6.6667 is seen full at the 7.0 observation, not at 6.6667. A finer
observation step narrows the bracket.

**Stepping back** does not undo an observation. `isimu_step_backward` walks
the sequence, and a grid point is not in it, so the session returns to its
start rather than to the previous observation. The TUI refuses the key after
a playback and points at reset.

## The engines muscadet translates for

muscadet carries one translator per engine, under `muscadet/engines/`, and
registers each of them itself:

| name | engine | what has to be installed |
|---|---|---|
| `pycatshoo` | PyCATSHOO | the PyCATSHOO native library, found through `PYTHONPATH` and `LD_LIBRARY_PATH` |
| `raichu` | RAICHU | the `pyraichu` wheel, from RAICHU's public releases |

Neither is a dependency: muscadet declares and checks a model with no engine at
all, and a run that names an engine absent from the machine is refused by name.

```python
import muscadet.engine

muscadet.engine.registered_engines()        # ('pycatshoo', 'raichu') where both are installed
system.simulate(params, engine="raichu")
```

The RAICHU translator writes the declared model as a native RAICHU model and
hands it to the engine. That is all it does: the engine is RAICHU's own, and
nothing of it lives here.

An engine may spell a variable otherwise than muscadet does. What reads a
session in muscadet's vocabulary asks the engine rather than restating its
naming:

```python
muscadet.engine.engine_variable_names("raichu", declaration["components"]["TANK"])
# {"tank_qty_q": "tank_content_q", ...}   muscadet's name -> the engine's
```

## Engine conformance: where an engine does it otherwise

muscadet is a modelling interface over more than one engine, and it decides
what a muscadet model means. Where an engine cannot honour a decision, the gap
is written down in `muscadet.conformance` rather than left to be discovered on
a result nobody can explain.

Reading the record builds no system, loads no engine and runs nothing:

```sh
python -m muscadet.conformance pycatshoo
```

```
muscadet conformance -- engine 'pycatshoo'
(the engine muscadet is written against; being the reference does not make it conformant)

Departs from muscadet on 1 point:

  [transition_instant_observation]
    muscadet defines : An indicator observed at instant t sees the state AFTER every transition that fires at t.
    this engine      : Observes the state BEFORE the transitions due at that instant are resolved.
    consequence      : Visible only when a DETERMINISTIC transition falls exactly on an observation instant, [...]
    compensated by   : nothing; it reaches the result
    source           : COD3S Platform ADR-2026-09-01-multi-moteur-simulation-raichu, decision 9; [...]

Honours: continuous_crossing_resolution, armed_transition_date, interactive_step_granularity, advance_to_date

Informational. muscadet refuses no run on the strength of this record; whether an engine can carry a study is the capability matrix's question, and it is asked elsewhere.
```

or from Python:

```python
import muscadet

for deviation in muscadet.conformance.deviations("raichu"):
    print(deviation.point, "->", deviation.behaviour)

print(muscadet.conformance.describe("raichu"))
```

| Call | Answers |
|---|---|
| `deviations(engine=None, point=None)` | where things are done otherwise, in report order |
| `conformant_points(engine)` | the points that engine was reviewed against and honours |
| `is_assessed(engine)` | whether it was reviewed at all |
| `semantic_points()` | every point muscadet has decided, with its rule and why |
| `describe(engine=None)` | all of the above as text |

### What it is not

It is **not** the capability matrix. That one says what an engine *knows how*
to do, and a launch is refused by subtracting one set from the other. This one
says where an engine does it *otherwise*: the study runs, it returns numbers,
and those numbers follow a convention that is not muscadet's. Folding the two
together would make a divergence look like a missing capability and refuse an
engine perfectly able to carry the study.

So the registry **informs, it never forbids**. Nothing inside muscadet reads
it, which is what makes that a property of the code rather than a promise.

An engine nobody assessed gets an empty answer, and an empty answer is not a
clean bill of health -- `is_assessed` is what tells the two apart.

### The entries today

| Point | Engine | Does it otherwise |
|---|---|---|
| `transition_instant_observation` | `pycatshoo` | reads the state *before* the transitions due at that instant |
| `continuous_crossing_resolution` | `raichu` | locates a crossing instead of stepping a grid, so `pdmp_dt` reaches nothing |
| `armed_transition_date` | `raichu` | samples the law as soon as the transition is armed |
| `interactive_step_granularity` | `raichu` | one step draws a single transition instead of resolving the instant |
| `advance_to_date` | `raichu` | has no `isimu_step_to` primitive; the date is reached by repeating steps |
| `initial_state_occurrence` | `raichu` | counts a predicate true at the initial fixpoint as one occurrence |

The first one is permanent and reaches the result: PyCATSHOO is a third-party
library, so the gap is a known limit of the reference engine rather than a
defect to fix. It only shows when a **deterministic** transition falls exactly
on an observation instant, which commensurable durations make ordinary: a mode
with a 1000 h delay observed at 1000 h.

The second is the only one about the **continuous** calculation, and it is the
other entry nothing compensates. A study *requests* a resolution through
`pdmp_dt`, and muscadet reads that number as a **floor**: no continuous
phenomenon lasting longer than it goes unnoticed for want of looking often
enough. Below the floor nothing is promised, so an engine that sees more is
still conformant.

That widens what the field is declared to be upstream, and deliberately: cod3s
calls `pdmp_dt` the base integration step of the PDMP solver and applies it as
one (`setDt`). A step size is a mechanism only one solver family has, and read
that way the number means nothing to an engine built otherwise -- muscadet
would be transcribing PyCATSHOO rather than deciding anything. Read as a
floor, the same number is a question every engine can be asked. On PyCATSHOO
the two readings coincide, a fixed grid of `dt` catching everything longer
than `dt`.

RAICHU has no base step to set, because it locates a crossing by scanning and
bisecting rather than by sampling a grid, so the request is accepted and never
read. On a purely discrete model that costs nothing -- there is nothing for it
to govern on either engine. On a continuous one the floor is met or missed *by
accident*: RAICHU watches at a spacing of its own (`max_step`, `sub_samples`,
so no coarser than 0.00625), which clears the 0.02 a platform study writes and
misses a study asking 0.002, without either being noticed. What is lost is the
link rather than the precision.

The last three are compensated by the COD3S Platform's interactive worker, so
a platform user never meets them. **A library user driving the engine directly
does** -- which is why this record lives here and not in the platform.

### Declaring a third engine

muscadet imports no engine, so an engine it cannot know adds its own record:

```python
from muscadet.conformance import Deviation, assess_engine, register_deviation

register_deviation(Deviation(
    engine="my-engine",
    point="advance_to_date",
    behaviour="Advances to the date, then rounds it to its own grid.",
    consequence="A stop lands near the asked date, not on it.",
    source="my integration notes",
))
assess_engine("my-engine")
```

The *points* stay muscadet's. An engine free to declare which rules it is
judged against would be certifying itself.

## Modelling pitfalls

Seven things measured on real models, none of them visible from the API, each of which cost a debugging cycle.

### An instrument publishes its default until the first integration step

A `MeasurementOut` carries `level_default`, which is 0 unless declared, until the
integrator first refreshes it. A band reading a level *through instruments* is
therefore evaluated against 0 at t = 0, so a low detector activates when the tank
is in fact full, and the run starts in the wrong state. Nothing is raised.

Reading a capacity directly does not have this defect: its published level starts
at its content. Declare `level_default` on any instrument whose reading a band or
a comparison will see at t = 0.

### The time unit decides whether a model is simulable

The integrator's cost scales with the number of **time units** crossed, not with the physics. The same domestic hot-water circuit written in seconds, its heat-up spanning 5380 units, cost 19 s of wall clock for 300 s of simulated time. Written in hours, spanning 1.5 units, the whole test file runs in under a second.

Bisecting it showed that removing the thermostat *and* the transfer pair changed nothing, so this is the integrator and not any one mechanism. Choose the unit that puts your horizon in the tens, not the thousands.

### A rule's coefficients are a ratio, not a rating

```python
rules=[dict(cons={"elec": 2}, prod={"heat": 7})]
```

says seven of heat per two of electricity and leaves the **scale** free. Behind an ample supply and a consumer asking without bound, a 2 kW heat pump declared this way ran at scale 50 and delivered 350 kW.

What caps a machine is what it can **draw**. A rated machine therefore needs a rated supply, which is also where a breaker sits in the real installation.

### An infinite source is not a large one

`rate=math.inf` split between two finite consumers goes through `inf` arithmetic and delivers **NaN**, which then propagates into every level downstream and reads as `nan` where a temperature should be. Use a large finite rate.

### A repair that never happens is an integration horizon

The `1e6` idiom for "never repaired" is free in a discrete model and expensive
in a continuous one:

```python
comp.add_delay_failure_mode(name="wear", failure_time=8.0, repair_time=1e6)
```

Once that repair is the only transition left, the next step integrates a
million time units. Measured on a three-component chain, after two steps that
took 0.4 s and 1.0 s, the third had not returned when it was killed at 150 s.

Write the mode as one that cannot be repaired instead, so the session is left
with nothing to integrate towards:

```python
comp.add_delay_failure_mode(name="wear", failure_time=8.0, repair_cond=False)
```

`repair_time=math.inf` is not the fix either: it makes the repair the
infinite-end-time transition described under
[Interactive simulation](#a-step-that-would-run-the-clock-to-infinity-is-refused),
so the session stops advancing on its own and warns at every step.

### A composition is one evaluation behind at a bound crossing

A capacity's shares and fills are **explicit** variables: the capacity equation
recomputes them from the levels at every evaluation. The reset map that puts a
level back on a bound it has just crossed does not touch them, and never has.

On a fill the residue is numerical and invisible. On a share it is not. Measured
on a mixture of 40 water and 20 syrup drawn down at the composition it holds:
the empty bound is crossed at `t = 10.0025` against an analytic `10.0`, and at
that stop the levels read 0 while the shares still read two thirds and one
third. They are zero at the following stop.

The window is one evaluation, and it is only visible to something reading **at**
the crossing instant — an observation grid never lands there. What must not lag
reads `Capacity.current_ratio(flow)`, which recomputes from the levels, and it
is the path a republished reading already takes.

### A quantity carries about seven significant digits

PyCATSHOO stores a variable in single precision. An enthalpy balance that closes exactly in Python reads `240000.0078125` against `240000.0`, and that residual is exactly half an ulp of `float32` at that magnitude. Nothing leaks: it is representation.

Two consequences for assertions. An absolute or relative bound tighter than about `1e-7` measures the engine's storage rather than the model. And a balance formed as the **difference** of two large stored quantities needs an *absolute* tolerance scaled to the operands' ulp, because the cancellation lifts that residual into the seventh digit of the difference: a relative bound there measures the cancellation, not the physics.

## Worked models

[`docs/USE_CASES.md`](docs/USE_CASES.md) documents five complete models, each carrying figures computed outside MUSCADET: the heated-tank dynamic-reliability benchmark, advection against the analytic mixing solution, a counter-flow exchanger against the effectiveness-NTU relation, an industrial electrolysis plant built from shipped components alone, and a domestic hot-water circuit with a heat pump backed by an electric resistance.

Each carries two figures: the installation as an engineer would draw it, and the model with the rate on every connection, so a run can be checked against a picture rather than against prose.

## More Examples

[here](examples/datacenter/README.md).

## Importing models from COD3S Platform

The `muscadet.importers.cod3s_platform` plugin converts a model
exported from the COD3S Platform UI (`GET
/modelisation/{name}/export?include_kb=true`) into a live system (`muscadet.engines.pycatshoo.System`)
ready for `cod3s-isimu` interactive simulation or `cod3s.simulate()`
Monte Carlo runs.

```python
import json
from muscadet.importers import system_from_export

with open("detection_chain_export.json") as f:
    payload = json.load(f)

system = system_from_export(payload)

# system is a fully-populated live system :
#   - components instantiated as muscadet.ObjFlow
#   - class_name preserved in each component's metadata['class_name']
#     (the generic ObjFlow doesn't lose the source identity)
#   - input flows declared first, output flows resolved against them
#   - inter-component connections wired via System.connect_flow

# Now simulate :
system.isimu_start()
# or :
system.simulate({"nb_runs": 100, "schedule": [{"start": 0, "end": 24, "nvalues": 1000}]})
```

The plugin accepts both shapes :

- **Full Platform export** : `{export_version, model, kb_embedded, ...}`
  — what the export endpoint returns
- **Canonical** : `{model, kb}` — convenient for tests

Errors during conversion (malformed payload, unknown KB class,
dangling connection reference, ...) raise
`muscadet.importers.cod3s_platform.Cod3sPlatformImportError` (a
`ValueError` subclass).

### Phase 1 scope

The current converter handles the topology layer only :

- Components + their input / output flows
- Inter-component connections
- `class_name` preservation in metadata

Out of scope (deferred to later phases) :

- Failure modes (wire `add_exp_failure_mode` from KB attributes)
- Business attribute initial states (preserved in metadata as
  `attributes_initial` but not yet wired as `var_in_default`)
- Indicators / observation points

### Time profiles

A continuous port declares its quantity as a profile `{"cls": <shape>,
"value": <nominal rate>, ...}`: `production_profile` on an output,
`demand_profile` on an input. `value` is always the nominal rate; the shape is
the factor scaling it. `constant` builds no profile object, `sinusoidal` a
`SinusoidalProfile`, `square` a `TrapezoidProfile` and `drawn` a
`PiecewiseLinearProfile`, every modulated shape taking `value_min`,
`value_max`, `noise_amplitude` and `noise_time_scale`. A parameter of another
shape is refused by name. `noise_key` is never read from the export: muscadet
derives it from the component and the flow.

A modulated `demand_profile` is accepted on any continuous input; the engine
refuses it at pre-run on an input that is not a pure consumer.

A component may carry its own profile: an entry of its `attributes` with role
`production_profile` or `demand_profile` and a whole profile as `value`. It
replaces the profile of that flow on that component alone, shape, rate and
modifiers together; the other components of the class keep the class profile.
Any other per-instance override of a continuous flow is refused. The marker
`_SUPPORTS_INSTANCE_FLOW_PROFILE_OVERRIDE` lets the platform probe the channel.

### Interface keys

An interface is read through an allowlist, indexed by its cell: a flow family
and a direction. A key that no reader of the port's cell reads, and that carries
a value, is refused by name rather than dropped, because a dropped key is a
declaration the model silently does not have: a misspelt `prod_conds` on a
continuous output builds a valve that never closes. The refusal says what to
do, in one of three ways:

- a near miss of a key the cell reads names the key it was probably meant to
  be (`'prod_conds' is unknown (did you mean 'prod_cond'?)`);
- a key another cell reads names that cell (a `production_profile` on an
  input);
- any other key says to upgrade muscadet if the export comes from a more
  recent COD3S Platform, and to correct or drop the key otherwise. A near
  miss carries that advice too: the suggestion is a hint, not a verdict.

A key that carries nothing (`null`, an empty list or mapping, or the default
the platform serialises on every port) passes whatever its name, so an unset
field sent by a newer platform keeps its export importable.

See `tests/test_importer_cod3s_platform_*` for the full behaviour
specification and `tests/fixtures/` for sample inputs.




## Portable combinational gates

`ObjLogicGate` reads named source variables and exports its boolean `result`,
without an automaton. muscadet declares the gate and the engine builds it:
`muscadet.ObjLogicGate` is the declaration, and a system holding a gate needs
an engine that builds one: muscadet's PyCATSHOO translator does
(`muscadet.engines.pycatshoo`), where the PyCATSHOO library can be loaded.
Without it, adding a gate is refused by name. `system_spec()` retains its `cond` and `out_elements`;
`build_system()` resolves source dependencies before constructing each gate.
The declaration uses `kind="logic_gate"` and `logic_kind="or"`, `"and"` or `"k"`
(the constructor continues to use `kind` for the Boolean operator).

```python
spec = {
    "name": "Voter", "kind": "logic_gate", "cls": "ObjLogicGate",
    "logic_kind": "k", "k": 2,
    "cond": [[{"obj": source, "attr": "feed_fed_out", "value": True}]
             for source in ["Source1", "Source2", "Source3"]],
    "out_elements": ["feed"],
}
```

Each clause is a conjunction; OR, AND and k aggregate the clause verdicts.
An empty condition yields false for OR and k, true for AND. `k` is a positive
integer; a threshold greater than the clause count always yields false.
Portable conditions compare named variables by equality only. Unknown keys,
missing sources and duplicate output elements are refused by name.
