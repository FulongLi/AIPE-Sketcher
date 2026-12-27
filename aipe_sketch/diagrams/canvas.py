"""A plain SVG page for diagrams that are not schematics.

Millimetres, y down, the schematic's typeface and line.  Everything drawn is
an ordinary SVG element with an id, so the page can be parsed again and what
was drawn compared with the description: ``points_of`` gives back the
coordinates of a drawn path exactly as written.
"""
import re
import xml.etree.ElementTree as ET

from .. import config, typography
from ..labels import LABEL_SIZE, text_size

SVG = 'http://www.w3.org/2000/svg'
NS = '{%s}' % SVG
INK, PAGE = '#000000', '#ffffff'
THICK, LINE, THIN = 0.45, 0.264583, 0.18
SMALL_SIZE = config.NOTE_SIZE
ET.register_namespace('', SVG)


GREEK = {'alpha': '\u03b1', 'beta': '\u03b2', 'gamma': '\u03b3', 'delta': '\u03b4',
         'theta': '\u03b8', 'phi': '\u03c6', 'varphi': '\u03c6', 'psi': '\u03c8',
         'omega': '\u03c9', 'Phi': '\u03a6', 'Psi': '\u03a8', 'Theta': '\u0398', 'Delta': '\u0394', 'Omega': '\u03a9', 'tau': '\u03c4',
         'lambda': '\u03bb', 'mu': '\u00b5', 'sigma': '\u03c3', 'zeta': '\u03b6'}


def runs_of(label):
    """A name as runs of (text, subscript): ``E_f`` is E with subscript f,
    ``jX_d I_a`` two runs; words are kept apart by a thin space.  A Greek
    letter may be written by its name: ``phi_1``, ``delta``."""
    out = []
    for word in str(label).split():
        rest, first = word, True
        while rest:
            base, sep, tail = rest.partition('_')
            sub = _SUB.match(tail).group(0) if sep and _SUB.match(tail) else ''
            # a run is glued to the one before it unless it starts a word
            out.append((GREEK.get(base, base), GREEK.get(sub, sub) or None, first))
            rest, first = tail[len(sub):] if sep else '', False
    return [(base, sub) for base, sub, _ in out] if not _starts else out


_SUB = re.compile(r'[A-Za-z0-9*\u0370-\u03ff]+')
_starts = False


def _runs(label):
    """Runs as (text, subscript, starts a word)."""
    global _starts
    _starts = True
    try:
        return runs_of(label)
    finally:
        _starts = False


def plain(label):
    out = ''
    for index, (base, sub, starts) in enumerate(_runs(label)):
        out += (' ' if starts and index else '') + base + (sub or '')
    return out


def label_size(label, size=LABEL_SIZE):
    """Width and height of a name in millimetres."""
    runs = _runs(label)
    width = sum(text_size(base, sub, size)[0] if base or sub else 0.0
                for base, sub, _ in runs)
    words = sum(1 for _, _, starts in runs if starts)
    return width + 0.28 * size * (words - 1), size


