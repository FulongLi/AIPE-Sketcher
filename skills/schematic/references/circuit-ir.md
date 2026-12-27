# Circuit IR reference

Circuit IR is the electrical source of truth: components with named ports,
joined by named nets. It carries **no** coordinates, symbols, label positions
or routing hints; the engine decides all geometry.

```json
{
  "version": 1,
  "name": "RC low-pass",
  "components": [
    {"ref": "V1", "kind": "vsource"},
    {"ref": "R1", "kind": "res", "attrs": {"resistance_ohm": 1000}},
    {"ref": "C1", "kind": "cap", "attrs": {"capacitance_f": 1e-7}},
    {"ref": "VOUT", "kind": "terminal", "interface": "power", "attrs": {"name": "VOUT"}},
    {"ref": "GND1", "kind": "power_ground"}
  ],
  "nets": {
    "IN":  ["V1.p", "R1.a"],
    "OUT": ["R1.b", "C1.a", "VOUT.t"],
    "RTN": ["V1.n", "C1.b", "GND1.t"]
  }
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `version` | yes | Always `1` |
| `name` | no | Circuit name; also the drawing title |
| `components[].ref` | yes | Unique designator. The label is drawn from it: a letter followed by up to five letters or digits is the letter with a subscript (`Q1` -> Q<sub>1</sub>, `Lr` -> L<sub>r</sub>, `Cout` -> C<sub>out</sub>); `R_sense` asks for the subscript with an underscore; any other name (`Rsense_shunt_1`, a name in Chinese) is drawn whole and upright. The only source of a circuit, when its ref is a plain one (`V1`, `Vin`, `I1`), is drawn V<sub>in</sub> or I<sub>in</sub>; a source among several, or one with a name of its own, keeps its designator |
| `components[].kind` | yes | A kind or alias from the table below |
| `components[].ports` | no | Defaults to the kind's ports; must match them for built-in kinds |
| `components[].interface` | terminals only | `"power"` (drawn with an open boundary circle) or `"control"` |
| `components[].role` | no | Optional semantic role; normally omit |
| `components[].attrs` | no | Electrical attributes (values, part numbers), stored and hashed. A value is drawn as a second line under the designator: `attrs.value` (a string such as `"SiC 10 A"` or `"5:1"`) as written, otherwise `resistance_ohm`, `capacitance_f`, `inductance_h`, `voltage_v` or `current_a` (a number in SI base units) with an SI prefix (`1e-7` F is drawn `100 nF`). Give only values the user stated; none is computed or assumed. For a power terminal, `attrs.name` sets its label |
| `nets` | yes | `net name -> ["REF.port", ...]` |
| `annotations` | no | Notes on the drawing; see below |

## Annotations (optional)

A top-level `annotations` list says what the figure should show besides the
parts. It says what, never where; the engine finds the place, and a note
with no free place makes the layout not acceptable.

```json
"annotations": [
  {"type": "voltage", "across": "C2", "label": "v_o"},
  {"type": "voltage", "across": "D1", "positive": "k", "label": "v_D"},
  {"type": "voltage", "between": ["IN", "GND"], "label": "V_in"},
  {"type": "current", "through": "L1", "label": "i_L"},
  {"type": "net", "net": "SW", "label": "v_sw"}
]
```

| Type | Fields | Drawn as |
| --- | --- | --- |
| `voltage` | `across` (a two-terminal part), `label`, optional `positive` (port; default the first) | `+` at the positive terminal, `−` at the other, the name between them, beside the part |
| `voltage` | `between` (two nets, the positive one first), `label` | `+` at a wire of the first net, `−` at a wire of the second, the name half way, where the two wires face each other |
| `current` | `through` (a two-terminal part), `label`, optional `into` (port the current enters; default the first) | an arrowhead on the wire at that terminal, the name beside it |
| `net` | `net`, `label` | the name beside a wire of that net |

Labels follow the designator rule (`v_o` is drawn v<sub>o</sub>). Notes are
not electrical content: they do not enter the circuit's hash, add no wire and
cannot affect the connectivity check. Add only the notes the user asked for;
a reference direction is the user's choice, never yours.

## Rules the validator enforces

- Every declared port is on exactly one net; no port is left floating.
- Every net joins at least two ports.
- A `terminal` must declare `interface`; only a terminal may be an interface.
- Unknown fields and drawing attributes (`x`, `y`, `rotation`, `label_side`,
  `svg_symbol`, ...) are rejected.

## Component kinds (`kinds --json` is authoritative)

| Kind | Ports | Notes / aliases |
| --- | --- | --- |
| `vsource` | `p`, `n` | Voltage source, `+` at `p`. Alias `voltage_source` |
| `isource` | `p`, `n` | Current source; arrow from `n` to `p`. Alias `current_source` |
| `battery` | `p`, `n` | |
| `res` | `a`, `b` | Alias `resistor` |
| `cap` | `a`, `b` | Alias `capacitor` |
| `cap_pol` | `a`, `b` | Polarised; `a` is `+`. Alias `polarised_capacitor` |
| `ind` | `a`, `b` | Alias `inductor` |
| `ind_core` | `a`, `b` | Cored inductor. Alias `cored_inductor` |
| `vsource_ac` | `p`, `n` | AC voltage source, drawn with a sine and no polarity marks. Aliases `ac_source`, `ac_voltage_source` |
| `diode` | `a`, `k` | Anode, cathode. Alias `rectifier` |
| `schottky`, `zener`, `led` | `a`, `k` | Schottky diode, Zener diode, light-emitting diode. Aliases `schottky_diode`, `zener_diode` |
| `thyristor` | `a`, `k`, `g` | Alias `scr`. Its gate needs a `control` terminal like a switch's |
| `npn`, `pnp` | `c`, `e`, `b` | Bipolar transistors; the base is the control port. Alias `bjt` (npn) |
| `fuse`, `varistor` | `a`, `b` | |
| `nmos` | `d`, `s`, `g` | n-channel MOSFET (enhancement). Aliases `mosfet`, `n_mosfet`, `switch` |
| `pmos` | `s`, `d`, `g` | p-channel MOSFET, drawn with its source at the top and without a body diode. Aliases `p_mosfet`, `pfet` |
| `nmos_don` | `d`, `s`, `g` | Depletion-mode n-MOSFET |
| `igbt` | `c`, `e`, `g` | |
| `transformer` | `p1`, `p2`, `s1`, `s2` | Two windings; `p1` and `s1` are the dot-marked terminals. Connect them as the circuit's dot convention requires (a flyback: `p1` to the input, `s2` to the rectifier); the engine draws each dot at whichever end its terminal ends up |
| `coupled_inductors` | `p1`, `p2`, `s1`, `s2` | Two coupled windings without a core; terminals, dots and layout as for `transformer`. Alias `coupled_inductor` |
| `power_ground` | `t` | Earth-bar symbol. Aliases `gnd`, `ground`, `pgnd` |
| `digital_ground` | `t` | Open triangle. Aliases `dgnd`, `digital_gnd`, `signal_ground` |
| `chassis_ground` | `t` | Chassis symbol. Aliases `chassis`, `chassis_gnd` |
| `terminal` | `t` | External interface; needs `interface` |

Anything else (op-amps, controllers, multi-winding or centre-tapped
transformers, p-channel MOSFETs, mechanical switches, coupled inductors,
sensors) cannot be drawn yet: `validate` reports it under `symbol_support`. Do not substitute a
different kind without the user's agreement.

## Conventions you may apply without asking (state them as assumptions)

1. **Gate drives.** A switch's gate port must be connected. If the user gives
   no gate-drive circuit, add one `terminal` with `"interface": "control"` per
   gate (`G1` for `Q1`, ...) on its own net (`G_1: ["Q1.g", "G1.t"]`). It is
   drawn on the switch's own gate lead, with no extra wire; the lead ends
   in a small open ring.
2. **Ground symbol.** When the user names a ground, return or 0 V node, put
   one `power_ground` on that net. Galvanically isolated sides get separate
   grounds on separate nets (`GND1`, `GND2`) unless the user says they are
   joined.
3. **Designators.** Use conventional refs (`V1`, `C1`, `L1`, `Q1`, `D1`,
   `T1`, `R1`) or the user's own names.
4. **Outputs.** Do not add an output terminal to a node that already ends in a
   load. Add a `power` terminal only where the user wants an exposed port
   (for example a half-bridge switching node, or inverter phases).

Everything else that defines connectivity — which node each terminal joins,
polarity, winding ends, rectifier type, where a load sits — must come from the
user or from a reference circuit they chose. Ask when it is missing.

## Engine limits worth knowing

- Layout inference is structural. Multi-source, cyclic or very irregular
  graphs may fail layout gates; the engine then refuses or flags the drawing
  rather than altering the circuit.
- Bridge recognition covers two-device legs and legs of two like passives.
  Not yet laid out by a rule: multilevel stacks (NPC, flying capacitor),
  delta loads, several converters on one supply, snubbers across a switch,
  a drive network on a gate or a base, a part across the AC lines in front
  of a rectifier.
- When the placement rules cannot place a circuit, the engine leads the
  conflicting nets round other wires. The result is electrically right but
  is reported `layout.acceptable: false`; `layout.not_acceptable_because`
  says why and `layout.rerouted_nets` lists the nets. Expect this for
  roughly every second circuit of a kind the engine has not met.
- With several sources, name the input first: the first source in
  `components` (and sources equivalent to it, such as three phases) is drawn
  as the supply, any other where a load would be.
- Twelve geometry candidates are searched by default (`--candidates 1-12`).
