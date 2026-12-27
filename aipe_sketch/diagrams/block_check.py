"""Read a drawn block diagram back and compare it with its description.

Input is the SVG text that would be written and the checked description.
The arrows are read as geometry, not by their ids: every drawn line piece,
arrowhead and dot is collected, lines that meet end to end or at a dot are
one signal, and a signal's source is the element on whose edge its one tail
lies, its sinks the elements on whose edges its arrowheads end.  A line that
crosses another without a dot is not connected to it.

Checked:

* every signal of the description is drawn with exactly its source and its
  set of sinks (an end in the open is "enters" or "leaves the diagram"), and
  no further signal is drawn
* at every summing point, each entering arrow carries the sign the
  description gives it, read from the sign drawn beside that arrowhead
* no line ends on another line, and no three lines meet, without a dot;
  no line runs along a line of another
  signal, or passes through a block
* every named signal's name stands nearest to its own arrow, and every
  block carries its label
"""
import math

from . import canvas

TOL = 0.02          # mm
SIGN_REACH = 5.0    # mm from an arrowhead to its sign


def _key(p):
    return (round(p[0], 2), round(p[1], 2))


def _on_segment(p, a, b, tol=TOL):
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length < tol:
        return math.hypot(p[0] - a[0], p[1] - a[1]) < tol
    t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length ** 2
    if t < -1e-9 or t > 1 + 1e-9:
        return False
    x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
    return math.hypot(p[0] - x, p[1] - y) < tol


def _distance(p, a, b):
    length2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, (
        (p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length2))
    return math.hypot(p[0] - a[0] - t * (b[0] - a[0]), p[1] - a[1] - t * (b[1] - a[1]))


