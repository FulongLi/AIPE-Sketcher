# Phasor diagram description

A document with `"diagram": "phasor"` describes a phasor diagram: complex
values as arrows. It says what the phasors are, never where they go. The
engine finds the scales and the origin, places every name, reads the drawing
back, and writes it only if every drawn tip equals its value.

```json
{
  "version": 1,
  "diagram": "phasor",
  "name": "Generator feeding a lagging current",
  "phasors": [
    {"name": "V", "value": 230, "scale": "voltage"},
    {"name": "I", "value": {"mag": 10, "deg": -36.87}, "scale": "current"},
    {"name": "jXI", "label": "jX I", "value": {"re": 48.0, "im": 64.0}, "scale": "voltage"},
    {"name": "E", "value": {"re": 278.0, "im": 64.0}, "scale": "voltage"}
  ],
  "closes": [{"sum": ["V", "jXI"], "equals": "E"}],
  "angles": [{"from": "V", "to": "E", "label": "delta"},
             {"from": "I", "to": "V", "label": "phi"}],
  "axis": true
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `version` | yes | `1` |
| `diagram` | yes | `"phasor"` |
| `name` | no | Title of the drawing |
| `phasors` | yes | The arrows; see below |
| `closes` | no | Sums that close: the phasors of `sum` stand tip to tail, the first starting where `equals` starts, the last ending on the tip of `equals` |
| `angles` | no | Arcs to mark: `from`, `to`, optional `label` |
| `axis` | no | `true`, or `{"label": text}`: the reference axis through the origin along the real direction |

A phasor has:

| Field | Required | Meaning |
| --- | --- | --- |
| `name` | yes | Unique; other fields refer to it |
| `value` | yes | A real number, `[re, im]`, `{"re", "im"}`, `{"mag", "deg"}` or `{"mag", "rad"}`. You compute it; the engine computes nothing electrical |
| `scale` | no | The quantity it shares a scale with, e.g. `"voltage"`, `"current"`, `"flux"`; default `"voltage"`. Lengths of different scales are not comparable |
| `label` | no | The name as drawn; default the `name`. `null` draws no name |
| `on` | no | The phasor on whose tip this one stands. A `closes` entry sets it for the members of its sum, so it is rarely needed |

Names: `E_f` is drawn E with subscript f; several words (`jX I`) are set
apart by a thin space; a Greek letter may be written by its name (`delta`,
`phi_1`, `Phi`).

## What is checked before drawing

- A value of zero has no direction and is refused.
- A sum that does not add up to its `equals` (to one part in a million) is
  refused, with the difference.
- A phasor standing on one of another scale, on itself, or on a name that
  does not exist is refused.
- An angle is marked only between two phasors that start at one point.
- Unknown fields are refused: there is no field for a position, a length or
  a colour.

## What the engine refuses to draw, and says why

- A phasor shorter than 4 mm beside the longest of its scale (`too short to
  be seen`): give it a scale of its own, or a second diagram.
- Two phasors in phase that would end together on one line (one would hide
  the other).
- A name or an angle's name with no free place.
- An angle on a phasor too short to hold its arc.

Do not change values to get a drawing; report the refusal.

## The read-back

From the SVG text alone (the drawn paths, and the origin and scales the
drawing states about itself), to 0.01 mm: one arrow per phasor and none
besides; every tip and tail at origin + scale x value; every phasor that
stands on another starting at that one's drawn tip; every sum closing on
the drawn tip of its `equals`; every arc centred where its phasors start
and ending on their directions; every name present. If any of this fails,
no SVG is written.

The report's `layout.mm_per_unit` gives each scale; `layout.origin_mm` the
origin. It proves the drawing matches the values given, not that the values
are right.

## Examples

`examples --list --diagram phasor`: `phasor_generator_lagging`,
`phasor_line_voltage_drop`, `phasor_three_phase_set`,
`phasor_sequence_sets`, `phasor_power_factor_correction`.
`examples <name> --ir-only -o DIR` writes the description.
