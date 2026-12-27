"""The report every diagram kind writes: one form, whatever was drawn.

    diagram        the kind
    description    name, sha256 of the description in canonical form, counts
    validation     the description checked before anything is drawn
    read_back      the drawing compared with the description
    layout         acceptable or not, and why not, in sentences
    outputs, svg   what was written
    status         ok only when an SVG was written

A schematic's report carries the same keys beside its older ones.
"""
import hashlib
import os


def start(kind, name, canonical, out_dir, stem, counts):
    from ..cli import TOOL, _digest
    report_path = os.path.join(out_dir, f'{stem}.report.json')
    report = {'tool': TOOL, 'command': 'render', 'diagram': kind,
              'description': dict(name=name, sha256=_digest(canonical), **counts),
              'validation': {'status': 'passed', 'problems': []},
              'read_back': {'status': 'not_run', 'faults': []},
              'outputs': {'report': report_path}}
    return report, os.path.join(out_dir, f'{stem}.svg')


def refuse(report, sentence, limitations=()):
    report['error'] = sentence
    report['layout'] = {'acceptable': False, 'forced': False,
                        'not_acceptable_because': [sentence]}
    return finish(report, limitations)


def write_svg(report, path, text):
    from ..cli import _svg_is_wellformed
    data = text.encode('utf-8')
    with open(path, 'wb') as fh:
        fh.write(data)
    report['outputs']['svg'] = path
    report['svg'] = {'sha256': hashlib.sha256(data).hexdigest(),
                     'well_formed': _svg_is_wellformed(path)}


def finish(report, limitations, error=None):
    from ..cli import _write_json
    if error:
        report['error'] = error
    report['status'] = 'ok' if 'svg' in report['outputs'] else 'failed'
    report['limitations'] = list(limitations)
    _write_json(report['outputs']['report'], report)
    return report


def invalid(kind, problems, command='render'):
    """The report of a description that did not pass validation."""
    from ..cli import TOOL
    return {'tool': TOOL, 'command': command, 'diagram': kind, 'status': 'failed',
            'validation': {'status': 'failed', 'problems': list(problems)},
            'read_back': {'status': 'not_run', 'faults': []}}
