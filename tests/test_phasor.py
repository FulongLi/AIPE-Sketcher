"""Phasor diagrams: a description of complex values in, a drawing that reads
back as those values out, or nothing written."""
import cmath
import copy
import json
import math
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aipe_sketch import diagrams
from aipe_sketch.diagrams import canvas, phasor, phasor_check
from test_cli import TempDir, run, run_json

LINE = {
    'version': 1, 'diagram': 'phasor', 'name': 'Drop along a line',
    'phasors': [
        {'name': 'V_r', 'value': 100},
        {'name': 'I', 'value': {'mag': 20, 'deg': -30}, 'scale': 'current'},
        {'name': 'RI', 'label': 'R I', 'value': {'mag': 12, 'deg': -30}},
        {'name': 'jXI', 'label': 'jX I', 'value': {'mag': 24, 'deg': 60}},
        {'name': 'V_s', 'value': [122.392305, 14.784610]},
    ],
    'closes': [{'sum': ['V_r', 'RI', 'jXI'], 'equals': 'V_s'}],
    'angles': [{'from': 'I', 'to': 'V_r', 'label': 'phi'}],
    'axis': True,
}


def drawn(document=LINE, **options):
    model, problems = phasor.check(copy.deepcopy(document))
    assert not problems, problems
    layout = phasor.Layout(model, **options)
    return model, layout, phasor.draw(layout)


def problems_of(**changes):
    document = copy.deepcopy(LINE)
    document.update(changes)
    return '\n'.join(phasor.check(document)[1])


class KindOfDocument(TempDir):
    def test_a_document_without_the_field_is_a_schematic(self):
        self.assertEqual(diagrams.kind_of({'version': 1}), ('schematic', None))
        self.assertEqual(diagrams.kind_of({'diagram': 'phasor'}), ('phasor', None))

    def test_an_unknown_kind_is_refused_in_one_sentence(self):
        path = self.write('x.json', {'version': 1, 'diagram': 'smith_chart'})
        for command in (('validate', path), ('render', path, '-o', self.dir)):
            status, text = run(*command)
            self.assertEqual(status, 1)
            self.assertIn("diagram: unknown kind 'smith_chart'; it is one of schematic, phasor",
                          text)
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith('.svg')], [])

    def test_a_schematic_may_name_its_kind_and_is_unchanged_by_it(self):
        from test_cli import CUSTOM
        from aipe_sketch.circuit_io import check_circuit
        plain, _ = check_circuit(dict(CUSTOM))
        named, problems = check_circuit(dict(CUSTOM, diagram='schematic'))
        self.assertEqual(problems, [])
        self.assertEqual(named.to_dict(), plain.to_dict())

    def test_every_report_has_the_common_form(self):
        from test_cli import CUSTOM
        common = {'tool', 'command', 'diagram', 'description', 'validation', 'read_back',
                  'layout', 'outputs', 'svg', 'status', 'limitations'}
        _, schematic = run_json('render', self.write('c.json', CUSTOM), '-o', self.dir)
        _, diagram = run_json('render', self.write('p.json', LINE), '-o', self.dir)
        for report in (schematic, diagram):
            self.assertLessEqual(common, set(report), sorted(common - set(report)))
            self.assertEqual(report['status'], 'ok')
            self.assertEqual(report['read_back']['status'], 'passed')
            self.assertRegex(report['description']['sha256'], '^[0-9a-f]{64}$')
        self.assertEqual(schematic['diagram'], 'schematic')
        self.assertEqual(schematic['read_back'], schematic['drawing_connectivity'])
        self.assertEqual(diagram['diagram'], 'phasor')

    def test_kinds_and_examples_dispatch_on_the_kind(self):
        _, rows = run_json('kinds', '--diagram', 'phasor')
        self.assertEqual([r['element'] for r in rows], ['phasors[]', 'closes[]', 'angles[]', 'axis'])
        _, rows = run_json('examples', '--list', '--diagram', 'phasor')
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r['diagram'] == 'phasor' for r in rows))
        _, rows = run_json('examples', '--list', '--diagram', 'schematic')
        self.assertEqual(len(rows), 24)


