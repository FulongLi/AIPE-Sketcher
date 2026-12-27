"""Backend-independent electrical kinds and port semantics. No SVG dependencies."""
ROLES = {
    'nmos': 'power_switch', 'nmos_don': 'power_switch', 'igbt': 'power_switch',
    'diode': 'rectifier', 'schottky': 'rectifier', 'zener': 'rectifier', 'led': 'rectifier',
    'thyristor': 'power_switch', 'npn': 'power_switch', 'pnp': 'power_switch',
    'pmos': 'power_switch',
    'fuse': 'load', 'varistor': 'load',
    'vsource_ac': 'source', 'chassis_ground': 'reference',
    'ind': 'magnetic', 'ind_core': 'magnetic', 'transformer': 'isolation',
    'coupled_inductors': 'isolation',
    'cap': 'filter', 'cap_pol': 'filter',
    'res': 'load',
    'vsource': 'source', 'isource': 'source', 'battery': 'source',
    'power_ground': 'reference', 'digital_ground': 'reference',
    'terminal': 'terminal',
}

# Ports that are electrically interchangeable, so colour refinement does not
# treat two otherwise identical structures as different.
SYMMETRIC_PORTS = {
    'res': {'a': '*', 'b': '*'},
    'cap': {'a': '*', 'b': '*'},
    'fuse': {'a': '*', 'b': '*'},
    'varistor': {'a': '*', 'b': '*'},
    'ind': {'a': '*', 'b': '*'},
    'ind_core': {'a': '*', 'b': '*'},
    'transformer': {'p1': 'p*', 'p2': 'p*', 's1': 's*', 's2': 's*'},
    'coupled_inductors': {'p1': 'p*', 'p2': 'p*', 's1': 's*', 's2': 's*'},
}


def canonical_port(kind, port):
    return SYMMETRIC_PORTS.get(kind, {}).get(port, port)


ALIASES = {
    'capacitor': 'cap', 'polarised_capacitor': 'cap_pol',
    'resistor': 'res', 'inductor': 'ind', 'cored_inductor': 'ind_core',
    'voltage_source': 'vsource', 'current_source': 'isource',
    'mosfet': 'nmos', 'n_mosfet': 'nmos',
    'gnd': 'power_ground', 'ground': 'power_ground',
    'power_gnd': 'power_ground', 'pgnd': 'power_ground',
    'digital_gnd': 'digital_ground', 'dgnd': 'digital_ground',
    'signal_ground': 'digital_ground',
    'switch': 'nmos', 'rectifier': 'diode',
    'schottky_diode': 'schottky', 'zener_diode': 'zener', 'scr': 'thyristor',
    'p_mosfet': 'pmos', 'pfet': 'pmos',
    'coupled_inductor': 'coupled_inductors',
    'bjt': 'npn', 'npn_transistor': 'npn', 'pnp_transistor': 'pnp',
    'ac_source': 'vsource_ac', 'ac_voltage_source': 'vsource_ac',
    'chassis': 'chassis_ground', 'chassis_gnd': 'chassis_ground',
}

# Families of kinds that the layout treats alike.
TRANSFORMERS = ('transformer', 'coupled_inductors')
DIODES = ('diode', 'schottky', 'zener', 'led')
SOURCES = ('vsource', 'vsource_ac', 'isource', 'battery')
# Switches whose symbol is drawn with an antiparallel diode and node dots.
DOTTED_SWITCHES = ('nmos', 'nmos_don', 'igbt')
SWITCHES = DOTTED_SWITCHES + ('npn', 'pnp', 'thyristor', 'pmos')


PORTS = {
    **{k: ('a', 'b') for k in ('res', 'cap', 'cap_pol', 'ind', 'ind_core', 'fuse', 'varistor')},
    **{k: ('p', 'n') for k in ('vsource', 'vsource_ac', 'isource', 'battery')},
    **{k: ('a', 'k') for k in ('schottky', 'zener', 'led')},
    'thyristor': ('a', 'k', 'g'), 'npn': ('c', 'e', 'b'), 'pnp': ('e', 'c', 'b'), 'pmos': ('s', 'd', 'g'),
    'chassis_ground': ('t',),
    'nmos': ('d', 's', 'g'), 'nmos_don': ('d', 's', 'g'),
    'igbt': ('c', 'e', 'g'), 'diode': ('a', 'k'),
    'transformer': ('p1', 'p2', 's1', 's2'),
    'coupled_inductors': ('p1', 'p2', 's1', 's2'),
    'power_ground': ('t',), 'digital_ground': ('t',),
    'terminal': ('t',),
}
CONTROL_PORTS = {'nmos': ('g',), 'nmos_don': ('g',), 'igbt': ('g',),
                 'thyristor': ('g',), 'npn': ('b',), 'pnp': ('b',), 'pmos': ('g',)}


def is_reference(component):
    """Whether a component is any supported electrical ground/reference."""
    return component.role == 'reference' or ROLES.get(component.kind) == 'reference'

def power_ports(component):
    return tuple(p for p in component.ports
                 if p not in CONTROL_PORTS.get(component.kind, ()))
