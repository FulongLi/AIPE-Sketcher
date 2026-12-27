# Block diagrams: rules of the drawing

The description is documented for agents in
[skills/schematic/references/block-diagram.md](../skills/schematic/references/block-diagram.md).
This page says how the engine draws one and how far that has been tried.

## Rules

- **Forward paths.** A path starts at the first sink of a signal that
  enters the diagram and follows, from each element, the first listed sink
  that is not yet on a path; it ends where its signal leaves the diagram.
  Each path lies on one line, left to right, in consecutive columns; a
  further path lies on a line below and starts one column after the
  element that feeds it.
- **Blocks on returns and links.** A block with one input that is on no
  path stands on a lane of its own under the upper of the two lines it
  joins, after its take-off when its signal runs forward, between target
  and take-off when it runs back, and faces the way its signal runs.
- **Sizes and spacing.** All blocks have one height; a block is as wide as
  its text needs, in steps of 2.5 mm; a column is as wide as its widest
  element; the gap between two columns holds the name of the signal that
  runs through it.
- **Sides.** The forward path enters at the left and leaves at the right.
  A return enters from below, a link from the line above from above, a
  signal that enters the diagram in mid-path from above. An element takes
  signals on three sides.
- **Arrows.** Right-angled, on a 2.5 mm grid, found by search: the
  shortest route with the fewest corners and crossings that passes through
  no block, runs along no other arrow, and neither ends nor bends on one.
  Arrows of the forward paths are led first, then the others, shortest
  first, so that inner loops lie inside outer ones. A further arrow of one
  signal leaves it at a dot; nothing leaves an arrowhead.
- **Signs and names.** A sign stands beside the arrowhead it belongs to,
  outside the summing point. A name stands above the level stretch of its
  arrow that leaves the source, else above or below its longest stretch,
  else beside an upright one; never on a block, a line or another name.
- **Narrow edition.** If the text would be under 9 px in the column, the
  same placement is made with the axes exchanged: paths run top to bottom,
  returns at their right. A drawing slimmer than 80 mm is centred on a
  page of that width, not enlarged.

The conventions are those of the block kit of AIPE Academy (MIT, same
owner). The placement from a description, the routing and the read-back
are new here; the kit's glyphs (saturation, PWM and so on) and dashed
groups are not taken over.

## How far the rules reach

The rules were written against the four examples and then tried once on
twelve descriptions written without looking at the engine (a plain loop, a
sensor in the feedback, a disturbance, a feed-forward, an anti-windup
integrator with a second small diagram beside it, three nested loops, an
open chain, a block with two inputs, an outer voltage loop, a ring, a
fan-out to three parallel blocks, a Smith predictor). They are kept in
`tests/fixtures/diagrams`.

At the first attempt ten were drawn and two refused (a signal that could
not be led: two lines too close together, and two blocks on one link
standing on each other). After the spacing was corrected, the read-back
refused the same two for a new reason: an arrow had been led away from
the tip of an arrow that leaves the diagram, so the drawing showed one
sink fewer than described. The router now lets nothing leave an
arrowhead. One name stood on the return of its signal instead of its
forward stretch, and one link was led round a block the long way; the
rules for names and for blocks on links above were corrected. Since then
all twelve are drawn and read back, and all twelve fit a 390 px column,
four of them top to bottom.

Not drawn: a block with two outputs, more than three signals into one
element, glyphs in blocks, dashed groups, a block spanning two paths.
Expect a diagram with many links between more than two paths to be
refused or to be drawn with long detours.
