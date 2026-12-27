# Phasor diagrams: rules of the drawing

The description is documented for agents in
[skills/schematic/references/phasor-diagram.md](../skills/schematic/references/phasor-diagram.md).
This page says how the engine draws one and how far that has been tried.

## Rules

- **Plane.** Real part to the right, imaginary part upwards; an angle counts
  anticlockwise. The drawing is 100 mm wide whatever it holds; its height
  follows the phasors, up to 110 mm.
- **Scales.** Phasors of one scale have one length per unit. The first
  scale named fills the drawing; the longest arrow of the second is 0.6
  times as long as the longest of the first, of the third 0.42, of any
  further 0.3, so that arrows of different scales in phase do not end
  together. Lengths of different scales are never compared, and each scale
  is stated in the report and in the drawing's own `<desc>`.
- **Arrows.** The first scale has thick arrows with filled heads, every
  further scale open heads; in the light style each scale also takes a
  series colour. Colour is never the only cue.
- **Chains.** A phasor that stands on another starts at its tip; the
  members of a sum stand tip to tail and the sum closes them.
- **Angles.** An arc between two phasors that start at one point, the short
  way round, at a radius of 7 mm or a third of the shorter phasor; a second
  arc about the same point lies 4.5 mm further out.
- **Names.** Beyond the tip of a phasor that starts at the origin, beside
  the middle of one that stands on a tip, on the outer side first; never on
  an arrow, an arc, the axis or another name, never outside the drawing.
- **Refusals.** An arrow under 4 mm; two arrows in phase ending within
  3 mm of each other on one line; a name without a free place; an arc on a
  phasor too short to hold it. Each is one sentence naming the phasor and
  the rule, and nothing is written.

The placement of names and arcs is adapted from the phasor kit of AIPE
Academy (MIT, same owner). What is added here is the description, the
automatic fit and the read-back.

## How far the rules reach

The rules were written against the five examples and then tried once on
twelve descriptions written without looking at the engine (a series RLC
circuit, a synchronous motor, a transformer at no load, line-to-line
voltages, a dq frame, a small drop on a large voltage, phasors all in
phase, parallel admittances, fault currents, two machines, long names,
opposed phasors). At that first attempt nine were drawn and three refused
with the reason; none read back wrongly. Looking at the nine, two were
faithful but unreadable (two arrows of different scales exactly on each
other; a sum drawn on the line of its own members). The share of each
further scale and the refusal of arrows ending together were added for
them. After that: nine drawn, three refused (an arrow too short, a sum in
phase with its members, an angle's name without room).

Expect a diagram with many phasors in phase, or with one very small
phasor beside large ones, to be refused. Three-dimensional or
time-varying figures, loci and circle diagrams are not drawn.
