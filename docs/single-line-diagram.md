# Single-line diagrams: rules of the drawing

The description is documented for agents in
[skills/schematic/references/single-line-diagram.md](../skills/schematic/references/single-line-diagram.md).

## Rules

- **Levels.** The bus with a `grid` is the root (else one with a
  generator, else the first). Buses are reached breadth first through the
  elements between them, in the order of the description; a bus lies one
  level below the bus it is reached from. A network in several parts has
  several roots, side by side.
- **Bars.** Level, 0.9 mm thick, from their first attachment to their
  last. A bar is one node.
- **Branches.** Everything stands upright on a 2.5 mm grid, each symbol
  four steps long, one step of line between two symbols. What feeds a bus
  stands above its bar, everything else hangs below, left to right in the
  order of the description. The branch to a lower bus hangs from the
  upper bar, with the devices of the upper side first, and ends on the
  lower bar; the lower bus and all that hangs from it lie under that
  branch. What hangs from a bar does not start straight under the line
  that comes in from above, so that the two do not read as one line.
- **Ring branches.** An element between two buses that are already joined
  hangs from the higher of the two and is led to the other by search (the
  router of the block diagram): to its top when it lies lower, else round
  below. Where it goes to the bus one level below and nothing is in the
  way, the lower bar is made long enough to stand under it and the branch
  drops straight (two transformers in parallel). Lines cross only
  straight through and never run along each other.
- **Labels.** To the right of the symbol, name over note; a bus's at the
  right end of its bar. Every slot is as wide as its symbols and labels
  need.
- **Narrow edition.** Text is enlarged until it is 9 px in the column; a
  drawing slimmer than 80 mm is not enlarged. A network whose text would
  have to be more than 1.6 times its size, or whose symbols would be
  under 14 px, is refused as too wide: it is not re-laid.

## Symbols

Every symbol is this project's own drawing, of plain strokes, circles and
letters, in common usage: generator and motor (a circle with G or M and a
tilde), transformer (two circles), line (a plain line), series impedance
(a slim rectangle), converter (a square with a diagonal and the supply on
each side), breaker (a small square, filled when closed and hollow when open),
disconnector (a blade across its gap when closed, swung aside when open),
relay (a small circle on the line), load (an
arrow), feeding network (a hatched square), battery (cell plates), PV (a
rectangle with a notch). Most are adapted from the single-line symbols of
AIPE Academy's schematic kit (MIT, same owner), which are that
repository's own drawings. None is copied from the figure or the symbol
table of a standard, and the drawings do not claim to follow one. The CC0
symbol sheet used for schematics has circuit symbols only; none of these
single-line forms is in it, and its battery is not used here because
this kind draws plain strokes on its own page.

## How far the rules reach

The rules were written against the four examples and then tried once on
twelve descriptions written without looking at the engine (a radial
feeder, a generator with its step-up transformer, a ring of four buses,
two transformers in parallel, a microgrid with a DC link, a bus fed from
two sides, a motor control centre, a series reactor with switchgear on
both sides, two separate islands, a five-bus mesh, an HVDC link, a wind
farm collector). They are kept in `tests/fixtures/diagrams`. All twelve
were drawn and read back at the first attempt. (Buses were given a kind
afterwards: three tries had their DC bus declared, and one, a battery
straight at an AC collector bus, is now refused at validation, as it
should be; its test expects that refusal.) Looking at them, none was
wrong; the five-bus mesh is correct but small and its ring lines take
long ways round. In the narrow edition twelve of the fifteen that draw fit a 390 px
column; three are refused as too wide (the five-bus mesh, and the
examples of the DC plant and the substation with a bus section).

Not drawn, and refused by name where there is one: three-winding
transformers, bus couplers, instrument transformers, earthing switches,
fuses, capacitor banks, shunt reactors, surge arresters. Also not drawn:
a tie between two bars of one level straight between their facing ends
(it is led round below), winding connections, trip lines from a relay to its breaker, double
busbars, lines drawn between bars side by side. Rings are drawn.
A bus fed from two networks puts the second network's bus at the bottom,
which is faithful but not how one would draw it by hand.
