"""Read a drawn single-line diagram back and compare it with its description.

Input is the SVG text that would be written and the checked description.
Connectivity is read as geometry: the busbars, the plain lines and the
terminals of the symbols (the outer end of each lead a symbol draws).  A
busbar is one node however long it is.  A line joins what its two ends
touch: a busbar, a terminal or the end of another line.  Lines that cross
are not joined.

Checked:

* with every busbar as one node, the nodes of the drawing are exactly those
  of the description: the same terminals on each busbar, the same pairs of
  terminals joined between two symbols of a branch, and nothing else
* every breaker and disconnector shows the state the description gives it
  (a breaker filled when closed and hollow when open, a disconnector's
  blade across its gap or swung aside); the connectivity is that of the
  drawn conductors whatever the state
* every element and device is drawn once, and its ends are the right way
  round (the first end of a transformer or a converter towards its first
  bus, a device's first end towards its bus)
* no line ends in the open, ends on another line, crosses or lies on a
  busbar, or passes through a symbol; no line joins two busbars directly
* every label stands nearest the symbol or busbar it names
"""
import math

from . import canvas
from .single_line import connectivity

TOL = 0.02          # mm


def _key(p):
    return (round(p[0], 2), round(p[1], 2))


def _on(p, a, b, tol=TOL):
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length < tol:
        return math.hypot(p[0] - a[0], p[1] - a[1]) < tol
    t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length ** 2
    if t < -tol / length or t > 1 + tol / length:       # the very end of a bar counts
        return False
    return math.hypot(p[0] - a[0] - t * (b[0] - a[0]), p[1] - a[1] - t * (b[1] - a[1])) < tol


def _inner(p, a, b):
    return _on(p, a, b) and _key(p) not in (_key(a), _key(b))


def _meet(a, b, c, d):
    """Whether two right-angled pieces meet: False, 'cross' or 'along'."""
    flat_ab, flat_cd = abs(a[1] - b[1]) < TOL, abs(c[1] - d[1]) < TOL
    if flat_ab == flat_cd:
        same = abs(a[1] - c[1]) < TOL if flat_ab else abs(a[0] - c[0]) < TOL
        k = 0 if flat_ab else 1
        lo = max(min(a[k], b[k]), min(c[k], d[k]))
        hi = min(max(a[k], b[k]), max(c[k], d[k]))
        return 'along' if same and hi - lo > TOL else False
    h, v = ((a, b), (c, d)) if flat_ab else ((c, d), (a, b))
    x, y = v[0][0], h[0][1]
    inside = (min(h[0][0], h[1][0]) - TOL <= x <= max(h[0][0], h[1][0]) + TOL and
              min(v[0][1], v[1][1]) - TOL <= y <= max(v[0][1], v[1][1]) + TOL)
    return 'cross' if inside else False


