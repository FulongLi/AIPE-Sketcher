"""Annotations: what a figure says about a circuit beyond its parts.

Three kinds, each stating *what* to show and never *where*:

``voltage``  the voltage across a part: a plus sign at its positive terminal,
             a minus sign at the other, and the name between them; or the
             voltage between two nodes: a plus sign at a wire of the first,
             a minus sign at a wire of the second, the name between them
``current``  the current through a part: an arrowhead on the wire at one of
             its terminals, and the name beside it
``net``      the name of a node, beside one of its wires

They are drawing notes, not electrical content.  They are kept beside the
Netlist, not in it: ``Netlist.to_dict`` and the circuit's hash do not change
when a note is added, and no note adds a wire, so the connectivity read-back
cannot be affected.  Every note is placed by the same collision rules as a
label; one that finds no free place is reported and the layout is then not
acceptable, like a label without room.
"""
from weakref import WeakKeyDictionary

from . import config, router
from .labels import LABEL_SIZE, overlaps, text_bbox
from .pins import COARSE as G
from .presentation import designator

KINDS = ('voltage', 'current', 'net')
SIZE = config.NOTE_SIZE
SIGN_SIZE = 2.5
HEAD_LENGTH = 1.2            # mm, arrowhead along the wire
HEAD_HALF = 0.5              # mm, half its width
_notes = WeakKeyDictionary()


def attach(circuit, annotations):
    """Keep annotations beside a Netlist, outside its electrical content."""
    _notes[circuit] = [dict(a) for a in annotations or ()]


def of(circuit):
    return [dict(a) for a in _notes.get(circuit, ())]


def problems(annotations, circuit):
    """What is wrong with an ``annotations`` list for this circuit."""
    if annotations is None:
        return []
    if not isinstance(annotations, list):
        return ['annotations: must be a list']
    out = []
    for i, note in enumerate(annotations):
        where = f'annotations[{i}]'
        if not isinstance(note, dict):
            out.append(f'{where}: must be an object')
            continue
        kind = note.get('type')
        if kind not in KINDS:
            out.append(f'{where}: type must be one of {", ".join(KINDS)}')
            continue
        if not isinstance(note.get('label'), str) or not note['label'].strip():
            out.append(f'{where}: label must be a nonempty string')
        allowed = {'voltage': {'type', 'label', 'across', 'positive', 'between'},
                   'current': {'type', 'label', 'through', 'into'},
                   'net': {'type', 'label', 'net'}}[kind]
        if set(note) - allowed:
            out.append(f'{where}: unknown field(s) {sorted(set(note) - allowed)}; a note '
                       'says what to show, never where')
        if circuit is None:
            continue
        if kind == 'net':
            if note.get('net') not in circuit.nets:
                out.append(f'{where}: unknown net {note.get("net")!r}')
            continue
        if kind == 'voltage' and 'between' in note:
            pair = note['between']
            if 'across' in note or 'positive' in note:
                out.append(f'{where}: give either across (a part) or between (two nets), '
                           'not both')
            elif not (isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1]):
                out.append(f'{where}: between must list two different nets, the positive '
                           'one first')
            else:
                for net in pair:
                    if net not in circuit.nets:
                        out.append(f'{where}: unknown net {net!r}')
            continue
        key, port_key = ('across', 'positive') if kind == 'voltage' else ('through', 'into')
        ref = note.get(key)
        if ref not in circuit.components:
            out.append(f'{where}: unknown component {ref!r}')
            continue
        from .electrical import power_ports
        ports = power_ports(circuit.components[ref])
        if len(ports) != 2:
            out.append(f'{where}: {ref} has {len(ports)} power terminals; a {kind} '
                       'note needs a part with two')
        elif note.get(port_key) is not None and note[port_key] not in ports:
            out.append(f'{where}: {ref} has no power terminal {note[port_key]!r}; '
                       f'it has {", ".join(ports)}')
    return out


# ------------------------------------------------------------------ placement
def _box(texts):
    # a sign is a mark, not a word: it needs far less air than a name
    boxes = [text_bbox(t['x'], t['y'], t['text'], t.get('sub'), t['anchor'], t['size'],
                       **({'pad_x': 0.3, 'pad_y': 0.1} if t.get('sign') else {}))
             for t in texts]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _free(placer, box, taken):
    if any(overlaps(box, p.bbox) for p in placer.bodies):
        return False
    if any(overlaps(box, other) for other in list(placer.boxes.values()) + taken):
        return False
    if any(router.seg_penetrates(seg, box) for seg in placer.segments):
        return False
    return not any(overlaps(box, m) for m in placer.markers + placer.junctions)


def _name(label, x, y, anchor, scale):
    style = designator(label.strip())
    return dict(x=x, y=y, text=style.label, sub=style.sub, anchor=anchor,
                size=SIZE * scale, italic=style.italic)


def _sign(text, x, y, anchor, scale):
    return dict(x=x, y=y, text=text, sub=None, anchor=anchor,
                size=SIGN_SIZE * scale, italic=False, sign=True)


