"""Read a drawn phasor diagram back and compare it with its description.

Input is the SVG text that would be written and the checked description.
Nothing is taken from the layout: the arrows are read from the drawn paths,
the scale and the origin from what the drawing states about itself.

Checked, each to 0.01 mm:

* there is exactly one arrow for every phasor and none besides
* every arrow's tip, read from its head, lies at origin + scale * value of
  its phasor's tip (imaginary part upwards), and its tail likewise
* the shaft runs along the arrow, from the tail towards the tip
* an arrow that stands on another starts at that one's drawn tip
* every chain said to close starts where its sum starts and ends on the
  drawn tip of its sum
* every marked angle's arc starts on the direction of its first phasor,
  ends on the direction of its second, and is centred where they start
* every named phasor carries its name
"""
import json
import math

from . import canvas

TOL = 0.01          # mm


def _near(a, b, tol=TOL):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def read_back(model, svg_text):
    """(faults, what was checked)."""
    faults = []
    root = canvas.parse(svg_text)
    ids = canvas.by_id(root)
    layer = ids.get('phasor-diagram')
    if layer is None:
        return ['the drawing has no phasor diagram layer'], {}
    try:
        stated = json.loads(canvas.children(layer, 'desc')[0].text)
        origin = tuple(stated['origin_mm'])
        scales = {s: float(k) for s, k in stated['mm_per_unit'].items()}
    except (IndexError, KeyError, TypeError, ValueError):
        return ['the drawing does not state its origin and scales'], {}
    for scale in model['scales']:
        if not scales.get(scale, 0.0) > 0.0:
            faults.append(f'no scale is stated for {scale!r}')
    if faults:
        return faults, {}

    def want(phasor, z):
        k = scales[phasor['scale']]
        return (origin[0] + k * z.real, origin[1] - k * z.imag)

    drawn = {}
    groups = [gid for gid in ids if gid.startswith('phasor-') and gid != 'phasor-diagram']
    if len(groups) != len(model['phasors']):
        faults.append(f'{len(groups)} arrows are drawn for {len(model["phasors"])} phasors')
    for i, p in enumerate(model['phasors']):
        group = ids.get(f'phasor-{i}')
        if group is None:
            faults.append(f'phasor {p["name"]!r} is not drawn')
            continue
        paths = {el.get('class'): canvas.points_of(el) for el in canvas.children(group, 'path')}
        shaft, head = paths.get('shaft'), paths.get('head')
        if not shaft or not head or len(shaft) != 2 or len(head) != 3:
            faults.append(f'phasor {p["name"]!r} is not drawn as one shaft and one head')
            continue
        tail, tip = shaft[0], head[0]
        drawn[p['name']] = (tail, tip)
        if not _near(tip, want(p, p['tip'])):
            faults.append(f'phasor {p["name"]!r}: its tip is drawn at {tip}, not at its '
                          f'value {want(p, p["tip"])}')
        if not _near(tail, want(p, p['tail'])):
            faults.append(f'phasor {p["name"]!r}: its tail is drawn at {tail}, not at '
                          f'{want(p, p["tail"])}')
        # the shaft's end and the head's base lie on the arrow, between tail and tip
        length = math.hypot(tip[0] - tail[0], tip[1] - tail[1])
        if length < TOL:
            faults.append(f'phasor {p["name"]!r} is drawn without length')
            continue
        for point in (shaft[1], ((head[1][0] + head[2][0]) / 2, (head[1][1] + head[2][1]) / 2)):
            along = ((point[0] - tail[0]) * (tip[0] - tail[0]) +
                     (point[1] - tail[1]) * (tip[1] - tail[1])) / length
            across = ((point[0] - tail[0]) * (tip[1] - tail[1]) -
                      (point[1] - tail[1]) * (tip[0] - tail[0])) / length
            if abs(across) > TOL or not -TOL <= along <= length + TOL:
                faults.append(f'phasor {p["name"]!r}: its shaft or head does not lie on '
                              'the arrow')
                break
        if p['label']:
            name = ids.get(f'name-{i}')
            if name is None or canvas.text_of(name) != canvas.plain(p['label']):
                faults.append(f'phasor {p["name"]!r} does not carry its name')

    for p in model['phasors']:
        if p['on'] is not None and p['name'] in drawn and p['on'] in drawn:
            if not _near(drawn[p['name']][0], drawn[p['on']][1]):
                faults.append(f'phasor {p["name"]!r} does not start at the drawn tip of '
                              f'{p["on"]!r}')
    closed = 0
    for chain in model['closes']:
        members = chain['sum']
        if any(n not in drawn for n in members + [chain['equals']]):
            continue
        if not _near(drawn[members[0]][0], drawn[chain['equals']][0]):
            faults.append(f'the sum {" + ".join(members)} does not start where '
                          f'{chain["equals"]!r} starts')
        elif not _near(drawn[members[-1]][1], drawn[chain['equals']][1]):
            faults.append(f'the sum {" + ".join(members)} does not close on the tip of '
                          f'{chain["equals"]!r}')
        else:
            closed += 1

    arcs = 0
    index = model['index']
    for i, mark in enumerate(model['angles']):
        arc = ids.get(f'angle-{i}')
        first = model['phasors'][index[mark['from']]]
        second = model['phasors'][index[mark['to']]]
        if arc is None or mark['from'] not in drawn:
            faults.append(f'the angle between {mark["from"]!r} and {mark["to"]!r} is not drawn')
            continue
        points = canvas.points_of(arc)
        centre = drawn[mark['from']][0]
        radii = [math.hypot(x - centre[0], y - centre[1]) for x, y in points]
        if len(points) < 3 or max(radii) - min(radii) > TOL:
            faults.append(f'the arc between {mark["from"]!r} and {mark["to"]!r} is not '
                          'centred where they start')
            continue
        for point, phasor in ((points[0], first), (points[-1], second)):
            angle = math.atan2(-(point[1] - centre[1]), point[0] - centre[0])
            value = math.atan2(phasor['value'].imag, phasor['value'].real)
            off = (angle - value + math.pi) % (2 * math.pi) - math.pi
            if abs(off) * radii[0] > TOL:
                faults.append(f'the arc between {mark["from"]!r} and {mark["to"]!r} does not '
                              f'end on the direction of {phasor["name"]!r}')
                break
        else:
            arcs += 1
        if mark['label']:
            name = ids.get(f'angle-name-{i}')
            if name is None or canvas.text_of(name) != canvas.plain(mark['label']):
                faults.append(f'the angle between {mark["from"]!r} and {mark["to"]!r} does '
                              'not carry its name')
    checked = {'arrows': len(drawn), 'chains_closed': closed, 'angles': arcs,
               'tolerance_mm': TOL, 'mm_per_unit': scales}
    return faults, checked
