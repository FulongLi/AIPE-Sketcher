"""Phasor diagrams: complex numbers as arrows, placed by the engine.

A description gives each phasor's complex value and the scale it belongs to
(the voltages, the currents), says which sums close, and which angles and
which reference axis to mark.  It never says where anything goes.  The
engine finds the scales and the origin, places every name, and writes the
drawing only when ``phasor_check.read_back`` finds every drawn tip at its
value and every chain closed.

The placement of names and arcs is adapted from the phasor kit of AIPE
Academy (MIT, same owner); see THIRD_PARTY_NOTICES.md.
"""
import cmath
import json
import math
import os

from . import Refused
from .canvas import (Canvas, INK, PAGE, SMALL_SIZE, THICK, THIN, label_size, plain)
from ..labels import LABEL_SIZE

WIDTH = 100.0                # mm; a drawing is this wide whatever it holds
MAX_HEIGHT = 110.0
# longest arrow of each further scale against the first's: every scale its
# own share, so arrows of different scales in phase do not end together
SHARES = (1.0, 0.6, 0.42, 0.3)
MIN_ARROW = 4.0              # mm: shorter than this an arrow cannot be seen
HEAD, HEAD_HALF = 2.2, 0.75
GAPS = (1.3, 2.6, 4.3)
TOL = 1e-9
LIMITATIONS = [
    'The read-back proves that every drawn arrow has the value given in the '
    'description at the stated scale, and that every chain said to close does; '
    'it does not establish that the values are right.',
    'Lengths of different scales are not comparable; each scale is stated in the report.',
]
FIELDS = {'version', 'diagram', 'name', 'phasors', 'closes', 'angles', 'axis'}


# ------------------------------------------------------------------ checking
def _complex(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return complex(value, 0.0)
    if isinstance(value, list) and len(value) == 2 and \
            all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
        return complex(*value)
    if isinstance(value, dict):
        keys = set(value)
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value.values()):
            return None
        if keys == {'re', 'im'}:
            return complex(value['re'], value['im'])
        if keys == {'mag', 'deg'}:
            return cmath.rect(value['mag'], math.radians(value['deg']))
        if keys == {'mag', 'rad'}:
            return cmath.rect(value['mag'], value['rad'])
    return None


