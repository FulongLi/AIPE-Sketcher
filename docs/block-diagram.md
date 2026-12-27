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
- **Two paths.** Two forward paths are recognised by their inputs: each
  signal that enters the diagram starts a path at its first sink, and a
  path never continues into an element that is already on one. What
  joins two paths (a decoupling term from the output of one to a summing
  point of the other) is therefore on neither and is placed between
  them. The first path returns above itself, every other below, so that
  the room between two paths holds only what couples them.
- **Elements on returns and links.** An element that no path from an
  input reaches (a sensor, a decoupling gain, a summing point that
  compares two outputs) stands on a lane of its own under the upper of the two lines it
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
- **Score.** Measured on the placed drawing: the length of all arrows
  against the length of the forward paths, turns per arrow, crossings,
  and the empty share of the sheet. The score is 100 less 15 for every
  unit the arrows exceed twice the forward paths, 20 for every turn per
  arrow above a half, 4 for every crossing and 40 for every unit of empty
  share above 0.6. Under 55, or with arrows more than 4.5 times the
  forward paths, or more than three quarters empty, the drawing is not
  acceptable and is not written without `--force-layout`. So is a
  drawing whose main text would be under 11 px when shown 1000 px wide.
- **Narrow edition.** Main text is at least 11 px in the column. If it
  would be less, the
  same placement is made with the axes exchanged: paths run top to bottom,
  returns at their right; if that does not reach 11 px either, the
  edition is refused with the size it would have. A drawing slimmer than 80 mm is centred on a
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

A second pass followed a reading of all sixteen drawings by someone
else. Two of the twelve tries (the anti-windup integrator and the Smith
predictor) were faithful but sprawling: a summing point on no forward
path had been given a line of its own in a far corner. Such elements now
stand on a lane beside what they connect, the first of two paths returns
above itself, the score above was added with its floor, and the narrow
edition is held to 11 px main text. With that all sixteen are acceptable;
the lowest score is 60 (the Smith predictor), the next 84.

Not drawn: a block with two outputs or named inputs (the form
`{"block", "port"}` is reserved and refused), more than three signals
into one element, glyphs other than the limiter's, dashed groups, a block
spanning two paths.
Expect a diagram with many links between more than two paths to be
refused or to be drawn with long detours.