def _voltage(schematic, note, scale):
    """Candidate layouts for a voltage note: lists of text operations."""
    from .electrical import power_ports
    part = schematic.placed[note['across']]
    ports = power_ports(schematic.netlist.components[note['across']])
    positive = note.get('positive') or ports[0]
    negative = ports[1] if positive == ports[0] else ports[0]
    p, n = part.port(positive), part.port(negative)
    x0, y0, x1, y1 = part.bbox
    lift = 0.33 * SIGN_SIZE * scale         # baseline below the glyph's middle
    upright = abs(p[1] - n[1]) > abs(p[0] - n[0])
    from .labels import preferred_side
    sides = ('left', 'right') if preferred_side(part) == 'right' else ('right', 'left')
    for step in (1.6, 3.2, 4.8):
        if upright:
            inset = 0.17 * (n[1] - p[1])
            middle = (p[1] + n[1]) / 2
            for x, anchor in [(x1 + step * G / 1.6 * 0.9, 'start') if side == 'right'
                              else (x0 - step * G / 1.6 * 0.9, 'end') for side in sides]:
                yield [_sign('+', x, p[1] + inset + lift, anchor, scale),
                       _name(note['label'], x, middle + 0.33 * SIZE * scale, anchor, scale),
                       _sign('\u2212', x, n[1] - inset + lift, anchor, scale)]
        else:
            inset = 0.17 * (n[0] - p[0])
            middle = (p[0] + n[0]) / 2
            for y in (y1 + step * G / 1.6 * 0.9 + 0.8 * SIZE * scale,
                      y0 - step * G / 1.6 * 0.9):
                yield [_sign('+', p[0] + inset, y, 'middle', scale),
                       _name(note['label'], middle, y, 'middle', scale),
                       _sign('\u2212', n[0] - inset, y, 'middle', scale)]


def _between(schematic, note, scale):
    """Candidate layouts for the voltage between two nodes.

    Two wires that face each other across open space, one of each net: the
    signs stand at the wires, the name half way.  Nearer pairs come first.
    """
    positive, negative = note['between']
    def runs(net, flat):
        out = []
        for pts in schematic.paths.get(net, ()):
            for a, b in router.path_segments(pts):
                if (abs(a[1] - b[1]) < router.TOL) == flat and a != b:
                    out.append((a, b))
        return out
    sign_h = SIGN_SIZE * scale
    need = 2 * (sign_h + 0.9) + 1.3 * SIZE * scale       # two signs and a name
    found = []
    for a, b in runs(positive, True):
        for c, d in runs(negative, True):
            lo = max(min(a[0], b[0]), min(c[0], d[0]))
            hi = min(max(a[0], b[0]), max(c[0], d[0]))
            if hi - lo >= 1.5 * G and abs(a[1] - c[1]) >= need:
                found.append((abs(a[1] - c[1]), 0, lo, hi, a[1], c[1]))
    for a, b in runs(positive, False):
        for c, d in runs(negative, False):
            lo = max(min(a[1], b[1]), min(c[1], d[1]))
            hi = min(max(a[1], b[1]), max(c[1], d[1]))
            width = abs(a[0] - c[0])
            if hi - lo >= 1.5 * G and width >= 3 * sign_h + 1.5 * G:
                found.append((width, 1, lo, hi, a[0], c[0]))
    for _, upright, lo, hi, p, n in sorted(found):
        for fraction in (0.5, 0.3, 0.7, 0.15, 0.85):
            along = lo + (hi - lo) * fraction
            if not upright:                     # flat wires, one above the other
                down = 1 if n > p else -1
                yield [_sign('+', along, p + down * (0.9 + sign_h / 2) + 0.33 * sign_h,
                             'middle', scale),
                       _name(note['label'], along, (p + n) / 2 + 0.33 * SIZE * scale,
                             'middle', scale),
                       _sign('\u2212', along, n - down * (0.9 + sign_h / 2) + 0.33 * sign_h,
                             'middle', scale)]
            else:                               # upright wires, side by side
                right = 1 if n > p else -1
                y = along + 0.33 * SIZE * scale
                yield [_sign('+', p + right * 1.0, y, 'start' if right > 0 else 'end', scale),
                       _name(note['label'], (p + n) / 2, y, 'middle', scale),
                       _sign('\u2212', n - right * 1.0, y, 'end' if right > 0 else 'start',
                             scale)]


def _wire_at(schematic, ref, port):
    """The wire segment that ends on a terminal, as (terminal end, far end)."""
    point = schematic.placed[ref].port(port)
    net = schematic.netlist.net_of(ref, port)
    best = None
    for pts in schematic.paths.get(net, ()):
        for a, b in router.path_segments(pts):
            for end, far in ((a, b), (b, a)):
                if abs(end[0] - point[0]) < router.TOL and abs(end[1] - point[1]) < router.TOL:
                    length = abs(far[0] - end[0]) + abs(far[1] - end[1])
                    if best is None or length > best[0]:
                        best = (length, end, far)
    return best


