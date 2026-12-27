"""The pipeline.

    netlist -> analysis -> plan -> placement -> routing
            -> scoring -> repair -> connectivity check -> render

Only geometry is ever repaired.  The netlist is never touched, and the
drawing is checked back against it before anything is written out.
"""
import math
import os

from . import (analysis, config, labels, placement, router, score, symlib,
               validate)
from .config import LABEL_SIZE, NOTE_SIZE
from .electrical import DOTTED_SWITCHES
from .labels import LabelPlacer, text_bbox
from .parts import build_specs, port_table
from .pins import COARSE as G
from .sketch import Sketch

# kept for callers that import them from here
LABEL_PAD_X = config.LABEL_PAD_X_MM
LABEL_PAD_Y = config.LABEL_PAD_Y_MM
MIN_STACK_OFFSET = config.MIN_STACK_OFFSET_MM
GLYPH_W, LINE_H = config.GLYPH_W, config.LINE_H


def _runs_beside(a, b):
    """Two wire segments parallel, under one grid step apart, for over a step."""
    a_flat = abs(a[0][1] - a[1][1]) < router.TOL
    if a_flat != (abs(b[0][1] - b[1][1]) < router.TOL):
        return False
    axis, across = (0, 1) if a_flat else (1, 0)
    gap = abs(a[0][across] - b[0][across])
    if not router.TOL < gap < G - router.TOL:
        return False
    lo = max(min(a[0][axis], a[1][axis]), min(b[0][axis], b[1][axis]))
    hi = min(max(a[0][axis], a[1][axis]), max(b[0][axis], b[1][axis]))
    return hi - lo > G + router.TOL


GATE_MARK_R = 0.45          # mm; smaller than a power terminal's ring