class Description(unittest.TestCase):
    def test_value_forms_agree(self):
        z = cmath.rect(5, math.radians(30))
        for value in ([z.real, z.imag], {'re': z.real, 'im': z.imag}, {'mag': 5, 'deg': 30},
                      {'mag': 5, 'rad': math.radians(30)}):
            model, problems = phasor.check({'version': 1, 'diagram': 'phasor',
                                            'phasors': [{'name': 'A', 'value': value}]})
            self.assertEqual(problems, [])
            self.assertAlmostEqual(abs(model['phasors'][0]['value'] - z), 0.0, places=9)

    def test_a_sum_puts_its_members_tip_to_tail(self):
        model, _ = phasor.check(copy.deepcopy(LINE))
        by = {p['name']: p for p in model['phasors']}
        self.assertEqual(by['RI']['on'], 'V_r')
        self.assertEqual(by['jXI']['on'], 'RI')
        self.assertAlmostEqual(abs(by['jXI']['tip'] - by['V_s']['tip']), 0.0, places=5)

    def test_a_sum_that_does_not_add_up_is_refused_with_the_difference(self):
        rows = copy.deepcopy(LINE['phasors'])
        rows[4]['value'] = [120, 14]
        text = problems_of(phasors=rows)
        self.assertIn('closes[0]: V_r + RI + jXI is said to equal V_s but differs from it by',
                      text)

    def test_problems_name_the_part_and_the_rule(self):
        rows = copy.deepcopy(LINE['phasors'])
        cases = [
            (dict(phasors=rows[:1] + [{'name': 'Z', 'value': 0}]), "phasor 'Z': is zero"),
            (dict(phasors=rows + [{'name': 'I', 'value': 1}]), "phasor 'I': the name is used twice"),
            (dict(phasors=rows + [{'name': 'K', 'value': 1, 'on': 'I'}]),
             "phasor 'K': stands on the tip of 'I', which is of another scale"),
            (dict(phasors=rows + [{'name': 'K', 'value': 1, 'on': 'nobody'}]),
             "phasor 'K': stands on 'nobody', which is not a phasor"),
            (dict(phasors=rows + [{'name': 'K', 'value': 'big'}]), "phasor 'K': value must be"),
            (dict(phasors=rows + [{'name': 'K', 'value': 1, 'x': 3}]), "unknown field(s) ['x']"),
            (dict(angles=[{'from': 'RI', 'to': 'V_s'}]),
             'the two phasors do not start at one point'),
            (dict(closes=[{'sum': ['V_r', 'I'], 'equals': 'V_s'}]),
             'the phasors of a sum are of one scale'),
            (dict(where='left'), "unknown field(s) ['where']; a description says what"),
            (dict(axis='x'), 'axis: must be true, false'),
            (dict(version=2), 'version: must be 1'),
        ]
        for changes, sentence in cases:
            with self.subTest(sentence):
                self.assertIn(sentence, problems_of(**changes))

    def test_a_phasor_cannot_stand_on_itself(self):
        text = '\n'.join(phasor.check({'version': 1, 'diagram': 'phasor', 'phasors': [
            {'name': 'A', 'value': 1, 'on': 'B'}, {'name': 'B', 'value': 1, 'on': 'A'}]})[1])
        self.assertIn('on itself', text)