def check(document):
    """(model, problems).  The model is None when there is any problem."""
    problems = []
    if document.get('version') != 1:
        problems.append('version: must be 1')
    extra = set(document) - FIELDS
    if extra:
        problems.append(f'unknown field(s) {sorted(extra)}; a description says what to '
                        'show, never where')
    rows = document.get('phasors')
    if not isinstance(rows, list) or not rows:
        return None, problems + ['phasors: must be a nonempty list']
    phasors, index = [], {}
    for i, row in enumerate(rows):
        where = f'phasors[{i}]'
        if not isinstance(row, dict):
            problems.append(f'{where}: must be an object')
            continue
        name = row.get('name')
        if not isinstance(name, str) or not name.strip():
            problems.append(f'{where}: name must be a nonempty string')
            continue
        where = f'phasor {name!r}'
        if name in index:
            problems.append(f'{where}: the name is used twice')
            continue
        if set(row) - {'name', 'label', 'value', 'scale', 'on'}:
            problems.append(f'{where}: unknown field(s) '
                            f'{sorted(set(row) - {"name", "label", "value", "scale", "on"})}')
        value = _complex(row.get('value'))
        if value is None or not (math.isfinite(value.real) and math.isfinite(value.imag)):
            problems.append(f'{where}: value must be a number, [re, im], '
                            '{"re", "im"}, {"mag", "deg"} or {"mag", "rad"}')
            continue
        if abs(value) == 0.0:
            problems.append(f'{where}: is zero and has no direction')
            continue
        scale = row.get('scale', 'voltage')
        if not isinstance(scale, str) or not scale:
            problems.append(f'{where}: scale must be a word such as "voltage" or "current"')
            continue
        label = row.get('label', name)
        if label is not None and not isinstance(label, str):
            problems.append(f'{where}: label must be a string, or null for no name')
            continue
        index[name] = len(phasors)
        phasors.append(dict(name=name, label=label or None, value=value, scale=scale,
                            on=row.get('on'), where=where))
    if problems:
        return None, problems

    # chains said to close put their members tip to tail
    closes = []
    for i, row in enumerate(document.get('closes') or ()):
        where = f'closes[{i}]'
        if not (isinstance(row, dict) and isinstance(row.get('sum'), list)
                and len(row['sum']) >= 2 and isinstance(row.get('equals'), str)
                and set(row) == {'sum', 'equals'}):
            problems.append(f'{where}: must be {{"sum": [two or more names], "equals": name}}')
            continue
        names = row['sum'] + [row['equals']]
        unknown = [n for n in names if n not in index]
        if unknown or len(set(names)) != len(names):
            problems.append(f'{where}: unknown or repeated phasor(s) '
                            f'{unknown or sorted(n for n in names if names.count(n) > 1)}')
            continue
        members = [phasors[index[n]] for n in row['sum']]
        result = phasors[index[row['equals']]]
        if len({p['scale'] for p in members + [result]}) != 1:
            problems.append(f'{where}: the phasors of a sum are of one scale')
            continue
        total = sum(p['value'] for p in members)
        size = max(abs(p['value']) for p in members + [result])
        if abs(total - result['value']) > 1e-6 * size:
            problems.append(
                f'{where}: {" + ".join(row["sum"])} is said to equal {row["equals"]} but '
                f'differs from it by {abs(total - result["value"]):.6g} '
                f'({_show(total)} against {_show(result["value"])})')
            continue
        for previous, member in zip(members, members[1:]):
            if member['on'] not in (None, previous['name']):
                problems.append(f'{where}: {member["name"]} is given on {member["on"]!r} but '
                                f'follows {previous["name"]} in this sum')
            member['on'] = previous['name']
        if (members[0]['on'] or None) != (result['on'] or None):
            problems.append(f'{where}: {row["sum"][0]} and {row["equals"]} must start at '
                            'one point for the sum to close on it')
        closes.append(dict(sum=list(row['sum']), equals=row['equals']))

    for p in phasors:
        if p['on'] is not None and p['on'] not in index:
            problems.append(f'{p["where"]}: stands on {p["on"]!r}, which is not a phasor')
        elif p['on'] is not None and phasors[index[p['on']]]['scale'] != p['scale']:
            problems.append(f'{p["where"]}: stands on the tip of {p["on"]!r}, which is of '
                            f'another scale ({phasors[index[p["on"]]]["scale"]!r}, not '
                            f'{p["scale"]!r})')
    if problems:
        return None, problems
    for p in phasors:                        # tails, and no phasor standing on itself
        seen, at, tail = set(), p, 0j
        while at['on'] is not None:
            if at['name'] in seen:
                problems.append(f'{p["where"]}: stands, through {at["on"]!r}, on itself')
                break
            seen.add(at['name'])
            at = phasors[index[at['on']]]
            tail += at['value']
        p['tail'], p['tip'] = tail, tail + p['value']

    angles = []
    for i, row in enumerate(document.get('angles') or ()):
        where = f'angles[{i}]'
        if not (isinstance(row, dict) and set(row) <= {'from', 'to', 'label'}
                and row.get('from') in index and row.get('to') in index
                and row.get('from') != row.get('to')):
            problems.append(f'{where}: must be {{"from": name, "to": name, "label": text}} '
                            'with two different phasors')
            continue
        first, second = phasors[index[row['from']]], phasors[index[row['to']]]
        if problems:
            continue
        same_point = abs(first['tail']) < TOL and abs(second['tail']) < TOL or (
            first['scale'] == second['scale'] and abs(first['tail'] - second['tail']) < TOL)
        if not same_point:
            problems.append(f'{where}: the angle between {row["from"]} and {row["to"]} cannot '
                            'be marked: the two phasors do not start at one point')
            continue
        label = row.get('label')
        if label is not None and not isinstance(label, str):
            problems.append(f'{where}: label must be a string')
            continue
        angles.append({'from': row['from'], 'to': row['to'],
                       'label': label or None})

    axis = document.get('axis', False)
    if axis not in (True, False, None) and not (
            isinstance(axis, dict) and set(axis) <= {'label'}
            and isinstance(axis.get('label', ''), str)):
        problems.append('axis: must be true, false or {"label": text}')
    if problems:
        return None, problems
    scales = []
    for p in phasors:
        if p['scale'] not in scales:
            scales.append(p['scale'])
    model = dict(name=document.get('name') or 'Phasor diagram', phasors=phasors,
                 index=index, closes=closes, angles=angles, scales=scales,
                 axis=None if not axis else {'label': axis.get('label') if isinstance(axis, dict)
                                             else None})
    return model, []


