# Single-line diagram description

A document with `"diagram": "single_line"` describes a single-line diagram:
busbars, what stands at a bus, what lies between two buses, and the
switching devices in each branch. It says what is connected to what, never
where anything goes. The engine places the bars and branches, reads the
drawing back with every busbar as one node, and writes it only if the
connectivity equals the description.

```json
{
  "version": 1,
  "diagram": "single_line",
  "name": "A feeder with protection",
  "buses": [{"name": "B1", "label": "110 kV"}, {"name": "B2", "label": "20 kV"}],
  "elements": [
    {"name": "Grid", "kind": "grid", "at": "B1", "label": "network"},
    {"name": "T1", "kind": "transformer", "between": ["B1", "B2"], "note": "40 MVA"},
    {"name": "Q1", "kind": "breaker", "in": "T1", "side": "B1", "label": "Q1"},
    {"name": "Q2", "kind": "breaker", "in": "T1", "side": "B2", "label": "Q2"},
    {"name": "F1", "kind": "load", "at": "B2", "label": "feeder 1"},
    {"name": "QS1", "kind": "disconnector", "in": "F1"},
    {"name": "Q3", "kind": "breaker", "in": "F1", "label": "Q3"}
  ]
}
```

A bus has `name` (unique), optional `label` (default the name), `note`
(a second, smaller line: a voltage, "slack") and `kind`: `"ac"` (the
default) or `"dc"`. Every bus an element names must be declared.

An element has `name` (unique among buses and elements), `kind`, and:

| Kinds | Connection | Meaning |
| --- | --- | --- |
| `grid`, `generator`, `motor`, `load`, `battery`, `pv` | `"at": bus` | Stands at one bus. `grid` is the network that feeds the diagram. `grid`, `generator` and `motor` stand at an AC bus, `battery` and `pv` at a DC bus, a `load` at either |
| `line`, `transformer`, `converter`, `impedance` | `"between": [bus, bus]` | Lies between two different buses. Only a `converter` joins an AC and a DC bus, and it joins nothing else; a `transformer` joins two AC buses. A converter shows the supply on each side from the kinds of its buses; `"supply": ["3~", "="]` (in the order of `between`; `=`, `~` or `3~`) says it more exactly and must agree with them |
| `breaker`, `disconnector`, `relay` | `"in": element`, `"side": bus` | A device in the branch of that element, on the side of that bus (`side` is left out for an element at one bus: the breaker of a generator or a load). Several devices on one side are listed from the bus towards the element. A `breaker` or `disconnector` has `"state": "closed"` (the default) or `"open"`. A `relay` is a small circle on the line, named by its label (`"I>"`); no trip lines are drawn |

`label` (default the name; a device has none unless given) and `note` (a
second line: a rating) are drawn beside the symbol. `G_1` is G with
subscript 1.

There is no field for a position, a length, a level or a colour; an
unknown field is refused. A bus is one node however long it is drawn:
do not describe a long bar as two buses unless there is an element (a
section reactor, a bus tie) between them.

## What the engine does

Bars lie level. The bus with a `grid` (else a generator, else the first)
is at the top; every bus reached from it through an element lies one level
lower, under the branch that reaches it. What feeds a bus (`grid`,
`generator`) stands above its bar, everything else hangs below. A branch
between the first two buses under one parent (a bus tie, a line between
two neighbouring buses) lies straight between the facing ends of their
bars; any other branch that closes a ring is led round the others at right
angles and ends on its second bar. Labels stand to the right of their symbol, a bus's label at the
right end of its bar.

A breaker is drawn filled when closed and hollow when open; a
disconnector with its blade across the gap when closed and swung aside
when open. The connectivity is that of the drawn conductors whatever the
state: an open breaker still joins its two neighbours in the drawing.

Not yet drawn, and refused by name: `transformer_3w`, `bus_coupler`,
`fuse`, `ct`, `vt`, `earthing_switch`, `capacitor`, `reactor`,
`surge_arrester`. Two bus sections with a tie are two buses with an
`impedance` or a `line` and its breaker between them.

## What the engine refuses, and says why

- A ring branch that cannot be led to its bus without running along
  another line or through a symbol.
- A narrow edition whose labels would be under 11 px even with the text
  enlarged 1.6 times, or whose symbols would be under 14 px: the network
  is too wide for the column and is not re-laid. The refusal gives the
  size it would have.

## The read-back

From the SVG text alone, as geometry: the busbars, the plain lines and the
terminals of the symbols (the outer end of each lead a symbol draws). A
line joins what its two ends touch. With every busbar as one node, the
nodes of the drawing must be exactly those of the description: the same
ends on each busbar, the same pairs joined between the symbols of a
branch, with each two-ended symbol the right way round. Every breaker
and disconnector must show the state described, read from its symbol.
Also: no line ends
in the open or on another line, crosses or lies on a bar, passes through
a symbol or joins two bars directly; every label stands nearest its
symbol. If any of this fails, no SVG is written.

It proves that the drawing shows the network described, not that the
network is right, rated or protected as it should be.

## Symbols

All symbols of this kind are AIPE Sketcher's own drawings in common usage
(a circle with G or M, two circles for a transformer, a square for a
breaker, an arrow for a load, a hatched square for the feeding network).
They follow no particular standard's table; say so if the user needs a
drawing to a named standard.

## Examples

`examples --list --diagram single_line`: `single_line_feeder_protection`,
`single_line_three_bus_network`, `single_line_dc_plant`,
`single_line_substation_bus_section`.