class ReadBack(unittest.TestCase):
    """The check reads the drawn paths; these tests draw, then spoil the drawing."""

    def test_a_faithful_drawing_passes_and_says_what_was_checked(self):
        model, _, svg = drawn()
        faults, checked = phasor_check.read_back(model, svg)
        self.assertEqual(faults, [])
        self.assertEqual(checked['arrows'], 5)
        self.assertEqual(checked['chains_closed'], 1)
        self.assertEqual(checked['angles'], 1)

    def test_every_drawn_tip_is_its_value_at_the_stated_scale(self):
        """Computed here from the SVG alone, without the check under test."""
        model, layout, svg = drawn()
        root = canvas.parse(svg)
        ids = canvas.by_id(root)
        stated = json.loads(canvas.children(ids['phasor-diagram'], 'desc')[0].text)
        ox, oy = stated['origin_mm']
        self.assertEqual(stated['mm_per_unit'].keys(), {'voltage', 'current'})
        for i, p in enumerate(model['phasors']):
            head = [el for el in ids[f'phasor-{i}'] if el.get('class') == 'head'][0]
            x, y = canvas.points_of(head)[0]
            k = stated['mm_per_unit'][p['scale']]
            self.assertAlmostEqual((x - ox) / k, p['tip'].real, delta=0.02 / k)
            self.assertAlmostEqual((oy - y) / k, p['tip'].imag, delta=0.02 / k)

    def _spoil(self, pattern, replacement, count=1):
        model, _, svg = drawn()
        spoiled, n = re.subn(pattern, replacement, svg, count=count, flags=re.S)
        self.assertEqual(n, count)
        return phasor_check.read_back(model, spoiled)[0]

    def test_a_moved_tip_is_found(self):
        faults = self._spoil(r'(<g id="phasor-4"><path [^>]*/><path d="M )([-\d.]+),',
                             lambda m: f'{m.group(1)}{float(m.group(2)) + 0.5},')
        text = '\n'.join(faults)
        self.assertIn("phasor 'V_s': its tip is drawn at", text)
        self.assertIn('does not close on the tip of', text)

    def test_a_moved_tail_breaks_the_chain(self):
        faults = self._spoil(r'(<g id="phasor-3"><path d="M )([-\d.]+),',
                             lambda m: f'{m.group(1)}{float(m.group(2)) + 0.5},')
        text = '\n'.join(faults)
        self.assertIn("phasor 'jXI': its tail is drawn at", text)
        self.assertIn("phasor 'jXI' does not start at the drawn tip of 'RI'", text)

    def test_a_missing_or_an_extra_arrow_is_found(self):
        faults = self._spoil(r'<g id="phasor-1">.*?</g>', '')
        self.assertIn("phasor 'I' is not drawn", '\n'.join(faults))
        faults = self._spoil(r'(<g id="phasor-0">.*?</g>)',
                             lambda m: m.group(1) + m.group(1).replace('phasor-0', 'phasor-9'))
        self.assertIn('6 arrows are drawn for 5 phasors', '\n'.join(faults))

    def test_a_wrong_stated_scale_is_found(self):
        faults = self._spoil(r'("voltage": )([\d.]+)',
                             lambda m: f'{m.group(1)}{float(m.group(2)) * 1.01}')
        self.assertTrue(any('its tip is drawn at' in f for f in faults))

    def test_a_wrong_name_and_a_bent_arc_are_found(self):
        faults = self._spoil(r'(<text [^>]*id="name-0"><tspan[^>]*>)V', r'\1E')
        self.assertIn("phasor 'V_r' does not carry its name", '\n'.join(faults))
        faults = self._spoil(r'(<path d="M )([-\d.]+)(,[^>]*id="angle-0")',
                             lambda m: f'{m.group(1)}{float(m.group(2)) + 0.4}{m.group(3)}')
        self.assertIn('arc between', '\n'.join(faults))

    def test_nothing_is_written_when_the_read_back_fails(self):
        import tempfile
        from unittest import mock
        model, _ = phasor.check(copy.deepcopy(LINE))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(phasor_check, 'read_back',
                                  return_value=(['a made-up fault'], {})):
            report = phasor.render(model, tmp, 'x')
            self.assertEqual(report['status'], 'failed')
            self.assertEqual(report['read_back']['faults'], ['a made-up fault'])
            self.assertNotIn('svg', report['outputs'])
            self.assertEqual(os.listdir(tmp), ['x.report.json'])


