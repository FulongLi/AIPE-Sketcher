"""Optional schematic text, deliberately outside the electrical IR.

The weak sidecar supports the historic Netlist.add(label=..., sub=...) API.
New callers can supply a SchematicText mapping to Schematic.from_netlist.
Serialization of a circuit never includes this backend-specific data.
"""
from __future__ import annotations
from dataclasses import dataclass
import re
from weakref import WeakKeyDictionary


@dataclass(frozen=True)
class SchematicText:
    label: str | None = None
    sub: str | None = None
    italic: bool = True
    value: str | None = None        # a second line under the designator


_legacy = WeakKeyDictionary()


def set_legacy(component, label, sub, italic):
    _legacy[component] = SchematicText(label, sub, italic)


# A designator is a letter with a short subscript: Q1, Lr, Cout, Rsense.
_SHORT = re.compile(r'([A-Za-z])([0-9A-Za-z]{0,5})')
# An underscore asks for the subscript explicitly: R_sense, V_bus2.
_EXPLICIT = re.compile(r'([A-Za-z])_([0-9A-Za-z]{1,12})')
# A source named like any first source: V1, I1, E, Vin.
_PLAIN_SOURCE = re.compile(r'[VvIiEeBb]\d*|[VvIi]_?in')
SOURCE_KINDS = ('vsource', 'vsource_ac', 'isource', 'battery')


def designator(ref):
    """How a reference designator is drawn.

    A letter followed by up to five letters or digits, or by an underscore
    and a word, is the letter in italics with the rest as its subscript.
    Anything else, a longer name or one that does not start with a Latin
    letter, is the user's own word and is drawn whole and upright: splitting
    it after its first character would make a subscript of most of the name.
    """
    for pattern in (_SHORT, _EXPLICIT):
        match = pattern.fullmatch(ref)
        if match:
            return SchematicText(match.group(1), match.group(2) or None)
    return SchematicText(ref, None, italic=False)


# Electrical attributes that state a part's value, and the unit of each.
_QUANTITIES = (
    (('resistance_ohm', 'resistance'), '\u03a9'),
    (('capacitance_f', 'capacitance'), 'F'),
    (('inductance_h', 'inductance'), 'H'),
    (('voltage_v', 'voltage'), 'V'),
    (('current_a', 'current'), 'A'),
)
_PREFIXES = ((1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1.0, ''), (1e-3, 'm'),
             (1e-6, '\u00b5'), (1e-9, 'n'), (1e-12, 'p'))


def engineering(number, unit):
    """A number with an SI prefix and its unit: 4.7e-6 F -> '4.7 \u00b5F'."""
    if number == 0:
        return f'0 {unit}'
    magnitude = abs(number)
    scale, prefix = next(((s, p) for s, p in _PREFIXES if magnitude >= s * 0.9995),
                         _PREFIXES[-1])
    text = f'{number / scale:.3g}'
    if 'e' in text:                     # beyond the prefixes: plain notation
        text = f'{number / scale:g}'
    return f'{text} {prefix}{unit}'


def value_of(component):
    """The value drawn under a designator, or None.

    ``attrs.value`` is drawn as written.  Otherwise a numeric attribute that
    states the part's value (``resistance_ohm``, ``capacitance_f``,
    ``inductance_h``, ``voltage_v``, ``current_a``, or the same names without
    the unit) is drawn with an SI prefix.  Nothing is computed or assumed: a
    part without such an attribute has no value line.
    """
    attrs = component.attrs
    explicit = attrs.get('value')
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    if isinstance(explicit, (int, float)) and not isinstance(explicit, bool):
        return f'{explicit:g}'
    for names, unit in _QUANTITIES:
        for name in names:
            number = attrs.get(name)
            if isinstance(number, (int, float)) and not isinstance(number, bool):
                return engineering(float(number), unit)
    return None


def text_for(component, netlist=None):
    style = _designation(component, netlist)
    if style.label and component.interface is None:
        value = value_of(component)
        if value:
            return SchematicText(style.label, style.sub, style.italic, value)
    return style


def _designation(component, netlist=None):
    """The text drawn beside a component.

    With ``netlist`` the circuit is known: its only source, when it carries
    a plain designator, is the input and is drawn V_in (I_in for a current
    source), as the layout rules require.  A source among several, or one the
    user named, keeps its designator, so no two sources read alike.  Without
    ``netlist`` a source is assumed to be the only one.
    """
    if component in _legacy:
        return _legacy[component]
    from .electrical import is_reference
    if is_reference(component) or component.interface == 'control':
        return SchematicText()
    if component.interface == 'power':
        return SchematicText(component.attrs.get('name', component.ref), italic=False)
    if component.kind in SOURCE_KINDS:
        alone = netlist is None or sum(
            c.kind in SOURCE_KINDS for c in netlist.components.values()) == 1
        if alone and (netlist is None or _PLAIN_SOURCE.fullmatch(component.ref)):
            return SchematicText('I' if component.kind == 'isource' else 'V', 'in')
    # Standard designator notation is global and independent of circuit name.
    return designator(component.ref)
