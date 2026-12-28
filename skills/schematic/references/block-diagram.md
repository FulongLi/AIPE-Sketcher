# Block diagram description

A document with `"diagram": "block"` describes a control block diagram:
blocks, summing points and the signals between them. It says what is
connected to what, never where anything goes. The engine finds the forward
paths, leads the returns and links, places every name, reads the drawing
back, and writes it only if every drawn arrow has the source, the sinks and
the signs the description gives.

```json
{
  "version": 1,
  "diagram": "block",
  "name": "Loop with a sensor",
  "blocks": [
    {"name": "s", "kind": "sum"},
    {"name": "C", "label": "C(s)"},
    {"name": "G", "label": "G(s)"},
    {"name": "H", "label": "H(s)", "sub": "sensor"}
  ],
  "signals": [
    {"name": "r", "from": null, "to": [{"block": "s", "sign": "+"}]},
    {"name": "e", "from": "s", "to": ["C"]},
    {"name": "u", "from": "C", "to": ["G"]},
    {"name": "y", "from": "G", "to": [null, "H"]},
    {"name": "y_m", "from": "H", "to": [{"block": "s", "sign": "-"}]}
  ]
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `version` | yes | `1` |
| `diagram` | yes | `"block"` |
| `name` | no | Title of the drawing |
| `blocks` | yes | The elements; see below |
| `signals` | yes | The arrows; see below |

An element of `blocks`:

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Unique; signals refer to it |
| `kind` | no | `"block"` (default): a box; `"sum"`: a summing point; `"gain"`: a triangle with its label; `"limiter"`: a box with a limiting characteristic. Anything else is a block with a label |
| `label` | no | Text in the box; default the `name`. A summing point has none |
| `sub` | no | A second, smaller line in the box (`"sensor"`, `"speed"`) |

A signal:

| Field | Required | Meaning |
| --- | --- | --- |
| `from` | yes | The element that drives it, or `null`: it enters the diagram |
| `to` | yes | Its sinks, in a list. Each is an element's name, `null` (it leaves the diagram), or `{"block": name, "sign": "+" or "-"}` at a summing point (the sign defaults to `+`) |
| `name` | no | Unique; leave it out for an arrow without a name |
| `label` | no | The name as drawn; default the `name` |

Rules of a description:

- Every element drives exactly one signal, which may go to several sinks.
  A constant or a disturbance is a signal `from` `null`, not a block.
- A block takes one to three signals, a summing point two or three, a
  gain one.
- A source or a sink may be written `{"block": name, "port": name}`. That
  form is reserved for blocks with several outputs or named inputs and is
  refused in this version: an element has one output and unnamed inputs.
- A signal without a `name` (or with `"label": null`) is drawn without
  one; internal signals may stay unnamed.
- **List the sink on the forward path first.** A signal's first listed sink
  that is not yet on a path continues the forward path; a signal that
  leaves the diagram ends its path there. Further sinks are returns and
  links. This is the only thing the order of a list means.
- Names: `i_d` is i with subscript d, also inside a formula (`K_t/(Js)`);
  several words are set apart by a thin space; a Greek letter may be
  written by its name (`omega`, `theta`, `Delta omega`).
- There is no field for a position, a size, a side or a colour; an unknown
  field is refused.

## What the engine does

Each forward path lies on one line, left to right, blocks all of one
height. A second path (the q axis beside the d axis) lies on a line below.
A block with a single input that is on no forward path (a sensor in the
feedback, a decoupling term, a feed-forward) stands on a lane under the
upper of the lines it joins, facing the way its signal runs; so does a
summing point that no path from an input reaches. Returns enter a summing
point from below; with two or more paths the first returns above itself,
so that the room between the paths is left to what couples them. A signal that enters the diagram in mid-path (a disturbance, a constant)
enters from above, or from below where that side is taken. Every arrow runs at right angles;
arrows cross only straight through, a dot marks every branch, and no arrow
runs along another or through a block. Signs stand beside the arrowhead
they belong to; names stand above their arrow.

With `--narrow`, a path too long for the column runs top to bottom, with
the returns at its right.

## What the engine refuses, and says why

- A signal that cannot be led to its sink without running along another
  arrow or through a block.
- An element with no free side left for a further signal.
- A name with no free place beside its arrow.
- A layout whose score is under 55 of 100 (`layout.overall_score`, with
  what was measured in `layout.measured`: arrow length against the length
  of the forward paths, turns per arrow, crossings, empty share of the
  sheet): the drawing is faithful but hard to follow, and is written only
  with `--force-layout`.
- A drawing so wide that its main text would be under 11 px when shown
  1000 px wide, or, in the narrow edition, under 11 px at 390 px even top
  to bottom.

Do not rename, reorder or drop signals to get a drawing; report the refusal.

## The read-back

From the SVG text alone, as geometry: every line piece, arrowhead and dot
is collected; lines that meet end to end or at a dot are one signal; its
source is the element on whose edge its one tail lies, its sinks the
elements on whose edges its arrowheads end; an end in the open enters or
leaves the diagram; a branch at a dot is the same signal; the sign of an
arrow at a summing point is the sign drawn nearest its head, and an arrow
there without a sign fails. The set of signals so read must equal the
description, sign for sign. Also checked: no line ends on another without
a dot, none runs along another or through a block, every name stands
nearest its own arrow. If any of this fails, no SVG is written.

It proves that the drawing shows the structure described, not that the
structure is right or the loop stable.

## Examples

`examples --list --diagram block`: `block_cascaded_speed_current`,
`block_dq_current_control`, `block_pll`, `block_droop_control`,
`block_limiter_and_gain`.