class Canvas:
    def __init__(self, width, height, title, layer_id='diagram'):
        self.width, self.height = width, height
        self.svg = ET.Element(NS + 'svg', {
            'width': f'{round(width, 3)}mm', 'height': f'{round(height, 3)}mm',
            'viewBox': f'0 0 {round(width, 3)} {round(height, 3)}', 'version': '1.1'})
        ET.SubElement(self.svg, NS + 'title').text = title
        self.layer = ET.SubElement(self.svg, NS + 'g', {'id': layer_id})
        self._series = []                   # (element, series index)

    # -- drawing ---------------------------------------------------------
    def group(self, gid, parent=None):
        return ET.SubElement(parent if parent is not None else self.layer, NS + 'g', {'id': gid})

    def state(self, text):
        """What the drawing says about itself in words (scale, origin)."""
        ET.SubElement(self.layer, NS + 'desc').text = text

    def path(self, points, width=LINE, gid=None, parent=None, closed=False, fill='none',
             stroke=INK, series=None, dash=None, cls=None):
        d = 'M ' + ' L '.join(f'{round(x, 4)},{round(y, 4)}' for x, y in points)
        if closed:
            d += ' Z'
        style = (f'fill:{fill};stroke:{stroke};stroke-width:{width};'
                 'stroke-linecap:round;stroke-linejoin:round')
        if dash:
            style += f';stroke-dasharray:{dash}'
        attrs = {'d': d, 'style': style}
        if gid:
            attrs['id'] = gid
        if cls:
            attrs['class'] = cls
        element = ET.SubElement(parent if parent is not None else self.layer, NS + 'path', attrs)
        if series is not None:
            self._series.append((element, series))
        return element

    def circle(self, x, y, r, gid=None, parent=None, fill=INK, stroke='none', width=LINE):
        attrs = {'cx': str(round(x, 4)), 'cy': str(round(y, 4)), 'r': str(round(r, 4)),
                 'style': f'fill:{fill};stroke:{stroke};stroke-width:{width}'}
        if gid:
            attrs['id'] = gid
        return ET.SubElement(parent if parent is not None else self.layer, NS + 'circle', attrs)

    def text(self, x, y, label, size=LABEL_SIZE, anchor='middle', italic=True, gid=None,
             parent=None):
        style = (f"font-style:{'italic' if italic else 'normal'};"
                 f'font-weight:{config.FONT_WEIGHT};font-size:{round(size, 4)}px;'
                 f'font-family:{config.FONT_FAMILY_CSS};fill:{INK};stroke:none')
        attrs = {'x': str(round(x, 4)), 'y': str(round(y, 4)), 'text-anchor': anchor,
                 'style': style}
        if gid:
            attrs['id'] = gid
        element = ET.SubElement(parent if parent is not None else self.layer, NS + 'text', attrs)
        runs = _runs(label)
        for index, (base, sub, _) in enumerate(runs):
            span = ET.SubElement(element, NS + 'tspan')
            span.text = base
            if sub:
                ET.SubElement(span, NS + 'tspan', {
                    'style': f'font-size:{round(size * 0.72, 4)}px;'
                             'baseline-shift:sub;font-style:normal'}).text = sub
            if index < len(runs) - 1 and runs[index + 1][2]:
                span.tail = '\u2009'
        return element

    # -- output ----------------------------------------------------------
    def restyle(self, style):
        palette = config.FIGURE_STYLES[style]
        if not palette:
            return
        for element in self.svg.iter():
            value = element.get('style')
            if value:
                element.set('style', value.replace(INK, palette['ink'])
                            .replace(PAGE, palette['page']))
        colours = palette['series']
        for element, index in self._series:
            element.set('style', element.get('style').replace(
                palette['ink'], colours[index % len(colours)]))
        page = ET.Element(NS + 'rect', {
            'id': 'page', 'x': '0', 'y': '0', 'width': str(round(self.width, 3)),
            'height': str(round(self.height, 3)), 'style': f'fill:{palette["page"]};stroke:none'})
        self.svg.insert(list(self.svg).index(self.layer), page)

    def to_string(self, style='default'):
        self.restyle(style)
        typography.apply_svg_font(self.svg)
        return '<?xml version=\'1.0\' encoding=\'utf-8\'?>\n' + \
            ET.tostring(self.svg, encoding='unicode')


# ---------------------------------------------------------------- reading back
_NUMBER = re.compile(r'-?\d+(?:\.\d+)?(?:e-?\d+)?')


def parse(svg_text):
    return ET.fromstring(svg_text.encode('utf-8'))


def by_id(root):
    return {el.get('id'): el for el in root.iter() if el.get('id')}


def points_of(path):
    """The points of a drawn path, as written."""
    numbers = [float(v) for v in _NUMBER.findall(path.get('d', ''))]
    return list(zip(numbers[0::2], numbers[1::2]))


def text_of(element):
    return ''.join(element.itertext()).replace('\u2009', ' ')


def children(element, tag):
    return [child for child in element if child.tag == NS + tag]