def _current(schematic, note, scale):
    """Candidate layouts for a current note: (text operations, arrowhead)."""
    from .electrical import power_ports
    ref = note['through']
    ports = power_ports(schematic.netlist.components[ref])
    into = note.get('into') or ports[0]
    out = ports[1] if into == ports[0] else ports[0]
    for port, towards in ((into, True), (out, False)):
        wire = _wire_at(schematic, ref, port)
        if wire is None or wire[0] < HEAD_LENGTH + 0.8 * G:
            continue
        length, end, far = wire
        ux, uy = (far[0] - end[0]) / length, (far[1] - end[1]) / length
        at = min(length / 2, 1.2 * G)
        cx, cy = end[0] + ux * at, end[1] + uy * at
        heading = (-ux, -uy) if towards else (ux, uy)      # into the part, or out of it
        head = (round(cx, 4), round(cy, 4), heading)
        if abs(uy) < 0.5:                                   # a flat wire: name above or below
            for y in (cy - 1.1 * scale - 0.6, cy + 0.6 + 0.85 * SIZE * scale + 0.5):
                yield [_name(note['label'], cx, y, 'middle', scale)], head
        else:
            for x, anchor in ((cx + 1.3, 'start'), (cx - 1.3, 'end')):
                yield [_name(note['label'], x, cy + 0.33 * SIZE * scale, anchor, scale)], head


def _net(schematic, note, scale):
    segments = sorted((seg for pts in schematic.paths.get(note['net'], ())
                       for seg in router.path_segments(pts)),
                      key=lambda s: -(abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1])))
    for a, b in segments:
        for fraction in (0.5, 0.25, 0.75):
            cx, cy = a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction
            if abs(a[1] - b[1]) < router.TOL:
                for y in (cy - 1.1 * scale - 0.6, cy + 0.6 + 0.85 * SIZE * scale + 0.5):
                    yield [_name(note['label'], cx, y, 'middle', scale)]
            else:
                for x, anchor in ((cx + 1.3, 'start'), (cx - 1.3, 'end')):
                    yield [_name(note['label'], x, cy + 0.33 * SIZE * scale, anchor, scale)]


def _leaves_room(placer, part, reserved):
    """Whether the part's designator still finds a place beside these boxes."""
    if not part.label:
        return True
    before = dict(placer.boxes)
    for i, box in enumerate(reserved):
        placer.boxes[f'pending {i}'] = box
    try:
        return placer.place(part) is not None
    finally:
        placer.boxes.clear()
        placer.boxes.update(before)


def place(schematic, placer, annotations):
    """Place every note.

    Returns (text operations, arrowheads, text boxes, arrowhead boxes,
    unplaced).  An arrowhead's box is kept apart: it lies on its wire by
    design and is not a label.
    """
    scale = schematic.text_scale
    texts, heads, boxes, head_boxes, unplaced = [], [], [], [], []
    for index, note in enumerate(annotations):
        kind = note['type']
        apart = kind == 'voltage' and 'between' in note
        if apart:
            options = ((ops, None) for ops in _between(schematic, note, scale))
        elif kind == 'voltage':
            options = ((ops, None) for ops in _voltage(schematic, note, scale))
        elif kind == 'current':
            options = _current(schematic, note, scale)
        else:
            options = ((ops, None) for ops in _net(schematic, note, scale))
        for ops, head in options:
            box = _box(ops)
            if head is not None:
                # the arrowhead sits on its wire; only other things must clear it
                hx, hy, _ = head
                head_box = (hx - HEAD_LENGTH, hy - HEAD_LENGTH, hx + HEAD_LENGTH, hy + HEAD_LENGTH)
                if any(overlaps(head_box, p.bbox) for p in placer.bodies) or \
                        any(overlaps(head_box, b)
                            for b in list(placer.boxes.values()) + boxes + head_boxes) or \
                        any(overlaps(head_box, j) for j in placer.junctions):
                    continue
            # between two nodes the three marks stand apart, with wires
            # allowed to pass between them; beside a part they are one block
            own = [_box([op]) for op in ops] if apart else [box]
            if not all(_free(placer, b, boxes + head_boxes) for b in own):
                continue
            if kind == 'voltage' and not apart and not _leaves_room(placer, schematic.placed[note['across']],
                                                      boxes + head_boxes + [box]):
                continue                # it would crowd out the part's own name
            texts.extend(ops)
            boxes.extend(own)
            if head is not None:
                heads.append(head)
                head_boxes.append(head_box)
            break
        else:
            what = note.get('across') or note.get('through') or note.get('net') or \
                ' and '.join(note.get('between', ()))
            unplaced.append(f'{kind} note {note["label"]!r} on {what}')
    return texts, heads, boxes, head_boxes, unplaced


def head_points(head):
    """The three corners of an arrowhead whose tip leads along its heading."""
    x, y, (ux, uy) = head
    tip = (x + ux * HEAD_LENGTH / 2, y + uy * HEAD_LENGTH / 2)
    back = (x - ux * HEAD_LENGTH / 2, y - uy * HEAD_LENGTH / 2)
    px, py = -uy, ux
    return [tip, (back[0] + px * HEAD_HALF, back[1] + py * HEAD_HALF),
            (back[0] - px * HEAD_HALF, back[1] - py * HEAD_HALF)]