class Schematic:
    """A schematic view of Circuit IR, with automatic or expert planning."""

    MARGIN = 2 * G          # breathing room around the drawn content

    def __init__(self, source, netlist, plan=None, size=None, title=None, text=None,
                 show_values=True, text_scale=1.0):
        self.show_values = show_values
        self.text_scale = text_scale    # label text relative to the sheet's own size
        self.source = source
        self.netlist = netlist
        self.fixed_size = size            # None means fit the sheet to content
        self.size = size or (0, 0)
        self.title = title or netlist.name
        self.symbols = symlib.load_shared(source)[1]
        self.specs = build_specs(self.symbols)

        problems = netlist.validate() + netlist.validate(port_table(self.symbols))
        if problems:
            raise ValueError('netlist is not well formed:\n  ' +
                             '\n  '.join(problems))

        self.analysis = analysis.analyse(netlist)
        self.classes = analysis.repeated_classes(netlist)
        self.auto = plan is None
        if plan is None:
            from .planner import auto_plan
            from .grammar import lower
            self.semantic_plan = auto_plan(netlist, self.analysis)
            plan = lower(self.semantic_plan, netlist, text_scale)
        else:
            self.semantic_plan = getattr(plan, 'semantic', None)
        self.plan = plan
        self.placed, self.extents = placement.place(plan, netlist, self.specs, text=text,
                                                    show_values=show_values,
                                                    text_scale=text_scale)
        self._coalesce_gate_interfaces()

        if text:
            for ref, style in text.items():
                part = self.placed[ref]
                part.label, part.sub, part.italic = style.label, style.sub, style.italic
                part.value = style.value if show_values else None

        regularity = placement.check_regularity(self.placed, self.classes)
        # A hand-made plan that breaks a repeated structure is a mistake in
        # the plan.  The automatic plan may meet a circuit whose symmetry no
        # conventional drawing shows (the three arms of a T network are
        # equivalent, and two of them are still drawn in line and one
        # upright); the scorer reports it, and the drawing goes on.
        if regularity and getattr(plan, 'semantic', None) is None:
            raise ValueError('placement breaks a repeated structure:\n  ' +
                             '\n  '.join(regularity))

        self.trunks = dict(getattr(plan, "trunks", {}))
        self._route_offset = (0.0, 0.0)
        self.candidate_report = []
        self.selected_candidate = None
        self.free_nets = set()
        self.paths = {}
        self.labels = []
        self.texts = []
        self._notes = []          # free annotations, kept across label rebuilds
        self.homeless_labels = []
        self.rerouted_nets = ()
        self.narrow = None          # set by for_width
        from . import annotate
        self.annotations = annotate.of(netlist)     # drawing notes, not circuit
        self.arrowheads, self.unplaced_notes = [], []
        self.figure_style = 'default'   # or 'light'; see config.FIGURE_STYLES
        self.gate_marks = True      # open ring on a gate lead that goes nowhere

    def _coalesce_gate_interfaces(self):
        """Put an invisible control interface directly on its switch gate.

        The library symbol already contains the visible gate lead.  A control
        terminal remains in Circuit IR so connectivity is explicit, but its
        port is made coincident with the gate instead of drawing an extra stub.
        """
        from .electrical import CONTROL_PORTS
        for members in self.netlist.nets.values():
            gates = [(ref, port) for ref, port in members
                     if port in CONTROL_PORTS.get(
                         self.netlist.components[ref].kind, ())]
            controls = [(ref, port) for ref, port in members
                        if self.netlist.components[ref].interface == 'control']
            if len(gates) != 1:
                continue
            target = self.placed[gates[0][0]].port(gates[0][1])
            for ref, port in controls:
                part = self.placed[ref]
                ox, oy = placement._transform(
                    part.spec.ports[port], part.rot, part.mirror)
                part.x, part.y = target[0] - ox, target[1] - oy
                part.ports = {name: tuple(round(v, 4) for v in (
                    part.x + placement._transform(offset, part.rot,
                                                  part.mirror)[0],
                    part.y + placement._transform(offset, part.rot,
                                                  part.mirror)[1]))
                    for name, offset in part.spec.ports.items()}
                part.bbox = (target[0], target[1], target[0], target[1])

    @classmethod
    def from_netlist(cls, circuit, *, source=None, plan=None, text=None,
                     size=None, title=None, candidates=12, gate_marks=True, values=True,
                     text_scale=1.0, style='default'):
        """Generate a schematic view; manual geometry is an optional override."""
        from .paths import master_path
        if not 1 <= candidates <= 12:
            raise ValueError('candidate count must be between 1 and 12')
        schematic = cls(source or master_path(), circuit, plan, size=size, title=title, text=text,
                        show_values=values, text_scale=text_scale)
        if style not in config.FIGURE_STYLES:
            raise ValueError(f'unknown figure style {style!r}; one of '
                             f'{", ".join(config.FIGURE_STYLES)}')
        schematic.gate_marks = gate_marks
        schematic.figure_style = style
        if plan is None and candidates > 1:
            from .candidates import select
            return select(schematic, candidates, text=text)
        return schematic

    @classmethod
    def for_width(cls, circuit, width_px=390, min_text_px=9.0, max_scale=2.4,
                  min_symbol_px=16.0, **options):
        """A schematic whose text is still readable in a column ``width_px`` wide.

        The drawing itself is not rearranged: its label text is enlarged,
        and the room the placer reserves for labels with it, until a
        designator is at least ``min_text_px`` high when the whole drawing is
        shown ``width_px`` wide.  ``narrow`` on the result records the scale
        and what it achieves; ``narrow['fits']`` is False when even
        ``max_scale`` leaves the text too small, or when a symbol (one
        component dimension) would be under ``min_symbol_px`` high: larger
        text does not make a symbol legible.  Either means the circuit is too
        wide for such a column and should be split or shown wider.
        """
        scale, schematic = 1.0, None
        for _ in range(4):
            schematic = cls.from_netlist(circuit, text_scale=scale, **options)
            if not schematic.paths:
                schematic.route()
            if not schematic.labels:
                schematic.build_labels()
            schematic.resolve_markers()
            x0, _, x1, _ = schematic.content_box()
            width_mm = (x1 - x0) + 2 * schematic.MARGIN
            text_px = LABEL_SIZE * scale * width_px / width_mm
            if text_px >= min_text_px - 0.05 or scale >= max_scale:
                break
            scale = min(max_scale, round(scale * min_text_px / text_px + 0.005, 2))
        symbol_px = config.CELL_MM * width_px / width_mm
        schematic.narrow = dict(width_px=width_px, text_px=round(text_px, 1),
                                symbol_px=round(symbol_px, 1),
                                text_scale=scale, min_text_px=min_text_px,
                                min_symbol_px=min_symbol_px,
                                fits=(text_px >= min_text_px - 0.05
                                      and symbol_px >= min_symbol_px - 0.05))
        return schematic

    # -------------------------------------------------------------- routing
    def default_trunks(self):
        """Derive a routing style per net from topology, not from geometry.

        Equivalent nets get equivalent treatment, which is what keeps the
        three legs of a bridge looking alike.
        """
        trunks = {}
        rails = self.analysis['rails']
        for net in self.netlist.nets:
            if net == rails['positive']:
                trunks[net] = ('h', self.plan.rows['dc_pos'])
            elif net == rails['negative']:
                trunks[net] = ('h', self.plan.rows['dc_neg'])
        for leg in self.analysis['legs']:
            high, low = self.placed[leg['high']], self.placed[leg['low']]
            # only a vertically stacked leg gets a vertical midpoint rail;
            # if the two devices sit side by side the caller must say where
            if abs(high.x - low.x) < 1e-6:
                trunks[leg['mid']] = ('v', (high.x - self._route_offset[0]) / G)
        return trunks

    def route(self):
        trunks = self.default_trunks()
        trunks.update(self.trunks)
        obstacles = [p.bbox for p in self.placed.values()
                     if not p.spec.is_terminal]
        self.paths = {}
        ordered = list(self.netlist.nets.items())
        if self.semantic_plan:
            main = set(self.semantic_plan.main_power_nets)
            ordered.sort(key=lambda entry: (entry[0] not in main, entry[0]))
        for net, members in ordered:
            pts = [self.placed[ref].port(port) for ref, port in members]
            if len(pts) < 2:
                continue
            if (max(p[0] for p in pts) - min(p[0] for p in pts) < router.TOL
                    and max(p[1] for p in pts) - min(p[1] for p in pts)
                    < router.TOL):
                self.paths[net] = []
                continue
            spec = trunks.get(net)
            local_trunk = False
            if spec is None and len(pts) > 2:
                spread_x = max(p[0] for p in pts) - min(p[0] for p in pts)
                spread_y = max(p[1] for p in pts) - min(p[1] for p in pts)
                orient = 'h' if spread_x >= spread_y else 'v'
                pos = router.choose_trunk(pts, orient, obstacles, G)
                spec = (orient, pos / G)
                local_trunk = True
            if spec is not None:
                orient, gpos = spec
                offset = 0.0 if local_trunk else self._route_offset[0 if orient == 'v' else 1]
                if isinstance(gpos, str):
                    if '.' in gpos and gpos.split('.')[0] in self.placed:
                        ref, port = gpos.split('.', 1)   # a port's own axis
                        point = self.placed[ref].port(port)
                        gpos = (point[0] if orient == 'v' else point[1]) / G
                        offset = 0.0
                    elif gpos in self.plan.rows:     # a named row
                        gpos = self.plan.rows[gpos]
                    else:                            # a component's own axis
                        ref = self.placed[gpos]
                        gpos = (ref.x if orient == 'v' else ref.y) / G
                        offset = 0.0
                self.paths[net] = router.route_trunk(pts, orient, gpos * G + offset,
                                                     obstacles)
            else:
                self.paths[net] = [router.route_pair(pts[0], pts[1],
                                                     obstacles, G)]
        self._reroute_conflicts()
        return self.paths

    def _reroute_conflicts(self):
        """Route again, around everything else, the nets that touch another
        net, pass over a foreign port or run through a body.

        The trunk router draws each net on its own.  Where that is enough,
        which includes every reference circuit, nothing changes here.  The
        connectivity check still decides whether the drawing is written.
        """
        from . import netroute
        self.rerouted_nets = ()
        bad = netroute.conflicts(self.netlist, self.placed, self.paths)
        if not bad:
            return
        fixed = netroute.reroute(self.netlist, self.placed, self.paths, bad)
        if fixed is not None:
            self.paths.update(fixed)
            self.rerouted_nets = tuple(bad)

    # -------------------------------------------------------------- labels
    def build_labels(self):
        """Place every label through the one global engine.

        Free annotations are reserved first so component labels route around
        them, then each label takes the cheapest legal side.
        """
        junctions = []
        for net, net_paths in self.paths.items():
            terms = [self.placed[r].port(p)
                     for r, p in self.netlist.nets.get(net, [])
                     if r in self.placed]
            junctions += router.junction_points(net_paths, terms)

        placer = LabelPlacer(self.placed, self.paths, junctions, self.text_scale)
        for note in self._notes:
            placer.reserve(note['key'], note['box'])

        # Voltage, current and node notes are placed first and reserved, so
        # that a designator moves to another side rather than a note finding
        # no room; a voltage note prefers the side the designator does not.
        from . import annotate
        self.arrowheads, self.unplaced_notes = [], []
        note_texts, note_boxes = [], []
        if self.annotations:
            note_texts, self.arrowheads, note_boxes, head_boxes, self.unplaced_notes = \
                annotate.place(self, placer, self.annotations)
            for i, box in enumerate(note_boxes + head_boxes):
                placer.reserve(f'note {i}', box)

        for part in self.placed.values():
            part.label_keepout = None
        placements, homeless = placer.place_all()
        self.homeless_labels = homeless
        self.labels, self.texts = [], []
        for item in placements:
            part = self.placed[item['ref']]
            part.label_side = item['side']
            part.label_keepout = item['box']
            self.labels.append((item['ref'], item['box']))
            self.texts.append(dict(x=item['x'], y=item['y'],
                                   text=item['text'], sub=item['sub'],
                                   anchor=item['anchor'], size=item['size'],
                                   italic=item['italic']))
            if item.get('value'):
                # the part's value, upright, on the line under its designator
                self.texts.append(dict(x=item['x'], y=item['value_y'], text=item['value'],
                                       sub=None, anchor=item['anchor'],
                                       size=config.VALUE_SIZE * self.text_scale,
                                       italic=False))
        for note in self._notes:
            self.texts.append(note['text_op'])
            self.labels.append((note['key'], note['box']))
        self.texts.extend(note_texts)
        self.labels.extend((f'note {i}', box) for i, box in enumerate(note_boxes))
        return self.labels

    def note(self, ref, row, text, sub=None, dx=0, dy=0, anchor='middle',
             size=NOTE_SIZE, italic=True):
        """Free text positioned relative to a placed component and a row."""
        gx = self.placed[ref].x / G + dx
        gy = (self.plan.row_y(row) if isinstance(row, str) else row) + dy
        self.annotate(gx, gy, text, sub=sub, anchor=anchor, size=size,
                      italic=italic)

    def annotate(self, gx, gy, text, sub=None, anchor='middle',
                 size=NOTE_SIZE, italic=False):
        x, y = gx * G, gy * G
        op = dict(x=x, y=y, text=text, sub=sub, anchor=anchor, size=size,
                  italic=italic)
        self._notes.append(dict(text_op=op, key=f'"{text}"',
                                box=text_bbox(x, y, text, sub, anchor, size)))
        self.build_labels()

    # -------------------------------------------------------------- markers
    def resolve_markers(self):
        """Place the boundary circle of every power interface.

        The circle sits just outside the wire's end, along the wire's own
        axis, so the wire stops at the circumference instead of running to
        the centre.  The outward direction is taken from the wire that
        actually arrives, so nothing has to be declared by hand.
        """
        from .parts import TERMINAL_R
        gates = self._open_gates() if self.gate_marks else {}
        for ref, part in self.placed.items():
            part.marker = None
            part.gate_mark = None
            if ref in gates:
                # A gate with nothing drawn on it but its control terminal:
                # the symbol's own lead ends in a small open ring, so it
                # reads as a terminal and not as a wire left unfinished.
                pt = part.port(next(iter(part.ports)))
                dx, dy = gates[ref]
                part.gate_mark = (round(pt[0] + dx * GATE_MARK_R, 4),
                                  round(pt[1] + dy * GATE_MARK_R, 4), GATE_MARK_R)
                continue
            if not part.marks_boundary:
                continue
            pt = part.port(next(iter(part.ports)))
            outward = self._outward(pt)
            cx = pt[0] + outward[0] * TERMINAL_R
            cy = pt[1] + outward[1] * TERMINAL_R
            part.marker = (round(cx, 4), round(cy, 4), TERMINAL_R)
            # the circle is part of the symbol's visual extent
            part.bbox = (min(part.bbox[0], cx - TERMINAL_R),
                         min(part.bbox[1], cy - TERMINAL_R),
                         max(part.bbox[2], cx + TERMINAL_R),
                         max(part.bbox[3], cy + TERMINAL_R))

    def _symbol_nodes(self, net):
        """Power terminals on ``net`` of switches whose symbol has node dots."""
        return [self.placed[r].port(p) for r, p in self.netlist.nets[net]
                if self.placed[r].kind in DOTTED_SWITCHES
                and p in analysis.POLARITY[self.placed[r].kind]]

    @staticmethod
    def _branches_at(net_paths, point):
        """Wire ends and passages at a point: an end counts one, a passage two."""
        count = 0
        for pts in net_paths:
            for a, b in router.path_segments(pts):
                for end in (a, b):
                    if abs(end[0] - point[0]) < router.TOL and abs(end[1] - point[1]) < router.TOL:
                        count += 1
                        break
                else:
                    flat = abs(a[1] - b[1]) < router.TOL
                    axis, across = (0, 1) if flat else (1, 0)
                    if abs(point[across] - a[across]) < router.TOL and \
                            min(a[axis], b[axis]) < point[axis] < max(a[axis], b[axis]):
                        count += 2
        return count

    def _open_gates(self):
        """{control terminal: unit vector along its gate lead, away from the
        switch} for every gate joined to nothing but one control terminal."""
        from .electrical import CONTROL_PORTS
        out = {}
        for members in self.netlist.nets.values():
            if len(members) != 2:
                continue
            gate = [(r, p) for r, p in members
                    if p in CONTROL_PORTS.get(self.netlist.components[r].kind, ())]
            control = [r for r, p in members
                       if self.netlist.components[r].interface == 'control']
            if len(gate) == 1 and len(control) == 1:
                switch = self.placed[gate[0][0]]
                # the lead runs towards the side of the symbol the gate is on
                side = -1.0 if switch.spec.ports[gate[0][1]][0] < 0 else 1.0
                dx, dy = placement._transform((side, 0.0), switch.rot, switch.mirror)
                out[control[0]] = (round(dx), round(dy))
        return out

    def _outward(self, pt):
        """Unit vector pointing away from the wire that reaches this point."""
        for net_paths in self.paths.values():
            for pts in net_paths:
                for a, b in router.path_segments(pts):
                    for end, other in ((a, b), (b, a)):
                        if (abs(end[0] - pt[0]) < router.TOL
                                and abs(end[1] - pt[1]) < router.TOL):
                            dx, dy = end[0] - other[0], end[1] - other[1]
                            length = (dx * dx + dy * dy) ** 0.5
                            if length > router.TOL:
                                return (dx / length, dy / length)
        return (1.0, 0.0)

    # -------------------------------------------------------------- sheet
    def content_box(self):
        """Bounding box of everything that will be drawn."""
        xs, ys = [], []
        for part in self.placed.values():
            x0, y0, x1, y1 = part.bbox
            xs += [x0, x1]
            ys += [y0, y1]
        for net_paths in self.paths.values():
            for pts in net_paths:
                xs += [p[0] for p in pts]
                ys += [p[1] for p in pts]
        for _, box in self.labels:
            xs += [box[0], box[2]]
            ys += [box[1], box[3]]
        if not xs:
            return (0.0, 0.0, 0.0, 0.0)
        return (min(xs), min(ys), max(xs), max(ys))

    def fit_sheet(self):
        """Size the sheet to its content and shift it into the margin."""
        if self.fixed_size:
            self.size = self.fixed_size
            return 0.0, 0.0
        x0, y0, x1, y1 = self.content_box()
        # snap the offset to whole grid steps so placement stays on the grid
        dx = math.ceil((self.MARGIN - x0) / G) * G
        dy = math.ceil((self.MARGIN - y0) / G) * G
        # content ends up spanning [x0+dx, x1+dx], so the sheet must reach
        # x1+dx plus the far margin
        self.size = (round(x1 + dx + self.MARGIN, 3),
                     round(y1 + dy + self.MARGIN, 3))
        return dx, dy

    # -------------------------------------------------------------- scoring
    def evaluate(self):
        faults = validate.check(self.netlist, self.placed, self.paths)
        card = score.evaluate(self.netlist, self.placed, self.paths,
                              self.labels, self.classes,
                              bounds=((0, 0, self.size[0], self.size[1])
                                      if self.size != (0, 0) else self.content_box()),
                              connectivity_faults=faults,
                              structure=self.analysis,
                              plan_groups=[
                                  (g.id, [i.ref for s in g.slots
                                          for i in s.items])
                                  for g in self.plan.groups],
                              notes=self._notes,
                              registry=self.specs)
        tangled = self._tangled_nets()
        card.raw['tangled'] = len(tangled)
        if tangled:
            card.sub['routing'] = max(0, card.sub['routing'] - 25 * len(tangled))
            card.cost += 20000 * len(tangled)
            card.faults.extend(tangled)
        card.raw['unplaced_labels'] = len(self.homeless_labels) + len(self.unplaced_notes)
        card.faults.extend(f'{note}: no free place' for note in self.unplaced_notes)
        if self.unplaced_notes:
            card.cost += 10000 * len(self.unplaced_notes)
        if self.homeless_labels:
            card.sub['labelling'] = max(0, card.sub['labelling'] - 20 * len(self.homeless_labels))
            card.cost += 10000 * len(self.homeless_labels)
            card.faults.extend(f'{ref}: label has no collision-free position'
                               for ref in self.homeless_labels)
        return card

    def _tangled_nets(self):
        """One sentence for every net the second routing pass had to place.

        A net led round other wires is electrically right, and the read-back
        proves it.  But it was placed by a search, not by a layout rule, and
        on the circuits tried such drawings read poorly more often than
        well.  So a drawing with any such net is not acceptable: it is
        written only when the caller forces it, and says so.
        """
        out = []
        rerouted = set(getattr(self, 'rerouted_nets', ()))
        segments = {net: [seg for pts in wires for seg in router.path_segments(pts)]
                    for net, wires in self.paths.items()}
        for net in sorted(rerouted):
            wires = self.paths.get(net) or []
            if not wires:
                continue
            bends = sum(router.bend_count(pts) for pts in wires)
            close = sorted({other for other, others in segments.items() if other != net
                            and any(_runs_beside(a, b) for a in segments[net] for b in others)})
            if close:
                out.append(f'net {net} had to be led round other wires and runs less '
                           f'than one grid step beside net {close[0]}')
            else:
                out.append(f'net {net} had to be led round other wires ({bends} bend(s)): '
                           'the layout rules found no place for it')
        return out

    def repair(self):
        """Report geometry selection and any unresolved label placement.

        The automatic factory scores and repairs geometry through the bounded
        candidate search before rendering. Manual overrides remain unchanged.
        Every final drawing is validated again below.
        """
        log = []
        if self.candidate_report and self.selected_candidate:
            initial = self.candidate_report[0].get('score', 'invalid')
            chosen = self.candidate_report[self.selected_candidate]
            log.append(f'geometry candidate {self.selected_candidate}: '
                       f'score {initial} -> {chosen.get("score")}; '
                       'rerouted, relabelled and connectivity validated')
        for ref in getattr(self, 'homeless_labels', ()):
            log.append(f'no collision-free position for label {ref}')
        return self.evaluate(), log

    # -------------------------------------------------------------- render
    def render(self, path, force=False):
        if not self.paths:
            self.route()
        if not self.labels:
            self.build_labels()
        self.resolve_markers()
        self.build_labels()
        dx, dy = self.fit_sheet()
        if dx or dy:
            self._shift(dx, dy)
        card, log = self.repair()

        faults = validate.check(self.netlist, self.placed, self.paths)
        if faults:
            from . import drawing_rules
            hints = drawing_rules.port_facing(self.netlist, self.placed)
            message = ('CONNECTIVITY FAULT -- drawing does not match the '
                       'netlist:\n  ' + '\n  '.join(faults))
            if hints:
                message += ('\nprobable cause:\n  ' + '\n  '.join(hints))
            raise RuntimeError(message)
        if not card.acceptable and not force:
            raise RuntimeError('layout rejected\n' + str(card))

        sketch = Sketch(self.source, self.size[0], self.size[1], self.title)
        for ref, part in self.placed.items():
            self._draw(sketch, part)
        for net, net_paths in self.paths.items():
            for pts in net_paths:
                sketch.wire(*pts)
            terms = [self.placed[r].port(p)
                     for r, p in self.netlist.nets[net]]
            own = self._symbol_nodes(net)
            for dot in router.junction_points(net_paths, terms):
                # A wire that ends on the terminal of a switch drawn with its
                # diode meets it half a step from the symbol's own node dot.
                # A tee needs no dot to be read as joined, and a second dot
                # that close reads as a blot; where four lines meet, the dot
                # stays, or the joint would read as a crossing.
                if any(abs(dot[0] - p[0]) < router.TOL and abs(dot[1] - p[1]) < router.TOL
                       for p in own) and self._branches_at(net_paths, dot) <= 2:
                    continue
                sketch.dot(dot)
        from . import annotate
        for head in self.arrowheads:
            sketch.polygon(annotate.head_points(head))
        for t in self.texts:
            sketch.label(t['x'], t['y'], t['text'], sub=t['sub'],
                         size=t['size'], anchor=t['anchor'], italic=t['italic'])

        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        sketch.save(path, self.figure_style)
        return card, log

    def _shift(self, dx, dy):
        """Translate the whole drawing; relative geometry is untouched."""
        self._route_offset = (self._route_offset[0] + dx,
                              self._route_offset[1] + dy)
        for part in self.placed.values():
            part.x += dx
            part.y += dy
            part.ports = {p: (x + dx, y + dy) for p, (x, y) in part.ports.items()}
            x0, y0, x1, y1 = part.bbox
            part.bbox = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
            if part.marker:
                cx, cy, r = part.marker
                part.marker = (cx + dx, cy + dy, r)
            if part.gate_mark:
                cx, cy, r = part.gate_mark
                part.gate_mark = (cx + dx, cy + dy, r)
        self.paths = {net: [[(x + dx, y + dy) for x, y in pts] for pts in ps]
                      for net, ps in self.paths.items()}
        for note in self._notes:
            note['text_op']['x'] += dx
            note['text_op']['y'] += dy
            b = note['box']
            note['box'] = (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)
        self.build_labels()

    def _draw(self, sketch, part):
        spec = part.spec
        if spec.compound is None:
            sketch.place(part.symbol, part.x, part.y, rot=part.rot,
                         mirror=part.mirror)
        else:
            for kind, dx, dy, rot, mirror in spec.compound['symbols']:
                ox, oy = placement._transform((dx, dy), part.rot, part.mirror)
                sketch.place(kind, part.x + ox, part.y + oy,
                             rot=rot + part.rot, mirror=mirror ^ part.mirror)
        self._draw_decor(sketch, part)

    def _draw_decor(self, sketch, part):
        """Marks laid over the symbol: polarity, arrows, terminal rings."""
        decor = part.spec.decor

        def at(point):
            dx, dy = placement._transform(point, part.rot, part.mirror)
            return part.x + dx, part.y + dy

        for a, b in decor.get('strokes', ()):
            sketch.wire(at(a), at(b))
        for dx, dy, r in decor.get('dots', ()):
            sketch.dot(tuple(round(v, 4) for v in at((dx, dy))), r=r)
        # An open ring marks a main power-side boundary and nothing else:
        # not a gate drive, not a control port, never an internal node.
        if part.marker:
            sketch.open_circle(*part.marker)
        # A smaller ring on a gate lead that goes nowhere.  It is not a
        # boundary marker: those stay reserved for power interfaces.
        if part.gate_mark:
            sketch.open_circle(*part.gate_mark)
        for tx, ty, text, size in decor.get('texts', ()):
            if part.rot or part.mirror:
                # The mark is positioned by its baseline; what has to turn
                # with the symbol is the middle of the glyph.
                lift = 0.3 * size
                x, y = at((tx, ty - lift))
                y += lift
            else:
                x, y = at((tx, ty))
            sketch.label(x, y, text, size=size, anchor='middle', italic=False)