class LayoutRules(TempDir):
    def test_scales_are_apart_and_arrows_of_one_scale_share_a_length_per_unit(self):
        _, layout, _ = drawn()
        (t0, h0), (t2, h2) = layout.arrows['V_r'], layout.arrows['RI']
        self.assertAlmostEqual(math.dist(t0, h0) / 100, math.dist(t2, h2) / 12, places=6)
        longest_v = max(math.dist(*layout.arrows[n]) for n in ('V_r', 'RI', 'jXI', 'V_s'))
        self.assertAlmostEqual(math.dist(*layout.arrows['I']) / longest_v, 0.6, places=6)

    def test_first_scale_heads_are_filled_and_further_scales_open(self):
        _, _, svg = drawn()
        ids = canvas.by_id(canvas.parse(svg))
        style = lambda i: [el for el in ids[f'phasor-{i}'] if el.get('class') == 'head'][0].get('style')
        self.assertIn('fill:#000000', style(0))
        self.assertIn('fill:#ffffff', style(1))

    def test_names_keep_clear_of_arrows_and_of_each_other(self):
        for name, document in phasor.examples().items():
            with self.subTest(name):
                _, layout, _ = drawn(document)
                boxes = list(layout.names.values()) + [a['box'] for a in layout.arcs if a['box']]
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
                    for tail, tip in layout.arrows.values():
                        self.assertFalse(phasor._meets(tail, tip, a))
                    self.assertTrue(0 <= a[0] and a[2] <= layout.width and 0 <= a[1]
                                    and a[3] <= layout.height)

    def refusal(self, document):
        path = self.write('r.json', document)
        status, report = run_json('render', path, '-o', self.dir)
        self.assertEqual(status, 1)
        self.assertEqual(report['status'], 'failed')
        self.assertNotIn('svg', report['outputs'])
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith('.svg')], [])
        return report['layout']['not_acceptable_because'][0]

    def test_an_arrow_too_short_to_see_is_refused(self):
        sentence = self.refusal({'version': 1, 'diagram': 'phasor', 'phasors': [
            {'name': 'V', 'value': 230}, {'name': 'dV', 'value': [0.5, 0.2], 'on': 'V'}]})
        self.assertIn("phasor 'dV' is too short to be seen beside the longest of the scale "
                      "'voltage'", sentence)

    def test_arrows_in_phase_that_end_together_are_refused(self):
        sentence = self.refusal({'version': 1, 'diagram': 'phasor', 'phasors': [
            {'name': 'A', 'value': 10}, {'name': 'B', 'value': 6}, {'name': 'C', 'value': 16}],
            'closes': [{'sum': ['A', 'B'], 'equals': 'C'}]})
        self.assertIn("phasors 'B' and 'C' are in phase and would be drawn on one line",
                      sentence)

    def test_arrows_in_phase_of_different_scales_do_not_end_together(self):
        model, layout, svg = drawn({'version': 1, 'diagram': 'phasor', 'phasors': [
            {'name': 'V', 'value': [0, 1]}, {'name': 'I', 'value': 1, 'scale': 'current'},
            {'name': 'Phi', 'value': 1, 'scale': 'flux'}]})
        self.assertGreater(math.dist(layout.arrows['I'][1], layout.arrows['Phi'][1]), 3.0)
        self.assertEqual(phasor_check.read_back(model, svg)[0], [])

    def test_an_angle_on_a_short_phasor_is_refused(self):
        sentence = self.refusal({'version': 1, 'diagram': 'phasor', 'phasors': [
            {'name': 'V', 'value': 100}, {'name': 'W', 'value': [5, 5]}],
            'angles': [{'from': 'V', 'to': 'W', 'label': 'alpha'}]})
        self.assertIn("'W' is too short to hold its arc", sentence)


class Editions(TempDir):
    def test_light_style_changes_colours_only(self):
        model, _ = phasor.check(copy.deepcopy(LINE))
        layout = phasor.Layout(model)
        plain, light = phasor.draw(layout), phasor.draw(phasor.Layout(model), 'light')
        geometry = lambda svg: re.findall(r' d="[^"]+"| x="[^"]+"| y="[^"]+"', svg)
        self.assertEqual(geometry(plain), geometry(light)[2:])       # after the page rectangle
        self.assertIn('#fdfcf9', light)
        self.assertIn('#1f6f9c', light)             # voltages in the first series colour
        self.assertIn('#c8641e', light)             # currents in the second
        self.assertNotIn('#000000', light)
        self.assertEqual(phasor_check.read_back(model, light)[0], [])

    def test_narrow_edition_reports_its_text_size_and_reads_back(self):
        path = self.write('p.json', LINE)
        status, report = run_json('render', path, '-o', self.dir, '--narrow')
        self.assertEqual(status, 0)
        self.assertGreaterEqual(report['narrow']['text_px'], 9.0)
        self.assertTrue(report['narrow']['fits'])
        status, report = run_json('render', path, '-o', self.dir, '--width-px', '200')
        self.assertEqual(status, 1)
        self.assertIn('too narrow: at 200 px', report['error'])


class TrackedPhasorDrawings(unittest.TestCase):
    def test_every_example_reads_back_and_matches_its_tracked_drawing(self):
        examples = phasor.examples()
        self.assertEqual(len(examples), 5)
        for name, document in examples.items():
            with self.subTest(name):
                model, layout, svg = drawn(document)
                self.assertEqual(phasor_check.read_back(model, svg)[0], [])
                with open(os.path.join(ROOT, 'out', name + '.svg'), 'rb') as fh:
                    self.assertEqual(svg.encode('utf-8'), fh.read().replace(b'\r\n', b'\n'))


if __name__ == '__main__':
    unittest.main()
