from fractions import Fraction
import unittest
import xml.etree.ElementTree as ET

from export_musicxml import build_musicxml


class MusicXMLRhythmTest(unittest.TestCase):
    def test_duration_type_dots_and_tuplet_ratios_agree_in_every_voice(self):
        project = {
            'source': {'sampleRate': 48000, 'duration': 4},
            'project': {'meter': '4/4', 'tempoMap': [
                {'startSample': 0, 'bpm': 120}, {'startSample': 72000, 'bpm': 90}]},
            'notes': [
                {'id': 'dotted', 'startSample': 0, 'endSample': 18000, 'midi': 60},
                {'id': 'free', 'startSample': 22000, 'endSample': 62123, 'midi': 62},
                {'id': 'overlap', 'startSample': 24000, 'endSample': 34000, 'midi': 67},
                {'id': 'cross', 'startSample': 64000, 'endSample': 150000, 'midi': 64},
            ]}
        root = ET.fromstring(build_musicxml(project))
        self.assertEqual(len(root.findall('.//metronome')), 2)
        self.assertTrue(root.findall('.//backup'))
        self.assertTrue(root.findall('.//tie'))
        self.assertTrue(root.findall('.//rest'))
        self.assertTrue(root.findall('.//dot'))
        values = {'breve': 8, 'whole': 4, 'half': 2, 'quarter': 1,
                  'eighth': Fraction(1,2), '16th': Fraction(1,4),
                  '32nd': Fraction(1,8), '64th': Fraction(1,16)}
        for measure in root.findall('.//measure'):
            totals = {}
            for note in measure.findall('note'):
                duration = int(note.findtext('duration'))
                value = values[note.findtext('type')]*480*(2-Fraction(1,2**len(note.findall('dot'))))
                modifier = note.find('time-modification')
                if modifier is not None:
                    value *= Fraction(int(modifier.findtext('normal-notes')),
                                      int(modifier.findtext('actual-notes')))
                self.assertEqual(value, duration)
                voice = note.findtext('voice')
                totals[voice] = totals.get(voice, 0)+duration
            self.assertTrue(all(total == 1920 for total in totals.values()), totals)

    def test_sub_tick_barline_attack_does_not_overfill_measure(self):
        project = {'source': {'sampleRate':48000,'duration':4},
                   'project': {'tempoMap':[{'startSample':0,'bpm':120}]},
                   'notes':[{'id':'tiny','startSample':95999,'endSample':97000,'midi':60}]}
        root = ET.fromstring(build_musicxml(project))
        for measure in root.findall('.//measure'):
            self.assertEqual(sum(int(note.findtext('duration')) for note in measure.findall('note')),1920)


if __name__ == '__main__':
    unittest.main()