def read_back(model, svg_text):
    faults = []
    root = canvas.parse(svg_text)
    ids = canvas.by_id(root)
    layer = ids.get('single-line-diagram')
    if layer is None:
        return ['the drawing has no single-line diagram layer'], {}
    # -- what is drawn --------------------------------------------------------
    bars = {}
    for i, bus in enumerate(model['buses']):
        el = ids.get(f'bus-{i}')
        if el is None or el.get('class') != 'bus':
            faults.append(f'{bus["where"]} is not drawn')
            continue
        bars[bus['name']] = tuple(canvas.points_of(el)[:2])
    terminals, boxes = {}, {}
    wanted = [('element', i, e) for i, e in enumerate(model['elements'])] + \
             [('device', i, d) for i, d in enumerate(model['devices'])]
    for kind, i, entry in wanted:
        group = ids.get(f'{kind}-{i}')
        if group is None:
            faults.append(f'{entry["where"]} is not drawn')
            continue
        leads = [canvas.points_of(el) for el in canvas.children(group, 'path')
                 if el.get('class') == 'lead']
        ends = 2 if kind == 'device' or len(entry['buses']) == 2 else 1
        if len(leads) != ends:
            faults.append(f'{entry["where"]} is drawn with {len(leads)} ends, not {ends}')
            continue
        for k, lead in enumerate(leads):
            terminals[(kind, i, k)] = lead[0]
        if kind == 'device' and entry.get('state'):          # the state, from the symbol
            if entry['kind'] == 'breaker':
                contact = [el for el in canvas.children(group, 'path')
                           if el.get('class') == 'contact']
                seen = None if len(contact) != 1 else \
                    'open' if 'fill:none' in contact[0].get('style', '') else 'closed'
            else:
                blade = [canvas.points_of(el) for el in canvas.children(group, 'path')
                         if el.get('class') == 'blade']
                gap = sorted(leads, key=lambda lead: lead[0][1])
                seen = None
                if len(blade) == 1:
                    ends = {_key(blade[0][0]), _key(blade[0][1])}
                    inner = {_key(lead[1]) for lead in gap}
                    seen = 'closed' if ends == inner else 'open'
            if seen != entry['state']:
                faults.append(f'{entry["where"]} is described {entry["state"]} and drawn '
                              f'{seen or "without a state"}')
        xs, ys = [], []
        for el in group.iter():
            if el.tag == canvas.NS + 'path':
                pts = canvas.points_of(el)
                xs += [p[0] for p in pts]
                ys += [p[1] for p in pts]
            elif el.tag == canvas.NS + 'circle':
                cx, cy, r = (float(el.get(a)) for a in ('cx', 'cy', 'r'))
                xs += [cx - r, cx + r]
                ys += [cy - r, cy + r]
        boxes[(kind, i)] = (min(xs), min(ys), max(xs), max(ys))
    groups_drawn = sum(1 for gid, el in ids.items() if el.get('class') == 'symbol')
    if groups_drawn != len(wanted):
        faults.append(f'{groups_drawn} symbols are drawn for {len(wanted)} elements and devices')
    bus_paths = sum(1 for el in layer.iter() if el.get('class') == 'bus')
    if bus_paths != len(model['buses']):
        faults.append(f'{bus_paths} busbars are drawn for {len(model["buses"])}')
    wires = [canvas.points_of(el) for el in layer.iter() if el.get('class') == 'wire']
    pieces = [(w, a, b) for w, pts in enumerate(wires) for a, b in zip(pts, pts[1:])]

    # -- nodes ----------------------------------------------------------------
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    for name in bars:
        find(('bus', name))
    for t in terminals:
        find(t)
    spots = {}                                      # where line ends and terminals lie
    for t, p in terminals.items():
        spots.setdefault(_key(p), []).append(t)
    for w, pts in enumerate(wires):
        find(('wire', w))
        for p in (pts[0], pts[-1]):
            spots.setdefault(_key(p), []).append(('wire', w))
    for key, things in spots.items():
        for other in things[1:]:
            union(things[0], other)
        on_bar = [name for name, (a, b) in bars.items() if _on(key, a, b)]
        for name in on_bar:
            union(things[0], ('bus', name))
        lines_here = [t for t in things if t[0] == 'wire']
        if len(things) == 1 and things[0][0] == 'wire' and not on_bar:
            faults.append(f'a line ends in the open at {key}')
        if len(lines_here) > 2 and not on_bar:
            faults.append(f'more than two lines meet at {key}')
        for w, a, b in pieces:                       # no end on the run of a line
            if _inner(key, a, b):
                faults.append(f'a line or a terminal ends on another line at {key}')
    crossings = 0
    for i, (w, a, b) in enumerate(pieces):
        for name, (c, d) in bars.items():
            hit = _meet(a, b, c, d)
            if hit == 'along':
                faults.append(f'a line lies on busbar {name!r}')
            elif hit == 'cross':
                ends_here = any(_on(p, c, d) for p in (wires[w][0], wires[w][-1])
                                if _key(p) in (_key(a), _key(b)))
                if not ends_here:
                    faults.append(f'a line crosses busbar {name!r} without ending on it')
        for w2, c, d in pieces[i + 1:]:
            if w2 == w:
                continue
            hit = _meet(a, b, c, d)
            shared = {_key(a), _key(b)} & {_key(c), _key(d)}
            if hit == 'along':
                faults.append(f'two lines run along each other near {_key(a)}')
            elif hit == 'cross' and not shared:
                crossings += 1
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        for (kind, k), (x0, y0, x1, y1) in boxes.items():
            if x0 + TOL < mid[0] < x1 - TOL and y0 + TOL < mid[1] < y1 - TOL \
                    and (x1 - x0) > 0.5:
                entry = model['elements' if kind == 'element' else 'devices'][k]
                faults.append(f'a line passes through {entry["where"]}')

    # -- compare ----------------------------------------------------------------
    members = {}
    for thing in list(parent):
        members.setdefault(find(thing), []).append(thing)
    drawn = set()
    for things in members.values():
        buses = [t[1] for t in things if t[0] == 'bus']
        ends = frozenset(t for t in things if t[0] in ('element', 'device'))
        if len(buses) > 1:
            faults.append(f'busbars {" and ".join(sorted(buses))} are joined by a plain line')
            continue
        if ends or buses:
            drawn.add((ends, buses[0] if buses else None))
    wanted_nodes = connectivity(model)

    def name(t):
        entry = model['elements' if t[0] == 'element' else 'devices'][t[1]]
        if t[0] == 'element':
            return entry['name'] if len(entry['buses']) == 1 else \
                f'{entry["name"]} (its end towards {entry["buses"][t[2]]})'
        return f'{entry["name"]} ({"bus" if t[2] == 0 else "element"} side)'

    def show(ends):
        return ', '.join(sorted(name(t) for t in ends)) or 'nothing'

    drawn_by_bus = {bus: ends for ends, bus in drawn if bus}
    for ends, bus in sorted(wanted_nodes - drawn, key=lambda g: str(g[1])):
        if bus:
            faults.append(f'busbar {bus!r}: described with {show(ends)} on it; drawn with '
                          f'{show(drawn_by_bus.get(bus, frozenset()))}')
        else:
            faults.append(f'{show(ends)}: described as joined; not drawn so')
    for ends, bus in drawn - wanted_nodes:
        if not bus:
            faults.append(f'{show(ends)}: drawn as joined'
                          + ('' if len(ends) > 1 else ' to nothing')
                          + '; the description does not say so')

    # -- labels ------------------------------------------------------------------
    texts = [(float(el.get('x')), float(el.get('y')), canvas.text_of(el))
             for gid, el in ids.items() if gid.startswith('label-')]
    labelled = 0
    for kind, i, entry in wanted:
        box = boxes.get((kind, i))
        for text in (entry['label'], entry['note']):
            if not text or box is None:
                continue
            found = [t for t in texts if t[2] == canvas.plain(text)]
            centre = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)

            def nearest(t):
                return min(boxes, key=lambda k: math.hypot(
                    t[0] - (boxes[k][0] + boxes[k][2]) / 2, t[1] - (boxes[k][1] + boxes[k][3]) / 2))
            if not any(nearest(t) == (kind, i) for t in found):
                faults.append(f'{entry["where"]} does not carry its label {text!r}')
            else:
                labelled += 1
    for bus in model['buses']:
        for text in (bus['label'], bus['note']):
            if text and not any(t[2] == canvas.plain(text) for t in texts):
                faults.append(f'{bus["where"]} does not carry its label {text!r}')
    checked = {'busbars': len(bars), 'terminals': len(terminals), 'lines': len(wires),
               'nodes': len(drawn), 'crossings': crossings, 'labels_on_their_symbol': labelled,
               'tolerance_mm': TOL}
    return sorted(set(faults)), checked