def read_back(model, svg_text):
    faults = []
    root = canvas.parse(svg_text)
    ids = canvas.by_id(root)
    layer = ids.get('block-diagram')
    if layer is None:
        return ['the drawing has no block diagram layer'], {}
    # -- elements -----------------------------------------------------------
    shapes = {}
    for i, e in enumerate(model['elements']):
        if e['kind'] == 'sum':
            el = ids.get(f'sum-{i}')
            if el is None:
                faults.append(f'summing point {e["name"]!r} is not drawn')
                continue
            shapes[e['name']] = ('sum', float(el.get('cx')), float(el.get('cy')),
                                 float(el.get('r')))
        else:
            el = ids.get(f'block-{i}')
            if el is None:
                faults.append(f'block {e["name"]!r} is not drawn')
                continue
            pts = canvas.points_of(el)
            shapes[e['name']] = ('block', min(p[0] for p in pts), min(p[1] for p in pts),
                                 max(p[0] for p in pts), max(p[1] for p in pts))
            if e['kind'] == 'gain' and len(pts) != 3 or e['kind'] != 'gain' and len(pts) != 4:
                faults.append(f'block {e["name"]!r} is not drawn as a {e["kind"]}')
            text = ids.get(f'block-text-{i}')
            if e['label'] and (text is None or canvas.text_of(text) != canvas.plain(e['label'])):
                faults.append(f'block {e["name"]!r} does not carry its label')
    drawn_shapes = sum(1 for gid in ids if gid.startswith(('block-', 'sum-'))
                       and gid.split('-')[1].isdigit())
    if drawn_shapes != len(model['elements']):
        faults.append(f'{drawn_shapes} elements are drawn for {len(model["elements"])}')

    def element_at(p):
        for name, shape in shapes.items():
            if shape[0] == 'sum':
                if abs(math.hypot(p[0] - shape[1], p[1] - shape[2]) - shape[3]) < TOL:
                    return name
            else:
                _, x0, y0, x1, y1 = shape
                inside = x0 - TOL <= p[0] <= x1 + TOL and y0 - TOL <= p[1] <= y1 + TOL
                edge = min(abs(p[0] - x0), abs(p[0] - x1), abs(p[1] - y0), abs(p[1] - y1)) < TOL
                if inside and edge:
                    return name
        return None

    # -- lines, heads, dots -------------------------------------------------
    segments, heads, dots, signs = [], [], [], []
    for el in layer.iter():
        cls = el.get('class')
        if cls == 'signal':
            pts = canvas.points_of(el)
            segments += list(zip(pts, pts[1:]))
        elif cls == 'head':
            pts = canvas.points_of(el)
            base = ((pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2)
            heads.append((pts[0], base))
            segments.append((base, pts[0]))
        elif cls == 'dot':
            dots.append((float(el.get('cx')), float(el.get('cy'))))
        elif cls == 'sign':
            signs.append((float(el.get('x')), float(el.get('y')), canvas.text_of(el)))
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    degree = {}
    for a, b in segments:
        union(_key(a), _key(b))
        for p in (a, b):
            degree[_key(p)] = degree.get(_key(p), 0) + 1
    for dot in dots:                                  # a dot joins what passes through it
        for a, b in segments:
            if _on_segment(dot, a, b):
                union(_key(dot), _key(a))
        degree[_key(dot)] = degree.get(_key(dot), 0) + 2
    dot_keys = {_key(d) for d in dots}
    for key, count in list(degree.items()):           # so does a point where lines part
        if count >= 3 and key not in dot_keys:
            faults.append(f'lines part at {key} without a dot')
    for a, b in segments:                             # an end on a line needs a dot
        for p in (a, b):
            for c, d in segments:
                if (c, d) == (a, b) or _key(p) in (_key(c), _key(d)):
                    continue
                if _on_segment(p, c, d) and _key(p) not in dot_keys:
                    faults.append(f'a line ends on another line at {_key(p)} without a dot')
    crossings = 0
    for i, (a, b) in enumerate(segments):
        for c, d in segments[i + 1:]:
            if find(_key(a)) == find(_key(c)):
                continue
            hit = _cross(a, b, c, d)
            if hit == 'along':
                faults.append(f'two signals run along each other near {_key(a)}')
            elif hit:
                crossings += 1
    for a, b in segments:
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        for name, shape in shapes.items():
            if shape[0] == 'block' and shape[1] + TOL < mid[0] < shape[3] - TOL \
                    and shape[2] + TOL < mid[1] < shape[4] - TOL:
                faults.append(f'a line passes through block {name!r}')

    # -- signals as drawn ---------------------------------------------------
    tips = {_key(tip): tip for tip, _ in heads}
    nets = {}
    for a, b in segments:
        nets.setdefault(find(_key(a)), dict(tails=[], sinks=[], segments=[]))['segments'] \
            .append((a, b))
    for key, count in degree.items():
        if count != 1:
            continue
        net = nets[find(key)]
        if key in tips:
            to = element_at(tips[key])
            sign = None
            if to is not None and shapes[to][0] == 'sum':
                near = sorted((math.hypot(s[0] - key[0], s[1] - key[1]), s) for s in signs)
                if not near or near[0][0] > SIGN_REACH:
                    faults.append(f'the arrow entering summing point {to!r} at {key} '
                                  'carries no sign')
                else:
                    sign = near[0][1][2]
                    if len(near) > 1 and near[1][0] - near[0][0] < 0.3:
                        faults.append(f'two signs stand equally near the arrow entering '
                                      f'{to!r} at {key}')
            net['sinks'].append((to, sign))
        else:
            net['tails'].append(element_at(key))
    drawn = []
    for net in nets.values():
        if len(net['tails']) != 1:
            faults.append(f'a drawn signal has {len(net["tails"])} beginnings '
                          f'(near {_key(net["segments"][0][0])})')
            continue
        drawn.append((net['tails'][0], frozenset(net['sinks']), net))

    def show(source, sinks):
        ends = ', '.join(sorted((f'{to} ({sign})' if sign else str(to)) if to else
                                'out of the diagram' for to, sign in sinks))
        return f'from {source or "outside"} to {ends}'

    matched, unused = {}, list(drawn)
    for i, s in enumerate(model['signals']):
        want = (s['source'], frozenset((k['to'], k['sign']) for k in s['sinks']))
        hit = next((d for d in unused if (d[0], d[1]) == want), None)
        if hit is None:
            near = next((d for d in unused if d[0] == want[0] and want[0] is not None), None)
            faults.append(f'{s["where"]}: described {show(*want)}; drawn '
                          + (show(near[0], near[1]) if near else 'not at all'))
            if near:
                unused.remove(near)
        else:
            unused.remove(hit)
            matched[i] = hit[2]
    for source, sinks, _ in unused:
        faults.append(f'a signal is drawn {show(source, sinks)} that the description '
                      'does not have')
    named = 0
    for i, s in enumerate(model['signals']):
        if not s['label'] or i not in matched:
            continue
        text = ids.get(f'signal-name-{i}')
        if text is None or canvas.text_of(text) != canvas.plain(s['label']):
            faults.append(f'{s["where"]} does not carry its name')
            continue
        at = (float(text.get('x')), float(text.get('y')) - 1.0)
        own = min(_distance(at, a, b) for a, b in matched[i]['segments'])
        other = min((_distance(at, a, b) for net in nets.values() if net is not matched[i]
                     for a, b in net['segments']), default=1e9)
        if own > other + TOL:
            faults.append(f'the name of {s["where"]} stands nearer to another arrow')
        else:
            named += 1
    checked = {'signals': len(matched), 'arrowheads': len(heads),
               'signs': sum(1 for d in drawn for _, sign in d[1] if sign),
               'names_on_their_arrow': named, 'crossings': crossings, 'tolerance_mm': TOL}
    return sorted(set(faults)), checked


def _cross(a, b, c, d):
    """False, True (the two cross at one point) or 'along' (they overlap)."""
    def flat(p, q):
        return abs(p[1] - q[1]) < TOL
    if flat(a, b) == flat(c, d):
        if flat(a, b) and abs(a[1] - c[1]) < TOL:
            lo, hi = max(min(a[0], b[0]), min(c[0], d[0])), min(max(a[0], b[0]), max(c[0], d[0]))
            return 'along' if hi - lo > TOL else False
        if not flat(a, b) and abs(a[0] - c[0]) < TOL:
            lo, hi = max(min(a[1], b[1]), min(c[1], d[1])), min(max(a[1], b[1]), max(c[1], d[1]))
            return 'along' if hi - lo > TOL else False
        return False
    h, v = ((a, b), (c, d)) if flat(a, b) else ((c, d), (a, b))
    x, y = v[0][0], h[0][1]
    return (min(h[0][0], h[1][0]) - TOL < x < max(h[0][0], h[1][0]) + TOL and
            min(v[0][1], v[1][1]) - TOL < y < max(v[0][1], v[1][1]) + TOL)