def _show(z):
    return f'{z.real:.6g}{z.imag:+.6g}j'


def canonical(model):
    """The description in one form, for its hash."""
    return {'diagram': 'phasor',
            'phasors': [{'name': p['name'], 'label': p['label'], 'scale': p['scale'],
                         'on': p['on'], 'value': [p['value'].real, p['value'].imag]}
                        for p in model['phasors']],
            'closes': model['closes'], 'angles': model['angles'], 'axis': model['axis']}


# -------------------------------------------------------------------- layout
def _meets(a, b, box):
    """Whether the line from a to b touches the box."""
    t0, t1, dx, dy = 0.0, 1.0, b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]),
                 (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        elif p < 0:
            t0 = max(t0, q / p)
        else:
            t1 = min(t1, q / p)
    return t0 <= t1


class Layout:
    """Where everything goes: scales, origin, arrows, arcs and names."""

    def __init__(self, model, text_scale=1.0, width=WIDTH):
        self.model, self.width = model, width
        self.size = LABEL_SIZE * text_scale
        self.small = SMALL_SIZE * text_scale
        self._fit()
        self.lines, self.placed = [], []
        self.arrows = {}
        for p in model['phasors']:
            tail, tip = self.at(p, p['tail']), self.at(p, p['tip'])
            if math.hypot(tip[0] - tail[0], tip[1] - tail[1]) < MIN_ARROW:
                raise Refused(
                    f'phasor {p["name"]!r} is too short to be seen beside the longest of '
                    f'the scale {p["scale"]!r}; give it a scale of its own or draw it in a '
                    'second diagram')
            self.arrows[p['name']] = (tail, tip)
            self.lines.append((f'the arrow of {p["name"]!r}', tail, tip))
        self._refuse_arrows_on_one_line()
        self.ends = [pt for pair in self.arrows.values() for pt in pair]
        self.axis = None
        if model['axis'] is not None:
            start = (min([self.origin[0] - 3.5] + [p[0] for p in self.ends]), self.origin[1])
            end = (self.width - 1.0, self.origin[1])
            self.axis = (start, end)
            self.lines.append(('the reference axis', start, end))
        self.arcs = self._arcs()
        self.names = {}
        for p in model['phasors']:
            if p['label']:
                box = self._place_name(p)
                self.names[p['name']] = box
                self.placed.append((box, f'the name of {p["name"]!r}'))
        for arc in self.arcs:
            if arc['label']:
                arc['box'] = self._place_angle(arc)
                self.placed.append((arc['box'], f'the name of the {arc["name"]}'))
        self.axis_name = None
        if self.axis and model['axis']['label']:
            label = model['axis']['label']
            w = label_size(label, self.small)[0]
            high = self.small * 1.1
            for top in (self.origin[1] + 1.0, self.origin[1] - 1.0 - high):
                box = (self.width - w - 1.5, top, self.width - 0.5, top + high)
                reason = self._blocked(box)
                if reason is None:
                    break
            else:
                raise Refused(f'the name of the reference axis would lie on {reason}; '
                              'leave it out or shorten it')
            self.axis_name = box

    def _refuse_arrows_on_one_line(self):
        """Two arrows along one line that end together cannot be told apart."""
        names = list(self.arrows)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                (at, ah), (bt, bh) = self.arrows[a], self.arrows[b]
                length = math.hypot(ah[0] - at[0], ah[1] - at[1])
                ux, uy = (ah[0] - at[0]) / length, (ah[1] - at[1]) / length
                def across(p):
                    return abs((p[0] - at[0]) * uy - (p[1] - at[1]) * ux)
                def along(p):
                    return (p[0] - at[0]) * ux + (p[1] - at[1]) * uy
                if across(bt) > 0.35 or across(bh) > 0.35 or along(bh) <= along(bt):
                    continue                      # not on one line, or pointing back
                overlap = min(length, along(bh)) - max(0.0, along(bt))
                if overlap > 1.0 and math.hypot(ah[0] - bh[0], ah[1] - bh[1]) < 3.0:
                    raise Refused(
                        f'phasors {a!r} and {b!r} are in phase and would be drawn on one '
                        'line with their tips together, so one would hide the other; a '
                        'phasor diagram cannot show them apart')

    def _fit(self):
        model = self.model
        reach = {}
        for p in model['phasors']:
            reach[p['scale']] = max(reach.get(p['scale'], 0.0), abs(p['value']))
        order = model['scales']
        weight = {s: SHARES[min(order.index(s), len(SHARES) - 1)] / r
                  for s, r in reach.items()}
        spots = [0j] + [weight[p['scale']] * z for p in model['phasors']
                        for z in (p['tail'], p['tip'])]
        left, right = -min(z.real for z in spots), max(z.real for z in spots)
        up, down = max(z.imag for z in spots), -min(z.imag for z in spots)
        widest = max([label_size(p['label'], self.size)[0] for p in model['phasors']
                      if p['label']], default=0.0)
        pad_x = min(widest + 2.6, self.width / 5)
        pad_y = self.size * 1.2 + 2.6
        factor = (self.width - 2 * pad_x) / max(left + right, 1e-9)
        if (up + down) * factor > MAX_HEIGHT - 2 * pad_y:
            factor = (MAX_HEIGHT - 2 * pad_y) / (up + down)
        self.height = max((up + down) * factor + 2 * pad_y, 2 * pad_y + 14.0)
        self.scales = {s: factor * w for s, w in weight.items()}
        self.origin = (self.width / 2 + factor * (left - right) / 2,
                       self.height / 2 + factor * (up - down) / 2)

    def at(self, phasor, z):
        k = self.scales[phasor['scale']]
        return (self.origin[0] + k * z.real, self.origin[1] - k * z.imag)

    def _blocked(self, box):
        if box[0] < 0.3 or box[2] > self.width - 0.3 or box[1] < 0.3 or box[3] > self.height - 0.3:
            return 'the edge of the drawing'
        for name, a, b in self.lines:
            if _meets(a, b, box):
                return name
        for other, name in self.placed:
            if box[0] < other[2] and other[0] < box[2] and box[1] < other[3] and other[1] < box[3]:
                return name
        return None

    @staticmethod
    def _name_box(label, size, base, direction, gap):
        half_w, half_h = label_size(label, size)[0] / 2 + 0.6, size * 0.55
        # a subscript hangs below the line; the box holds it
        below = half_h + (0.3 * size if '_' in label else 0.0)
        reach = min(half_w / max(abs(direction[0]), 1e-9),
                    (below if direction[1] < 0 else half_h) / max(abs(direction[1]), 1e-9))
        cx = base[0] + direction[0] * (gap + reach)
        cy = base[1] + direction[1] * (gap + reach)
        return (cx - half_w, cy - half_h, cx + half_w, cy + below)

    def _place_name(self, phasor):
        tail, tip = self.arrows[phasor['name']]
        length = math.hypot(tip[0] - tail[0], tip[1] - tail[1])
        along = ((tip[0] - tail[0]) / length, (tip[1] - tail[1]) / length)
        side = (-along[1], along[0])
        middle = (sum(p[0] for p in self.ends) / len(self.ends),
                  sum(p[1] for p in self.ends) / len(self.ends))
        if (tip[0] - middle[0]) * side[0] + (tip[1] - middle[1]) * side[1] < 0:
            side = (-side[0], -side[1])                 # the outer side of the arrow first
        other = (-side[0], -side[1])

        def point(part):
            return (tail[0] + (tip[0] - tail[0]) * part, tail[1] + (tip[1] - tail[1]) * part)

        def slant(way):
            return ((along[0] + way[0]) / math.sqrt(2.0), (along[1] + way[1]) / math.sqrt(2.0))

        at_tip = [(tip, along), (tip, slant(side)), (tip, slant(other)),
                  (point(0.85), side), (point(0.85), other)]
        beside = [(point(0.5), side), (point(0.5), other), (point(0.7), side),
                  (point(0.7), other), (point(0.3), side), (point(0.3), other)]
        order = beside + at_tip if phasor['on'] is not None else at_tip + beside
        first = None
        for gap in GAPS:
            for base, direction in order:
                box = self._name_box(phasor['label'], self.size, base, direction, gap)
                reason = self._blocked(box)
                first = first or reason
                if reason is None:
                    return box
        raise Refused(f'no free place for the name of phasor {phasor["name"]!r}: it would lie '
                      f'on {first}; shorten the name, or draw fewer phasors in one diagram')

    def _arcs(self):
        out, count = [], {}
        index, phasors = self.model['index'], self.model['phasors']
        for mark in self.model['angles']:
            first, second = phasors[index[mark['from']]], phasors[index[mark['to']]]
            name = f'angle between {first["name"]!r} and {second["name"]!r}'
            centre = self.arrows[first['name']][0]
            lengths = {p['name']: abs(p['value']) * self.scales[p['scale']]
                       for p in (first, second)}
            shorter = min(lengths.values())
            key = (round(centre[0], 3), round(centre[1], 3))
            rank = count.get(key, 0)
            count[key] = rank + 1
            radius = max(7.0, 0.34 * shorter) + rank * 4.5
            if radius > shorter - 3.0:
                raise Refused(f'the {name} cannot be marked: '
                              f'{min(lengths, key=lengths.get)!r} is too short to hold its arc')
            start = cmath.phase(first['value'])
            turn = (cmath.phase(second['value']) - start + math.pi) % (2 * math.pi) - math.pi
            steps = max(int(abs(turn) / math.radians(3.0)), 2)
            points = [(centre[0] + radius * math.cos(start + turn * k / steps),
                       centre[1] - radius * math.sin(start + turn * k / steps))
                      for k in range(steps + 1)]
            self.lines += [(f'the arc of the {name}', a, b) for a, b in zip(points, points[1:])]
            out.append(dict(mark, name=name, centre=centre, radius=radius, start=start,
                            turn=turn, points=points, box=None))
        return out

    def _place_angle(self, arc):
        first = None
        for part in (0.5, 0.35, 0.65):
            way = arc['start'] + arc['turn'] * part
            out = (math.cos(way), -math.sin(way))
            for reach, inward in ((1.0, False), (3.0, False), (5.3, False), (8.0, False),
                                  (-1.0, True)):
                base = (arc['centre'][0] + out[0] * (arc['radius'] + reach),
                        arc['centre'][1] + out[1] * (arc['radius'] + reach))
                box = self._name_box(arc['label'], self.small, base,
                                     (-out[0], -out[1]) if inward else out, 0.0)
                reason = self._blocked(box)
                first = first or reason
                if reason is None:
                    return box
        raise Refused(f'no free place for the name of the {arc["name"]}: beside its arc it '
                      f'would lie on {first}; mark the angle between longer phasors')

    # -- what the drawing states about itself --------------------------------
    def statement(self):
        return {'origin_mm': [round(self.origin[0], 4), round(self.origin[1], 4)],
                'mm_per_unit': {s: round(k, 9) for s, k in self.scales.items()},
                'plane': 'real part to the right, imaginary part upwards'}


# ------------------------------------------------------------------- drawing
def draw(layout, style='default'):
    """The SVG text of a laid-out diagram."""
    model = layout.model
    canvas = Canvas(layout.width, layout.height, model['name'], layer_id='phasor-diagram')
    canvas.state(json.dumps(layout.statement(), sort_keys=True))
    if layout.axis:
        canvas.path(layout.axis, THIN, gid='axis')
    for i, arc in enumerate(layout.arcs):
        canvas.path(arc['points'], THIN, gid=f'angle-{i}')
    for i, p in enumerate(model['phasors']):
        tail, tip = layout.arrows[p['name']]
        length = math.hypot(tip[0] - tail[0], tip[1] - tail[1])
        ux, uy = (tip[0] - tail[0]) / length, (tip[1] - tail[1]) / length
        base = (tip[0] - ux * HEAD, tip[1] - uy * HEAD)
        series = model['scales'].index(p['scale'])
        group = canvas.group(f'phasor-{i}')
        canvas.path([tail, base], THICK, parent=group, cls='shaft', series=series)
        # the first scale has filled heads, every further one open heads: the
        # scales stay apart without colour
        canvas.path([tip, (base[0] - uy * HEAD_HALF, base[1] + ux * HEAD_HALF),
                     (base[0] + uy * HEAD_HALF, base[1] - ux * HEAD_HALF)],
                    0.3, parent=group, cls='head', closed=True,
                    fill=INK if series == 0 else PAGE, series=series)
    for i, p in enumerate(model['phasors']):
        box = layout.names.get(p['name'])
        if box:
            canvas.text((box[0] + box[2]) / 2, box[1] + layout.size * 0.9,
                        p['label'], layout.size, gid=f'name-{i}')
    for i, arc in enumerate(layout.arcs):
        if arc['box']:
            box = arc['box']
            canvas.text((box[0] + box[2]) / 2, box[1] + layout.small * 0.9,
                        arc['label'], layout.small, gid=f'angle-name-{i}')
    if layout.axis_name:
        box = layout.axis_name
        canvas.text(box[2], box[3] - layout.small * 0.25, model['axis']['label'],
                    layout.small, anchor='end', italic=False, gid='axis-name')
    return canvas.to_string(style)


# -------------------------------------------------------------------- render
def render(model, out_dir, stem, width_px=None, style='default', force_layout=False, **_):
    from . import phasor_check, report as reports
    report, svg_path = reports.start('phasor', model['name'], canonical(model), out_dir, stem,
                                     counts={'phasors': len(model['phasors']),
                                             'scales': len(model['scales'])})
    text_scale, narrow = 1.0, None
    if width_px:
        px = width_px / WIDTH
        text_scale = max(1.0, 9.0 / (SMALL_SIZE * px))
        narrow = {'width_px': width_px, 'text_scale': round(text_scale, 3),
                  'text_px': round(SMALL_SIZE * text_scale * px, 1),
                  'arrow_px': round(MIN_ARROW * px, 1), 'fits': MIN_ARROW * px >= 10.0}
        report['narrow'] = narrow
    try:
        if narrow and not narrow['fits'] and not force_layout:
            raise Refused(f'too narrow: at {width_px} px the shortest arrow allowed would be '
                          f'{narrow["arrow_px"]} px long; show the diagram wider')
        layout = Layout(model, text_scale)
        svg = draw(layout, style)
    except Refused as exc:
        return reports.refuse(report, str(exc))
    faults, checked = phasor_check.read_back(model, svg)
    report['read_back'] = {'status': 'failed' if faults else 'passed', 'faults': faults,
                           'checked': checked}
    if faults:
        return reports.finish(report, LIMITATIONS,
                              error='the drawing did not read back as the description; '
                                    'nothing was written')
    report['layout'] = {'acceptable': True, 'forced': False, 'not_acceptable_because': [],
                        'size_mm': [round(layout.width, 3), round(layout.height, 3)],
                        'text_scale': round(text_scale, 3), **layout.statement()}
    reports.write_svg(report, svg_path, svg)
    return reports.finish(report, LIMITATIONS)


# ------------------------------------------------------------------ examples
def examples():
    folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), '_diagrams')
    out = {}
    for name in sorted(os.listdir(folder)):
        if name.startswith('phasor_') and name.endswith('.json'):
            with open(os.path.join(folder, name), encoding='utf-8') as fh:
                out[name[:-5]] = json.load(fh)
    return out


def elements():
    return [
        {'element': 'phasors[]', 'fields': ['name', 'value', 'scale', 'label', 'on'],
         'meaning': 'an arrow for a complex value; value is a number, [re, im], '
                    '{re, im}, {mag, deg} or {mag, rad}; scale names the quantity it shares '
                    'a scale with (default "voltage"); on names the phasor on whose tip it '
                    'stands'},
        {'element': 'closes[]', 'fields': ['sum', 'equals'],
         'meaning': 'the phasors of sum stand tip to tail and end on the tip of equals; '
                    'refused unless the values add up'},
        {'element': 'angles[]', 'fields': ['from', 'to', 'label'],
         'meaning': 'an arc from one phasor to another that starts at the same point, '
                    'the short way round'},
        {'element': 'axis', 'fields': ['label'],
         'meaning': 'the reference axis through the origin along the real direction'},
    ]
